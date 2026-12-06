import os
import subprocess
from pathlib import Path


def study_mode_enabled() -> bool:
    return os.getenv("CODAI_STUDY_MODE", "").strip().lower() in {"1", "true", "yes", "on"}


def software_commit() -> str:
    configured = os.getenv("CODAI_SOFTWARE_COMMIT", "").strip()
    if configured:
        return configured

    repository_root = Path(__file__).resolve().parents[2]
    commit_result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repository_root,
        capture_output=True,
        check=False,
        text=True,
    )
    if commit_result.returncode != 0 or not commit_result.stdout.strip():
        return "unknown"

    status_result = subprocess.run(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "backend/src",
            "backend/main.py",
            "frontend/src",
        ],
        cwd=repository_root,
        capture_output=True,
        check=False,
        text=True,
    )
    commit = commit_result.stdout.strip()
    if status_result.returncode != 0:
        return "unknown"
    if status_result.stdout.strip():
        return f"{commit}-dirty"
    return commit
