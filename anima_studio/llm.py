import requests

from .config import project_path
from .prompting import build_llm_user_message, clean_llm_output


class LLMClient:
    def __init__(self, config, log):
        self.config = config
        self.log = log

    def generate(self, tags, extra_direction):
        llm_config = self.config.get("llm", {})
        base_url = llm_config.get("base_url", "").rstrip("/")
        api_key = llm_config.get("api_key", "")
        model = llm_config.get("model", "")
        timeout = int(llm_config.get("timeout_seconds", 60))

        if not base_url or not api_key or not model:
            raise ValueError("LLM base_url, api_key, and model must be configured in config.json.")

        system_prompt = project_path("prompt.txt").read_text(encoding="utf-8")
        url = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": build_llm_user_message(tags, extra_direction)},
            ],
            "temperature": 0.7,
        }
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self.log.info("Calling LLM.", model=model, url=url)
        response = requests.post(url, json=payload, headers=headers, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        prompt = clean_llm_output(content)
        if not prompt:
            raise ValueError("LLM returned an empty prompt.")
        self.log.info("LLM prompt generated.")
        return prompt
