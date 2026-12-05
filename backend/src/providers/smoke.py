"""Exercise a provider explicitly without starting the API or touching projects."""

import argparse
import json
from pathlib import Path
from tempfile import mkdtemp

from dotenv import load_dotenv

from ..design_review import DesignReview
from ..flux_client import _save_result
from ..project_store import MAX_UPLOAD_BYTES, validate_image
from ..schemas import DesignBrief
from .base import ImageInput, ProviderError
from .factory import PROVIDERS, make_provider

TEXT_PROMPT = "Describe a minimalist classroom poster in one short sentence."
IMAGE_PROMPT = "Create an original square classroom poster illustration of a teal circle and a yellow triangle."
VISION_PROMPT = (
    "Describe only visible shapes and colors. Return a JSON object with summary, current_state, "
    "visual_observations (at least one string), requirement_checks (empty), feedback (at least one object "
    "with priority low, suggestion and reason), supplied_views, constraints_provided, unknowns "
    "and limitations (arrays of strings), design_issues and evaluation_scores (null if uncertain)."
)


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=sorted(PROVIDERS), default="mock")
    parser.add_argument("--live", action="store_true", help="Explicitly permit a live provider call.")
    parser.add_argument("--reference", type=Path, help="A local image you have permission to send to the provider.")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("operation", choices=("init", "models", "text", "structured", "image", "download", "vision", "edit"))
    args = parser.parse_args()

    if args.provider not in {"mock", "replay"} and not args.live:
        parser.error("Pass --live to contact a provider.")
    if args.operation in {"vision", "edit"} and args.reference is None:
        parser.error("Vision and editing require --reference.")

    try:
        provider = make_provider(args.provider)
        image = None
        if args.reference:
            with args.reference.open("rb") as reference:
                data = reference.read(MAX_UPLOAD_BYTES + 1)
            mime_type, _ = validate_image(data)
            image = ImageInput(data, mime_type)

        if args.operation == "models":
            health = provider.check_health()
            result = {"provider": provider.name, "models": health.get("models", []),
                      "unavailable_configured_models": health.get("unavailable_configured_models", [])}
        elif args.operation == "init":
            result = provider.check_health()
        elif args.operation == "text":
            result = {"text": provider.generate_text([{"role": "user", "content": TEXT_PROMPT}])}
        elif args.operation == "structured":
            messages = [{"role": "user", "content": "Return an object with subject and style for a minimalist classroom poster."}]
            result = provider.generate_structured_output(messages, DesignBrief).model_dump(exclude_none=True)
        elif args.operation == "vision":
            result = provider.analyse_image(image, VISION_PROMPT, DesignReview).model_dump()
        else:
            edit = args.operation == "edit"
            capability = "edit" if edit else "image"
            if capability not in provider.capabilities:
                raise ProviderError("unsupported", f"{provider.name} does not support {capability}.")
            directory = args.output_dir or Path(mkdtemp(prefix="codai-smoke-"))
            with provider.observe(args.operation, capability):
                response = (
                    provider.edit_image(image, "Make the main visible shape blue and preserve the composition.")
                    if edit else provider.generate_image(IMAGE_PROMPT, aspect_ratio="1:1")
                )
                asset = _save_result(provider, response, capability, directory)
                result = {**asset.info.as_dict(), "path": str(asset.path), "bytes": asset.path.stat().st_size}
        print(json.dumps(result, indent=2))
    except ProviderError as exc:
        parser.exit(1, f"{exc.code}: {exc}\n")
    except (OSError, ValueError, OverflowError):
        parser.exit(1, "The smoke test could not read or validate the local reference image.\n")


if __name__ == "__main__":
    main()
