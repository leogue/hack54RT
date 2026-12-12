from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="", extra="ignore")

    # postgresql+asyncpg://... ou sqlite+aiosqlite:///./hack54.db (fallback sans Docker)
    database_url: str = "postgresql+asyncpg://hack54:hack54@localhost:5432/hack54"

    # Interface Wi-Fi de capture (ALFA). "auto" = première carte Wi-Fi USB, jamais le Wi-Fi intégré
    wifi_iface: str = "auto"
    # Canaux à balayer (vide = ne pas changer de canal)
    wifi_channels: str = "1,6,11,36,40,44,48,149,153,157,161"
    wifi_hop_interval: float = 0.3
    # Dossier où écrire les pcap / CSV bruts
    data_dir: str = "./data"

    # rtl_power : plage de fréquences "debut:fin:pas" et intégration (s)
    rtl_power_range: str = "2400M:2500M:500k"
    rtl_power_interval: int = 1
    rtl_power_gain: str = "30"

    # Diffusion WebSocket : période de regroupement des observations (s)
    broadcast_period: float = 0.5


settings = Settings()
