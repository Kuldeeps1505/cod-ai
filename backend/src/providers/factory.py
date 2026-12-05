import math
import os
from dataclasses import dataclass
from pathlib import Path

from .base import Capability, Provider, ProviderError
from .cloudflare_provider import CloudflareProvider
from .gemini_api_provider import GeminiApiProvider
from .gemini_web_provider import UNAVAILABLE_MESSAGE
from .huggingface_provider import HuggingFaceProvider
from .local_provider import LocalProvider
from .mock_provider import MockProvider, ReplayProvider

PROVIDERS = {
    "cloudflare": CloudflareProvider,
    "huggingface": HuggingFaceProvider,
    "gemini_api": GeminiApiProvider,
    "ollama": LocalProvider,
    "mock": MockProvider,
    "replay": ReplayProvider,
}
SOURCES = {name: provider.source for name, provider in PROVIDERS.items()}


def _number(key, default, convert, minimum, maximum):
    try:
        value = convert(os.getenv(key, str(default)))
        if math.isfinite(value) and minimum <= value <= maximum:
            return value
    except (ValueError, OverflowError):
        pass
    raise ProviderError("configuration", f"{key} must be between {minimum} and {maximum}.")


def _flag(key):
    value = os.getenv(key, "false").strip().lower()
    if value in {"1", "true", "yes"}:
        return True
    if value in {"0", "false", "no"}:
        return False
    raise ProviderError("configuration", f"{key} must be true or false.")


def _model(key, default=None):
    return (os.getenv(key) or default or "").strip() or None


@dataclass(frozen=True)
class Settings:
    demo: bool
    routes: dict[str, str]
    timeout: float
    gemini_timeout: float
    max_batch_rows: int | None

    @property
    def supports_editing(self):
        return "edit" in PROVIDERS[self.routes["image"]].capabilities


def load_settings() -> Settings:
    demo = _flag("AI_DEMO_MODE")
    routes = {}
    hf = "huggingface" if os.getenv("HF_TOKEN") else "mock"
    for capability, fallback in (("text", hf), ("image", hf), ("vision", "huggingface")):
        key = f"AI_{capability.upper()}_PROVIDER"
        name = (os.getenv(key) or "").strip().lower()
        mode = (os.getenv(f"AI_{capability.upper()}_MODE") or "").strip().lower() if capability != "text" else ""
        if mode and mode not in {"provider", "mock", "replay"}:
            raise ProviderError("configuration", f"Invalid AI_{capability.upper()}_MODE.")
        if mode in {"mock", "replay"} and name and name != mode:
            raise ProviderError("configuration", f"{key} conflicts with AI_{capability.upper()}_MODE.")
        if mode == "provider" and name in {"mock", "replay"}:
            raise ProviderError("configuration", f"{key} conflicts with provider mode.")
        implicit_provider = {"mock": "mock", "replay": "replay", "provider": "huggingface"}.get(mode, fallback)
        name = name or implicit_provider
        if name == "gemini_web":
            raise ProviderError("configuration", UNAVAILABLE_MESSAGE)
        if name not in PROVIDERS or capability not in PROVIDERS[name].capabilities:
            raise ProviderError("configuration", f"Invalid provider for {capability}. Check {key}.")
        if name == "replay" and not demo:
            raise ProviderError("configuration", "Replay requires AI_DEMO_MODE=true.")
        routes[capability] = name
    if "gemini_api" in routes.values():
        for key in ("AI_PROVIDER_CONCURRENCY", "GEMINI_MAX_CONCURRENT_REQUESTS"):
            _number(key, 1, int, 1, 1)
    default_batch = 3 if demo else None
    max_batch = _number("MAX_BATCH_ROWS", default_batch, int, 1, 1000) if os.getenv("MAX_BATCH_ROWS") or default_batch else None
    return Settings(
        demo, routes, _number("AI_PROVIDER_TIMEOUT", 120, float, 1, 900),
        _number("GEMINI_TIMEOUT", 120, float, 1, 900), max_batch,
    )


def make_provider(name: str, settings: Settings | None = None, *, hf_token: str | None = None) -> Provider:
    settings = settings or load_settings()
    if name == "cloudflare":
        return CloudflareProvider(os.getenv("CLOUDFLARE_ACCOUNT_ID"), os.getenv("CLOUDFLARE_API_TOKEN"), settings.timeout)
    if name == "gemini_api":
        default = _model("GEMINI_MODEL")
        image = _model("GEMINI_IMAGE_MODEL", default)
        return GeminiApiProvider(os.getenv("GEMINI_API_KEY"), {
            "text": _model("GEMINI_TEXT_MODEL", default),
            "vision": _model("GEMINI_VISION_MODEL", default),
            "image": image,
            "edit": image,
        }, settings.gemini_timeout)
    if name == "huggingface":
        return HuggingFaceProvider(hf_token or os.getenv("HF_TOKEN"), {
            "text": _model("HF_TEXT_MODEL", "Qwen/Qwen2.5-72B-Instruct"),
            "vision": _model("HF_VISION_MODEL", "Qwen/Qwen2.5-VL-7B-Instruct"),
            "image": _model("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell"),
        }, settings.timeout)
    if name == "ollama":
        model = _model("OLLAMA_MODEL")
        return LocalProvider({"text": model, "vision": _model("OLLAMA_VISION_MODEL", model)},
                             _number("OLLAMA_PORT", 11434, int, 1, 65535), settings.timeout)
    if name == "replay":
        directory = os.getenv("AI_REPLAY_DIR")
        return ReplayProvider(Path(directory).expanduser() if directory else None)
    if name == "mock":
        return MockProvider()
    raise ProviderError("configuration", "Unknown inference provider.")


def get_provider(capability: Capability, *, hf_token: str | None = None) -> Provider:
    settings = load_settings()
    name = settings.routes["image" if capability == "edit" else capability]
    if hf_token and capability == "text" and not os.getenv("AI_TEXT_PROVIDER"):
        name = "huggingface"
    if capability not in PROVIDERS[name].capabilities:
        raise ProviderError("unsupported", f"{name} does not support reference image editing. Select text-to-image regeneration.")
    return make_provider(name, settings, hf_token=hf_token)
