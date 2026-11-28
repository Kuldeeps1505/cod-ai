from typing import Optional
from .schemas import DesignBrief

def get_next_question(brief: DesignBrief) -> Optional[str]:
    """
    Determine the next most important question to ask.
    Prioritize: use case -> style -> colour palette.
    """
    if not brief.use_case:
        return "What are you designing this for? (e.g., logo, poster, social media post)"
    
    if not brief.style:
        return "Which visual style should I use? (e.g., minimalist, cyberpunk, vintage, watercolor)"
    
    if not brief.palette:
        return "Which colour direction should I use? (e.g., warm, cool, monochrome, or specific colours)"
        
    return None # All key fields are filled
