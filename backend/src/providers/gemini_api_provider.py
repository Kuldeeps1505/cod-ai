import base64
import math
import os
import re
import stat
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from .base import ImageOutput, Provider, ProviderError
from .http import request_json

MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
SLOT_DIRECTORY = Path(f"/tmp/codai-gemini-{os.getuid()}") if os.name == "posix" else None
IMAGE_RATIOS = frozenset({"1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"})


@contextmanager
def inference_slot(timeout: float):
    # Use one lock for text, vision, generation and editing across all local processes.
    # The kernel releases the lock if a worker exits or is killed.
    if SLOT_DIRECTORY is None:
        raise ProviderError("configuration", "Run the Gemini provider in a POSIX environment such as Linux or WSL.")
    import fcntl

    directory = SLOT_DIRECTORY
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        metadata = directory.lstat()
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            raise OSError("Unsafe lock directory.")
        fd = os.open(directory / "inference.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError:
        raise ProviderError("configuration", "Gemini needs a private, writable local inference lock directory.") from None

    with os.fdopen(fd, "r+") as lock:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderError("busy", "Gemini is processing another request. Try again shortly.")
                time.sleep(min(0.05, remaining))
        cooldown = lock.read(64).strip()
        try:
            remaining = math.ceil(float(cooldown) - time.time()) if cooldown else 0
        except (ValueError, OverflowError):
            remaining = 0
        if remaining > 0:
            raise ProviderError("rate_limit", "Gemini quota or rate limit reached. Wait or switch providers.", remaining)
        try:
            yield
        except ProviderError as exc:
            if exc.code == "rate_limit" and exc.retry_after is not None:
                lock.seek(0)
                lock.write(str(time.time() + exc.retry_after))
                lock.truncate()
            raise


class GeminiApiProvider(Provider):
    name = "gemini_api"
    capabilities = frozenset({"text", "vision", "image", "edit"})

    def __init__(self, api_key: str | None, models: dict, timeout: float):
        self.api_key = api_key
        self.models = models
        self.timeout = timeout

    def model(self, capability):
        return self.models.get(capability)

    @contextmanager
    def _client(self):
        if not self.api_key:
            raise ProviderError("configuration", "Configure GEMINI_API_KEY on the backend or select another AI provider.")
        with inference_slot(self.timeout), httpx.Client(
            base_url="https://generativelanguage.googleapis.com/v1beta/",
            headers={"x-goog-api-key": self.api_key}, timeout=self.timeout,
            follow_redirects=False,
        ) as client:
            yield client

    def list_models(self):
        with self.observe("list_models", "text"), self._client() as client:
            discovered = []
            params = {"pageSize": 100}
            for _ in range(20):
                response = request_json(client, self.name, "GET", "models", params=params)
                models = response.get("models") or []
                if not isinstance(models, list):
                    raise ProviderError("invalid_json", "Gemini returned an invalid model list.")
                discovered.extend(
                    {"name": item["name"], "methods": item.get("supportedGenerationMethods") or []}
                    for item in models
                    if isinstance(item, dict) and isinstance(item.get("name"), str)
                )
                token = response.get("nextPageToken")
                if not token:
                    return discovered
                params["pageToken"] = token
            raise ProviderError("unavailable", "Gemini model discovery did not finish. Try again later.")

    def check_health(self):
        models = self.list_models()
        available = {item["name"] for item in models if "generateContent" in item["methods"]}
        return {
            **super().check_health(),
            "status": "reachable",
            "models": models,
            "unavailable_configured_models": sorted({
                name for name in self.models.values() if name and f"models/{name}" not in available
            }),
        }

    def _generate(self, capability, contents, config, *, system=None):
        with self._client() as client:
            model = self.model(capability)
            if not model or not MODEL_NAME.fullmatch(model):
                raise ProviderError(
                    "configuration",
                    f"Set a Gemini {capability} model discovered with the model-list smoke command.",
                )
            payload = {"contents": contents, "generationConfig": config}
            if system:
                payload["systemInstruction"] = {"parts": [{"text": system}]}
            reply = request_json(client, self.name, "POST", f"models/{model}:generateContent", json=payload)
        candidates = reply.get("candidates") or []
        feedback = reply.get("promptFeedback") or {}
        if not isinstance(candidates, list) or not isinstance(feedback, dict):
            raise ProviderError("invalid_json", "Gemini returned an invalid response.")
        candidate = candidates[0] if candidates else {}
        if not isinstance(candidate, dict):
            raise ProviderError("invalid_json", "Gemini returned an invalid candidate.")
        finish_reason = candidate.get("finishReason")
        if feedback.get("blockReason") or finish_reason in (
            "SAFETY", "IMAGE_SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "RECITATION", "IMAGE_PROHIBITED_CONTENT",
        ):
            raise ProviderError("rejected", "Gemini could not return this result. Check the prompt and input.")
        if finish_reason == "MAX_TOKENS":
            raise ProviderError("empty_response", "Gemini reached its output limit before completing the response.")
        content = candidate.get("content") or {}
        parts = content.get("parts") or [] if isinstance(content, dict) else None
        if not isinstance(parts, list) or not all(isinstance(part, dict) for part in parts):
            raise ProviderError("invalid_json", "Gemini returned invalid content.")
        return parts

    @staticmethod
    def _image_part(image):
        return {"inlineData": {
            "mimeType": image.mime_type,
            "data": base64.b64encode(image.data).decode("ascii"),
        }}

    def _text(self, messages, max_tokens, temperature, *, structured=False, image=None):
        system = "\n".join(message["content"] for message in messages if message["role"] == "system")
        contents = [
            {"role": "model" if message["role"] == "assistant" else "user",
             "parts": [{"text": message["content"]}]}
            for message in messages if message["role"] != "system"
        ]
        if image is not None:
            contents[-1]["parts"].append(self._image_part(image))
        # Allow headroom for models whose output budget includes thinking tokens.
        config = {"maxOutputTokens": max(4096, max_tokens), "temperature": temperature}
        if structured:
            config["responseMimeType"] = "application/json"
        parts = self._generate("vision" if image is not None else "text", contents, config, system=system)
        return "".join(part["text"] for part in parts if isinstance(part.get("text"), str) and not part.get("thought"))

    def _image(self, prompt, *, aspect_ratio=None, image=None):
        parts = [{"text": f"{prompt}\nReturn an original image generated for this request."}]
        if image is not None:
            parts.insert(0, self._image_part(image))
        config = {"responseModalities": ["TEXT", "IMAGE"]}
        parameters = {}
        if aspect_ratio in IMAGE_RATIOS:
            config["imageConfig"] = {"aspectRatio": aspect_ratio}
            parameters["requested_aspect_ratio"] = aspect_ratio
        result = self._generate("edit" if image is not None else "image", [{"role": "user", "parts": parts}], config)
        for part in result:
            blob = part.get("inlineData") or {}
            if part.get("thought") or not isinstance(blob, dict) or not str(blob.get("mimeType", "")).startswith("image/"):
                continue
            try:
                encoded = blob["data"]
                if not isinstance(encoded, str) or len(encoded) > 40 * 1024 * 1024:
                    raise ValueError("Invalid or oversized image data.")
                data = base64.b64decode(encoded, validate=True)
            except (KeyError, ValueError):
                raise ProviderError("image_download", "Gemini returned an image that could not be decoded.") from None
            return ImageOutput(data, parameters)
        raise ProviderError("missing_image", "Gemini returned no generated image. Check the image model or revise the prompt.")
