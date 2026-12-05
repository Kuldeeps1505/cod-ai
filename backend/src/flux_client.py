"""Image generation and storage, with the historical FLUX entry point."""

import asyncio
import os
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .project_store import IMAGE_FORMATS, MAX_IMAGE_PIXELS
from .providers.base import AssetInfo, GeneratedAsset, ImageInput, ProviderError
from .providers.factory import get_provider, make_provider
from .providers.gemini_api_provider import IMAGE_RATIOS

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "outputs"
MAX_PROVIDER_IMAGE_BYTES = 30 * 1024 * 1024


def _save_result(provider, result, capability, output_dir, aspect_ratio=None) -> GeneratedAsset:
    path = output_dir / f"{provider.name}_{uuid.uuid4().hex}.png"
    if len(result.data) > MAX_PROVIDER_IMAGE_BYTES:
        raise ProviderError("invalid_image", "The provider image exceeds the download size limit.")
    buffer = BytesIO(result.data)
    try:
        with Image.open(buffer) as image:
            if image.format not in IMAGE_FORMATS or image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Unsupported format or dimensions")
            if getattr(image, "is_animated", False):
                raise ValueError("Animated image")
            image.verify()
        buffer.seek(0)
        with Image.open(buffer) as original:
            raw_width, raw_height = original.size
            image = ImageOps.exif_transpose(original)
            image = image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB")
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
        raise ProviderError("invalid_image", "The provider returned an invalid PNG, JPEG or WebP image.") from None

    parameters = dict(result.parameters)
    if aspect_ratio in IMAGE_RATIOS:
        x, y = (int(value) for value in aspect_ratio.split(":"))
        if abs(image.width / image.height - x / y) > 0.005:
            scale = max((image.width + x - 1) // x, (image.height + y - 1) // y)
            target = (scale * x, scale * y)
            if target[0] * target[1] > MAX_IMAGE_PIXELS:
                scale = int((MAX_IMAGE_PIXELS / (x * y)) ** 0.5)
                target = (scale * x, scale * y)
                image.thumbnail(target, Image.Resampling.LANCZOS)
            padded = Image.new(image.mode, target, (255, 255, 255, 0) if image.mode == "RGBA" else "white")
            padded.paste(image, ((target[0] - image.width) // 2, (target[1] - image.height) // 2))
            image = padded
            parameters["postprocessing"] = "aspect_ratio_padding"

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        image.save(path, format="PNG")
    except OSError:
        path.unlink(missing_ok=True)
        raise ProviderError("unavailable", "The backend could not save the provider image. Check asset storage.") from None
    info = AssetInfo(provider.name, provider.source, provider.model(capability), image.width, image.height,
                     raw_width, raw_height, parameters)
    return GeneratedAsset(path, info)


def generate_asset(prompt: str, *, output_dir: Path = OUTPUT_DIR, aspect_ratio: str | None = None) -> GeneratedAsset:
    provider = get_provider("image")
    with provider.observe("generate_image", "image"):
        response = provider.generate_image(prompt, aspect_ratio=aspect_ratio)
        return _save_result(provider, response, "image", output_dir, aspect_ratio)


def edit_asset(image: ImageInput, instructions: str, *, output_dir: Path) -> GeneratedAsset:
    provider = get_provider("edit")
    with provider.observe("edit_image", "edit"):
        return _save_result(provider, provider.edit_image(image, instructions), "edit", output_dir)


def generate_image_flux(prompt: str) -> str:
    """Generate using the configured image provider and return a local path."""
    return os.fspath(generate_asset(prompt).path)


async def generate_assets_async(prompts: list[str], *, aspect_ratio: str | None = None) -> list[GeneratedAsset]:
    results = await asyncio.gather(
        *(asyncio.to_thread(generate_asset, prompt, aspect_ratio=aspect_ratio) for prompt in prompts),
        return_exceptions=True,
    )
    if error := next((result for result in results if isinstance(result, BaseException)), None):
        for result in results:
            if isinstance(result, GeneratedAsset):
                result.path.unlink(missing_ok=True)
        raise error
    return results


async def generate_image_variations_async(prompt: str, count: int = 2) -> list[str]:
    assets = await generate_assets_async([f"{prompt} (Variation {i})" for i in range(count)])
    return [os.fspath(asset.path) for asset in assets]


def generate_mock_image(prompt: str) -> str:
    provider = make_provider("mock")
    return os.fspath(_save_result(provider, provider.generate_image(prompt), "image", OUTPUT_DIR).path)
