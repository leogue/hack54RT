import struct

from app.remoteid import (
    decode_ble_service_data,
    decode_message,
    decode_pack,
    decode_vendor_ie,
    encode_test_pack,
)


def _pack():
    return encode_test_pack(
        uas_id="1581F5FKD229400D3TZC", lat=48.8156, lon=7.7893, alt=180.0, height=45.5, speed=12.5,
        direction=270, op_lat=48.8150, op_lon=7.7880, self_id="Vol test 54RT", operator_id="FRA87astrdge12k8",
    )


def test_message_pack_roundtrip():
    d = decode_pack(_pack())
    assert d["id"] == "1581F5FKD229400D3TZC"
    assert d["id_type"] == "serial" and d["ua_type"] == "multirotor"
    assert abs(d["lat"] - 48.8156) < 1e-6 and abs(d["lon"] - 7.7893) < 1e-6
    assert d["alt_geo"] == 180.0 and d["height"] == 45.5
    assert d["speed"] == 12.5 and d["direction"] == 270.0
    assert d["status"] == "airborne"
    assert abs(d["op_lat"] - 48.815) < 1e-6 and abs(d["op_lon"] - 7.788) < 1e-6
    assert d["op_alt_geo"] == 134.5
    assert d["self_id"] == "Vol test 54RT" and d["operator_id"] == "FRA87astrdge12k8"


def test_location_hand_encoded():
    # Vecteur construit octet par octet d'après la spec (core-c encodeLocationMessage)
    msg = bytes([0x12, 0x23, 10, 100, 0xFC]) + struct.pack("<ii", 485000000, 77500000)
    msg += struct.pack("<HHH", 2200, 2200, 2100) + bytes([0, 0]) + struct.pack("<H", 600) + bytes([0, 0])
    d = decode_message(msg)
    assert d["status"] == "airborne"
    assert d["direction"] == 190.0  # bit E/W => +180
    assert d["speed"] == 100 * 0.75 + 255 * 0.25  # multiplicateur x0.75
    assert d["vspeed"] == -2.0
    assert d["lat"] == 48.5 and abs(d["lon"] - 7.75) < 1e-9
    assert d["alt_geo"] == 100.0 and d["height"] == 50.0
    assert d["loc_time"] == 60.0


def test_wifi_vendor_ie_astm():
    payload = bytes.fromhex("fa0bbc0d") + bytes([7]) + _pack()
    proto, d = decode_vendor_ie(payload)
    assert proto == "astm" and d["id"] == "1581F5FKD229400D3TZC"


def test_wifi_vendor_ie_french():
    def tlv(t, v):
        return bytes([t, len(v)]) + v

    body = (
        tlv(1, b"\x01")
        + tlv(2, b"ILLMINI0000000000000000000001X")
        + tlv(4, struct.pack(">i", 4881560))
        + tlv(5, struct.pack(">i", 778930))
        + tlv(6, struct.pack(">h", 180))
        + tlv(7, struct.pack(">h", 45))
        + tlv(8, struct.pack(">i", 4881500))
        + tlv(9, struct.pack(">i", 778800))
        + tlv(10, b"\x0c")
        + tlv(11, struct.pack(">H", 270))
    )
    proto, d = decode_vendor_ie(bytes.fromhex("6a5c3501") + body)
    assert proto == "fr"
    assert d["id"].startswith("ILLMINI")
    assert abs(d["lat"] - 48.8156) < 1e-9 and abs(d["lon"] - 7.7893) < 1e-9
    assert d["alt_geo"] == 180.0 and d["height"] == 45.0 and d["speed"] == 12.0 and d["direction"] == 270.0
    assert abs(d["op_lat"] - 48.815) < 1e-9


def test_ble_service_data():
    basic = _pack()[3:28]  # 1er message du pack = Basic ID
    d = decode_ble_service_data(bytes([0x0D, 3]) + basic)
    assert d["id"] == "1581F5FKD229400D3TZC"
    assert decode_ble_service_data(bytes([0x0A, 3]) + basic) is None


def test_other_vendor_ie_ignored():
    assert decode_vendor_ie(bytes.fromhex("0050f204") + b"\x00" * 10) is None
