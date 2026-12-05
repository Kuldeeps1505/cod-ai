import hashlib
import json
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from .base import ImageOutput, Provider, ProviderError


class MockProvider(Provider):
    name = "mock"
    source = "mock"
    capabilities = frozenset({"text", "image", "vision"})

    def _text(self, messages, max_tokens, temperature, *, structured=False, image=None):
        if image is None:
            return "{}" if structured else messages[-1]["content"]
        return json.dumps({
            "summary": "Mock review fixture",
            "current_state": "No visual analysis was performed.",
            "visual_observations": ["Demonstration fixture."],
            "requirement_checks": [],
            "feedback": [{
                "priority": "low",
                "suggestion": "Try accepting this example revision in the project workspace.",
                "reason": "This suggestion demonstrates the approval workflow.",
            }],
            "supplied_views": [],
            "constraints_provided": [],
            "unknowns": ["The image was not evaluated."],
            "limitations": ["Mock fixture. These results are for workflow demonstration."],
            "design_issues": [],
            "evaluation_scores": None,
        })

    def _image(self, prompt, *, aspect_ratio=None, image=None):
        result = Image.new("RGB", (1024, 1024), color=(73, 109, 137))
        ImageDraw.Draw(result).text((50, 500), f"Mock generation\n{prompt[:50]}", fill=(255, 255, 0))
        buffer = BytesIO()
        result.save(buffer, format="PNG")
        return ImageOutput(buffer.getvalue())


class ReplayProvider(Provider):
    name = "replay"
    source = "prerecorded"
    capabilities = frozenset({"image"})

    def __init__(self, directory: Path | None):
        self.directory = directory

    def _files(self):
        if self.directory is None or not self.directory.is_dir():
            raise ProviderError("configuration", "Set AI_REPLAY_DIR to a folder of approved prerecorded designs.")
        files = sorted(
            path for path in self.directory.iterdir()
            if not path.is_symlink() and path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        )
        if not files:
            raise ProviderError("configuration", "Add PNG, JPEG or WebP designs to AI_REPLAY_DIR.")
        return files

    def _image(self, prompt, *, aspect_ratio=None, image=None):
        files = self._files()
        variation = re.fullmatch(r"(.*) \(Variation (\d+)\)", prompt, flags=re.DOTALL)
        key = variation.group(1) if variation else prompt
        offset = int(variation.group(2)) if variation else 0
        index = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big") + offset
        try:
            with files[index % len(files)].open("rb") as design:
                return ImageOutput(design.read(30 * 1024 * 1024 + 1))
        except OSError:
            raise ProviderError("image_download", "The prerecorded image could not be read.") from None

    def check_health(self):
        return {**super().check_health(), "assets": len(self._files())}
