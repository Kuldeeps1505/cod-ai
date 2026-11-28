import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO

from botocore.config import Config
from botocore.exceptions import ClientError


def bucket() -> str | None:
    return os.getenv("ASSET_S3_BUCKET") or None


@lru_cache
def s3_client(*, public: bool = False):
    import boto3

    endpoint = os.getenv("ASSET_S3_PUBLIC_ENDPOINT") if public else os.getenv("ASSET_S3_ENDPOINT")
    return boto3.client(
        "s3",
        endpoint_url=endpoint or None,
        region_name=os.getenv("AWS_REGION", "us-east-1"),
        config=Config(
            connect_timeout=3,
            read_timeout=10,
            retries={"max_attempts": 2, "mode": "standard"},
            s3={"addressing_style": "path"} if endpoint else {},
        ),
    )


def put(key: str, source: Path, mime_type: str, local: Path) -> None:
    if name := bucket():
        with source.open("rb") as body:
            s3_client().put_object(Bucket=name, Key=key, Body=body, ContentType=mime_type)
    else:
        with source.open("rb") as body, local.open("xb") as target:
            try:
                shutil.copyfileobj(body, target)
            except BaseException:
                local.unlink(missing_ok=True)
                raise


def remove(key: str, local: Path) -> None:
    if name := bucket():
        s3_client().delete_object(Bucket=name, Key=key)
    else:
        local.unlink(missing_ok=True)


def read(key: str, local: Path) -> BinaryIO:
    if name := bucket():
        try:
            return s3_client().get_object(Bucket=name, Key=key)["Body"]
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
                raise FileNotFoundError(key) from exc
            raise
    return local.open("rb")


def signed_download(key: str, mime_type: str, filename: str | None) -> str | None:
    name = bucket()
    if not name or not os.getenv("ASSET_S3_PRESIGN_DOWNLOADS") == "true":
        return None
    params = {
        "Bucket": name,
        "Key": key,
        "ResponseContentType": mime_type,
        "ResponseCacheControl": "private, no-store",
    }
    if filename:
        params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
    return s3_client(public=True).generate_presigned_url("get_object", Params=params, ExpiresIn=60)


def open_version(path: Path) -> BinaryIO:
    # Older installations retain their private version files during migration.
    if path.is_file() and not path.is_symlink():
        return path.open("rb")
    return read(f"versions/{path.name}", path)


def check_storage() -> None:
    if name := bucket():
        s3_client().head_bucket(Bucket=name)
