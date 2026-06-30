import time
from urllib.parse import urlencode

import requests


class ComfyUIClient:
    def __init__(self, config, log):
        self.config = config
        self.log = log

    def status(self):
        base_url = self._base_url()
        try:
            response = requests.get(f"{base_url}/system_stats", timeout=3)
            return {"ok": response.ok, "base_url": base_url}
        except requests.RequestException as exc:
            return {"ok": False, "base_url": base_url, "error": str(exc)}

    def generate(self, workflow):
        comfy_config = self.config.get("comfyui", {})
        base_url = self._base_url()
        timeout = int(comfy_config.get("timeout_seconds", 300))
        interval = float(comfy_config.get("poll_interval_seconds", 1))
        payload = {
            "prompt": workflow,
            "client_id": comfy_config.get("client_id", "anima-ui"),
        }

        self.log.info("Submitting workflow to ComfyUI.", url=f"{base_url}/prompt")
        response = requests.post(f"{base_url}/prompt", json=payload, timeout=30)
        response.raise_for_status()
        prompt_id = response.json().get("prompt_id")
        if not prompt_id:
            raise ValueError("ComfyUI did not return prompt_id.")
        self.log.info("ComfyUI prompt submitted.", prompt_id=prompt_id)

        history = self._wait_for_history(base_url, prompt_id, timeout, interval)
        images = self._extract_images(history)
        self.log.info("ComfyUI generation finished.", prompt_id=prompt_id, image_count=len(images))
        return {"submitted": True, "prompt_id": prompt_id, "images": images}

    def _wait_for_history(self, base_url, prompt_id, timeout, interval):
        deadline = time.time() + timeout
        while time.time() < deadline:
            response = requests.get(f"{base_url}/history/{prompt_id}", timeout=30)
            response.raise_for_status()
            data = response.json()
            if prompt_id in data:
                return data[prompt_id]
            time.sleep(interval)
        raise TimeoutError(f"Timed out waiting for ComfyUI prompt_id {prompt_id}.")

    @staticmethod
    def _extract_images(history):
        images = []
        for node_output in history.get("outputs", {}).values():
            for image in node_output.get("images", []):
                params = {
                    "filename": image.get("filename", ""),
                    "type": image.get("type", "output"),
                    "subfolder": image.get("subfolder", ""),
                }
                image = dict(image)
                image["url"] = f"/api/comfy-image?{urlencode(params)}"
                images.append(image)
        return images

    def _base_url(self):
        return self.config.get("comfyui", {}).get("base_url", "http://127.0.0.1:8188").rstrip("/")
