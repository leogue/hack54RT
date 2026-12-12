"""Moteur de capture : collecteurs actifs, enregistrement en cours, diffusion WebSocket, écriture DB.

- La *capture* (collecteurs démarrés) alimente le flux live, qu'on enregistre ou non.
- Un *enregistrement* (Recording) persiste en base les observations reçues tant qu'il est actif.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

from fastapi import WebSocket
from sqlalchemy import insert

from .collectors import REGISTRY, Collector
from .config import settings
from .db import SessionLocal
from .models import Observation

log = logging.getLogger("engine")

OBS_FIELDS = ("source", "kind", "mac", "ssid", "rssi", "channel", "freq_hz", "power_db", "extra")


class Engine:
    def __init__(self) -> None:
        self.collectors: dict[str, Collector] = {}
        self.recording_id: int | None = None
        self.clients: set[WebSocket] = set()
        self._buffer: list[dict] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self.stats = {"received": 0, "stored": 0}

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
            await col.start()
            self.collectors[name] = col
            log.info("collecteur %s démarré", name)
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
            await self.broadcast({"type": "observations", "recording_id": rec, "items": batch})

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


engine = Engine()
