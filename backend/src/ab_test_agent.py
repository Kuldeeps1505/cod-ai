"""
A/B Test Agent
--------------
Takes a single design brief/prompt and generates two CONCEPTUALLY DIFFERENT
prompt interpretations, then calls FLUX on both.
Returns two images for the user to compare side-by-side.
"""

import asyncio
import logging
import os

from huggingface_hub import InferenceClient

from .flux_client import generate_image_flux

logger = logging.getLogger(__name__)

_AB_SYSTEM_PROMPT = """You are a creative director specializing in A/B testing design concepts.

Given a design brief, generate exactly TWO very different conceptual directions.
Each direction must have a completely different visual approach (e.g. one minimalist, one bold).

Respond ONLY with valid JSON in this format:
{
  "variant_a": {
    "concept": "<1-sentence concept name>",
    "prompt": "<Full FLUX image generation prompt for this variant, under 200 words>"
  },
  "variant_b": {
    "concept": "<1-sentence concept name>",
    "prompt": "<Full FLUX image generation prompt for this variant, under 200 words>"
  }
}
"""


def generate_ab_prompts(brief_prompt: str, hf_token: str) -> dict:
    """Uses LLM to create two conceptually different prompts for A/B testing."""
    import json
    import re

    try:
        client = InferenceClient(token=hf_token, timeout=20)
        response = client.chat_completion(
            model=os.getenv("HF_TEXT_MODEL", "Qwen/Qwen2.5-72B-Instruct"),
            messages=[
                {"role": "system", "content": _AB_SYSTEM_PROMPT},
                {"role": "user", "content": f"Design brief:\n{brief_prompt}\n\nGenerate two A/B variants:"},
            ],
            max_tokens=600,
            temperature=0.8,
        )
        raw = (response.choices[0].message.content or "").strip()
        # Strip markdown fences
        clean = re.sub(r"```(?:json)?", "", raw).replace("```", "").strip()
        result = json.loads(clean)
        for name in ["variant_a", "variant_b"]:
            if not all(
                isinstance(result[name][key], str) and 0 < len(result[name][key]) <= 4000
                for key in ["concept", "prompt"]
            ):
                raise ValueError("Invalid variant response.")
        return result
    except Exception as e:
        logger.info("ab_prompt_fallback type=%s", type(e).__name__)
        # Fallback: two simple variations
        return {
            "variant_a": {
                "concept": "Minimalist & Clean",
                "prompt": f"{brief_prompt}, minimalist design, clean white background, simple typography",
            },
            "variant_b": {
                "concept": "Bold & Vivid",
                "prompt": f"{brief_prompt}, bold vibrant colors, dramatic lighting, high contrast, energetic composition",
            },
        }


async def run_ab_test(brief_prompt: str) -> dict:
    """
    Runs the full A/B test: generates two prompt variants and calls FLUX on both concurrently.
    Returns:
    {
      "variant_a": {"concept": "...", "prompt": "...", "image_path": "..."},
      "variant_b": {"concept": "...", "prompt": "...", "image_path": "..."}
    }
    """
    hf_token = os.getenv("HF_TOKEN")

    variants = (
        generate_ab_prompts(brief_prompt, hf_token)
        if hf_token
        else {
            "variant_a": {"concept": "Minimalist", "prompt": f"{brief_prompt}, minimalist"},
            "variant_b": {"concept": "Bold", "prompt": f"{brief_prompt}, bold vibrant colors"},
        }
    )

    prompt_a = variants["variant_a"]["prompt"]
    prompt_b = variants["variant_b"]["prompt"]

    results = await asyncio.gather(
        asyncio.to_thread(generate_image_flux, prompt_a, seed=1),
        asyncio.to_thread(generate_image_flux, prompt_b, seed=2),
        return_exceptions=True,
    )
    for result in results:
        if isinstance(result, BaseException):
            raise result
    path_a, path_b = results

    return {
        "variant_a": {**variants["variant_a"], "image_path": path_a},
        "variant_b": {**variants["variant_b"], "image_path": path_b},
    }
