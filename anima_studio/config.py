import json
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
    return config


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
