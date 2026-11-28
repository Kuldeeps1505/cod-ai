import csv
import io
import os
import zipfile
from pathlib import Path

from .errors import ApiError
from .flux_client import generate_image_flux
from .prompt_enricher import apply_exact_text, enrich_prompt, image_dimensions
from .schemas import DesignBrief

MAX_CSV_BYTES = 128 * 1024


def parse_csv_to_briefs(csv_content: str) -> list[DesignBrief]:
    reader = csv.DictReader(io.StringIO(csv_content), strict=True)
    fields = [item.strip().lower() for item in (reader.fieldnames or [])]
    if (
        not fields
        or len(fields) > 20
        or len(set(fields)) != len(fields)
        or not {"subject", "topic"}.intersection(fields)
    ):
        raise ValueError("CSV requires unique column names and a subject column.")
    reader.fieldnames = fields
    briefs: list[DesignBrief] = []
    for row in reader:
        if len(briefs) >= int(os.getenv("MAX_BATCH_ROWS", "12")):
            raise ValueError("The CSV exceeds the maximum batch size.")
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Each CSV row must match the header.")
        values = {key: value.strip() for key, value in row.items()}
        subject = values.get("subject") or values.get("topic")
        if not subject:
            raise ValueError("Each row requires a subject.")
        briefs.append(
            DesignBrief(
                subject=subject,
                use_case=values.get("use_case") or values.get("type"),
                style=values.get("style"),
                palette=values.get("palette") or values.get("color") or values.get("colors"),
                aspect_ratio=values.get("aspect_ratio") or values.get("ratio"),
                mood=values.get("mood"),
                text_to_include=values.get("text_to_include") or values.get("text"),
                target_platform=values.get("target_platform"),
                brand_requirements=values.get("brand_requirements"),
            )
        )
    if not briefs:
        raise ValueError("The CSV has no design rows.")
    return briefs


def run_batch_agent(briefs: list[DesignBrief], directory: Path, report=lambda value: None) -> dict:
    results = []
    zip_path = directory / "batch.zip"
    with zipfile.ZipFile(zip_path, "w") as bundle:
        for index, brief in enumerate(briefs, start=1):
            filename = f"design-{index:03}.png"
            try:
                width, height = image_dimensions(brief)
                path = generate_image_flux(enrich_prompt(brief), width=width, height=height)
                path = apply_exact_text(path, brief)
                bundle.write(path, filename)
                results.append({"subject": brief.subject, "filename": filename})
            except ApiError as exc:
                if not results:
                    raise
                results.append({"subject": brief.subject, "filename": None, "error": exc.code})
            report({"completed": index, "total": len(briefs)})
    return {"zip_path": zip_path, "total": len(briefs), "results": results}
