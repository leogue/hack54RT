"""Interface commune des collecteurs.

Un collecteur produit des observations (dict) via `emit(obs)`. `emit` est thread-safe :
il peut être appelé depuis un thread de sniff (Scapy) ou depuis la boucle asyncio.

Format d'une observation (toutes les clés sont optionnelles sauf ts/source) :
    ts       float  epoch en secondes
    source   str    "wifi" | "rf"
    kind     str    beacon, probe_req, probe_resp, data, sweep...
    mac      str    adresse émettrice (Wi-Fi)
    ssid     str
    rssi     float  dBm
    channel  int
    freq_hz  float
    power_db float
    extra    dict   données brutes (ex : bins du sweep rtl_power)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable

Emit = Callable[[dict], None]


class Collector(ABC):
    name: str = "base"
    label: str = "Base"
    description: str = ""

    def __init__(self, emit: Emit):
        self.emit = emit
        self.error: str | None = None

    @classmethod
    def availability(cls) -> tuple[bool, str | None]:
        """(disponible, raison si indisponible)."""
        return True, None

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def stop(self) -> None: ...
