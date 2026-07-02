import json
import random

from .config import project_path, workflow_option_by_id, workflow_option_payload


class WorkflowService:
    def __init__(self, config, log):
        self.config = config
        self.log = log

    def write_prompt(self, final_prompt, image_size=None, sampling=None, workflow_id=None):
        workflow_config = workflow_option_by_id(self.config, workflow_id)
        source_path = project_path(workflow_config.get("source", "workflows/Anima8.json"))
        output_path = project_path(workflow_config.get("output", "workflows/Anima8.generated.json"))
        input_bindings = workflow_config.get("input_bindings", {})

        with source_path.open("r", encoding="utf-8") as handle:
            workflow = json.load(handle)

        prompt_binding = input_bindings.get("prompt") or workflow_binding(
            self._detect_prompt_node(workflow),
            workflow_config.get("prompt_input_name", "text"),
        )
        prompt_node_id, _ = self._set_bound_input(workflow, "prompt", prompt_binding, final_prompt)

        resolved_size = self._resolve_image_size(workflow, image_size, workflow_config)
        if resolved_size:
            self._set_bound_input(workflow, "width", input_bindings.get("width"), resolved_size["width"])
            self._set_bound_input(workflow, "height", input_bindings.get("height"), resolved_size["height"])

        resolved_sampling = self._resolve_sampling(workflow, sampling, workflow_config)
        if resolved_sampling:
            self._set_bound_input(workflow, "steps", input_bindings.get("steps"), resolved_sampling["steps"], required=False)
            self._set_bound_input(workflow, "cfg", input_bindings.get("cfg"), resolved_sampling["cfg"], required=False)

        seed_binding = input_bindings.get("seed", "")
        seed = None
        if seed_binding:
            seed = random.randint(1, 2**63 - 1)
            self._set_bound_input(workflow, "seed", seed_binding, seed)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as handle:
            json.dump(workflow, handle, ensure_ascii=False, indent=2)

        self.log.info(
            "Workflow written.",
            source=str(source_path),
            output=str(output_path),
            workflow_id=workflow_config.get("id"),
            workflow_label=workflow_config.get("label"),
            prompt_node_id=str(prompt_node_id),
            image_size=resolved_size,
            sampling=resolved_sampling,
            seed=seed,
        )
        return workflow, str(output_path.relative_to(project_path("."))), workflow_option_payload(workflow_config)

    def _set_bound_input(self, workflow, logical_name, binding, value, required=True):
        if not binding:
            if required:
                raise ValueError(f"Workflow input binding '{logical_name}' is not configured.")
            return None, None
        node_id, input_name = parse_workflow_input_binding(binding, logical_name)
        self._set_input(workflow, node_id, input_name, value)
        return node_id, input_name

    def _get_bound_input(self, workflow, logical_name, workflow_config):
        binding = workflow_config.get("input_bindings", {}).get(logical_name)
        if not binding:
            return None
        node_id, input_name = parse_workflow_input_binding(binding, logical_name)
        return workflow.get(str(node_id), {}).get("inputs", {}).get(input_name)

    def _set_input(self, workflow, node_id, input_name, value):
        node_id = str(node_id)
        if node_id not in workflow:
            raise ValueError(f"Workflow node '{node_id}' was not found. Check config.json.")
        inputs = workflow[node_id].setdefault("inputs", {})
        if input_name not in inputs:
            raise ValueError(f"Input '{input_name}' was not found on workflow node '{node_id}'.")
        inputs[input_name] = value

    @staticmethod
    def _detect_prompt_node(workflow):
        for node_id, node in workflow.items():
            title = node.get("_meta", {}).get("title", "").lower()
            inputs = node.get("inputs", {})
            if "text" in inputs and "prompt" in title and "negative" not in title:
                return node_id
        raise ValueError("Could not auto-detect prompt node. Set workflow.prompt_node_id in config.json.")

    def _resolve_image_size(self, workflow, image_size, workflow_config):
        width = None
        height = None
        if image_size:
            width = image_size.get("width")
            height = image_size.get("height")
        if width is None or height is None:
            defaults = workflow_config.get("defaults", {})
            width = width if width is not None else defaults.get("width", workflow_config.get("default_width"))
            height = height if height is not None else defaults.get("height", workflow_config.get("default_height"))
        if width is None or height is None:
            width = width if width is not None else self._get_bound_input(workflow, "width", workflow_config)
            height = height if height is not None else self._get_bound_input(workflow, "height", workflow_config)
        if width is None or height is None:
            size_node_id = self._detect_size_node(workflow)
            inputs = workflow.get(str(size_node_id), {}).get("inputs", {})
            width = width if width is not None else inputs.get("width")
            height = height if height is not None else inputs.get("height")
        return {
            "width": normalize_dimension(width, "width"),
            "height": normalize_dimension(height, "height"),
        }

    def _resolve_sampling(self, workflow, sampling, workflow_config):
        steps = None
        cfg = None
        if sampling:
            steps = sampling.get("steps")
            cfg = sampling.get("cfg")
        if steps is None or cfg is None:
            defaults = workflow_config.get("defaults", {})
            steps = steps if steps is not None else defaults.get("steps")
            cfg = cfg if cfg is not None else defaults.get("cfg")
        if steps is None or cfg is None:
            steps = steps if steps is not None else self._get_bound_input(workflow, "steps", workflow_config)
            cfg = cfg if cfg is not None else self._get_bound_input(workflow, "cfg", workflow_config)
        if steps is None and cfg is None:
            return None
        return {
            "steps": normalize_steps(steps),
            "cfg": normalize_cfg(cfg),
        }

    @staticmethod
    def _detect_size_node(workflow):
        for node_id, node in workflow.items():
            inputs = node.get("inputs", {})
            if "width" in inputs and "height" in inputs:
                return node_id
        raise ValueError("Could not auto-detect image size node. Set workflow.size_node_id in config.json.")


def normalize_dimension(value, name):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Image {name} must be a number.")
    if number < 64 or number > 4096:
        raise ValueError(f"Image {name} must be between 64 and 4096.")
    return number


def normalize_steps(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError("Sampling steps must be a number.")
    if number < 1 or number > 150:
        raise ValueError("Sampling steps must be between 1 and 150.")
    return number


def normalize_cfg(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("CFG must be a number.")
    if number < 0 or number > 30:
        raise ValueError("CFG must be between 0 and 30.")
    if number.is_integer():
        return int(number)
    return number


def parse_workflow_input_binding(binding, logical_name):
    parts = str(binding or "").split(".")
    if len(parts) != 3 or parts[1] not in ("input", "inputs"):
        raise ValueError(
            f"Workflow input binding '{logical_name}' must look like '24.inputs.steps'."
        )
    return parts[0], parts[2]


def workflow_binding(node_id, input_name):
    return f"{node_id}.inputs.{input_name}"
