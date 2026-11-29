import asyncio
import logging
import os
import threading
import time
import uuid

from huggingface_hub import InferenceClient
from PIL import Image, ImageDraw

from . import usage
from .assets import working_directory
from .circuit import Circuit
from .errors import ApiError
from .telemetry import CIRCUIT, PROVIDER_DURATION

logger = logging.getLogger(__name__)
_slots = threading.BoundedSemaphore(int(os.getenv("AI_PROVIDER_CONCURRENCY", "4")))


_circuit = Circuit(int(os.getenv("AI_CIRCUIT_THRESHOLD", "5")), float(os.getenv("AI_CIRCUIT_COOLDOWN", "30")))


def uses_mock_images() -> bool:
    return os.getenv("AI_IMAGE_MODE", "provider") == "mock" and os.getenv("CODAI_ENV", "development") in {
        "development",
        "test",
    }


def generate_image_flux(
    prompt: str, *, width: int = 1024, height: int = 1024, seed: int | None = None
) -> str:
    if uses_mock_images():
        started = time.monotonic()
        result = generate_mock_image(prompt, width, height)
        usage.record(
            "image",
            "mock",
            "development",
            {"width": width, "height": height, "seed": seed},
            time.monotonic() - started,
            "succeeded",
        )
        return result
    token = os.getenv("HF_TOKEN")
    if not token:
        raise ApiError(503, "AI_PROVIDER_UNAVAILABLE", "The image generation provider is unavailable.")
    if not _slots.acquire(blocking=False):
        raise ApiError(
            503,
            "AI_PROVIDER_BUSY",
            "Image generation is currently at capacity.",
            retryable=True,
            headers={"Retry-After": "5"},
        )
    try:
        if not _circuit.enter():
            raise ApiError(
                503,
                "AI_CIRCUIT_OPEN",
                "The image provider is temporarily unavailable.",
                retryable=True,
                headers={"Retry-After": "30"},
            )
        try:
            result = _provider_image(prompt, width, height, seed, token)
        except ApiError as exc:
            _circuit.finish(failed=exc.retryable)
            raise
        except BaseException:
            _circuit.finish(failed=True)
            raise
        else:
            _circuit.finish(failed=False)
            return result
    finally:
        CIRCUIT.set(_circuit.state())
        _slots.release()


def _provider_image(prompt: str, width: int, height: int, seed: int | None, token: str) -> str:
    started = time.monotonic()
    model = os.getenv("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
    parameters = {"width": width, "height": height, "seed": seed, "prompt_version": 1}
    try:
        client = InferenceClient(
            token=token,
            provider=os.getenv("HF_IMAGE_PROVIDER", "auto"),  # type: ignore[arg-type]
            timeout=float(os.getenv("AI_PROVIDER_TIMEOUT", "45")),
        )
        image = client.text_to_image(
            prompt=prompt,
            model=model,
            width=width,
            height=height,
            seed=seed,
        )
    except Exception as exc:
        elapsed = time.monotonic() - started
        PROVIDER_DURATION.labels("image", "error").observe(elapsed)
        usage.record("image", "huggingface", model, parameters, elapsed, "error")
        status = getattr(getattr(exc, "response", None), "status_code", None)
        retryable = (
            status in {408, 429}
            or (status is not None and status >= 500)
            or "timeout" in type(exc).__name__.lower()
            or isinstance(exc, ConnectionError)
        )
        logger.warning("image_provider_failed type=%s status=%s", type(exc).__name__, status)
        if status == 402:
            raise ApiError(
                402,
                "AI_PROVIDER_PAYMENT_REQUIRED",
                "Hugging Face blocked image generation. Check your Inference Providers credits and billing before retrying.",
            ) from exc
        if status == 429:
            raise ApiError(
                503,
                "AI_PROVIDER_RATE_LIMITED",
                "The image provider is temporarily rate limited.",
                retryable=True,
                headers={"Retry-After": "15"},
            ) from exc
        raise ApiError(
            503 if retryable else 502,
            "AI_PROVIDER_UNAVAILABLE",
            "The image generation provider could not generate the design.",
            retryable=retryable,
        ) from exc
    elapsed = time.monotonic() - started
    PROVIDER_DURATION.labels("image", "succeeded").observe(elapsed)
    usage.record("image", "huggingface", model, parameters, elapsed, "succeeded")
    return save_image_locally(image)


async def generate_image_variations_async(
    prompt: str, count: int = 2, *, width: int = 1024, height: int = 1024
) -> list[str]:
    results = await asyncio.gather(
        *[
            asyncio.to_thread(generate_image_flux, prompt, width=width, height=height, seed=index + 1)
            for index in range(count)
        ],
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return [path for path in results if isinstance(path, str)]


def save_image_locally(image: Image.Image) -> str:
    path = working_directory() / f"{uuid.uuid4().hex}.png"
    if max(image.size) > 4096 or min(image.size) < 1:
        raise ApiError(502, "AI_PROVIDER_RESPONSE_INVALID", "The image provider returned invalid dimensions.")
    image.save(path, format="PNG")
    return str(path)


def generate_mock_image(prompt: str, width: int = 1024, height: int = 1024) -> str:
    image = Image.new("RGB", (width, height), color=(73, 109, 137))
    ImageDraw.Draw(image).text((24, 24), "Development image\n" + prompt[:72], fill="white")
    return save_image_locally(image)
