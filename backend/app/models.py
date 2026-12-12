from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class UTCDateTime(TypeDecorator):
    """Datetime toujours en UTC « aware ». SQLite ne garde pas le fuseau : on stocke en UTC
    et on remet tzinfo=UTC à la lecture (sinon le navigateur lit l'heure comme locale)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# BigInteger en Postgres, Integer en SQLite (autoincrement)
BigId = BigInteger().with_variant(Integer, "sqlite")


class Drone(Base):
    __tablename__ = "drones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    mac: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    drone_id: Mapped[int | None] = mapped_column(ForeignKey("drones.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    collectors: Mapped[list] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    files: Mapped[list | None] = mapped_column(JSON, nullable=True)  # captures brutes (pcap) de l'enregistrement

    drone: Mapped[Drone | None] = relationship(lazy="joined")


class Annotation(Base):
    __tablename__ = "annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    label: Mapped[str] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(BigId, primary_key=True, autoincrement=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)
    source: Mapped[str] = mapped_column(String(32))  # wifi | rf
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)  # beacon, probe_req, data, sweep...
    mac: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    ssid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rssi: Mapped[float | None] = mapped_column(Float, nullable=True)
    channel: Mapped[int | None] = mapped_column(Integer, nullable=True)
    freq_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    power_db: Mapped[float | None] = mapped_column(Float, nullable=True)
    frame_len: Mapped[int | None] = mapped_column(Integer, nullable=True)  # taille de la trame Wi-Fi (octets)
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)
