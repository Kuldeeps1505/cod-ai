import base64

import httpx

from .base import Provider, ProviderError
from .http import request_json


class LocalProvider(Provider):
    name = "ollama"
    capabilities = frozenset({"text", "vision"})

    def __init__(self, models, port, timeout):
        self.models = models
        self.base_url = f"http://127.0.0.1:{port}"
        self.timeout = timeout

    def model(self, capability):
        return self.models.get(capability)

    def _text(self, messages, max_tokens, temperature, *, structured=False, image=None):
        model = self.model("vision" if image is not None else "text")
        if not model:
            raise ProviderError("configuration", "Set OLLAMA_MODEL or OLLAMA_VISION_MODEL to an installed model.")
        if image is not None:
            messages = [*messages[:-1], {
                **messages[-1], "images": [base64.b64encode(image.data).decode("ascii")],
            }]
        payload = {"model": model, "messages": messages, "stream": False,
                   "options": {"num_predict": max_tokens, "temperature": temperature}}
        if structured:
            payload["format"] = "json"
        with httpx.Client(base_url=self.base_url, timeout=self.timeout, trust_env=False) as client:
            reply = request_json(client, self.name, "POST", "/api/chat", json=payload)
        return (reply.get("message") or {}).get("content")

    def check_health(self):
        with self.observe("check_health", "text"), httpx.Client(
            base_url=self.base_url, timeout=self.timeout, trust_env=False,
        ) as client:
            reply = request_json(client, self.name, "GET", "/api/tags")
        return {**super().check_health(), "status": "reachable", "models": reply.get("models", [])}
