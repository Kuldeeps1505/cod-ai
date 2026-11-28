"""Start an isolated backend for the browser test runner."""

import os
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(root))


def run() -> None:
    with tempfile.TemporaryDirectory(prefix="codai-browser-") as directory:
        os.environ.update(
            {
                "CODAI_ENV": "test",
                "CODAI_PROJECT_DB": f"{directory}/db.sqlite3",
                "CODAI_UPLOAD_DIR": f"{directory}/versions",
                "CODAI_ASSET_DIR": f"{directory}/assets",
                "ASSET_S3_BUCKET": "",
                "REDIS_URL": "",
                "FRONTEND_ORIGIN": "http://127.0.0.1:3100",
                "CORS_ALLOWED_ORIGINS": "http://127.0.0.1:3100",
                "AI_IMAGE_MODE": "mock",
                "AI_VISION_MODE": "mock",
                "JOB_EXECUTION": "inline",
                "HF_TOKEN": "",
                "RATE_LIMIT_REGISTRATION": "200",
                "RATE_LIMIT_LOGIN": "200",
                "RATE_LIMIT_GENERAL": "1000",
            }
        )
        import uvicorn
        from src.database import migrate

        migrate()
        uvicorn.run(
            "main:app",
            host="127.0.0.1",
            port=8180,
            access_log=False,
            server_header=False,
        )


if __name__ == "__main__":
    run()
