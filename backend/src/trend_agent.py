"""
Trend-Aware Prompt Agent
--------------------------
Fetches currently trending design & creative keywords from a public source
(Google Trends RSS or curated fallback list) and injects them into the
design prompt to make the output feel modern and timely.
"""

import logging
import random
import re
from datetime import UTC, datetime
from typing import List

import requests

logger = logging.getLogger(__name__)

# --- Curated trend pools (updated periodically, fallback when scraping fails) ---
TREND_POOLS = {
    "design_styles": [
        "bento grid layout",
        "glassmorphism",
        "neobrutalism",
        "retro-futurism",
        "maximalism",
        "dark academia",
        "clean core",
        "y2k aesthetic",
        "analog warmth",
        "editorial minimalism",
        "earthy tones",
        "digital surrealism",
    ],
    "color_trends": [
        "millennial peach",
        "digital lavender",
        "butter yellow",
        "cobalt blue",
        "clay rose",
        "glacier mint",
        "warm terracotta",
        "electric violet",
    ],
    "photography_moods": [
        "golden hour rim lighting",
        "film grain texture",
        "muted editorial tones",
        "high key studio lighting",
        "dramatic chiaroscuro",
        "soft dreamy bokeh",
    ],
    "typography": [
        "oversized serif",
        "variable font animation",
        "hand-lettered texture",
        "condensed grotesque",
        "italic display",
        "retro slab-serif",
    ],
}


def fetch_google_trends_keywords() -> List[str]:
    """
    Attempts to fetch trending design keywords from Google Trends daily RSS.
    Falls back gracefully to the curated pool.
    """
    try:
        # Google Trends RSS - no auth needed, public endpoint
        rss_url = "https://trends.google.com/trends/trendingsearches/daily/rss?geo=US"
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(rss_url, headers=headers, timeout=5)
        resp.raise_for_status()

        # Extract titles from RSS
        titles = re.findall(r"<title><!\[CDATA\[(.*?)\]\]></title>", resp.text)

        # Filter to design-adjacent terms
        design_keywords = [
            t
            for t in titles
            if any(
                word in t.lower()
                for word in ["design", "art", "logo", "brand", "color", "creative", "poster", "style"]
            )
        ]

        if design_keywords:
            logger.info("trend_keywords_retrieved count=%s", len(design_keywords))
            return design_keywords[:5]
        else:
            raise ValueError("No design-adjacent trends found in feed.")

    except Exception as e:
        logger.info("trend_fetch_fallback type=%s", type(e).__name__)
        return []


def get_trend_keywords(n_keywords: int = 3) -> tuple[list[str], str]:
    """
    Returns n trending keywords to inject into a design prompt.
    Uses live scraping first, falls back to curated pool.
    """
    live_keywords = fetch_google_trends_keywords()

    if live_keywords:
        chosen = random.SystemRandom().sample(live_keywords, min(n_keywords, len(live_keywords)))
    else:
        # Pick from different categories for variety
        chosen = []
        pools = list(TREND_POOLS.values())
        random.SystemRandom().shuffle(pools)
        for pool in pools:
            if len(chosen) >= n_keywords:
                break
            chosen.append(random.SystemRandom().choice(pool))

    return chosen, "Google Trends RSS" if live_keywords else "Curated suggestions"


def inject_trends_into_prompt(base_prompt: str) -> dict:
    """
    Takes a base FLUX prompt and enriches it with trending aesthetics.
    Returns:
    {
        "enriched_prompt": "...",
        "trends_injected": ["...", "...", "..."]
    }
    """
    trends, source = get_trend_keywords(n_keywords=3)
    trends_str = ", ".join(trends)

    enriched = f"{base_prompt}, design references: {trends_str}"

    return {
        "enriched_prompt": enriched,
        "trends_injected": trends,
        "trend_source": source,
        "retrieved_at": datetime.now(UTC).isoformat() if source == "Google Trends RSS" else None,
    }
