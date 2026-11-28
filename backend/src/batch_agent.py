"""
Batch Design Agent
-------------------
Takes a CSV file of design briefs and generates an image for each row.
Returns a ZIP bundle of all generated images named after the brief.

Expected CSV columns (all optional except 'subject'):
  subject, use_case, style, palette, aspect_ratio, mood, text_to_include
"""
import os
import csv
import uuid
import zipfile
import io
from typing import List, Dict

from .schemas import DesignBrief
from .prompt_enricher import enrich_prompt
from .flux_client import generate_image_flux


def parse_csv_to_briefs(csv_content: str) -> List[DesignBrief]:
    """
    Parse CSV text into a list of DesignBrief objects.
    Gracefully handles missing columns.
    """
    reader = csv.DictReader(io.StringIO(csv_content))
    briefs = []
    
    for row in reader:
        # Normalize keys to lowercase, strip whitespace from values
        norm = {k.strip().lower(): v.strip() for k, v in row.items() if v.strip()}
        
        brief = DesignBrief(
            subject=norm.get("subject") or norm.get("topic") or "untitled",
            use_case=norm.get("use_case") or norm.get("type"),
            style=norm.get("style"),
            palette=norm.get("palette") or norm.get("color") or norm.get("colors"),
            aspect_ratio=norm.get("aspect_ratio") or norm.get("ratio"),
            mood=norm.get("mood"),
            text_to_include=norm.get("text_to_include") or norm.get("text"),
        )
        briefs.append(brief)
    
    return briefs


def run_batch_agent(csv_content: str, output_dir: str) -> dict:
    """
    Processes a CSV, generates one image per row, and returns a ZIP bundle.
    
    Returns:
    {
        "zip_path": "...",
        "total": int,
        "results": [{"subject": "...", "image_path": "...", "prompt": "..."}, ...]
    }
    """
    briefs = parse_csv_to_briefs(csv_content)
    
    if not briefs:
        raise ValueError("No valid rows found in CSV.")
    
    session_id = uuid.uuid4().hex[:8]
    batch_dir = os.path.join(output_dir, f"batch_{session_id}")
    os.makedirs(batch_dir, exist_ok=True)
    
    results = []
    
    for i, brief in enumerate(briefs):
        subject_slug = (brief.subject or f"design_{i}").replace(" ", "_")[:30]
        print(f"[BatchAgent] Generating {i+1}/{len(briefs)}: {brief.subject}")
        
        prompt = enrich_prompt(brief)
        image_path = generate_image_flux(prompt)
        
        # Copy to batch dir with descriptive name
        import shutil
        dest_filename = f"{i+1:03d}_{subject_slug}.png"
        dest_path = os.path.join(batch_dir, dest_filename)
        shutil.copy(image_path, dest_path)
        
        results.append({
            "subject": brief.subject,
            "prompt": prompt,
            "image_path": dest_path,
            "filename": dest_filename,
        })
    
    # Create ZIP of all outputs
    zip_filename = f"batch_export_{session_id}.zip"
    zip_path = os.path.join(output_dir, zip_filename)
    
    with zipfile.ZipFile(zip_path, "w") as zf:
        for result in results:
            zf.write(result["image_path"], result["filename"])
    
    return {
        "zip_path": zip_path,
        "zip_filename": zip_filename,
        "total": len(results),
        "results": results,
    }
