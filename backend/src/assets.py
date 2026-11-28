import hashlib
import logging
import os
import re
import tempfile
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from PIL import Image

from . import object_storage
from .database import Connection, database
from .errors import ApiError
from .identity import now

logger = logging.getLogger(__name__)
MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp", ".zip": "application/zip"}
_work_dir: ContextVar[Path | None] = ContextVar("asset_work_dir", default=None)
_collection: ContextVar["AssetCollection | None"] = ContextVar("asset_collection", default=None)


def storage_root() -> Path:
    root = Path(
        os.getenv("CODAI_ASSET_DIR", Path(__file__).resolve().parents[1] / "data" / "assets")
    ).resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


@contextmanager
def operation_directory() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="codai-") as directory:
        path = Path(directory).resolve()
        token = _work_dir.set(path)
        try:
            yield path
        finally:
            _work_dir.reset(token)


def working_directory() -> Path:
    path = _work_dir.get()
    if path is None:
        raise RuntimeError("Image generation requires an operation directory.")
    return path


def storage_path(key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}\.(png|jpg|webp|zip)", key):
        raise ApiError(404, "ASSET_NOT_FOUND", "Asset not found.")
    root = storage_root()
    path = root / key
    if path.is_symlink() or path.resolve().parent != root:
        raise ApiError(404, "ASSET_NOT_FOUND", "Asset not found.")
    return path


@dataclass(frozen=True)
class Asset:
    id: str
    key: str
    mime_type: str
    size: int
    owner: str
    checksum: str
    width: int | None = None
    height: int | None = None

    @property
    def filename(self) -> str:
        return f"design-{self.id}{Path(self.key).suffix}"

    @property
    def object_key(self) -> str:
        prefix = "exports" if self.key.endswith(".zip") else "assets"
        return f"{prefix}/{self.key}"

    def open(self) -> BinaryIO:
        try:
            return object_storage.read(self.object_key, storage_path(self.key))
        except FileNotFoundError as exc:
            raise ApiError(404, "ASSET_NOT_FOUND", "Asset not found.") from exc


class AssetCollection:
    def __init__(self) -> None:
        self.entries: list[Asset] = []
        self.keep = False
        self.callbacks: list[Callable[[Connection], None]] = []

    def save(self, owner: str, source: Path) -> str:
        identifier = uuid.uuid4().hex
        key = identifier + source.suffix
        size = source.stat().st_size
        if size > 256 * 1024 * 1024:
            raise ApiError(422, "ASSET_TOO_LARGE", "The operation produced an oversized asset.")
        with source.open("rb") as body:
            checksum = hashlib.file_digest(body, "sha256").hexdigest()
        mime_type = MIME_TYPES[source.suffix]
        width = height = None
        if mime_type.startswith("image/"):
            with Image.open(source) as image:
                width, height = image.size
        asset = Asset(identifier, key, mime_type, size, owner, checksum, width, height)
        object_storage.put(asset.object_key, source, asset.mime_type, storage_path(key))
        self.entries.append(asset)
        return identifier

    def commit(self, db: Connection, job_id: str | None = None) -> None:
        for asset in self.entries:
            db.execute(
                """INSERT INTO design_assets (id, owner_id, storage_key, mime_type, size_bytes,
                checksum, created_at, job_id, width, height) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    asset.id,
                    asset.owner,
                    asset.key,
                    asset.mime_type,
                    asset.size,
                    asset.checksum,
                    now(),
                    job_id,
                    asset.width,
                    asset.height,
                ),
            )
        for callback in self.callbacks:
            callback(db)


def on_asset_commit(callback: Callable[[Connection], None]) -> None:
    collection = _collection.get()
    if collection is not None:
        collection.callbacks.append(callback)
    else:
        with database(write=True) as db:
            callback(db)


@contextmanager
def collect_assets() -> Iterator[AssetCollection]:
    collection = AssetCollection()
    token = _collection.set(collection)
    try:
        yield collection
    finally:
        _collection.reset(token)
        if not collection.keep:
            for asset in collection.entries:
                try:
                    object_storage.remove(asset.object_key, storage_path(asset.key))
                except Exception as exc:
                    logger.warning("asset_cleanup_pending type=%s", type(exc).__name__)


def publish(user_id: str, paths: list[str | Path]) -> list[str]:
    directory = working_directory()
    originals = [Path(path).resolve(strict=True) for path in paths]
    if any(not path.is_relative_to(directory) or not path.is_file() for path in originals):
        raise RuntimeError("Asset is outside its operation directory.")
    collection = _collection.get()
    if collection is not None:
        return [collection.save(user_id, path) for path in originals]
    with collect_assets() as collection:
        identifiers = [collection.save(user_id, path) for path in originals]
        with database(write=True) as db:
            collection.commit(db)
        collection.keep = True
        return identifiers


def lookup(user_id: str, asset_id: str) -> Asset:
    with database() as db:
        row = db.execute(
            "SELECT * FROM design_assets WHERE id = ? AND owner_id = ?",
            (asset_id, user_id),
        ).fetchone()
    if row is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "Asset not found.")
    return Asset(row["id"], row["storage_key"], row["mime_type"], row["size_bytes"], user_id, row["checksum"])


def stage_image(user_id: str, asset_id: str) -> str:
    source = lookup(user_id, asset_id)
    if not source.mime_type.startswith("image/"):
        raise ApiError(415, "INVALID_ASSET_TYPE", "Choose an image asset.")
    target = working_directory() / "source.png"
    with source.open() as body, Image.open(body) as image:
        image.save(target, format="PNG")
    return str(target)
