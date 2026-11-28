"""Run explicit storage inventories or copy legacy version images to a private bucket."""

import argparse
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

from .database import database
from .object_storage import bucket, put, s3_client
from .project_store import upload_directory


def references() -> dict[str, str]:
    with database() as db:
        rows = db.execute("SELECT filename, mime_type FROM project_versions").fetchall()
    return {row["filename"]: row["mime_type"] for row in rows}


def transfer_versions() -> int:
    if not bucket():
        raise RuntimeError("Set ASSET_S3_BUCKET before copying versions.")
    source = Path(upload_directory()).resolve()
    moved = 0
    for key, mime in references().items():
        if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)", key):
            raise RuntimeError("Found an invalid legacy asset name.")
        path = source / key
        if path.is_symlink() or path.resolve().parent != source:
            raise RuntimeError("Invalid legacy asset path.")
        if path.is_file():
            put(f"versions/{key}", path, mime, path)
            moved += 1
    return moved


def inventory(days: int) -> list[str]:
    name = bucket()
    if not name:
        raise RuntimeError("Set ASSET_S3_BUCKET before running the storage inventory.")
    with database() as db:
        assets = db.execute("SELECT storage_key FROM design_assets").fetchall()
    active = {
        (f"exports/{key}" if key.endswith(".zip") else f"assets/{key}")
        for row in assets
        if (key := row["storage_key"])
    }
    active.update(f"versions/{key}" for key in references())
    cutoff = datetime.now(UTC) - timedelta(days=max(days, 1))
    candidates = []
    for page in s3_client().get_paginator("list_objects_v2").paginate(Bucket=name):
        for item in page.get("Contents", []):
            key = item["Key"]
            if (
                key.partition("/")[0] in {"assets", "exports", "versions"}
                and key not in active
                and item["LastModified"] < cutoff
            ):
                candidates.append(key)
    return candidates


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["copy-versions", "inventory"])
    parser.add_argument("--older-than-days", type=int, default=7)
    args = parser.parse_args()
    if args.command == "copy-versions":
        print(f"Copied {transfer_versions()} legacy version files. Local files were preserved.")
    else:
        for key in inventory(args.older_than_days):
            print(key)


if __name__ == "__main__":
    main()
