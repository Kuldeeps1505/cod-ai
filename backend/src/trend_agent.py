"""
Trend-Aware Prompt Agent
--------------------------
Fetches currently trending design & creative keywords from a public source
(Google Trends RSS or curated fallback list) and injects them into the
design prompt to make the output feel modern and timely.
"""
import os
import re
import json
import random
import requests
from typing import List

# --- Curated trend pools (updated periodically, fallback when scraping fails) ---
TREND_POOLS = {
    "design_styles": [
        "bento grid layout", "glassmorphism", "neobrutalism", "retro-futurism",
        "maximalism", "dark academia", "clean core", "y2k aesthetic",
        "analog warmth", "editorial minimalism", "earthy tones", "digital surrealism",
    ],
    "color_trends": [
        "millennial peach", "digital lavender", "butter yellow", "cobalt blue",
        "clay rose", "glacier mint", "warm terracotta", "electric violet",
    ],
    "photography_moods": [
        "golden hour rim lighting", "film grain texture", "muted editorial tones",
        "high key studio lighting", "dramatic chiaroscuro", "soft dreamy bokeh",
    ],
    "typography": [
        "oversized serif", "variable font animation", "hand-lettered texture",
        "condensed grotesque", "italic display", "retro slab-serif",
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
            t for t in titles
            if any(word in t.lower() for word in ["design", "art", "logo", "brand", "color", "creative", "poster", "style"])
        ]
        
        if design_keywords:
            print(f"[TrendAgent] Scraped {len(design_keywords)} trending design keywords.")
            return design_keywords[:5]
        else:
            raise ValueError("No design-adjacent trends found in feed.")
            
    except Exception as e:
        print(f"[TrendAgent] Trend scraping failed: {e}. Using curated pool.")
        return []


def get_trend_keywords(n_keywords: int = 3, *, allow_live: bool = True) -> List[str]:
    """
    Returns n trending keywords to inject into a design prompt.
    Uses live scraping first, falls back to curated pool.
    """
    live_keywords = fetch_google_trends_keywords() if allow_live else []
    
    if live_keywords:
        chosen = random.sample(live_keywords, min(n_keywords, len(live_keywords)))
    else:
        # Pick from different categories for variety
        chosen = []
        pools = list(TREND_POOLS.values())
        random.shuffle(pools)
        for pool in pools:
            if len(chosen) >= n_keywords:
                break
            chosen.append(random.choice(pool))
    
    return chosen


def inject_trends_into_prompt(base_prompt: str, *, allow_live: bool = True) -> dict:
    """
    Takes a base FLUX prompt and enriches it with trending aesthetics.
    Returns:
    {
        "enriched_prompt": "...",
        "trends_injected": ["...", "...", "..."]
    }
    """
    trends = get_trend_keywords(n_keywords=3, allow_live=allow_live)
    trends_str = ", ".join(trends)
    
    enriched = f"{base_prompt}, trending aesthetics: {trends_str}, contemporary design 2025"
    
    print(f"[TrendAgent] Injected trends: {trends_str}")
    
    return {
        "enriched_prompt": enriched,
        "trends_injected": trends,
    }
