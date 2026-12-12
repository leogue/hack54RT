"""Capture Wi-Fi réelle via Scapy sur une interface en mode monitor (ALFA).

WIFI_IFACE=auto (défaut) : prend la première interface Wi-Fi USB (jamais le Wi-Fi intégré
brcmfmac qui porte le SSH). Au démarrage de la capture, l'interface est passée en monitor si besoin
(utile après un rebranchement à chaud). Ne pas utiliser `airmon-ng check kill` : il coupe wlan0.

Le backend doit tourner en root (ou avec CAP_NET_RAW/CAP_NET_ADMIN) pour sniffer et changer de canal.
Chaque démarrage écrit aussi un pcap brut dans DATA_DIR (relisible avec Wireshark / airodump).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time

from ..config import settings
from .base import Collector


def _iface() -> str | None:
    """Interface configurée, ou en mode auto la première interface Wi-Fi USB (pas brcmfmac)."""
    if settings.wifi_iface != "auto":
        return settings.wifi_iface if os.path.exists(f"/sys/class/net/{settings.wifi_iface}") else None
    for name in sorted(os.listdir("/sys/class/net")) if os.path.isdir("/sys/class/net") else []:
        base = f"/sys/class/net/{name}"
        if not os.path.exists(f"{base}/phy80211"):
            continue
        driver = os.path.basename(os.path.realpath(f"{base}/device/driver")) if os.path.exists(f"{base}/device/driver") else ""
        if driver and driver != "brcmfmac":
            return name
    return None


def _ensure_monitor(iface: str) -> None:
    """Passe l'interface en monitor si elle ne l'est pas (le backend tourne en root)."""
    info = subprocess.run(["iw", "dev", iface, "info"], capture_output=True, text=True).stdout
    if "type monitor" in info:
        return
    subprocess.run(["nmcli", "device", "set", iface, "managed", "no"], capture_output=True)
    subprocess.run(["ip", "link", "set", iface, "down"], check=True)
    subprocess.run(["iw", "dev", iface, "set", "type", "monitor"], check=True)
    subprocess.run(["ip", "link", "set", iface, "up"], check=True)


def _freq_to_channel(freq: int | None) -> int | None:
    if not freq:
        return None
    if freq == 2484:
        return 14
    if 2412 <= freq <= 2472:
        return (freq - 2407) // 5
    if 5000 <= freq <= 5900:
        return (freq - 5000) // 5
    if 5955 <= freq <= 7115:
        return (freq - 5950) // 5
    return None


class WifiScapyCollector(Collector):
    name = "wifi"
    label = "Wi-Fi (ALFA monitor)"
    description = "Sniff 802.11 avec Scapy (ALFA en monitor) + saut de canaux"

    def __init__(self, emit):
        super().__init__(emit)
        self._sniffer = None
        self._writer = None
        self._hop_stop = threading.Event()
        self._hop_thread: threading.Thread | None = None
        self._channel: int | None = None
        self._iface: str | None = None

    @classmethod
    def availability(cls):
        try:
            import scapy.all  # noqa: F401
        except Exception:
            return False, "scapy non installé (uv sync --extra capture)"
        if not _iface():
            if settings.wifi_iface == "auto":
                return False, "aucune carte Wi-Fi USB (ALFA) détectée"
            return False, f"interface {settings.wifi_iface} introuvable"
        return True, None

    async def start(self) -> None:
        from scapy.all import AsyncSniffer, PcapWriter

        self._iface = _iface()
        if not self._iface:
            raise RuntimeError("aucune carte Wi-Fi USB (ALFA) détectée")
        _ensure_monitor(self._iface)

        os.makedirs(settings.data_dir, exist_ok=True)
        path = os.path.join(settings.data_dir, f"wifi_{time.strftime('%Y%m%d_%H%M%S')}.pcap")
        self._writer = PcapWriter(path, append=False, sync=True)
        self._sniffer = AsyncSniffer(iface=self._iface, prn=self._on_packet, store=False)
        self._sniffer.start()

        channels = [int(c) for c in settings.wifi_channels.split(",") if c.strip()]
        if channels and shutil.which("iw"):
            self._hop_stop.clear()
            self._hop_thread = threading.Thread(target=self._hop, args=(channels,), daemon=True)
            self._hop_thread.start()

    async def stop(self) -> None:
        self._hop_stop.set()
        if self._sniffer:
            try:
                self._sniffer.stop()
            except Exception:
                pass
            self._sniffer = None
        if self._writer:
            self._writer.close()
            self._writer = None

    def _hop(self, channels: list[int]) -> None:
        i = 0
        while not self._hop_stop.is_set():
            ch = channels[i % len(channels)]
            r = subprocess.run(
                ["iw", "dev", self._iface, "set", "channel", str(ch)], capture_output=True
            )
            if r.returncode == 0:
                self._channel = ch
            i += 1
            self._hop_stop.wait(settings.wifi_hop_interval)

    def _on_packet(self, pkt) -> None:
        from scapy.layers.dot11 import Dot11, Dot11Elt, RadioTap

        if self._writer:
            try:
                self._writer.write(pkt)
            except Exception:
                pass
        if not pkt.haslayer(Dot11):
            return
        d = pkt[Dot11]
        mac = d.addr2
        if not mac:
            return
        kind = {
            (0, 8): "beacon",
            (0, 4): "probe_req",
            (0, 5): "probe_resp",
            (0, 0): "assoc_req",
            (0, 11): "auth",
            (0, 12): "deauth",
        }.get((d.type, d.subtype), "data" if d.type == 2 else "mgmt" if d.type == 0 else "ctrl")
        if kind == "ctrl":
            return

        ssid = None
        elt = pkt.getlayer(Dot11Elt)
        while elt is not None:
            if elt.ID == 0:
                try:
                    ssid = elt.info.decode("utf-8", errors="replace") or None
                except Exception:
                    ssid = None
                break
            elt = elt.payload.getlayer(Dot11Elt)

        rssi = channel = None
        if pkt.haslayer(RadioTap):
            rt = pkt[RadioTap]
            rssi = getattr(rt, "dBm_AntSignal", None)
            channel = _freq_to_channel(getattr(rt, "ChannelFrequency", None))
        self.emit(
            {
                "ts": float(pkt.time),
                "source": "wifi",
                "kind": kind,
                "mac": mac.lower(),
                "ssid": ssid,
                "rssi": float(rssi) if rssi is not None else None,
                "channel": channel or self._channel,
                "extra": {"bssid": d.addr3, "dst": d.addr1},
            }
        )
