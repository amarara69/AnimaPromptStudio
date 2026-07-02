import json
import re
from copy import deepcopy
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

DEFAULT_CONFIG = {
    "server": {"host": "127.0.0.1", "port": 7862},
    "llm": {
        "base_url": "",
        "api_key": "",
        "model": "",
        "timeout_seconds": 60,
    },
    "comfyui": {
        "base_url": "http://127.0.0.1:8188",
        "client_id": "anima-ui",
        "poll_interval_seconds": 1,
        "timeout_seconds": 300,
    },
    "workflow": {
        "default": "anima8",
        "source": "workflows/Anima8.json",
        "output": "workflows/Anima8.generated.json",
        "input_bindings": {
            "prompt": "11.inputs.text",
            "seed": "24.inputs.seed",
            "width": "12.inputs.width",
            "height": "12.inputs.height",
            "steps": "24.inputs.steps",
            "cfg": "24.inputs.cfg",
        },
        "defaults": {
            "width": 1024,
            "height": 1536,
            "steps": 10,
            "cfg": 1,
        },
        "options": [
            {
                "id": "anima8",
                "label": "Anima8",
                "source": "workflows/Anima8.json",
                "output": "workflows/Anima8.generated.json",
                "input_bindings": {
                    "prompt": "11.inputs.text",
                    "seed": "24.inputs.seed",
                    "width": "12.inputs.width",
                    "height": "12.inputs.height",
                    "steps": "24.inputs.steps",
                    "cfg": "24.inputs.cfg",
                },
                "defaults": {
                    "width": 1024,
                    "height": 1536,
                    "steps": 10,
                    "cfg": 1,
                },
            },
        ],
        "input_binding_descriptions": {
            "prompt": "Final positive prompt text written into the workflow.",
            "seed": "Random seed generated for each run. Set this binding to an empty string to leave the workflow seed unchanged.",
            "width": "Image width from the UI.",
            "height": "Image height from the UI.",
            "steps": "Sampler step count from the UI.",
            "cfg": "Classifier-free guidance scale from the UI.",
        },
    },
    "data": {
        "tag_dir": "data/anima_tools",
        "tag_file": "data/tags.json",
        "manifest_file": "data/source_manifest.json",
        "generated_dir": "data/generated",
        "image_cache_dir": "data/image_cache",
    },
    "image_cache": {
        "timeout_seconds": 45,
    },
    "raw_prompt": {
        "default_prefix": "masterpiece, best quality, score_9, score_8, highres, 2025, newest, safe,"
    },
}


def project_path(value):
    path = Path(value)
    if path.is_absolute():
        return path
    return ROOT / path


def deep_merge(base, override):
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path=None):
    config_path = project_path(path or "config.json")
    if not config_path.exists():
        return deepcopy(DEFAULT_CONFIG)
    with config_path.open("r", encoding="utf-8") as handle:
        loaded = json.load(handle)
    return normalize_config(deep_merge(DEFAULT_CONFIG, loaded), loaded)


def normalize_config(config, loaded):
    workflow = config.setdefault("workflow", {})
    loaded_workflow = loaded.get("workflow", {}) if isinstance(loaded, dict) else {}
    normalize_workflow_entry(workflow, loaded_workflow)

    loaded_options = loaded_workflow.get("options")
    if isinstance(loaded_options, list) and loaded_options:
        workflow["options"] = [
            normalize_workflow_option(workflow, option, index)
            for index, option in enumerate(loaded_options)
            if isinstance(option, dict)
        ]
    else:
        workflow["options"] = [normalize_workflow_option(workflow, workflow, 0, legacy=True)]

    if not workflow["options"]:
        workflow["options"] = [normalize_workflow_option(workflow, workflow, 0, legacy=True)]

    option_ids = {option.get("id") for option in workflow["options"]}
    if workflow.get("default") not in option_ids:
        normalized_default = slugify(workflow.get("default"))
        workflow["default"] = normalized_default if normalized_default in option_ids else workflow["options"][0].get("id")
    return config


