import json
import random

from .config import project_path


class WorkflowService:
    def __init__(self, config, log):
        self.config = config
        self.log = log

    def write_prompt(self, final_prompt, image_size=None):
        workflow_config = self.config.get("workflow", {})
        source_path = project_path(workflow_config.get("source", "workflows/Anima8.json"))
        output_path = project_path(workflow_config.get("output", "workflows/Anima8.generated.json"))

        with source_path.open("r", encoding="utf-8") as handle:
            workflow = json.load(handle)

        prompt_node_id = workflow_config.get("prompt_node_id") or self._detect_prompt_node(workflow)
        prompt_input_name = workflow_config.get("prompt_input_name", "text")
        self._set_input(workflow, prompt_node_id, prompt_input_name, final_prompt)

        resolved_size = self._resolve_image_size(workflow, image_size)
        if resolved_size:
            size_node_id = workflow_config.get("size_node_id") or self._detect_size_node(workflow)
            self._set_input(workflow, size_node_id, workflow_config.get("width_input_name", "width"), resolved_size["width"])
            self._set_input(workflow, size_node_id, workflow_config.get("height_input_name", "height"), resolved_size["height"])

        seed_node_id = workflow_config.get("seed_node_id", "")
        seed_input_name = workflow_config.get("seed_input_name", "seed")
        seed = None
        if seed_node_id:
            seed = random.randint(1, 2**63 - 1)
            self._set_input(workflow, seed_node_id, seed_input_name, seed)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as handle:
            json.dump(workflow, handle, ensure_ascii=False, indent=2)

        self.log.info(
            "Workflow written.",
            source=str(source_path),
            output=str(output_path),
            prompt_node_id=str(prompt_node_id),
            image_size=resolved_size,
            seed=seed,
        )
        return workflow, str(output_path.relative_to(project_path(".")))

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

    def _resolve_image_size(self, workflow, image_size):
        width = None
        height = None
        if image_size:
            width = image_size.get("width")
            height = image_size.get("height")
        if width is None or height is None:
            workflow_config = self.config.get("workflow", {})
            width = width if width is not None else workflow_config.get("default_width")
            height = height if height is not None else workflow_config.get("default_height")
        if width is None or height is None:
            size_node_id = self.config.get("workflow", {}).get("size_node_id") or self._detect_size_node(workflow)
            inputs = workflow.get(str(size_node_id), {}).get("inputs", {})
            width = width if width is not None else inputs.get("width")
            height = height if height is not None else inputs.get("height")
        return {
            "width": normalize_dimension(width, "width"),
            "height": normalize_dimension(height, "height"),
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
