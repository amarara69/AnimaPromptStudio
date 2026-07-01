import hashlib
import json
import mimetypes
import uuid
from pathlib import Path
from urllib.parse import quote, urlparse

import requests
from flask import send_file

from .config import project_path


DEFAULT_TIMEOUT_SECONDS = 45
USER_AGENT = "Anima-Prompt-Studio/1.0"


class ImageCache:
    def __init__(self, config, log):
        self.config = config
        self.log = log
        self.cache_dir = project_path(config["data"].get("image_cache_dir", "data/image_cache"))
        self.timeout = int(config.get("image_cache", {}).get("timeout_seconds") or DEFAULT_TIMEOUT_SECONDS)

    def cached_url(self, remote_url):
        remote_url = normalize_remote_url(remote_url)
        if not remote_url:
            return ""
        digest = url_digest(remote_url)
        return f"/api/cached-image/{digest}?url={quote(remote_url, safe='')}"

    def tag_payload(self, tag):
        payload = dict(tag)
        remote_url = normalize_remote_url(payload.get("image"))
        if remote_url:
            payload["remote_image"] = remote_url
            payload["image"] = self.cached_url(remote_url)
            payload["has_image"] = True
        else:
            payload["has_image"] = False
        return payload

    def send(self, digest, remote_url):
        remote_url = normalize_remote_url(remote_url)
        if not remote_url:
            raise ValueError("Missing image URL.")
        expected_digest = url_digest(remote_url)
        if digest != expected_digest:
            raise ValueError("Image cache key does not match URL.")

        image_path, metadata_path = self._paths_for(remote_url)
        if not image_path.exists():
            self._download(remote_url, image_path, metadata_path)
        metadata = read_metadata(metadata_path)
        content_type = metadata.get("content_type") or guess_content_type(remote_url)
        return send_file(image_path, mimetype=content_type, max_age=86400, conditional=True)

    def _paths_for(self, remote_url):
        digest = url_digest(remote_url)
        bucket = self.cache_dir / digest[:2]
        return bucket / f"{digest}.img", bucket / f"{digest}.json"

    def _download(self, remote_url, image_path, metadata_path):
        parsed = urlparse(remote_url)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("Only HTTP and HTTPS image URLs can be cached.")

        image_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = image_path.with_name(f"{image_path.name}.{uuid.uuid4().hex}.tmp")
        response = requests.get(
            remote_url,
            headers={"User-Agent": USER_AGENT},
            timeout=self.timeout,
        )
        response.raise_for_status()

        content_type = clean_content_type(response.headers.get("Content-Type")) or guess_content_type(remote_url)
        if not content_type.startswith("image/"):
            raise ValueError(f"Remote URL did not return an image: {content_type or 'unknown content type'}")

        temp_path.write_bytes(response.content)
        temp_path.replace(image_path)
        metadata_path.write_text(
            json.dumps({
                "source_url": remote_url,
                "content_type": content_type,
                "bytes": image_path.stat().st_size,
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.log.info("Cached remote image.", url=remote_url, path=str(image_path), bytes=image_path.stat().st_size)


def normalize_remote_url(value):
    url = str(value or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return ""
    return url


def url_digest(remote_url):
    return hashlib.sha256(remote_url.encode("utf-8")).hexdigest()


def clean_content_type(value):
    return str(value or "").split(";", 1)[0].strip().lower()


def guess_content_type(remote_url):
    parsed = urlparse(remote_url)
    return mimetypes.guess_type(Path(parsed.path).name)[0] or "application/octet-stream"


def read_metadata(path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
