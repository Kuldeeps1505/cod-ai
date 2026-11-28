import os
import io
import uuid
import asyncio
from typing import List
from PIL import Image
from huggingface_hub import InferenceClient

def generate_image_flux(prompt: str) -> str:
    """
    Calls the FLUX.1-schnell model using Hugging Face Inference API.
    Saves the image locally and returns the local path.
    """
    hf_token = os.getenv("HF_TOKEN")
    if not hf_token:
        # Mock behavior for testing when token is missing
        print("HF_TOKEN missing. Using mock image generation.")
        return generate_mock_image(prompt)
        
    client = InferenceClient(token=hf_token)
    
    try:
        # Call the FLUX.1-schnell model
        image = client.text_to_image(
            prompt=prompt,
            model="black-forest-labs/FLUX.1-schnell"
        )
        
        return save_image_locally(image)
        
    except Exception as e:
        print(f"Error calling HF API: {e}")
        # Fallback to mock for development resilience
        return generate_mock_image(prompt)

async def generate_image_variations_async(prompt: str, count: int = 2) -> List[str]:
    """
    Generates multiple variations of an image concurrently by slightly altering the prompt or seed.
    """
    # Append invisible variations to the prompt to force the HF API cache to generate distinct images
    prompts = [f"{prompt} (Variation {i})" for i in range(count)]
    
    # Run the synchronous generate_image_flux concurrently in threads
    loop = asyncio.get_event_loop()
    tasks = [loop.run_in_executor(None, generate_image_flux, p) for p in prompts]
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Filter out exceptions in case one API call fails
    valid_paths = [r for r in results if isinstance(r, str)]
    
    if not valid_paths:
        # Fallback if all fail
        return [generate_mock_image(prompt)]
        
    return valid_paths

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
