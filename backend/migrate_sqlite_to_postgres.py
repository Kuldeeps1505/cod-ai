import argparse
import hashlib
import re
import shutil
import sqlite3
from pathlib import Path

from src import project_store
from src.database import database
from src.database import migrate as run_migrations

TABLE_COLUMNS = {
    "projects": (
        "id",
        "token_hash",
        "title",
        "category",
        "brief_json",
        "current_version",
        "created_at",
        "updated_at",
    ),
    "project_versions": (
        "id",
        "project_id",
        "version_number",
        "label",
        "change_notes",
        "filename",
        "original_filename",
        "mime_type",
        "size_bytes",
        "review_json",
        "created_at",
    ),
    "review_links": (
        "id",
        "project_id",
        "version_id",
        "token_hash",
        "created_at",
        "revoked_at",
    ),
    "reviewer_feedback": (
        "id",
        "project_id",
        "version_id",
        "review_link_id",
        "reviewer_name",
        "clarity",
        "usability",
        "requirement_fit",
        "visual_appeal",
        "comment",
        "created_at",
    ),
    "revision_items": (
        "id",
        "project_id",
        "version_id",
        "source_type",
        "source_id",
        "instruction",
        "reason",
        "decision",
        "final_instruction",
        "created_at",
        "updated_at",
    ),
}


def _checksum(path: Path) -> str:
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def _copy_media(source: sqlite3.Connection, upload_source: Path, created: list[Path]) -> None:
    original_dir = upload_source.resolve()
    destination_dir = Path(project_store.upload_directory()).resolve()
    destination_dir.mkdir(parents=True, exist_ok=True)
    for row in source.execute("SELECT filename FROM project_versions"):
        name = row["filename"]
        if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp)", name):
            raise ValueError("Found an invalid legacy image filename.")
        original, destination = original_dir / name, destination_dir / name
        if original.is_symlink() or destination.is_symlink():
            raise ValueError("Legacy image paths cannot be symbolic links.")
        if not original.is_file():
            raise FileNotFoundError("A referenced legacy image was not found.")
        if original == destination:
            continue
        try:
            with destination.open("xb") as output, original.open("rb") as image:
                created.append(destination)
                shutil.copyfileobj(image, output)
        except FileExistsError as exc:
            if not destination.is_file() or _checksum(original) != _checksum(destination):
                raise RuntimeError("A different file already uses a legacy image name.") from exc


def migrate(source_path: Path, upload_source: Path, copy_uploads: bool) -> dict[str, int]:
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite source database not found: {source_path}")

    source = sqlite3.connect(source_path.resolve().as_uri() + "?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    created: list[Path] = []
    try:
        source.execute("BEGIN")
        if (
            source.execute("PRAGMA integrity_check(1)").fetchone()[0] != "ok"
            or source.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise RuntimeError("The SQLite source failed its integrity checks.")
        available_tables = {
            row["name"] for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "projects" not in available_tables:
            return {}
        if "users" in available_tables and source.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            raise RuntimeError("This legacy importer only accepts databases without account-owned records.")

        run_migrations()
        with database(write=True) as destination:
            if not destination.sqlite:
                destination.execute("SELECT pg_advisory_xact_lock(772038432)")
            destination_count = destination.execute("SELECT COUNT(*) AS count FROM projects").fetchone()[
                "count"
            ]
            if destination_count:
                raise RuntimeError("The destination already contains projects. Migration stopped.")
            if copy_uploads and "project_versions" in available_tables:
                _copy_media(source, upload_source, created)

            copied_counts: dict[str, int] = {}
            for table, columns in TABLE_COLUMNS.items():
                if table not in available_tables:
                    continue
                if table == "review_links":
                    names = {row["name"] for row in source.execute("PRAGMA table_info(review_links)")}
                    if "expires_at" in names:
                        columns = (*columns, "expires_at")
                column_list = ", ".join(columns)
                placeholders = ", ".join("?" for _ in columns)
                rows = source.execute(f"SELECT {column_list} FROM {table}").fetchall()
                for row in rows:
                    destination.execute(
                        f"INSERT INTO {table} ({column_list}) VALUES ({placeholders})",
                        tuple(row[column] for column in columns),
                    )
                copied_counts[table] = len(rows)
        return copied_counts
    except BaseException:
        for destination_file in created:
            destination_file.unlink(missing_ok=True)
        raise
    finally:
        source.close()


def main() -> None:
    default_source = Path(__file__).parent / "data" / "projects.db"
    parser = argparse.ArgumentParser(
        description="Copy existing CoD AI SQLite project data into the configured PostgreSQL database."
    )
    parser.add_argument("--source", type=Path, default=default_source)
    parser.add_argument(
        "--uploads-source",
        type=Path,
        default=Path(project_store.upload_directory()),
        help="Directory containing image files referenced by the SQLite project database.",
    )
    parser.add_argument(
        "--skip-upload-copy",
        action="store_true",
        help="Do not copy upload files; use only when PostgreSQL will reference the same upload directory.",
    )
    args = parser.parse_args()
    counts = migrate(args.source, args.uploads_source, not args.skip_upload_copy)
    if not counts:
        print("No existing SQLite project records were found.")
        return
    print("PostgreSQL migration completed:")
    for table, count in counts.items():
        print(f"  {table}: {count} rows")


if __name__ == "__main__":
    main()
