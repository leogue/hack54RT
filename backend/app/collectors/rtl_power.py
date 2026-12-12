"""Balayage spectral avec rtl_power (RTL-SDR).

Lance `rtl_power -f <range> -i <interval> -g <gain> -` et regroupe les lignes d'un même horodatage
en un sweep complet. Chaque sweep devient une observation source="rf", kind="sweep" avec :
    freq_hz / power_db = pic du sweep, extra = {f0, step, bins[]}.
Installer sur le Pi : sudo apt install rtl-sdr
"""

from __future__ import annotations

import asyncio
import glob
import shutil
from datetime import datetime

from ..config import settings
from .base import Collector


# Clés RTL2832U courantes (Realtek 0bda:2838 / 2832, plus quelques clones)
RTL_USB_IDS = {("0bda", "2838"), ("0bda", "2832"), ("0ccd", "00a9"), ("185b", "0620"), ("1d19", "1101")}


def _dongle_present() -> bool:
    for dev in glob.glob("/sys/bus/usb/devices/*"):
        try:
            with open(f"{dev}/idVendor") as v, open(f"{dev}/idProduct") as p:
                if (v.read().strip(), p.read().strip()) in RTL_USB_IDS:
                    return True
        except OSError:
            continue
    return False


class RtlPowerCollector(Collector):
    name = "rtl_power"
    label = "RTL-SDR (rtl_power)"
    description = f"Spectre {settings.rtl_power_range}, intégration {settings.rtl_power_interval}s"

    def __init__(self, emit):
        super().__init__(emit)
        self._proc: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task | None = None
        self._err_task: asyncio.Task | None = None
        self._last_err: str | None = None

    @classmethod
    def availability(cls):
        if not shutil.which("rtl_power"):
            return False, "rtl_power introuvable (sudo apt install rtl-sdr)"
        if not _dongle_present():
            return False, "clé RTL-SDR non détectée (USB)"
        return True, None

    async def start(self) -> None:
        self._proc = await asyncio.create_subprocess_exec(
            "rtl_power",
            "-f", settings.rtl_power_range,
            "-i", str(settings.rtl_power_interval),
            "-g", settings.rtl_power_gain,
            "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        self._task = asyncio.create_task(self._read())
        self._err_task = asyncio.create_task(self._drain())

    async def _drain(self) -> None:
        """Lit stderr en continu (sinon le tube se remplit) et garde la dernière ligne utile."""
        assert self._proc and self._proc.stderr
        while True:
            line = await self._proc.stderr.readline()
            if not line:
                return
            text = line.decode(errors="replace").strip()
            if text:
                self._last_err = text[:160]

    async def stop(self) -> None:
        if self._proc and self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), 3)
            except asyncio.TimeoutError:
                self._proc.kill()
        for t in (self._task, self._err_task):
            if t:
                t.cancel()
        self._proc = self._task = self._err_task = None

    async def _read(self) -> None:
        assert self._proc and self._proc.stdout
        current_key = None
        segments: list[tuple[float, float, list[float]]] = []
        while True:
            line = await self._proc.stdout.readline()
            if not line:
                await asyncio.sleep(0.2)  # laisse _drain lire les derniers messages
                self.error = f"rtl_power s'est arrêté : {self._last_err or '?'}"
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
