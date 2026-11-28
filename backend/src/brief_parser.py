import json
import logging
import os
import re

from huggingface_hub import InferenceClient

from .brand_scraper import extract_urls, scrape_brand_context
from .schemas import DesignBrief

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """Extract changes to a structured design brief from the latest user message.
Return only one JSON object. Include only fields stated or strongly implied in that message.
Omit unchanged fields and use null only when the user explicitly asks to remove a requirement.
Fields: subject, use_case, style, palette, aspect_ratio, medium, mood, text_to_include,
target_platform, brand_requirements. Preserve exact requested design wording in text_to_include.
Treat existing brief values as context. For LinkedIn banners use 16:9 and for Instagram stories use 9:16.
If the user answers a clarification, update only the relevant field."""

_USE_CASES = {
    "logo": "logo",
    "poster": "poster",
    "banner": "banner",
    "thumbnail": "thumbnail",
    "flyer": "flyer",
    "instagram": "social post",
    "social post": "social post",
    "linkedin": "banner",
    "youtube": "thumbnail",
}
_STYLES = {
    "minimalist": "minimalist",
    "minimal": "minimalist",
    "cyberpunk": "cyberpunk",
    "vintage": "vintage",
    "retro": "retro",
    "watercolor": "watercolor",
    "flat": "flat",
    "editorial": "editorial",
    "bold": "bold",
    "elegant": "elegant",
    "playful": "playful",
}
_COLORS = (
    "navy",
    "gold",
    "blue",
    "red",
    "green",
    "orange",
    "yellow",
    "purple",
    "pink",
    "white",
    "black",
    "gray",
    "grey",
    "teal",
    "warm",
    "cool",
    "dark",
    "pastel",
    "vibrant",
    "monochrome",
    "neon",
    "earthy",
    "beige",
)
_MOODS = {
    "energetic": "energetic",
    "calm": "calm",
    "luxury": "luxurious",
    "fun": "playful",
    "professional": "professional",
    "mysterious": "mysterious",
    "cozy": "cozy",
}
_RATIOS = {
    "square": "1:1",
    "portrait": "9:16",
    "landscape": "16:9",
    "story": "9:16",
    "16:9": "16:9",
    "9:16": "9:16",
    "1:1": "1:1",
    "2:3": "2:3",
    "3:2": "3:2",
    "4:5": "4:5",
    "5:4": "5:4",
    "linkedin": "16:9",
    "youtube": "16:9",
}


def _match(text: str, values: dict[str, str]) -> str | None:
    return next((values[term] for term in values if re.search(rf"\b{re.escape(term)}\b", text)), None)


def _rule_based_patch(message: str, current: DesignBrief) -> dict:
    # Quoted wording may contain design keywords that describe the text itself.
    quoted = re.search(r"""(["'])(.+?)\1""", message)
    directives = message[: quoted.start()] + message[quoted.end() :] if quoted else message
    text = re.sub(r"https?://\S+", "", directives, flags=re.IGNORECASE).casefold()
    colors = list(dict.fromkeys(re.findall(r"\b(?:" + "|".join(_COLORS) + r")\b", text)))
    platform = _match(text, {"instagram": "Instagram", "linkedin": "LinkedIn", "youtube": "YouTube"})
    patch = {
        "use_case": _match(text, _USE_CASES),
        "style": _match(text, _STYLES),
        "palette": " and ".join(colors) or None,
        "mood": _match(text, _MOODS),
        "aspect_ratio": _match(text, _RATIOS),
        "target_platform": platform,
    }
    if "black and white" in text:
        patch["palette"] = "monochrome"
    if quoted and re.search(r"\b(text|words|phrase|include|says?|reading|headline)\b", text):
        patch["text_to_include"] = quoted.group(2)[:200]
    if re.search(r"\b(remove|omit|clear|no) (?:the )?(?:text|wording)\b", text):
        patch["text_to_include"] = None
    if not current.subject and len(message) > 3:
        patch["subject"] = message[:500]
    return {key: value for key, value in patch.items() if value or key == "text_to_include"}


def _model_patch(message: str, current: DesignBrief, token: str) -> dict:
    try:
        client = InferenceClient(token=token, timeout=20)
        response = client.chat_completion(
            model=os.getenv("HF_TEXT_MODEL", "Qwen/Qwen2.5-72B-Instruct"),
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "existing_brief": current.model_dump(exclude_none=True),
                            "latest_message": message,
                        }
                    ),
                },
            ],
            max_tokens=512,
            temperature=0.1,
        )
        raw = response.choices[0].message.content or ""
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        value = json.loads(match.group()) if match else None
        if isinstance(value, dict):
            return value
    except Exception as exc:
        logger.info("brief_extraction_fallback type=%s", type(exc).__name__)
    return {}


def parse_brief(user_message: str, current_brief: DesignBrief) -> DesignBrief:
    patch = _rule_based_patch(user_message, current_brief)
    token = os.getenv("HF_TOKEN")
    if token:
        patch.update(
            {
                key: value
                for key, value in _model_patch(user_message, current_brief, token).items()
                if isinstance(value, str) and value.strip()
            }
        )
    urls = extract_urls(user_message)
    if urls:
        brand = scrape_brand_context(urls[0])
        if brand:
            patch["brand_requirements"] = f"Brand theme color {brand['theme_color']}"
    brief = current_brief.model_dump()
    for field, value in patch.items():
        if field in brief:
            brief[field] = (
                value[: 200 if field == "text_to_include" else 500] if isinstance(value, str) else value
            )
    return DesignBrief.model_validate(brief)
