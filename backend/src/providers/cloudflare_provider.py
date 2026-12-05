import base64
import re
from io import BytesIO

import httpx
from PIL import Image, ImageOps

from ..project_store import MAX_IMAGE_PIXELS
from .base import IMAGE_RATIOS, Capability, ImageInput, ImageOutput, Provider, ProviderError
from .http import request_json

IMAGE_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
ACCOUNT_ID = re.compile(r"[0-9a-fA-F]{32}")
API_TOKEN = re.compile(r"[A-Za-z0-9_-]+")


def _output_dimensions(width: int, height: int) -> tuple[int, int]:
    # Keep the long edge at 1024 and fit the aspect ratio within the model's limits.
    scale = 1024 / max(width, height)
    return max(256, round(width * scale / 16) * 16), max(256, round(height * scale / 16) * 16)


def _prepare_reference(image: ImageInput) -> tuple[bytes, int, int]:
    try:
        with Image.open(BytesIO(image.data)) as opened:
            if opened.width * opened.height > MAX_IMAGE_PIXELS:
                raise ValueError("Reference exceeds the pixel limit.")
            reference = ImageOps.exif_transpose(opened)
            width, height = reference.size
            reference.thumbnail((511, 511), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            reference.convert("RGBA").save(buffer, format="PNG")
            return buffer.getvalue(), width, height
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ProviderError("invalid_image", "The reference image could not be prepared for Cloudflare.") from None


class CloudflareProvider(Provider):
    name = "cloudflare"
    capabilities = frozenset({"image", "edit"})

    def __init__(self, account_id: str | None, api_token: str | None, timeout: float):
        self.account_id = (account_id or "").strip()
        self.api_token = (api_token or "").strip()
        self.timeout = timeout

    def model(self, capability: Capability) -> str | None:
        return IMAGE_MODEL if capability in self.capabilities else None

    def _request(self, method: str, path: str, **kwargs):
        if not ACCOUNT_ID.fullmatch(self.account_id):
            raise ProviderError("configuration", "Set CLOUDFLARE_ACCOUNT_ID to the 32-character Workers AI account ID.")
        if not API_TOKEN.fullmatch(self.api_token):
            raise ProviderError("configuration", "Set CLOUDFLARE_API_TOKEN to a Workers AI API token on the backend.")
        with httpx.Client(
            base_url=f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}/ai/",
            headers={"Authorization": f"Bearer {self.api_token}"}, timeout=self.timeout,
            follow_redirects=False,
        ) as client:
            response = request_json(client, "Cloudflare Workers AI", method, path, **kwargs)
        if response.get("success") is False:
            raise ProviderError("unavailable", "Cloudflare Workers AI reported an error. Check account access and usage.")
        if response.get("success") is not True or "result" not in response:
            raise ProviderError("invalid_json", "Cloudflare Workers AI returned an invalid response.")
        return response["result"]

    def _image(self, prompt: str, *, aspect_ratio: str | None = None, image: ImageInput | None = None) -> ImageOutput:
        reference = None
        if image is not None:
            reference, width, height = _prepare_reference(image)
            width, height = _output_dimensions(width, height)
        elif aspect_ratio in IMAGE_RATIOS:
            ratio_width, ratio_height = (int(part) for part in aspect_ratio.split(":"))
            width, height = _output_dimensions(ratio_width, ratio_height)
        else:
            width, height = 1024, 768

        # Workers AI expects multipart even when the prompt has no reference.
        fields = {"prompt": (None, prompt), "width": (None, str(width)), "height": (None, str(height))}
        if reference is not None:
            fields["input_image_0"] = ("reference.png", reference, "image/png")
        result = self._request("POST", f"run/{IMAGE_MODEL}", files=fields)

        encoded = result.get("image") if isinstance(result, dict) else None
        if encoded is None or encoded == "":
            raise ProviderError("missing_image", "Cloudflare Workers AI returned no generated image.")
        try:
            if not isinstance(encoded, str) or len(encoded) > 40 * 1024 * 1024:
                raise ValueError("Invalid image data.")
            data = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise ProviderError("image_download", "Cloudflare Workers AI returned an image that could not be decoded.") from None
        return ImageOutput(data, {"requested_width": str(width), "requested_height": str(height)})

    def check_health(self) -> dict:
        with self.observe("check_health", "image"):
            result = self._request("GET", "models/search", params={"search": "flux-2-klein-4b"})
            if not isinstance(result, list):
                raise ProviderError("invalid_json", "Cloudflare Workers AI returned an invalid model list.")
            if not any(isinstance(model, dict) and model.get("name") == IMAGE_MODEL for model in result):
                raise ProviderError("unavailable_model", "The FLUX.2 Klein 4B model is unavailable for this Cloudflare account.")
        return {**super().check_health(), "status": "reachable", "models": [{"name": IMAGE_MODEL}]}
