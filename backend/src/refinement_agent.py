"""
Iterative Refinement Loop Agent
--------------------------------
Automatically generates an image, "self-critiques" the prompt using the LLM,
then re-generates with an improved prompt up to max_iterations times.
The final (best) result is returned.
"""
import os
import json
from huggingface_hub import InferenceClient
from .flux_client import generate_image_flux

_CRITIC_SYSTEM_PROMPT = """You are a creative director reviewing a text-to-image prompt.

Your job is to read the current prompt and suggest ONE targeted improvement to make the final generated image better.

Rules:
- Focus on SPECIFICITY: add more precise visual details (lighting, camera angle, textures)
- Keep the core concept identical - only enhance the description
- Respond ONLY with the improved prompt, nothing else
- Do NOT add or change the subject of the image
- Keep the improved prompt under 300 words
"""

def critique_and_improve_prompt(prompt: str, hf_token: str) -> str:
    """Uses an LLM to self-critique and return an improved prompt."""
    try:
        client = InferenceClient(token=hf_token)
        response = client.chat_completion(
            model="Qwen/Qwen2.5-72B-Instruct",
            messages=[
                {"role": "system", "content": _CRITIC_SYSTEM_PROMPT},
                {"role": "user", "content": f"Current prompt:\n\n{prompt}\n\nImprove it:"},
            ],
            max_tokens=350,
            temperature=0.6,
        )
        improved = response.choices[0].message.content.strip()
        return improved if improved else prompt
    except Exception as e:
        print(f"[RefinementAgent] Critique LLM call failed: {e}. Using original prompt.")
        return prompt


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
    hf_token = os.getenv("HF_TOKEN")
    
    iterations = []
    current_prompt = initial_prompt
    
    for i in range(max_iterations):
        round_num = i + 1
        print(f"[RefinementAgent] Round {round_num}/{max_iterations}: Generating image...")
        
        image_path = generate_image_flux(current_prompt)
        iterations.append({
            "round": round_num,
            "prompt": current_prompt,
            "image_path": image_path,
        })
        
        # If we have more rounds, improve the prompt for the next one
        if hf_token and i < max_iterations - 1:
            print(f"[RefinementAgent] Round {round_num}: Critiquing prompt...")
            current_prompt = critique_and_improve_prompt(current_prompt, hf_token)
        elif not hf_token:
            # Without token, just append iteration marker to vary the output
            current_prompt = f"{initial_prompt} -- refined iteration {round_num + 1}, detailed"

    best = iterations[-1]["image_path"]
    all_prompts = [it["prompt"] for it in iterations]
    
    return {
        "iterations": iterations,
        "best_image_path": best,
        "all_prompts": all_prompts,
    }
