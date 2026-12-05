"""
Iterative Refinement Loop Agent
--------------------------------
Automatically generates an image, "self-critiques" the prompt using the LLM,
then re-generates with an improved prompt up to max_iterations times.
The final (best) result is returned.
"""
from pathlib import Path

from .flux_client import generate_asset
from .providers.factory import get_provider

_CRITIC_SYSTEM_PROMPT = """You are a creative director reviewing a text-to-image prompt.

Your job is to read the current prompt and suggest ONE targeted improvement to make the final generated image better.

Rules:
- Focus on SPECIFICITY: add more precise visual details (lighting, camera angle, textures)
- Keep the core concept identical - only enhance the description
- Respond ONLY with the improved prompt, nothing else
- Do NOT add or change the subject of the image
- Keep the improved prompt under 300 words
"""

def critique_and_improve_prompt(prompt: str, hf_token: str | None = None) -> str:
    """Return a targeted improvement using the configured text provider."""
    provider = get_provider("text", hf_token=hf_token)
    if provider.name == "mock":
        return f"{prompt}, with clear visual hierarchy and detailed composition"
    return provider.generate_text([
        {"role": "system", "content": _CRITIC_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ], max_tokens=350, temperature=0.6)


def run_refinement_loop(initial_prompt: str, max_iterations: int = 3) -> dict:
    """
    Runs the iterative refinement loop.
    Returns a dict with all iteration results and the best final image path.
    
    Structure:
    {
      "iterations": [
        {"round": 1, "prompt": "...", "image_path": "..."},
        {"round": 2, "prompt": "...", "image_path": "..."},
        ...
      ],
      "best_image_path": "...",  # always the last iteration
      "all_prompts": ["...", "...", "..."]
    }
    """
    if max_iterations < 1:
        raise ValueError("At least one refinement iteration is required.")
    iterations = []
    current_prompt = initial_prompt
    
    try:
        for i in range(max_iterations):
            round_num = i + 1
            print(f"[RefinementAgent] Round {round_num}/{max_iterations}: Generating image...")
        
            asset = generate_asset(current_prompt)
            iterations.append({
                "round": round_num,
                "prompt": current_prompt,
                "image_path": str(asset.path),
                "asset": asset.info.as_dict(),
            })
        
            if round_num < max_iterations:
                current_prompt = critique_and_improve_prompt(current_prompt)

    except Exception:
        for iteration in iterations:
            Path(iteration["image_path"]).unlink(missing_ok=True)
        raise

    best = iterations[-1]["image_path"]
    all_prompts = [it["prompt"] for it in iterations]
    
    return {
        "iterations": iterations,
        "best_image_path": best,
        "all_prompts": all_prompts,
    }
