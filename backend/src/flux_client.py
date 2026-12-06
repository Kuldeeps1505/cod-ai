import os
import io
import uuid
import asyncio
from typing import List
from PIL import Image
from huggingface_hub import InferenceClient

FLUX_MODEL_ID = "black-forest-labs/FLUX.1-schnell"

def generate_image_flux_with_status(prompt: str) -> dict:
    """
    Calls FLUX and reports whether the returned image came from the provider.
    """
    hf_token = os.getenv("HF_TOKEN")
    if not hf_token:
        print("HF_TOKEN missing. Using mock image generation.")
        return {
            "image_path": generate_mock_image(prompt),
            "provider_status": "failure",
            "mock_flag": True,
        }
    
    try:
        client = InferenceClient(token=hf_token)
        image = client.text_to_image(
            prompt=prompt,
            model=FLUX_MODEL_ID
        )
        return {
            "image_path": save_image_locally(image),
            "provider_status": "success",
            "mock_flag": False,
        }
    except Exception as e:
        print(f"Error calling HF API: {e}")
        return {
            "image_path": generate_mock_image(prompt),
            "provider_status": "failure",
            "mock_flag": True,
        }


def generate_image_flux(prompt: str) -> str:
    return generate_image_flux_with_status(prompt)["image_path"]


async def _generate_prompts_with_status_async(prompts: List[str]) -> List[dict]:
    loop = asyncio.get_event_loop()
    tasks = [
        loop.run_in_executor(None, generate_image_flux_with_status, item)
        for item in prompts
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return [
        result
        if isinstance(result, dict)
        else {
            "image_path": generate_mock_image(item),
            "provider_status": "failure",
            "mock_flag": True,
        }
        for item, result in zip(prompts, results)
    ]


async def generate_image_repeats_with_status_async(prompt: str, count: int = 2) -> List[dict]:
    return await _generate_prompts_with_status_async([prompt] * count)


async def generate_image_variations_with_status_async(prompt: str, count: int = 2) -> List[dict]:
    prompts = [f"{prompt} (Variation {i})" for i in range(count)]
    return await _generate_prompts_with_status_async(prompts)


async def generate_image_variations_async(prompt: str, count: int = 2) -> List[str]:
    """
    Generates multiple variations of an image concurrently by slightly altering the prompt or seed.
    """
    results = await generate_image_variations_with_status_async(prompt, count)
    return [result["image_path"] for result in results]

def save_image_locally(image: Image.Image) -> str:
    """Saves PIL Image to the outputs directory and returns the path."""
    output_dir = os.path.join(os.path.dirname(__file__), "..", "outputs")
    os.makedirs(output_dir, exist_ok=True)
    
    filename = f"flux_gen_{uuid.uuid4().hex[:8]}.png"
    filepath = os.path.join(output_dir, filename)
    
    image.save(filepath, format="PNG")
    return filepath

def generate_mock_image(prompt: str) -> str:
    """Generates a simple placeholder image for development without HF_TOKEN."""
    from PIL import ImageDraw
    
    img = Image.new('RGB', (1024, 1024), color = (73, 109, 137))
    d = ImageDraw.Draw(img)
    # Basic text without custom font to avoid dependency issues in mock
    d.text((50, 500), f"Mock Generation:\n{prompt[:50]}...", fill=(255, 255, 0))
    
    return save_image_locally(img)
