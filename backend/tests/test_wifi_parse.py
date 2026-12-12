from scapy.layers.dot11 import Dot11, Dot11Beacon, Dot11Elt, RadioTap

from app.collectors.wifi_scapy import WifiScapyCollector
from app.remoteid import encode_test_pack


def _collect(pkt):
    out = []
    col = WifiScapyCollector(out.append)
    col._on_packet(pkt)
    return out


def test_beacon_with_remote_id():
    pack = encode_test_pack(uas_id="DRONE123", lat=48.8, lon=7.7, alt=150, height=40, speed=8, direction=90,
                            op_lat=48.79, op_lon=7.69)
    rid_ie = Dot11Elt(ID=221, info=bytes.fromhex("fa0bbc0d") + b"\x01" + pack)
    pkt = (
        RadioTap(present="Flags+Rate+Channel+dBm_AntSignal", Rate=2, ChannelFrequency=2437, dBm_AntSignal=-48)
        / Dot11(type=0, subtype=8, addr1="ff:ff:ff:ff:ff:ff", addr2="60:60:1f:aa:bb:cc", addr3="60:60:1f:aa:bb:cc", SC=0x1230)
        / Dot11Beacon()
        / Dot11Elt(ID=0, info=b"RID-DRONE123")
        / rid_ie
    )
    pkt = RadioTap(bytes(pkt))
    obs = _collect(pkt)
    wifi, rid = obs
    assert wifi["kind"] == "beacon" and wifi["ssid"] == "RID-DRONE123" and wifi["rssi"] == -48
    assert wifi["channel"] == 6 and wifi["frame_len"] > 100
    assert wifi["extra"]["seq"] == 0x123 and wifi["extra"]["vendor_ouis"] == ["fa:0b:bc"]
    assert wifi["extra"]["freq_mhz"] == 2437 and wifi["extra"]["rate_mbps"] == 1.0
    assert rid["source"] == "remoteid" and rid["kind"] == "wifi_beacon"
    assert rid["extra"]["id"] == "DRONE123" and abs(rid["extra"]["lat"] - 48.8) < 1e-6


def test_rts_kept_ack_dropped():
    rts = Dot11(type=1, subtype=11, addr1="aa:aa:aa:aa:aa:aa", addr2="bb:bb:bb:bb:bb:bb")
    ack = Dot11(type=1, subtype=13, addr1="aa:aa:aa:aa:aa:aa")
    assert _collect(RadioTap() / rts)[0]["kind"] == "rts"
    assert _collect(RadioTap() / ack) == []
