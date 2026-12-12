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
from ..remoteid import decode_vendor_ie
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


def _default_channels() -> list[int]:
    return [int(c) for c in settings.wifi_channels.split(",") if c.strip()]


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
        self._lock = threading.Lock()
        self.pcap_path: str | None = None
        self._channels: list[int] = _default_channels()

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
        from scapy.all import AsyncSniffer

        self._iface = _iface()
        if not self._iface:
            raise RuntimeError("aucune carte Wi-Fi USB (ALFA) détectée")
        _ensure_monitor(self._iface)

        self._open_writer("wifi_live")
        self._sniffer = AsyncSniffer(iface=self._iface, prn=self._on_packet, store=False)
        self._sniffer.start()

        if shutil.which("iw"):
            self._hop_stop.clear()
            self._hop_thread = threading.Thread(target=self._hop, daemon=True)
            self._hop_thread.start()

    async def stop(self) -> None:
        self._hop_stop.set()
        if self._sniffer:
            try:
                self._sniffer.stop()
            except Exception:
                pass
            self._sniffer = None
        with self._lock:
            if self._writer:
                self._writer.close()
                self._writer = None

    def set_channels(self, channels: list[int] | None) -> None:
        """Canaux à écouter (None/vide = config). Lu à chaud par le thread de saut."""
        self._channels = list(channels) if channels else _default_channels()

    def _hop(self) -> None:
        i = 0
        while not self._hop_stop.is_set():
            channels = self._channels
            if not channels:
                self._hop_stop.wait(0.5)
                continue
            ch = channels[i % len(channels)]
            if ch != self._channel:  # un seul canal : on reste calé dessus sans relancer iw
                r = subprocess.run(["iw", "dev", self._iface, "set", "channel", str(ch)], capture_output=True)
                if r.returncode == 0:
                    self._channel = ch
            i += 1
            self._hop_stop.wait(settings.wifi_hop_interval)

    # ---------- pcap brut : un fichier par enregistrement ----------
    def _open_writer(self, prefix: str) -> str:
        from scapy.all import PcapWriter

        os.makedirs(settings.data_dir, exist_ok=True)
        path = os.path.abspath(os.path.join(settings.data_dir, f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}.pcap"))
        new = PcapWriter(path, append=False, sync=True)
        with self._lock:
            old, self._writer = self._writer, new
        if old:
            old.close()
        self.pcap_path = path
        return path

    def set_recording(self, recording_id: int | None) -> str:
        """Bascule le pcap brut : rec<id>_wifi_*.pcap pendant un enregistrement, wifi_live_* sinon."""
        return self._open_writer(f"rec{recording_id}_wifi" if recording_id is not None else "wifi_live")

    def _on_packet(self, pkt) -> None:
        """Toutes les trames vont dans le pcap ; chaque trame avec un émetteur devient une observation."""
        from scapy.layers.dot11 import Dot11, Dot11Elt, RadioTap

        with self._lock:
            if self._writer:
                try:
                    self._writer.write(pkt)
                except Exception:
                    pass
        if not pkt.haslayer(Dot11):
            return
        d = pkt[Dot11]
        mac = d.addr2
        if not mac:  # ACK / CTS : pas d'émetteur, seulement dans le pcap
            return
        kind = KINDS.get((d.type, d.subtype))
        if kind is None:
            kind = {0: "mgmt", 1: f"ctrl_{d.subtype}", 2: "data"}.get(d.type, f"type{d.type}")

        fc = int(d.FCfield)
        extra: dict = {
            "type": d.type,
            "subtype": d.subtype,
            "dst": d.addr1,
            "bssid": d.addr3,
            "retry": bool(fc & 0x08),
            "protected": bool(fc & 0x40),
            "to_ds": bool(fc & 0x01),
            "from_ds": bool(fc & 0x02),
        }
        if getattr(d, "addr4", None):
            extra["addr4"] = d.addr4
        if d.SC is not None and d.type != 1:
            extra["seq"] = int(d.SC) >> 4

        rssi = channel = None
        if pkt.haslayer(RadioTap):
            rt = pkt[RadioTap]
            rssi = getattr(rt, "dBm_AntSignal", None)
            freq = getattr(rt, "ChannelFrequency", None)
            channel = _freq_to_channel(freq)
            for key, field in (("freq_mhz", "ChannelFrequency"), ("noise", "dBm_AntNoise"),
                               ("tsft", "mac_timestamp"), ("mcs", "MCS_index")):
                v = getattr(rt, field, None)
                if v is not None:
                    extra[key] = int(v)
            rate = getattr(rt, "Rate", None)
            if rate:
                extra["rate_mbps"] = rate / 2

        # Éléments d'information (beacon, probe, assoc...) : SSID, OUI des vendor IE, Remote ID
        ssid = None
        rid: list[tuple[str, dict]] = []
        if d.type == 0:
            ouis = []
            elt = pkt.getlayer(Dot11Elt)
            while elt is not None:
                try:
                    raw = bytes(elt)
                    eid, n = raw[0], raw[1]
                    body = raw[2 : 2 + n]
                except Exception:
                    break
                if eid == 0 and ssid is None:
                    ssid = body.decode("utf-8", errors="replace") or None
                elif eid == 221 and len(body) >= 3:
                    ouis.append(body[:3].hex(":"))
                    dec = decode_vendor_ie(body)
                    if dec:
                        rid.append(dec)
                elt = elt.payload.getlayer(Dot11Elt)
            if ouis:
                extra["vendor_ouis"] = ouis

        ts = float(pkt.time)
        ch = channel or self._channel
        self.emit(
            {
                "ts": ts,
                "source": "wifi",
                "kind": kind,
                "mac": mac.lower(),
                "ssid": ssid,
                "rssi": float(rssi) if rssi is not None else None,
                "channel": ch,
                "frame_len": len(d),
                "extra": extra,
            }
        )
        for proto, fields in rid:
            self.emit(
                {
                    "ts": ts,
                    "source": "remoteid",
                    "kind": "wifi_beacon" if proto == "astm" else "fr_beacon",
                    "mac": mac.lower(),
                    "ssid": ssid,
                    "rssi": float(rssi) if rssi is not None else None,
                    "channel": ch,
                    "extra": {"protocol": proto, **fields},
                }
            )


KINDS = {
    (0, 0): "assoc_req",
    (0, 1): "assoc_resp",
    (0, 4): "probe_req",
    (0, 5): "probe_resp",
    (0, 8): "beacon",
    (0, 10): "disassoc",
    (0, 11): "auth",
    (0, 12): "deauth",
    (0, 13): "action",
    (1, 8): "ctrl_bar",
    (1, 9): "ctrl_ba",
    (1, 11): "rts",
    (2, 4): "null",
    (2, 8): "qos_data",
    (2, 12): "qos_null",
}
