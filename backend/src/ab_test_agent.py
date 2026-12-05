"""Generate and compare two conceptually different design directions."""

import asyncio

from pydantic import BaseModel, Field

from .flux_client import generate_assets_async
from .providers.factory import get_provider

_AB_SYSTEM_PROMPT = """You are a creative director specializing in A/B testing design concepts.

Generate exactly two different visual directions while preserving explicit user requirements.
Return a JSON object with keys variant_a and variant_b. Each value must contain a
one-sentence concept name under "concept" and an image generation prompt under "prompt".
Keep each prompt under 200 words."""


class Concept(BaseModel):
    concept: str = Field(min_length=1)
    prompt: str = Field(min_length=1)


class ABConcepts(BaseModel):
    variant_a: Concept
    variant_b: Concept


def generate_ab_prompts(brief_prompt: str, hf_token: str | None = None) -> dict:
    provider = get_provider("text", hf_token=hf_token)
    if provider.name == "mock":
        return {
            "variant_a": {
                "concept": "Minimalist & Clean",
                "prompt": f"{brief_prompt}, minimalist design, simple typography",
            },
            "variant_b": {
                "concept": "Bold & Vivid",
                "prompt": f"{brief_prompt}, bold vibrant colors, strong contrast",
            },
        }
    return provider.generate_structured_output([
        {"role": "system", "content": _AB_SYSTEM_PROMPT},
        {"role": "user", "content": brief_prompt},
    ], ABConcepts, max_tokens=600).model_dump()


async def run_ab_test(brief_prompt: str) -> dict:
    variants = await asyncio.to_thread(generate_ab_prompts, brief_prompt)
    names = ("variant_a", "variant_b")
    assets = await generate_assets_async([variants[name]["prompt"] for name in names])
    return {
        name: {**variants[name], "image_path": str(asset.path), "asset": asset.info.as_dict()}
        for name, asset in zip(names, assets, strict=True)
    }
