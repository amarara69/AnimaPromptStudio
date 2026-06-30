import json
import mimetypes
import re
from datetime import datetime
from pathlib import Path

import requests

from .config import project_path


class GeneratedAssetStore:
    def __init__(self, config, log):
        self.config = config
        self.log = log

    def save_run(self, *, final_prompt, mode, selected_tags, workflow_path, comfy_payload, label="selected", tags=None, image_size=None):
        run_dir = self._create_run_dir(label, comfy_payload.get("prompt_id"))
        saved_images = []
        errors = []

        prompt_path = run_dir / "prompt.txt"
        prompt_path.write_text(final_prompt or "", encoding="utf-8")

        for index, image in enumerate(comfy_payload.get("images") or [], start=1):
            try:
                saved_images.append(self._save_image(run_dir, index, image))
            except Exception as exc:
                error = {"image": image, "error": str(exc)}
                errors.append(error)
                self.log.error("Failed to save generated image.", **error)

        metadata = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "label": label,
            "mode": mode,
            "final_prompt": final_prompt,
            "selected_tags": selected_tags,
            "image_size": image_size or {},
            "tags": tags or [],
            "workflow_path": workflow_path,
            "comfyui": {
                "submitted": comfy_payload.get("submitted", False),
                "prompt_id": comfy_payload.get("prompt_id"),
                "images": comfy_payload.get("images") or [],
            },
            "saved_images": saved_images,
            "errors": errors,
        }
        metadata_path = run_dir / "metadata.json"
        metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

        self.log.info(
            "Saved generation output.",
            path=relative_to_project(run_dir),
            image_count=len(saved_images),
            error_count=len(errors),
        )
        return {
            "dir": relative_to_project(run_dir),
            "prompt": relative_to_project(prompt_path),
            "metadata": relative_to_project(metadata_path),
            "images": saved_images,
            "errors": errors,
        }

    def _save_image(self, run_dir, index, image):
        base_url = self.config.get("comfyui", {}).get("base_url", "http://127.0.0.1:8188").rstrip("/")
        params = {
            "filename": image.get("filename", ""),
            "type": image.get("type", "output"),
            "subfolder": image.get("subfolder", ""),
        }
        response = requests.get(f"{base_url}/view", params=params, timeout=60)
        response.raise_for_status()

        filename = safe_filename(image.get("filename")) or f"image-{index:03d}"
        extension = Path(filename).suffix
        if not extension:
            extension = mimetypes.guess_extension(response.headers.get("Content-Type", "").split(";")[0]) or ".png"
            filename = f"{filename}{extension}"
        target = run_dir / f"{index:03d}-{filename}"
        target.write_bytes(response.content)
        return {
            "path": relative_to_project(target),
            "filename": target.name,
            "source": image,
            "content_type": response.headers.get("Content-Type", ""),
            "bytes": len(response.content),
        }

    def _create_run_dir(self, label, prompt_id=None):
        output_dir = project_path(self.config.get("data", {}).get("generated_dir", "data/generated"))
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        suffix = safe_filename(prompt_id) if prompt_id else ""
        base_name = "-".join(part for part in [stamp, safe_filename(label), suffix] if part)
        run_dir = output_dir / base_name
        counter = 2
        while run_dir.exists():
            run_dir = output_dir / f"{base_name}-{counter}"
            counter += 1
        run_dir.mkdir(parents=True)
        return run_dir


def safe_filename(value):
    value = Path(str(value or "")).name
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip(".-")
    return value[:120]


def relative_to_project(path):
    try:
        return str(Path(path).resolve().relative_to(project_path("."))).replace("\\", "/")
    except ValueError:
        return str(path)
