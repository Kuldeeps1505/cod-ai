import os
import time
from collections.abc import Callable
from pathlib import Path

from .design_review import evaluate_design_image, vision_error
from .flux_client import generate_image_flux

WEIGHTS = {
    "adherence": 3,
    "brand": 2,
    "hierarchy": 2,
    "composition": 2,
    "color": 1,
    "readability": 2,
    "typography": 1,
    "platform_fit": 1,
    "accessibility": 1,
}


def run_refinement_loop(
    initial_prompt: str, max_iterations: int = 3, report: Callable[[dict], None] = lambda _: None
) -> dict:
    iterations = []
    prompt = initial_prompt
    deadline = time.monotonic() + int(os.getenv("REFINEMENT_BUDGET_SECONDS", "220"))
    threshold = float(os.getenv("REFINEMENT_QUALITY_THRESHOLD", "4.5"))
    for index in range(max_iterations):
        seed = index + 1
        path = generate_image_flux(prompt, seed=seed)
        try:
            evaluation = evaluate_design_image(Path(path).read_bytes(), initial_prompt)
        except Exception as exc:
            raise vision_error(exc) from exc
        criteria = evaluation.criteria.model_dump()
        score = sum(criteria[key] * weight for key, weight in WEIGHTS.items()) / sum(WEIGHTS.values())
        iterations.append(
            {
                "round": seed,
                "seed": seed,
                "prompt": prompt,
                "image_path": path,
                "score": round(score, 3),
                "criteria": criteria,
                "feedback": evaluation.improvements,
            }
        )
        report(
            {
                "completed": seed,
                "total": max_iterations,
                "best_score": max(item["score"] for item in iterations),
            }
        )
        if score >= threshold or time.monotonic() >= deadline:
            break
        prompt = f"{initial_prompt}\nPreserve the original requirements. Improve: {evaluation.improvements}"
    best = max(iterations, key=lambda item: item["score"])
    return {
        "iterations": iterations,
        "best_image_path": best["image_path"],
        "all_prompts": [item["prompt"] for item in iterations],
    }
