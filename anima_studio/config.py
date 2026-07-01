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
        "prompt_node_id": "11",
        "prompt_input_name": "text",
        "seed_node_id": "24",
        "seed_input_name": "seed",
        "size_node_id": "12",
        "width_input_name": "width",
        "height_input_name": "height",
        "default_width": 1024,
        "default_height": 1536,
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
    return deep_merge(DEFAULT_CONFIG, loaded)
