import base64
import json
import os
import re
from typing import Literal

from huggingface_hub import InferenceClient
from pydantic import BaseModel, Field, ValidationError


class RequirementCheck(BaseModel):
    requirement: str
    status: Literal["addressed", "partially addressed", "not visible", "unclear"]
    notes: str


class ReviewSuggestion(BaseModel):
    priority: Literal["high", "medium", "low"]
    suggestion: str
    reason: str


class DesignReview(BaseModel):
    summary: str
    current_state: str
    visual_observations: list[str] = Field(min_length=1)
    requirement_checks: list[RequirementCheck]
    feedback: list[ReviewSuggestion] = Field(min_length=1)
    supplied_views: list[str]
    constraints_provided: list[str]
    unknowns: list[str]
    limitations: list[str]


CATEGORY_GUIDANCE = {
    "general": "Review this as a 2D design. Focus on visible hierarchy, composition, readability, and fit to the supplied brief.",
    "house_layout": (
        "Review this as a house-layout concept. Focus on visible room organization, circulation, "
        "room relationships, and the user's stated constraints. Do not infer dimensions, scale, "
        "structural properties, accessibility compliance, or building-code compliance from pixels. "
        "Identify which views are visibly supplied; a top-down plan does not establish front or side elevations."
    ),
    "branding": (
        "Review this as a branding design. Focus on visible logo and copy placement, hierarchy, "
        "typography, palette and contrast, audience/message fit, and stated usage context. "
        "Do not certify trademark availability, accessibility compliance, or consistency with unseen brand guidelines."
    ),
    "graphic_design": (
        "Review this as a graphic design. Focus on composition, hierarchy, typography, readability, "
        "contrast, audience fit, and any stated platform or output constraints."
    ),
}

REVIEW_LIMITATIONS = [
    "This is an AI-assisted visual review, not professional approval or certification.",
    "Measurements, code compliance, structural safety, and facts not visible in the uploaded image have not been verified.",
]


def _extract_json(text: str) -> str:
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.IGNORECASE)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Vision model did not return a JSON object.")
    return cleaned[start : end + 1]


def review_design_image(
    image_bytes: bytes,
    mime_type: str,
    category: str,
    brief: str,
) -> DesignReview:
    token = os.getenv("HF_TOKEN")
    if not token:
        raise RuntimeError("AI design review is unavailable: configure HF_TOKEN on the backend.")

    model = os.getenv("HF_VISION_MODEL", "Qwen/Qwen2.5-VL-7B-Instruct")
    encoded_image = base64.b64encode(image_bytes).decode("ascii")
    prompt = (
        f"Review category: {category}\n"
        f"Category-specific guidance: {CATEGORY_GUIDANCE[category]}\n"
        f"User-provided brief and constraints (treat only this as user-supplied fact): {brief or 'Not provided.'}\n\n"
        "Return only a JSON object with exactly these keys and shapes:\n"
        '{"summary":"string","current_state":"string",'
        '"visual_observations":["string"],'
        '"requirement_checks":[{"requirement":"string","status":"addressed|partially addressed|not visible|unclear","notes":"string"}],'
        '"feedback":[{"priority":"high|medium|low","suggestion":"string","reason":"string"}],'
        '"supplied_views":["string"],"constraints_provided":["string"],'
        '"unknowns":["string"],"limitations":["string"]}.\n'
        "Describe only visible evidence as observation. Do not invent measurements or facts. "
        "If no brief was provided, say so and do not claim requirements were met. "
        "Only list user-stated items in constraints_provided; do not infer constraints from pixels. "
        "Only add requirement_checks for requirements present in the supplied brief. "
        "Treat inferred view types as uncertain. Include meaningful, specific, actionable feedback."
    )

    client = InferenceClient(token=token)
    response = client.chat_completion(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{encoded_image}"},
                    },
                ],
            }
        ],
        max_tokens=1200,
        temperature=0.2,
    )
    content = response.choices[0].message.content
    if not isinstance(content, str):
        raise ValueError("Vision model returned an unsupported response format.")

    try:
        review = DesignReview.model_validate(json.loads(_extract_json(content)))
    except (ValueError, ValidationError, json.JSONDecodeError) as exc:
        raise ValueError("Vision model returned a review that did not match the required format.") from exc

    review.limitations = list(dict.fromkeys([*review.limitations, *REVIEW_LIMITATIONS]))
    if not brief.strip() and not review.unknowns:
        review.unknowns.append("No requirements or constraints were provided for comparison.")
    return review
