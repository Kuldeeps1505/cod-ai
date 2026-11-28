import os
from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, HttpUrl, TypeAdapter


class Settings(BaseModel):
    environment: str = Field(pattern=r"^(development|test|staging|production)$")
    frontend_origin: str
    origins: tuple[str, ...]
    redis_url: str | None
    session_hours: int = Field(ge=1, le=168)
    review_days: int = Field(ge=1, le=90)

    @property
    def secure(self) -> bool:
        return self.environment in {"staging", "production"}


@lru_cache
def settings() -> Settings:
    environment = os.getenv("CODAI_ENV", "development")
    origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000").rstrip("/")
    origins = tuple(
        value.strip().rstrip("/")
        for value in os.getenv("CORS_ALLOWED_ORIGINS", origin).split(",")
        if value.strip()
    )
    config = Settings(
        environment=environment,
        frontend_origin=origin,
        origins=origins,
        redis_url=os.getenv("REDIS_URL") or None,
        session_hours=int(os.getenv("SESSION_HOURS", "24")),
        review_days=int(os.getenv("REVIEW_LINK_DAYS", "14")),
    )
    for value in {*origins, origin}:
        parsed = urlsplit(value)
        TypeAdapter(HttpUrl).validate_python(value)
        if (
            parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
            or parsed.password is not None
            or "*" in value
        ):
            raise RuntimeError("Frontend and CORS settings must contain exact HTTP(S) origins.")
        if config.secure and parsed.scheme != "https":
            raise RuntimeError("Staging and production frontend origins require HTTPS.")
    if config.secure:
        if not os.getenv("ASSET_S3_BUCKET"):
            raise RuntimeError("Staging and production require a private asset bucket.")
        if not config.redis_url or os.getenv("CODAI_PROJECT_DB"):
            raise RuntimeError("Staging and production require PostgreSQL and Redis.")
        if (
            os.getenv("AI_IMAGE_MODE", "provider") != "provider"
            or os.getenv("AI_VISION_MODE") == "mock"
            or not os.getenv("HF_TOKEN")
        ):
            raise RuntimeError("Staging and production require the configured image provider.")
    return config