def normalize_workflow_entry(workflow, loaded_workflow):
    input_bindings = workflow.setdefault("input_bindings", {})
    explicit_bindings = loaded_workflow.get("input_bindings") or {}

    legacy_bindings = legacy_workflow_bindings(loaded_workflow)
    for key, binding in legacy_bindings.items():
        if key not in explicit_bindings:
            input_bindings[key] = binding

    defaults = workflow.setdefault("defaults", {})
    for new_key, old_key in (("width", "default_width"), ("height", "default_height")):
        if old_key in loaded_workflow and new_key not in (loaded_workflow.get("defaults") or {}):
            defaults[new_key] = loaded_workflow[old_key]
    return workflow


def normalize_workflow_option(root_workflow, option, index, legacy=False):
    root_source = root_workflow.get("source", "workflows/Anima8.json")
    source = option.get("source") or root_source
    base = {
        "id": option.get("id") or slugify(Path(source).stem) or f"workflow-{index + 1}",
        "label": option.get("label") or Path(source).stem or f"Workflow {index + 1}",
        "source": source,
        "output": option.get("output") or (
            root_workflow.get("output") if legacy else default_workflow_output(source)
        ),
        "input_bindings": deepcopy(root_workflow.get("input_bindings", {})),
        "defaults": deepcopy(root_workflow.get("defaults", {})),
    }
    normalized = deep_merge(base, option)
    normalize_workflow_entry(normalized, option)
    normalized["id"] = slugify(normalized.get("id")) or f"workflow-{index + 1}"
    normalized["label"] = str(normalized.get("label") or normalized["id"])
    return normalized


def default_workflow_output(source):
    path = Path(source or "workflow.json")
    return str(path.with_name(f"{path.stem}.generated{path.suffix or '.json'}")).replace("\\", "/")


def slugify(value):
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(value or "").strip().lower()).strip("-")
    return slug[:80]


def workflow_options(config):
    workflow = config.get("workflow", {})
    options = workflow.get("options")
    if isinstance(options, list) and options:
        return options
    return [workflow]


def workflow_option_by_id(config, workflow_id=None):
    options = workflow_options(config)
    requested = str(workflow_id or config.get("workflow", {}).get("default") or "").strip()
    if requested:
        normalized_requested = slugify(requested)
        for option in options:
            if str(option.get("id")) in (requested, normalized_requested):
                return option
        raise ValueError(f"Workflow '{requested}' is not configured.")
    return options[0]


def workflow_option_payload(option):
    defaults = option.get("defaults", {})
    return {
        "id": option.get("id", ""),
        "label": option.get("label") or option.get("id", ""),
        "source": option.get("source", ""),
        "output": option.get("output", ""),
        "defaults": {
            "width": defaults.get("width"),
            "height": defaults.get("height"),
            "steps": defaults.get("steps"),
            "cfg": defaults.get("cfg"),
        },
    }


def workflow_option_payloads(config):
    return [workflow_option_payload(option) for option in workflow_options(config)]


def legacy_workflow_bindings(workflow):
    bindings = {}
    if workflow.get("prompt_node_id"):
        bindings["prompt"] = workflow_binding(
            workflow.get("prompt_node_id"),
            workflow.get("prompt_input_name", "text"),
        )
    if "seed_node_id" in workflow:
        bindings["seed"] = workflow_binding(
            workflow.get("seed_node_id"),
            workflow.get("seed_input_name", "seed"),
        ) if workflow.get("seed_node_id") else ""
    if workflow.get("size_node_id"):
        bindings["width"] = workflow_binding(
            workflow.get("size_node_id"),
            workflow.get("width_input_name", "width"),
        )
        bindings["height"] = workflow_binding(
            workflow.get("size_node_id"),
            workflow.get("height_input_name", "height"),
        )
    return bindings


def workflow_binding(node_id, input_name):
    return f"{node_id}.inputs.{input_name}"
