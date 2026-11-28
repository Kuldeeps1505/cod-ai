import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool: ConnectionPool | None = None
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


class Connection:
    def __init__(self, connection: Any, sqlite: bool):
        self.connection = connection
        self.sqlite = sqlite

    def execute(self, query: str, parameters: tuple[Any, ...] = ()) -> Any:
        if not self.sqlite:
            query = query.replace("?", "%s")
        return self.connection.execute(query, parameters)

    def locked(self, query: str, parameters: tuple[Any, ...]) -> Any:
        return self.execute(query if self.sqlite else query + " FOR UPDATE", parameters)


def database_url() -> str:
    url = os.getenv("DATABASE_URL") or os.getenv("POSTRE_SQL") or ""
    if not url.startswith(("postgresql://", "postgres://")):
        raise RuntimeError("Set DATABASE_URL to a PostgreSQL URI or configure a development SQLite file.")
    return url


def start_pool() -> None:
    global _pool
    if os.getenv("CODAI_PROJECT_DB") or _pool is not None:
        return
    pool = ConnectionPool(
        database_url(),
        min_size=int(os.getenv("DB_POOL_MIN_SIZE", "2")),
        max_size=int(os.getenv("DB_POOL_MAX_SIZE", "10")),
        timeout=float(os.getenv("DB_POOL_TIMEOUT", "5")),
        kwargs={
            "connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "10")),
            "row_factory": dict_row,
        },
        check=ConnectionPool.check_connection,
        open=False,
    )
    pool.open()
    _pool = pool


def stop_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def pool_stats() -> dict[str, int]:
    return _pool.get_stats() if _pool else {}


@contextmanager
def database(*, write: bool = False) -> Iterator[Connection]:
    sqlite_path = os.getenv("CODAI_PROJECT_DB")
    if sqlite_path:
        path = Path(sqlite_path).absolute()
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(path, timeout=10)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        try:
            with raw:
                if write:
                    raw.execute("BEGIN IMMEDIATE")
                yield Connection(raw, True)
        finally:
            raw.close()
    elif _pool is not None:
        with _pool.connection() as pooled:
            yield Connection(pooled, False)
    else:
        with psycopg.connect(
            database_url(),
            connect_timeout=int(os.getenv("DB_CONNECT_TIMEOUT", "10")),
            row_factory=dict_row,
        ) as direct:
            yield Connection(direct, False)


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS.glob("[0-9]*.sql"))


def migrate() -> list[str]:
    applied = []
    with database(write=True) as connection:
        if not connection.sqlite:
            connection.execute("SELECT pg_advisory_xact_lock(772038431)")
        connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY)")
        for path in migration_files():
            if connection.execute(
                "SELECT 1 FROM schema_migrations WHERE version = ?", (path.stem,)
            ).fetchone():
                continue
            # Migrations contain ordinary DDL without procedural blocks.
            for statement in path.read_text().split(";"):
                if statement.strip():
                    connection.execute(statement)
            connection.execute("INSERT INTO schema_migrations VALUES (?)", (path.stem,))
            applied.append(path.stem)
    return applied


def schema_ready() -> bool:
    with database() as connection:
        rows = connection.execute("SELECT version FROM schema_migrations").fetchall()
        return {row["version"] for row in rows} == {path.stem for path in migration_files()}
