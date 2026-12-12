from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DroneIn(BaseModel):
    name: str
    model: str | None = None
    mac: str | None = None
    notes: str | None = None


class DronePatch(BaseModel):
    name: str | None = None
    model: str | None = None
    mac: str | None = None
    notes: str | None = None


class DroneOut(DroneIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class RecordingStart(BaseModel):
    name: str | None = None
    drone_id: int | None = None
    notes: str | None = None
    collectors: list[str] | None = None  # None = garder la capture en cours, sinon ["simulated"]
    wifi_channels: list[int] | None = None  # None / vide = balayage par défaut


class RecordingPatch(BaseModel):
    name: str | None = None
    drone_id: int | None = None
    notes: str | None = None


class RecordingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    drone_id: int | None
    drone: DroneOut | None = None
    notes: str | None
    collectors: list[str]
    started_at: datetime
    ended_at: datetime | None
    files: list[str] | None = None
    annotation_count: int = 0
    observation_count: int = 0


class AnnotationIn(BaseModel):
    label: str
    note: str | None = None
    ts: datetime | None = None


class AnnotationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    recording_id: int
    ts: datetime
    label: str
    note: str | None


class CaptureStart(BaseModel):
    collectors: list[str]
    wifi_channels: list[int] | None = None


class WifiChannels(BaseModel):
    channels: list[int] = []
