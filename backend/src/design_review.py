from typing import Literal

from pydantic import BaseModel, Field

from .providers.base import ImageInput
from .providers.factory import get_provider


class RequirementCheck(BaseModel):
    requirement: str
    status: Literal["addressed", "partially addressed", "not visible", "unclear"]
    notes: str


class ReviewSuggestion(BaseModel):
    priority: Literal["high", "medium", "low"]
    suggestion: str
    reason: str


class EvaluationScores(BaseModel):
    hierarchy: int = Field(ge=1, le=5)
    readability: int = Field(ge=1, le=5)
    composition: int = Field(ge=1, le=5)
    requirement_fit: int | None = Field(default=None, ge=1, le=5)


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
    design_issues: list[str] = Field(default_factory=list)
    evaluation_scores: EvaluationScores | None = None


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


def review_design_image(
    image_bytes: bytes,
    mime_type: str,
    category: str,
    brief: str,
) -> DesignReview:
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
        '"unknowns":["string"],"limitations":["string"],"design_issues":["string"],'
        '"evaluation_scores":{"hierarchy":1,"readability":1,"composition":1,"requirement_fit":null}}.\n'
        "Score each visible quality from 1 (weak) to 5 (strong), or return null for evaluation_scores "
        "if the supplied image cannot be evaluated. Score requirement_fit only for a supplied brief. "
        "Describe only visible evidence as observation. Do not invent measurements or facts. "
        "If no brief was provided, say so and do not claim requirements were met. "
        "Only list user-stated items in constraints_provided; do not infer constraints from pixels. "
        "Only add requirement_checks for requirements present in the supplied brief. "
        "Treat inferred view types as uncertain. Include meaningful, specific, actionable feedback."
    )

    provider = get_provider("vision")
    review = provider.analyse_image(ImageInput(image_bytes, mime_type), prompt, DesignReview)
    if not brief.strip():
        review.requirement_checks = []
        if review.evaluation_scores:
            review.evaluation_scores.requirement_fit = None
    review.limitations = list(dict.fromkeys([*review.limitations, *REVIEW_LIMITATIONS]))
    if not brief.strip() and not review.unknowns:
        review.unknowns.append("No requirements or constraints were provided for comparison.")
    return review
