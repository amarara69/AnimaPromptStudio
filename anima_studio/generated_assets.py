import json
import mimetypes
import re
from datetime import datetime
from pathlib import Path

import requests

from .config import project_path


IMAGE_EXTENSIONS = {".apng", ".avif", ".gif", ".jpeg", ".jpg", ".png", ".webp"}


class GeneratedAssetStore:
    def __init__(self, config, log):
        self.config = config
        self.log = log

    def root_dir(self):
        return project_path(self.config.get("data", {}).get("generated_dir", "data/generated"))

    def list_runs(self, *, limit=100, query="", page=1, page_size=None):
        output_dir = self.root_dir()
        if not output_dir.exists():
            return {
                "items": [],
                "total": 0,
                "page": 1,
                "page_size": normalize_page_size(page_size or limit),
                "page_count": 1,
                "dir": relative_to_project(output_dir),
            }

        query = str(query or "").strip().lower()
        runs = []
        for run_dir in sorted((path for path in output_dir.iterdir() if path.is_dir()), key=dir_sort_time, reverse=True):
            run = self._run_payload(run_dir, output_dir)
            if not run:
                continue
            if query and query not in searchable_run_text(run):
                continue
            runs.append(run)

        page_size = normalize_page_size(page_size or limit)
        total = len(runs)
        page_count = max(1, (total + page_size - 1) // page_size)
        page = normalize_page(page, page_count)
        start = (page - 1) * page_size
        end = start + page_size
        return {
            "items": runs[start:end],
            "total": total,
            "page": page,
            "page_size": page_size,
            "page_count": page_count,
            "dir": relative_to_project(output_dir),
        }

    def save_run(self, *, final_prompt, mode, selected_tags, workflow_path, comfy_payload, label="selected", tags=None, image_size=None, sampling=None, workflow=None):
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
            "sampling": sampling or {},
            "tags": tags or [],
            "workflow_path": workflow_path,
            "workflow": workflow or {},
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

    def _run_payload(self, run_dir, output_dir):
        metadata = read_json(run_dir / "metadata.json")
        prompt_path = run_dir / "prompt.txt"
        prompt = str(metadata.get("final_prompt") or "")
        if not prompt and prompt_path.exists():
            prompt = prompt_path.read_text(encoding="utf-8")

        images = self._run_images(run_dir, output_dir, metadata)
        created_at = metadata.get("created_at") or datetime.fromtimestamp(dir_sort_time(run_dir)).isoformat(timespec="seconds")
        selected_tags = metadata.get("selected_tags") or []
        lightweight_metadata = {
            "created_at": created_at,
            "label": metadata.get("label") or run_dir.name,
            "mode": metadata.get("mode") or "",
            "final_prompt": prompt,
            "selected_tags": selected_tags,
            "image_size": metadata.get("image_size") or {},
            "sampling": metadata.get("sampling") or {},
            "workflow_path": metadata.get("workflow_path") or "",
            "workflow": metadata.get("workflow") or {},
            "comfyui": metadata.get("comfyui") or {},
            "saved_images": metadata.get("saved_images") or [],
            "errors": metadata.get("errors") or [],
            "tags": compact_tags(metadata.get("tags") or []),
        }
        return {
            "name": run_dir.name,
            "dir": relative_to_project(run_dir),
            "created_at": created_at,
            "label": lightweight_metadata["label"],
            "mode": lightweight_metadata["mode"],
            "final_prompt": prompt,
            "selected_tags": selected_tags,
            "image_size": lightweight_metadata["image_size"],
            "sampling": lightweight_metadata["sampling"],
            "workflow": lightweight_metadata["workflow"],
            "prompt_path": relative_to_project(prompt_path) if prompt_path.exists() else "",
            "metadata_path": relative_to_project(run_dir / "metadata.json") if (run_dir / "metadata.json").exists() else "",
            "images": images,
            "errors": lightweight_metadata["errors"],
            "metadata": lightweight_metadata,
        }

    def _run_images(self, run_dir, output_dir, metadata):
        images = []
        seen = set()
        for item in metadata.get("saved_images") or []:
            asset_path = asset_relative_path(item.get("path"), output_dir)
            if not asset_path:
                continue
            image_path = output_dir / asset_path
            if image_path.exists():
                seen.add(str(image_path.resolve()))
                images.append({
                    "path": item.get("path"),
                    "asset_path": asset_path,
                    "filename": item.get("filename") or image_path.name,
                    "bytes": item.get("bytes") or image_path.stat().st_size,
                    "content_type": item.get("content_type") or mimetypes.guess_type(image_path.name)[0] or "",
                    "source": item.get("source") or {},
                })

        for image_path in sorted((path for path in run_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS), key=lambda path: path.name):
            resolved = str(image_path.resolve())
            if resolved in seen:
                continue
            images.append({
                "path": relative_to_project(image_path),
                "asset_path": str(image_path.resolve().relative_to(output_dir.resolve())).replace("\\", "/"),
                "filename": image_path.name,
                "bytes": image_path.stat().st_size,
                "content_type": mimetypes.guess_type(image_path.name)[0] or "",
                "source": {},
            })
        return images


def safe_filename(value):
    value = Path(str(value or "")).name
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip(".-")
    return value[:120]


def normalize_page(value, page_count):
    try:
        page = int(value)
    except (TypeError, ValueError):
        page = 1
    return min(max(page, 1), max(int(page_count or 1), 1))


def normalize_page_size(value):
    try:
        page_size = int(value)
    except (TypeError, ValueError):
        page_size = 24
    return max(1, min(page_size, 100))


def relative_to_project(path):
    try:
        return str(Path(path).resolve().relative_to(project_path("."))).replace("\\", "/")
    except ValueError:
        return str(path)


def read_json(path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def dir_sort_time(path):
    metadata_path = path / "metadata.json"
    if metadata_path.exists():
        return metadata_path.stat().st_mtime
    return path.stat().st_mtime


def asset_relative_path(path_value, output_dir):
    if not path_value:
        return ""
    try:
        path = project_path(path_value)
        return str(path.resolve().relative_to(output_dir.resolve())).replace("\\", "/")
    except ValueError:
        return ""


def compact_tags(tags):
    compact = []
    for tag in tags:
        if not isinstance(tag, dict):
            continue
        compact.append({
            "id": tag.get("id", ""),
            "type": tag.get("type", ""),
            "name": tag.get("name", ""),
            "raw": tag.get("raw", ""),
            "source": tag.get("source", ""),
            "source_group": tag.get("source_group", ""),
        })
    return compact


def searchable_run_text(run):
    parts = [
        run.get("name", ""),
        run.get("label", ""),
        run.get("mode", ""),
        (run.get("workflow") or {}).get("id", ""),
        (run.get("workflow") or {}).get("label", ""),
        run.get("final_prompt", ""),
        " ".join(run.get("selected_tags") or []),
    ]
    return "\n".join(str(part) for part in parts).lower()
