"""Moteur de capture : collecteurs actifs, enregistrement en cours, diffusion WebSocket, écriture DB.

- La *capture* (collecteurs démarrés) alimente le flux live, qu'on enregistre ou non.
- Un *enregistrement* (Recording) persiste en base les observations reçues tant qu'il est actif.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from fastapi import WebSocket
from sqlalchemy import insert

from .collectors import REGISTRY, Collector
from .config import settings
from .db import SessionLocal
from .models import Observation

log = logging.getLogger("engine")

OBS_FIELDS = ("source", "kind", "mac", "ssid", "rssi", "channel", "freq_hz", "power_db", "frame_len", "extra")


class Engine:
    def __init__(self) -> None:
        self.collectors: dict[str, Collector] = {}
        self.recording_id: int | None = None
        # Horloge monotone : le chrono ne saute pas si l'heure système change (Pi sans RTC + NTP)
        self.recording_mono: float | None = None
        self.clients: set[WebSocket] = set()
        self._buffer: list[dict] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self.stats = {"received": 0, "stored": 0}
        # Canaux Wi-Fi choisis pour la capture (None = balayage par défaut de la config)
        self.wifi_channels: list[int] | None = None

    # ---------- cycle de vie ----------
    async def startup(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.create_task(self._flush_loop())

    async def shutdown(self) -> None:
        await self.stop_capture()
        if self._task:
            self._task.cancel()

    # ---------- collecteurs ----------
    def emit(self, obs: dict) -> None:
        """Thread-safe : appelé par les collecteurs."""
        if self._loop is None:
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self._loop:
            self._buffer.append(obs)
        else:
            self._loop.call_soon_threadsafe(self._buffer.append, obs)

    async def start_capture(self, names: list[str]) -> None:
        for name in names:
            if name in self.collectors:
                continue
            cls = REGISTRY.get(name)
            if cls is None:
                raise ValueError(f"collecteur inconnu : {name}")
            ok, reason = cls.availability()
            if not ok:
                raise ValueError(f"{name} indisponible : {reason}")
            col = cls(self.emit)
            if hasattr(col, "set_channels"):
                col.set_channels(self.wifi_channels)
            await col.start()
            self.collectors[name] = col
            log.info("collecteur %s démarré", name)
        await self.broadcast_status()

    def set_recording_files(self, recording_id: int | None) -> list[str]:
        """Ouvre un pcap dédié à l'enregistrement (ou revient au pcap live) ; renvoie les chemins."""
        paths = []
        for col in self.collectors.values():
            if hasattr(col, "set_recording"):
                try:
                    paths.append(col.set_recording(recording_id))
                except Exception:
                    log.exception("rotation pcap")
        return paths

    async def set_wifi_channels(self, channels: list[int] | None) -> None:
        """Choisit les canaux Wi-Fi ; appliqué à chaud si la capture Wi-Fi tourne."""
        self.wifi_channels = sorted(set(channels)) if channels else None
        col = self.collectors.get("wifi")
        if col is not None and hasattr(col, "set_channels"):
            col.set_channels(self.wifi_channels)
        await self.broadcast_status()

    async def stop_capture(self) -> None:
        for name, col in list(self.collectors.items()):
            try:
                await col.stop()
            except Exception:
                log.exception("arrêt %s", name)
            self.collectors.pop(name, None)
        await self.broadcast_status()

    def status(self) -> dict:
        return {
            "capture": {
                "running": bool(self.collectors),
                "collectors": list(self.collectors),
                "errors": {n: c.error for n, c in self.collectors.items() if c.error},
            },
            "recording_id": self.recording_id,
            "stats": self.stats,
            "wifi_channels": self.wifi_channels,
            "server_time": time.time(),
            "recording_elapsed": (
                time.monotonic() - self.recording_mono
                if self.recording_id is not None and self.recording_mono is not None
                else None
            ),
        }

    # ---------- WebSocket ----------
    async def broadcast(self, msg: dict) -> None:
        if not self.clients:
            return
        data = json.dumps(msg, default=str)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_text(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)

    async def broadcast_status(self) -> None:
        await self.broadcast({"type": "status", **self.status()})

    # ---------- flush ----------
    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(settings.broadcast_period)
            if not self._buffer:
                continue
            batch, self._buffer = self._buffer, []
            self.stats["received"] += len(batch)
            rec = self.recording_id
            if rec is not None:
                try:
                    await self._store(rec, batch)
                    self.stats["stored"] += len(batch)
                except Exception:
                    log.exception("écriture des observations")
            await self.broadcast({"type": "observations", "recording_id": rec, "items": [_live_view(o) for o in batch]})

    async def _store(self, recording_id: int, batch: list[dict]) -> None:
        rows = []
        for o in batch:
            row = {k: o.get(k) for k in OBS_FIELDS}
            row["recording_id"] = recording_id
            row["ts"] = datetime.fromtimestamp(o["ts"], tz=timezone.utc)
            rows.append(row)
        async with SessionLocal() as db:
            await db.execute(insert(Observation), rows)
            await db.commit()


LIVE_MAX_BINS = 512


def _live_view(o: dict) -> dict:
    """Pour le live seulement : un sweep large est réduit à 512 points (max par paquet).
    La base garde toujours le sweep complet."""
    extra = o.get("extra")
    bins = extra.get("bins") if isinstance(extra, dict) else None
    if not bins or len(bins) <= LIVE_MAX_BINS:
        return o
    k = -(-len(bins) // LIVE_MAX_BINS)
    small = [max(bins[i : i + k]) for i in range(0, len(bins), k)]
    return {**o, "extra": {**extra, "bins": small, "step": extra["step"] * k}}


engine = Engine()
