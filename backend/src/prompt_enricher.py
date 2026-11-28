from .schemas import DesignBrief

DIMENSIONS = {
    "1:1": (1024, 1024),
    "16:9": (1024, 576),
    "9:16": (576, 1024),
    "2:3": (640, 960),
    "3:2": (960, 640),
    "4:5": (768, 960),
    "5:4": (960, 768),
}


def image_dimensions(brief: DesignBrief) -> tuple[int, int]:
    return DIMENSIONS.get((brief.aspect_ratio or "").strip(), DIMENSIONS["1:1"])


def enrich_prompt(brief: DesignBrief) -> str:
    parts = [f"A {brief.medium}" + (f" of {brief.subject}" if brief.subject else "")]
    for value, template in (
        (brief.use_case, "designed as a {}"),
        (brief.style, "in a {} style"),
        (brief.palette, "using a {} color palette"),
        (brief.mood, "with a {} mood"),
        (brief.target_platform, "for {}"),
        (brief.aspect_ratio, "composed for aspect ratio {}"),
        (brief.brand_requirements, "following this brand direction: {}"),
    ):
        if value:
            parts.append(template.format(value))
    if brief.text_to_include:
        parts.append(
            "Leave a clear text area at the bottom for a separately typeset heading. Avoid lettering."
        )
    return " ".join(parts) + ", detailed, professional."


def apply_exact_text(path: str, brief: DesignBrief) -> str:
    if not brief.text_to_include:
        return path
    from .image_tools import add_text_overlay

    return add_text_overlay(path, brief.text_to_include)
