import json
from pydantic import create_model

from .providers.factory import get_provider
from .schemas import DesignBrief
from .brand_scraper import extract_urls, scrape_brand_context

# ── System prompt for the LLM ──────────────────────────────────────────────
_SYSTEM_PROMPT = """You are a design brief extraction agent.

Your job is to read a user's natural language design request and extract structured fields.
You must respond with ONLY valid JSON — no explanation, no markdown, no extra text.

Extract these fields (use null if not mentioned):
{
  "subject":        <what the design is about, e.g. "coffee shop", "AI hackathon">,
  "use_case":       <one of: logo, poster, banner, social post, thumbnail, flyer, illustration, or null>,
  "style":          <e.g. minimalist, cyberpunk, vintage, watercolor, flat, retro, editorial, or null>,
  "palette":        <e.g. warm, cool, dark, pastel, vibrant, monochrome, or specific colors like "navy and gold">,
  "aspect_ratio":   <one of: 1:1, 16:9, 9:16, 2:3, or null>,
  "medium":         <e.g. digital illustration, photography, 3D render — default "digital illustration">,
  "mood":           <e.g. energetic, calm, mysterious, playful, professional, or null>,
  "text_to_include":<exact text user wants in the design, or null>
}

Rules:
- Only extract fields that are clearly stated or strongly implied. Do NOT guess.
- If the user says "rave flyer", infer use_case="flyer", mood="energetic", style="dark/psychedelic" if mentioned.
- If user says "LinkedIn banner", infer use_case="banner", aspect_ratio="16:9".
- Return only changes the latest message explicitly requests or supplies. Do not overwrite existing fields based on brand context or a guess.
- If the user is answering a follow-up question (e.g. just says "minimalist"), only update the relevant field.
- Return valid JSON only."""

# ── Main LLM-powered parser ─────────────────────────────────────────────────

def parse_brief_with_llm(
    user_message: str,
    current_brief: DesignBrief,
    conversation_history: list[dict] | None = None
) -> DesignBrief:
    """Extract and validate the changes requested on the current turn."""
    provider = get_provider("text")
    if provider.name == "mock":
        return _rule_based_parse(user_message, current_brief.model_copy())

    # Build a context message so the LLM knows what's already been collected
    existing = current_brief.model_dump(exclude_none=True)
    
    # [BRAND SCRAPER AGENT INJECTION]
    # If the user pasted a URL, scrape it and add brand context for the LLM
    urls = extract_urls(user_message)
    scraped_info = ""
    if urls:
        brand_data = scrape_brand_context(urls[0])
        if brand_data:
            scraped_info = (
                f"\n\n[Extracted Brand Context from {urls[0]}]\n"
                f"Title: {brand_data['title']}\n"
                f"Description: {brand_data['description']}\n"
                f"Theme Color: {brand_data['theme_color']}\n"
                f"Website Text Snippet: {brand_data['snippet']}\n"
                "Please use this context to infer style, palette, and subject if not explicitly requested by the user."
            )

    context = f"Recent conversation (context for this turn): {json.dumps((conversation_history or [])[-6:])}\n\nAlready collected: {json.dumps(existing)}\n\nUser said: {user_message}{scraped_info}"

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user",   "content": context},
    ]

    extracted = provider.generate_structured_output(messages, _BriefUpdate, max_tokens=512)
    changes = {key: value for key, value in extracted.model_dump(exclude_none=True).items() if value.strip()}
    return DesignBrief.model_validate({**current_brief.model_dump(), **changes})


# A turn can leave any existing field unchanged, including the default medium.
_BriefUpdate = create_model("BriefUpdate", **{
    name: (str | None, None) for name in DesignBrief.model_fields
})


# ── Rule-based fallback (original parser kept for resilience) ───────────────

def _rule_based_parse(user_message: str, current_brief: DesignBrief) -> DesignBrief:
    """Original keyword-based extractor — used when LLM is unavailable."""
    msg = user_message.lower()

    # Use case
    if not current_brief.use_case:
        for keyword, value in [
            ("logo", "logo"), ("poster", "poster"), ("banner", "banner"),
            ("thumbnail", "thumbnail"), ("flyer", "flyer"),
            ("instagram", "social post"), ("social post", "social post"),
            ("linkedin", "banner"), ("youtube", "thumbnail"),
        ]:
            if keyword in msg:
                current_brief.use_case = value
                break

    # Style
    if not current_brief.style:
        for keyword, value in [
            ("minimal", "minimalist"), ("cyberpunk", "cyberpunk"),
            ("vintage", "vintage"), ("retro", "retro"),
            ("watercolor", "watercolor"), ("flat", "flat"),
            ("editorial", "editorial"), ("bold", "bold"),
            ("elegant", "elegant"), ("playful", "playful"),
        ]:
            if keyword in msg:
                current_brief.style = value
                break

    # Palette
    if not current_brief.palette:
        for keyword, value in [
            ("warm", "warm"), ("cool", "cool"), ("dark", "dark"),
            ("pastel", "pastel"), ("vibrant", "vibrant"),
            ("monochrome", "monochrome"), ("black and white", "monochrome"),
            ("neon", "neon"), ("earthy", "earthy"),
        ]:
            if keyword in msg:
                current_brief.palette = value
                break

    # Mood
    if not current_brief.mood:
        for keyword, value in [
            ("energetic", "energetic"), ("calm", "calm"), ("luxury", "luxurious"),
            ("fun", "playful"), ("professional", "professional"),
            ("mysterious", "mysterious"), ("cozy", "cozy"),
        ]:
            if keyword in msg:
                current_brief.mood = value
                break

    # Aspect ratio
    if not current_brief.aspect_ratio:
        for keyword, value in [
            ("square", "1:1"), ("portrait", "9:16"), ("landscape", "16:9"),
            ("story", "9:16"), ("16:9", "16:9"), ("9:16", "9:16"), ("1:1", "1:1"),
            ("linkedin", "16:9"), ("youtube", "16:9")
        ]:
            if keyword in msg:
                current_brief.aspect_ratio = value
                break

    # Subject fallback — set only if still empty
    if not current_brief.subject and len(user_message) > 3:
        current_brief.subject = user_message

    return current_brief


# ── Public interface ────────────────────────────────────────────────────────

def parse_brief(user_message: str, current_brief: DesignBrief, conversation_history: list[dict] | None = None) -> DesignBrief:
    """
    Parse using the configured text provider or the rule-based mock mode.
    """
    return parse_brief_with_llm(user_message, current_brief, conversation_history)
