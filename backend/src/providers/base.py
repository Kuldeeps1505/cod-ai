import json
import logging
import re
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal, TypeVar

from pydantic import BaseModel

Capability = Literal["text", "vision", "image", "edit"]
IMAGE_RATIOS = frozenset({"1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"})
Result = TypeVar("Result", bound=BaseModel)
Message = dict[str, str]
logger = logging.getLogger("codai.providers")

_HTTP_STATUS = {
    "configuration": 503,
    "authentication": 503,
    "access_denied": 503,
    "unavailable_model": 503,
    "unsupported": 422,
    "rate_limit": 429,
    "timeout": 504,
    "busy": 503,
    "network": 502,
    "empty_response": 502,
    "invalid_json": 502,
    "missing_image": 502,
    "image_download": 502,
    "invalid_image": 502,
    "unavailable": 503,
    "rejected": 422,
}


class ProviderError(RuntimeError):
    def __init__(self, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.code = code
        self.status = _HTTP_STATUS[code]
        self.retry_after = retry_after


@dataclass(frozen=True)
class ImageInput:
    data: bytes
    mime_type: str


@dataclass(frozen=True)
class ImageOutput:
    data: bytes
    parameters: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class AssetInfo:
    provider: str
    source: Literal["generated", "mock", "prerecorded"]
    model: str | None
    width: int
    height: int
    original_width: int
    original_height: int
    parameters: dict[str, str]

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class GeneratedAsset:
    path: Path
    info: AssetInfo


def parse_object(text: str, schema: type[Result]) -> Result:
    fenced = re.fullmatch(r"\s*```(?:json)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```\s*", text, re.IGNORECASE | re.DOTALL)
    try:
        payload = json.loads(fenced.group(1) if fenced else text)
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")
        if set(payload) - schema.model_fields.keys():
            raise ValueError("Unexpected fields.")
        return schema.model_validate(payload, strict=True)
    except ValueError:
        raise ProviderError("invalid_json", "The AI provider returned an invalid structured response.") from None


class Provider:
    name: str
    source: Literal["generated", "mock", "prerecorded"] = "generated"
    capabilities: frozenset[Capability]

    def model(self, capability: Capability) -> str | None:
        return None

    @contextmanager
    def observe(self, operation: str, capability: Capability, attempt: int = 1):
        start = time.monotonic()
        error = None
        try:
            yield
        except ProviderError as exc:
            error = exc.code
            raise
        except Exception:
            error = "internal"
            raise
        finally:
            logger.info(json.dumps({
                "event": "provider_request",
                "provider": self.name,
                "model": self.model(capability),
                "operation": operation,
                "duration_ms": round((time.monotonic() - start) * 1000),
                "outcome": "failed" if error else "succeeded",
                "attempt_count": attempt,
                "error_classification": error,
            }))

    def generate_text(self, messages: list[Message], *, max_tokens: int = 1200, temperature: float = 0.2) -> str:
        with self.observe("generate_text", "text"):
            return self._text_response(messages, max_tokens, temperature)

    def generate_structured_output(
        self, messages: list[Message], schema: type[Result], *, max_tokens: int = 1200,
    ) -> Result:
        return self._structured(messages, schema, max_tokens=max_tokens)

    def analyse_image(self, image: ImageInput, prompt: str, schema: type[Result]) -> Result:
        return self._structured([{"role": "user", "content": prompt}], schema, image=image)

    def _text_response(self, messages, max_tokens, temperature, *, structured=False, image=None):
        result = self._text(messages, max_tokens, temperature, structured=structured, image=image)
        if not isinstance(result, str) or not result.strip():
            raise ProviderError("empty_response", "The AI provider returned an empty response.")
        return result.strip()

    def _structured(self, messages, schema, *, max_tokens=1600, image=None):
        operation = "analyse_image" if image is not None else "generate_structured_output"
        capability = "vision" if image is not None else "text"
        instruction = "\nReturn only a JSON object matching the requested fields and types."
        for attempt in (1, 2):
            try:
                with self.observe(operation, capability, attempt):
                    request = [
                        *messages[:-1],
                        {**messages[-1], "content": messages[-1]["content"] + instruction},
                    ]
                    return parse_object(
                        self._text_response(request, max_tokens, 0.1, structured=True, image=image),
                        schema,
                    )
            except ProviderError as exc:
                if exc.code != "invalid_json" or attempt == 2:
                    raise
                instruction += " A prior response failed validation. Check all required fields and value types."

    def generate_image(self, prompt: str, *, aspect_ratio: str | None = None) -> ImageOutput:
        return self._image(prompt, aspect_ratio=aspect_ratio)

    def edit_image(self, image: ImageInput, instructions: str) -> ImageOutput:
        return self._image(instructions, image=image)

    def _text(self, messages, max_tokens, temperature, *, structured=False, image=None):
        raise ProviderError("unsupported", f"{self.name} does not support this text or vision operation.")

    def _image(self, prompt, *, aspect_ratio=None, image=None):
        raise ProviderError("unsupported", f"{self.name} does not support this image operation.")

    def check_health(self) -> dict:
        return {"provider": self.name, "capabilities": sorted(self.capabilities), "status": "configured"}
