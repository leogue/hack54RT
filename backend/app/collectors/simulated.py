"""Collecteur simulé : faux points d'accès Wi-Fi, un drone (avec Remote ID), un téléphone et un spectre 400-1700 MHz.

Permet de développer le frontend et le stockage sans ALFA ni RTL-SDR.
"""

from __future__ import annotations

import asyncio
import math
import random
import time

from ..remoteid import decode_vendor_ie, encode_test_pack
from .base import Collector

DEVICES = [
    # mac, ssid, kind, rssi de base, canal
    ("60:60:1f:5a:3f:1c", "TELLO-5A3F1C", "beacon", -55.0, 6),  # drone (OUI DJI/Ryze)
    ("a4:3e:51:12:00:01", "Livebox-8F21", "beacon", -72.0, 1),
    ("b8:27:eb:44:aa:10", "eduroam", "beacon", -80.0, 11),
    ("00:1a:11:ff:20:02", "54RT-OPS", "beacon", -65.0, 36),
    ("da:a1:19:7c:3e:90", None, "probe_req", -60.0, 6),  # téléphone (MAC aléatoire)
]


class SimulatedCollector(Collector):
    name = "simulated"
    label = "Simulé"
    description = "Données synthétiques Wi-Fi + RF (aucun matériel requis)"

    def __init__(self, emit):
        super().__init__(emit)
        self._task: asyncio.Task | None = None
        self._rssi = {d[0]: d[3] for d in DEVICES}

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self) -> None:
        t0 = time.time()
        last_sweep = 0.0
        while True:
            now = time.time()
            # Le drone "approche puis s'éloigne" sur un cycle de 60 s
            phase = math.sin((now - t0) / 60 * 2 * math.pi)
            for mac, ssid, kind, base, ch in DEVICES:
                if random.random() < 0.5:
                    continue
                target = base + (phase * 20 if ssid and ssid.startswith("TELLO") else 0)
                self._rssi[mac] += (target - self._rssi[mac]) * 0.3 + random.gauss(0, 2)
                self.emit(
                    {
                        "ts": now,
                        "source": "wifi",
                        "kind": kind,
                        "mac": mac,
                        "ssid": ssid,
                        "rssi": round(max(-100.0, min(-20.0, self._rssi[mac])), 1),
                        "channel": ch,
                    }
                )
            if now - last_sweep >= 1.0:
                last_sweep = now
                self.emit(self._sweep(now, phase))
                self.emit(self._remote_id(now, t0))
            await asyncio.sleep(0.2)

    def _remote_id(self, now: float, t0: float) -> dict:
        """Faux drone Remote ID (beacon Wi-Fi ASTM) qui tourne autour du Quartier Estienne."""
        a = (now - t0) / 90 * 2 * math.pi
        pack = encode_test_pack(
            uas_id="1581F5FKD229400D3TZC", lat=48.8156 + 0.002 * math.sin(a), lon=7.7893 + 0.003 * math.cos(a),
            alt=190 + 10 * math.sin(a), height=50 + 10 * math.sin(a), speed=9.5, direction=(math.degrees(a) + 90) % 360,
            op_lat=48.8150, op_lon=7.7880, self_id="Simulation 54RT", operator_id="FRA54RTsimu0001",
        )
        proto, fields = decode_vendor_ie(bytes.fromhex("fa0bbc0d") + b"\x00" + pack)
        return {
            "ts": now,
            "source": "remoteid",
            "kind": "wifi_beacon",
            "mac": "60:60:1f:5a:3f:1c",
            "rssi": round(self._rssi["60:60:1f:5a:3f:1c"], 1),
            "channel": 6,
            "extra": {"protocol": proto, **fields},
        }

    def _sweep(self, now: float, phase: float) -> dict:
        # Même plage que la vraie clé RTL-SDR par défaut : 400-1700 MHz, pas de 1 MHz
        f0, step, n = 400_000_000.0, 1_000_000.0, 1300
        drone_center = 868_000_000.0  # radiocommande 868 MHz
        bins = []
        for i in range(n):
            f = f0 + i * step
            v = -62 + random.gauss(0, 1.5)
            if abs(f - drone_center) < 10_000_000:
                v += 18 + phase * 12
            bins.append(round(v, 1))
        imax = max(range(n), key=lambda i: bins[i])
        return {
            "ts": now,
            "source": "rf",
            "kind": "sweep",
            "freq_hz": f0 + imax * step,
            "power_db": bins[imax],
            "extra": {"f0": f0, "step": step, "bins": bins},
        }
