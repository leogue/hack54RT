"""Balayage spectral avec rtl_power (RTL-SDR).

Lance `rtl_power -f <range> -i <interval> -g <gain> -` et regroupe les lignes d'un même horodatage
en un sweep complet. Chaque sweep devient une observation source="rf", kind="sweep" avec :
    freq_hz / power_db = pic du sweep, extra = {f0, step, bins[]}.
Installer sur le Pi : sudo apt install rtl-sdr
"""

from __future__ import annotations

import asyncio
import shutil
from datetime import datetime

from ..config import settings
from .base import Collector


class RtlPowerCollector(Collector):
    name = "rtl_power"
    label = "RTL-SDR (rtl_power)"
    description = f"Spectre {settings.rtl_power_range}, intégration {settings.rtl_power_interval}s"

    def __init__(self, emit):
        super().__init__(emit)
        self._proc: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task | None = None

    @classmethod
    def availability(cls):
        if not shutil.which("rtl_power"):
            return False, "rtl_power introuvable (sudo apt install rtl-sdr)"
        return True, None

    async def start(self) -> None:
        self._proc = await asyncio.create_subprocess_exec(
            "rtl_power",
            "-f", settings.rtl_power_range,
            "-i", str(settings.rtl_power_interval),
            "-g", settings.rtl_power_gain,
            "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        self._task = asyncio.create_task(self._read())

    async def stop(self) -> None:
        if self._proc and self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), 3)
            except asyncio.TimeoutError:
                self._proc.kill()
        if self._task:
            self._task.cancel()
        self._proc = self._task = None

    async def _read(self) -> None:
        assert self._proc and self._proc.stdout
        current_key = None
        segments: list[tuple[float, float, list[float]]] = []
        while True:
            line = await self._proc.stdout.readline()
            if not line:
                self.error = "rtl_power s'est arrêté"
                break
            parts = [p.strip() for p in line.decode().split(",")]
            if len(parts) < 7:
                continue
            key = f"{parts[0]} {parts[1]}"
            try:
                f_low, step = float(parts[2]), float(parts[4])
                vals = [float(v) for v in parts[6:] if v and v.lower() != "nan"]
            except ValueError:
                continue
            if current_key is not None and key != current_key and segments:
                self._emit_sweep(current_key, segments)
                segments = []
            current_key = key
            segments.append((f_low, step, vals))

    def _emit_sweep(self, key: str, segments) -> None:
        segments.sort(key=lambda s: s[0])
        f0, step = segments[0][0], segments[0][1]
        bins: list[float] = []
        for _, _, vals in segments:
            bins.extend(vals)
        if not bins:
            return
        try:
            ts = datetime.strptime(key, "%Y-%m-%d %H:%M:%S").timestamp()
        except ValueError:
            ts = datetime.now().timestamp()
        imax = max(range(len(bins)), key=lambda i: bins[i])
        self.emit(
            {
                "ts": ts,
                "source": "rf",
                "kind": "sweep",
                "freq_hz": f0 + imax * step,
                "power_db": bins[imax],
                "extra": {"f0": f0, "step": step, "bins": [round(b, 1) for b in bins]},
            }
        )
