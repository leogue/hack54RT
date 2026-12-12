"""Décodage Remote ID drone.

- ASTM F3411 / ASD-STAN EN 4709-002 (« Open Drone ID ») : messages de 25 octets, transportés
  dans un beacon Wi-Fi (vendor IE OUI FA:0B:BC, type 0x0D) ou en annonce BLE
  (Service Data UUID 0xFFFA, app code 0x0D).
- Signalement électronique français (arrêté du 27/12/2019) : vendor IE OUI 6A:5C:35, type 0x01, TLV.

Les fonctions renvoient des dict à plat, prêts à stocker dans `extra` (None = champ inconnu/absent).
Référence : opendroneid core-c (opendroneid.c) et sxjack/unix_rid_capture (france.c).
"""

from __future__ import annotations

import struct

ASTM_OUI = bytes.fromhex("fa0bbc")
ASTM_OUI_TYPE = 0x0D
FR_OUI = bytes.fromhex("6a5c35")
FR_OUI_TYPE = 0x01
BLE_UUID = "0000fffa-0000-1000-8000-00805f9b34fb"
BLE_APP_CODE = 0x0D
MSG_SIZE = 25

ID_TYPES = {0: "none", 1: "serial", 2: "caa", 3: "utm", 4: "specific_session"}
UA_TYPES = {
    0: "none", 1: "aeroplane", 2: "multirotor", 3: "gyroplane", 4: "hybrid_lift", 5: "ornithopter",
    6: "glider", 7: "kite", 8: "free_balloon", 9: "captive_balloon", 10: "airship",
    11: "parachute", 12: "rocket", 13: "tethered", 14: "ground_obstacle", 15: "other",
}
STATUS = {0: "undeclared", 1: "ground", 2: "airborne", 3: "emergency", 4: "remote_id_failure"}


def _text(b: bytes) -> str | None:
    s = b.split(b"\x00", 1)[0].decode("ascii", errors="replace").strip()
    return s or None


def _alt(raw: int) -> float | None:
    """Altitude ODID : val * 0.5 - 1000 m ; 0 (= -1000 m) signifie inconnue."""
    return None if raw == 0 else raw * 0.5 - 1000


def _latlon(raw: int) -> float | None:
    return None if raw == 0 else raw * 1e-7


def decode_message(msg: bytes) -> dict:
    """Décode UN message ODID de 25 octets. Renvoie {} si type non géré."""
    if len(msg) < MSG_SIZE:
        return {}
    mtype = msg[0] >> 4
    out: dict = {}
    if mtype == 0:  # Basic ID
        out["id_type"] = ID_TYPES.get(msg[1] >> 4, str(msg[1] >> 4))
        out["ua_type"] = UA_TYPES.get(msg[1] & 0x0F, str(msg[1] & 0x0F))
        out["id"] = _text(msg[2:22])
    elif mtype == 1:  # Location / Vector
        flags = msg[1]
        out["status"] = STATUS.get(flags >> 4, str(flags >> 4))
        out["height_ref"] = "ground" if flags & 0x04 else "takeoff"
        direction = msg[2] + (180 if flags & 0x02 else 0)
        out["direction"] = None if direction > 360 else float(direction)
        sh = msg[3]
        if flags & 0x01:
            speed = sh * 0.75 + 255 * 0.25
            out["speed"] = None if sh == 255 else round(speed, 2)
        else:
            out["speed"] = sh * 0.25
        sv = struct.unpack_from("<b", msg, 4)[0] * 0.5
        out["vspeed"] = None if sv == 63 else sv
        lat, lon = struct.unpack_from("<ii", msg, 5)
        out["lat"], out["lon"] = _latlon(lat), _latlon(lon)
        baro, geo, height = struct.unpack_from("<HHH", msg, 13)
        out["alt_baro"], out["alt_geo"], out["height"] = _alt(baro), _alt(geo), _alt(height)
        out["h_accuracy"] = msg[19] & 0x0F
        out["v_accuracy"] = msg[19] >> 4
        ts = struct.unpack_from("<H", msg, 21)[0]
        out["loc_time"] = None if ts == 0xFFFF else ts / 10  # secondes depuis le début de l'heure
    elif mtype == 2:  # Authentication : on note seulement la présence
        out["auth"] = True
    elif mtype == 3:  # Self-ID
        out["self_id"] = _text(msg[2:25])
    elif mtype == 4:  # System
        out["op_location_type"] = msg[1] & 0x03
        lat, lon = struct.unpack_from("<ii", msg, 2)
        out["op_lat"], out["op_lon"] = _latlon(lat), _latlon(lon)
        out["area_count"] = struct.unpack_from("<H", msg, 10)[0]
        out["area_radius"] = msg[12] * 10
        out["op_alt_geo"] = _alt(struct.unpack_from("<H", msg, 18)[0])
        out["system_time"] = struct.unpack_from("<I", msg, 20)[0]  # secondes depuis 2019-01-01 UTC
    elif mtype == 5:  # Operator ID
        out["operator_id_type"] = msg[1]
        out["operator_id"] = _text(msg[2:22])
    elif mtype == 0xF:  # Message Pack
        return decode_pack(msg)
    return out


