"""Remote ID en Bluetooth (ASTM F3411 « legacy » BLE 4) avec bleak, sur le Bluetooth du Pi.

Les annonces Remote ID portent un Service Data UUID 0xFFFA : app code 0x0D, compteur, puis un
message Open Drone ID de 25 octets. Le Bluetooth 5 « long range » (Coded PHY, annonces étendues)
n'est en général pas reçu par la puce intégrée du Pi : seul le mode legacy est garanti.
"""

from __future__ import annotations

import glob
import time

from ..remoteid import BLE_UUID, decode_ble_service_data
from .base import Collector


class RemoteIdBleCollector(Collector):
    name = "remoteid_ble"
    label = "Remote ID Bluetooth"
    description = "Annonces BLE Remote ID (ASTM F3411, UUID 0xFFFA) via bleak"

    def __init__(self, emit):
        super().__init__(emit)
        self._scanner = None

    @classmethod
    def availability(cls):
        try:
            import bleak  # noqa: F401
        except Exception:
            return False, "bleak non installé (uv sync --extra capture)"
        if not glob.glob("/sys/class/bluetooth/hci*"):
            return False, "aucun adaptateur Bluetooth"
        return True, None

    async def start(self) -> None:
        from bleak import BleakScanner

        self._scanner = BleakScanner(detection_callback=self._on_adv)
        await self._scanner.start()

    async def stop(self) -> None:
        if self._scanner:
            try:
                await self._scanner.stop()
            except Exception:
                pass
            self._scanner = None

    def _on_adv(self, device, adv) -> None:
        data = (adv.service_data or {}).get(BLE_UUID)
        if not data:
            return
        fields = decode_ble_service_data(bytes(data))
        if fields is None:
            return
        self.emit(
            {
                "ts": time.time(),
                "source": "remoteid",
                "kind": "ble",
                "mac": device.address.lower(),
                "rssi": float(adv.rssi) if adv.rssi is not None else None,
                "extra": {"protocol": "astm_ble", **fields},
            }
        )
