import re
import requests
from bs4 import BeautifulSoup
from typing import Optional, Dict

def extract_urls(text: str) -> list[str]:
    """Find all http/https URLs in a text string."""
    url_pattern = re.compile(r'(https?://\S+)')
    return url_pattern.findall(text)

def scrape_brand_context(url: str) -> Optional[Dict[str, str]]:
    """
    Scrapes a website to extract brand context for design generation.
    Returns a dict with 'title', 'description', and 'theme_color'.
    """
    try:
        # Pretend to be a browser to avoid simple bot blocks
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        response = requests.get(url, headers=headers, timeout=5)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 1. Title
        title_tag = soup.find('title')
        title = title_tag.text.strip() if title_tag else ""
        
        # 2. Meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        description = meta_desc['content'].strip() if meta_desc and meta_desc.get('content') else ""
        if not description:
            # Fallback to og:description
            og_desc = soup.find('meta', attrs={'property': 'og:description'})
            description = og_desc['content'].strip() if og_desc and og_desc.get('content') else ""
            
        # 3. Theme color (often defines the brand's primary color)
        theme_color_tag = soup.find('meta', attrs={'name': 'theme-color'})
        theme_color = theme_color_tag['content'].strip() if theme_color_tag and theme_color_tag.get('content') else ""
        
        # Extract a bit of body text for extra context (first 2 paragraphs)
        paragraphs = soup.find_all('p')
        body_snippet = " ".join([p.text.strip() for p in paragraphs[:2] if len(p.text.strip()) > 20])
        
        return {
            "title": title,
            "description": description,
            "theme_color": theme_color,
            "snippet": body_snippet[:300] # Cap length
        }
    except Exception as e:
        print(f"[BrandScraper] Failed to scrape {url}: {e}")
        return None
