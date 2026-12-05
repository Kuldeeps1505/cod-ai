"""
Batch Design Agent
-------------------
Takes a CSV file of design briefs and generates an image for each row.
Returns a ZIP bundle of all generated images named after the brief.

Expected CSV columns (all optional except 'subject'):
  subject, use_case, style, palette, aspect_ratio, mood, text_to_include
"""
import csv
import uuid
import zipfile
import io
import re
import shutil
from pathlib import Path
from typing import List

from .schemas import DesignBrief
from .prompt_enricher import enrich_prompt
from .flux_client import generate_asset
from .providers.factory import load_settings


def parse_csv_to_briefs(csv_content: str) -> List[DesignBrief]:
    """
    Parse CSV text into a list of DesignBrief objects.
    Gracefully handles missing columns.
    """
    reader = csv.DictReader(io.StringIO(csv_content))
    briefs = []
    max_rows = load_settings().max_batch_rows

    for row in reader:
        if max_rows is not None and len(briefs) >= max_rows:
            raise ValueError(f"Batch generation is limited to {max_rows} rows.")
        norm = {
            key.strip().lower(): value.strip() for key, value in row.items()
            if key is not None and isinstance(value, str) and value.strip()
        }
        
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
    
    session_id = uuid.uuid4().hex
    batch_dir = Path(output_dir) / f"batch_{session_id}"
    zip_filename = f"batch_export_{session_id}.zip"
    zip_path = batch_dir.parent / zip_filename
    results = []

    try:
        for i, brief in enumerate(briefs, 1):
            subject_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", brief.subject or "").strip("_")[:30]
            prompt = enrich_prompt(brief)
            asset = generate_asset(prompt, output_dir=batch_dir, aspect_ratio=brief.aspect_ratio)
            dest_filename = f"{i:03d}_{asset.info.source}_{subject_slug or 'design'}.png"
            dest_path = batch_dir / dest_filename
            asset.path.rename(dest_path)
            results.append({
                "subject": brief.subject,
                "prompt": prompt,
                "image_path": str(dest_path),
                "filename": dest_filename,
                "asset": asset.info.as_dict(),
            })

        with zipfile.ZipFile(zip_path, "w") as archive:
            for result in results:
                archive.write(result["image_path"], result["filename"])
    except Exception:
        shutil.rmtree(batch_dir, ignore_errors=True)
        zip_path.unlink(missing_ok=True)
        raise

    return {
        "zip_path": str(zip_path),
        "zip_filename": zip_filename,
        "total": len(results),
        "results": results,
    }
