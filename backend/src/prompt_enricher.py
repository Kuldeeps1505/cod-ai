from .schemas import DesignBrief

def enrich_prompt(brief: DesignBrief) -> str:
    """
    Converts the structured DesignBrief into a rich text prompt for FLUX.
    """
    parts = []
    if brief.subject:
        parts.append(f"A {brief.medium} of {brief.subject}")
    else:
        parts.append(f"A {brief.medium}")
        
    if brief.use_case:
        parts.append(f"designed as a {brief.use_case}")
        
    if brief.style:
        parts.append(f"in a {brief.style} style")
        
    if brief.palette:
        parts.append(f"using a {brief.palette} color palette")
        
    if brief.mood:
        parts.append(f"with a {brief.mood} mood")
        
    return " ".join(parts) + ", high quality, detailed, professional."
