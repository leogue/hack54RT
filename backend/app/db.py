from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with SessionLocal() as db:
        yield db


async def init_db() -> None:
    from . import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)


def _add_missing_columns(sync_conn) -> None:
    """Pas de migrations : ajoute les colonnes récentes aux tables existantes (SQLite/Postgres)."""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    for table, col, typ in (("observations", "frame_len", "INTEGER"), ("recordings", "files", "JSON")):
        if col not in {c["name"] for c in insp.get_columns(table)}:
            sync_conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {typ}"))


__all__ = ["engine", "SessionLocal", "Base", "get_db", "init_db", "AsyncSession"]
