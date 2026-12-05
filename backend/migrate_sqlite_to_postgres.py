import argparse
import shutil
import sqlite3
from pathlib import Path

from src import project_store


TABLE_COLUMNS = {
    "projects": (
        "id", "token_hash", "title", "category", "brief_json",
        "current_version", "created_at", "updated_at",
    ),
    "project_versions": (
        "id", "project_id", "version_number", "label", "change_notes",
        "filename", "original_filename", "mime_type", "size_bytes",
        "review_json", "created_at",
    ),
    "version_generations": ("version_id", "source_version_id", "asset_json"),
    "review_links": (
        "id", "project_id", "version_id", "token_hash", "created_at", "revoked_at",
    ),
    "reviewer_feedback": (
        "id", "project_id", "version_id", "review_link_id", "reviewer_name",
        "clarity", "usability", "requirement_fit", "visual_appeal",
        "comment", "created_at",
    ),
    "revision_items": (
        "id", "project_id", "version_id", "source_type", "source_id",
        "instruction", "reason", "decision", "final_instruction",
        "created_at", "updated_at",
    ),
}


def migrate(source_path: Path, upload_source: Path, copy_uploads: bool) -> dict[str, int]:
    if not source_path.is_file():
        raise FileNotFoundError(f"SQLite source database not found: {source_path}")

    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    try:
        available_tables = {
            row["name"]
            for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "projects" not in available_tables:
            return {}

        with project_store._database() as destination:
            project_store._initialize(destination)
            destination_count = destination.execute(
                "SELECT COUNT(*) AS count FROM projects"
            ).fetchone()["count"]
            if destination_count:
                raise RuntimeError(
                    "PostgreSQL already contains projects. Migration stopped to avoid merging unrelated data."
                )

        if copy_uploads:
            upload_destination = Path(project_store.upload_directory()).resolve()
            filename_rows = source.execute(
                "SELECT filename FROM project_versions"
            ).fetchall() if "project_versions" in available_tables else []
            filenames = [Path(row["filename"]).name for row in filename_rows]
            missing_files = [
                filename for filename in filenames
                if not (upload_source / filename).is_file()
            ]
            if missing_files:
                raise FileNotFoundError(
                    f"{len(missing_files)} project image file(s) were missing from the SQLite upload directory."
                )
            upload_destination.mkdir(parents=True, exist_ok=True)
            for filename in filenames:
                source_file = upload_source / filename
                destination_file = upload_destination / filename
                if source_file.resolve() != destination_file.resolve():
                    shutil.copy2(source_file, destination_file)

        with project_store._database() as destination:
            destination_count = destination.execute(
                "SELECT COUNT(*) AS count FROM projects"
            ).fetchone()["count"]
            if destination_count:
                raise RuntimeError(
                    "PostgreSQL already contains projects. Migration stopped to avoid merging unrelated data."
                )
            copied_counts: dict[str, int] = {}
            for table, columns in TABLE_COLUMNS.items():
                if table not in available_tables:
                    continue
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
