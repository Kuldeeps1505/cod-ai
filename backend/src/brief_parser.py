import os
import json
import re
from huggingface_hub import InferenceClient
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
- If the user is answering a follow-up question (e.g. just says "minimalist"), only update the relevant field.
- Return valid JSON only."""

# ── Main LLM-powered parser ─────────────────────────────────────────────────

def parse_brief_with_llm(
    user_message: str,
    current_brief: DesignBrief,
    conversation_history: list[dict] | None = None
) -> DesignBrief:
    brief, _ = parse_brief_with_mode(user_message, current_brief, conversation_history)
    return brief


def parse_brief_with_mode(
    user_message: str,
    current_brief: DesignBrief,
    conversation_history: list[dict] | None = None,
) -> tuple[DesignBrief, str]:
    """
    Uses Mistral (or Qwen) via the HF Inference API to extract a structured
    DesignBrief from natural language. Falls back to rule-based parser on failure.
    """
    hf_token = os.getenv("HF_TOKEN")
    if not hf_token:
        print("[LLM Parser] No HF_TOKEN found — falling back to rule-based parser.")
        return _rule_based_parse(user_message, current_brief), "keyword"

    # Build a context message so the LLM knows what's already been collected
    existing = current_brief.model_dump(exclude_none=True)
    
    # [BRAND SCRAPER AGENT INJECTION]
    # If the user pasted a URL, scrape it and add brand context for the LLM
    urls = extract_urls(user_message)
    scraped_info = ""
    if urls:
        print(f"[BrandScraper] Detected URL: {urls[0]} - scraping for context...")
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

    context = f"Already collected: {json.dumps(existing)}\n\nUser said: {user_message}{scraped_info}"

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user",   "content": context},
    ]

    try:
        client = InferenceClient(token=hf_token)

        # Qwen2.5-72B-Instruct is free on HF & very good at JSON extraction
        response = client.chat_completion(
            model="Qwen/Qwen2.5-72B-Instruct",
            messages=messages,
            max_tokens=512,
            temperature=0.1,    # Low temp = more deterministic JSON
        )

        raw_text = response.choices[0].message.content.strip()
        extracted = _parse_json_response(raw_text)

        if extracted:
            return _merge_into_brief(current_brief, extracted), "llm"
        else:
            print(f"[LLM Parser] Could not parse JSON from response: {raw_text[:200]}")
            return _rule_based_parse(user_message, current_brief), "keyword"

    except Exception as e:
        print(f"[LLM Parser] Error calling LLM: {e} — falling back to rule-based.")
        return _rule_based_parse(user_message, current_brief), "keyword"


def _parse_json_response(text: str) -> dict | None:
    """Extract JSON from LLM output, handling markdown code blocks."""
    # Strip markdown fences if present
    text = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find a JSON object inside the text as a last resort
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                return None
    return None


def _merge_into_brief(brief: DesignBrief, extracted: dict) -> DesignBrief:
    """
    Merge LLM-extracted fields into the existing brief.
    Only overwrite a field if the current value is null/empty.
    Never downgrade a field that already has a value.
    """
    brief_dict = brief.model_dump()

    for field, value in extracted.items():
        if value is None or value == "":
            continue
        if field not in brief_dict:
            continue
        # Always overwrite medium (has a default), otherwise only fill empty fields
        if brief_dict[field] is None or field == "medium":
            brief_dict[field] = str(value)

    return DesignBrief(**brief_dict)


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

def parse_brief(user_message: str, current_brief: DesignBrief) -> DesignBrief:
    """
    Main entry point. Tries LLM first, falls back to rule-based.
    """
    return parse_brief_with_llm(user_message, current_brief)
