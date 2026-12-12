from .base import Collector, Emit
from .remoteid_ble import RemoteIdBleCollector
from .rtl_power import RtlPowerCollector
from .simulated import SimulatedCollector
from .wifi_scapy import WifiScapyCollector

REGISTRY: dict[str, type[Collector]] = {
    SimulatedCollector.name: SimulatedCollector,
    WifiScapyCollector.name: WifiScapyCollector,
    RtlPowerCollector.name: RtlPowerCollector,
    RemoteIdBleCollector.name: RemoteIdBleCollector,
}

__all__ = ["Collector", "Emit", "REGISTRY"]