def decode_pack(data: bytes) -> dict:
    """Message ODID unique ou Message Pack (type 0xF) → dict fusionné."""
    if not data:
        return {}
    if data[0] >> 4 != 0xF:
        return decode_message(data[:MSG_SIZE])
    if len(data) < 3:
        return {}
    size, count = data[1], data[2]
    if size != MSG_SIZE:
        return {}
    out: dict = {}
    for i in range(count):
        chunk = data[3 + i * MSG_SIZE : 3 + (i + 1) * MSG_SIZE]
        if len(chunk) < MSG_SIZE:
            break
        out.update({k: v for k, v in decode_message(chunk).items() if v is not None or k not in out})
    return out


def decode_vendor_ie(payload: bytes) -> tuple[str, dict] | None:
    """Payload d'un élément 802.11 ID 221 (à partir de l'OUI). Renvoie (protocole, champs) ou None."""
    if len(payload) < 4:
        return None
    oui, otype = payload[:3], payload[3]
    if oui == ASTM_OUI and otype == ASTM_OUI_TYPE and len(payload) >= 5:
        # payload[4] = compteur de message, puis message ou message pack
        return "astm", decode_pack(payload[5:])
    if oui == FR_OUI and otype == FR_OUI_TYPE:
        return "fr", decode_french(payload[4:])
    return None


def decode_french(tlv: bytes) -> dict:
    """TLV du signalement électronique français (entiers gros-boutistes)."""
    out: dict = {}
    i = 0
    while i + 2 <= len(tlv):
        t, n = tlv[i], tlv[i + 1]
        v = tlv[i + 2 : i + 2 + n]
        i += 2 + n
        if len(v) < n:
            break
        if t == 1 and n >= 1:
            out["fr_version"] = v[0]
        elif t == 2:
            out["id"] = _text(v)
            out["id_type"] = "fr"
        elif t == 3:
            out["ansi_id"] = _text(v)
        elif t in (4, 5, 8, 9) and n == 4:
            val = struct.unpack(">i", v)[0] * 1e-5
            key = {4: "lat", 5: "lon", 8: "takeoff_lat", 9: "takeoff_lon"}[t]
            out[key] = val
        elif t in (6, 7) and n == 2:
            out["alt_geo" if t == 6 else "height"] = float(struct.unpack(">h", v)[0])
        elif t == 10 and n >= 1:
            out["speed"] = float(v[0])
        elif t == 11 and n == 2:
            out["direction"] = float(struct.unpack(">H", v)[0])
    # Le format français ne donne pas la position du pilote : on prend le point de décollage
    if "op_lat" not in out and "takeoff_lat" in out:
        out["op_lat"], out["op_lon"] = out.get("takeoff_lat"), out.get("takeoff_lon")
    return out


def decode_ble_service_data(data: bytes) -> dict | None:
    """Service Data 0xFFFA (sans l'UUID) : app code 0x0D, compteur, message ODID."""
    if len(data) < 2 + MSG_SIZE or data[0] != BLE_APP_CODE:
        return None
    return decode_pack(data[2:])


# ---------------------------------------------------------------- encodage (tests / simulateur)
def _enc_alt(m: float | None) -> int:
    return 0 if m is None else int(round((m + 1000) / 0.5))


def encode_test_pack(
    *, uas_id: str, lat: float, lon: float, alt: float, height: float, speed: float, direction: float,
    op_lat: float, op_lon: float, ua_type: int = 2, self_id: str = "", operator_id: str = "",
) -> bytes:
    """Construit un Message Pack ODID (Basic ID + Location + Self-ID + System + Operator ID)."""

    def pad(s: str, n: int) -> bytes:
        return s.encode("ascii")[:n].ljust(n, b"\x00")

    basic = bytes([0x02, (1 << 4) | ua_type]) + pad(uas_id, 20) + b"\x00" * 3
    ew = 0x02 if direction >= 180 else 0
    flags = (2 << 4) | ew  # airborne, vitesse x0.25
    loc = struct.pack(
        "<BBBBbiiHHHBBHBB",
        0x12, flags, int(direction) - (180 if ew else 0), min(254, int(speed / 0.25)), 0,
        int(round(lat * 1e7)), int(round(lon * 1e7)),
        _enc_alt(alt), _enc_alt(alt), _enc_alt(height), 0, 0, 0, 0, 0,
    )
    selfid = bytes([0x32, 0]) + pad(self_id, 23)
    system = struct.pack(
        "<BBiiHBHHBHIB", 0x42, 1, int(round(op_lat * 1e7)), int(round(op_lon * 1e7)), 1, 0, 0, 0, 0,
        _enc_alt(alt - height), 0, 0,
    )
    opid = bytes([0x52, 0]) + pad(operator_id, 20) + b"\x00" * 3
    msgs = [basic, loc, selfid, system, opid]
    assert all(len(m) == MSG_SIZE for m in msgs), [len(m) for m in msgs]
    return bytes([0xF2, MSG_SIZE, len(msgs)]) + b"".join(msgs)
