import csv
import io
import json
import time
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .collectors import REGISTRY
from .db import SessionLocal, get_db, init_db
from .engine import engine
from .models import Annotation, Drone, Observation, Recording, utcnow
from .schemas import (
    AnnotationIn,
    AnnotationOut,
    CaptureStart,
    DroneIn,
    DroneOut,
    DronePatch,
    RecordingOut,
    RecordingPatch,
    RecordingStart,
    WifiChannels,
)

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await engine.startup()
    # Un enregistrement resté ouvert (crash) est clôturé au démarrage
    async with SessionLocal() as db:
        for rec in (await db.scalars(select(Recording).where(Recording.ended_at.is_(None)))).all():
            rec.ended_at = utcnow()
        await db.commit()
    yield
    await engine.shutdown()


app = FastAPI(title="Hack54RT capture backend", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------------------------------------------------------------- status / capture
@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/api/collectors")
async def collectors():
    out = []
    for name, cls in REGISTRY.items():
        ok, reason = cls.availability()
        out.append(
            {
                "name": name,
                "label": cls.label,
                "description": cls.description,
                "available": ok,
                "reason": reason,
                "running": name in engine.collectors,
            }
        )
    return out


@app.get("/api/status")
async def status():
    return engine.status()


@app.post("/api/capture/start")
async def capture_start(body: CaptureStart):
    try:
        await engine.set_wifi_channels(body.wifi_channels)
        await engine.start_capture(body.collectors)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return engine.status()


@app.post("/api/capture/wifi-channels")
async def capture_wifi_channels(body: WifiChannels):
    """Change les canaux Wi-Fi écoutés, même pendant une capture (liste vide = balayage par défaut)."""
    if any(c < 1 or c > 233 for c in body.channels):
        raise HTTPException(400, "canal Wi-Fi invalide")
    await engine.set_wifi_channels(body.channels)
    return engine.status()


@app.post("/api/capture/stop")
async def capture_stop():
    if engine.recording_id is not None:
        raise HTTPException(409, "Arrêter l'enregistrement d'abord")
    await engine.stop_capture()
    return engine.status()


# ---------------------------------------------------------------- drones
@app.get("/api/drones", response_model=list[DroneOut])
async def list_drones(db: AsyncSession = Depends(get_db)):
    return (await db.scalars(select(Drone).order_by(Drone.name))).all()


@app.post("/api/drones", response_model=DroneOut)
async def create_drone(body: DroneIn, db: AsyncSession = Depends(get_db)):
    d = Drone(**body.model_dump())
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return d


@app.patch("/api/drones/{drone_id}", response_model=DroneOut)
async def update_drone(drone_id: int, body: DronePatch, db: AsyncSession = Depends(get_db)):
    d = await db.get(Drone, drone_id)
    if not d:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    await db.commit()
    await db.refresh(d)
    return d


@app.delete("/api/drones/{drone_id}")
async def delete_drone(drone_id: int, db: AsyncSession = Depends(get_db)):
    d = await db.get(Drone, drone_id)
    if not d:
        raise HTTPException(404)
    await db.delete(d)
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- recordings
async def _recording_out(db: AsyncSession, rec: Recording) -> RecordingOut:
    await db.refresh(rec, ["drone"])
    n_ann = await db.scalar(select(func.count()).where(Annotation.recording_id == rec.id))
    n_obs = await db.scalar(select(func.count()).where(Observation.recording_id == rec.id))
    out = RecordingOut.model_validate(rec)
    out.annotation_count, out.observation_count = n_ann or 0, n_obs or 0
    return out


@app.get("/api/recordings", response_model=list[RecordingOut])
async def list_recordings(db: AsyncSession = Depends(get_db)):
    recs = (await db.scalars(select(Recording).order_by(Recording.started_at.desc()))).unique().all()
    ann = dict(
        (await db.execute(select(Annotation.recording_id, func.count()).group_by(Annotation.recording_id))).all()
    )
    obs = dict(
        (await db.execute(select(Observation.recording_id, func.count()).group_by(Observation.recording_id))).all()
    )
    out = []
    for r in recs:
        o = RecordingOut.model_validate(r)
        o.annotation_count, o.observation_count = ann.get(r.id, 0), obs.get(r.id, 0)
        out.append(o)
    return out


@app.get("/api/recordings/current", response_model=RecordingOut | None)
async def current_recording(db: AsyncSession = Depends(get_db)):
    if engine.recording_id is None:
        return None
    rec = await db.get(Recording, engine.recording_id)
    return await _recording_out(db, rec) if rec else None


@app.post("/api/recordings/start", response_model=RecordingOut)
async def start_recording(body: RecordingStart, db: AsyncSession = Depends(get_db)):
    if engine.recording_id is not None:
        raise HTTPException(409, "Un enregistrement est déjà en cours")
    names = body.collectors if body.collectors else (list(engine.collectors) or ["simulated"])
    try:
        if body.wifi_channels is not None:
            await engine.set_wifi_channels(body.wifi_channels)
        await engine.start_capture(names)
    except ValueError as e:
        raise HTTPException(400, str(e))
    now = utcnow()
    rec = Recording(
        name=body.name or f"REC {now.astimezone().strftime('%d/%m %H:%M:%S')}",
        drone_id=body.drone_id,
        notes=body.notes,
        collectors=list(engine.collectors),
        started_at=now,
    )
    db.add(rec)
    await db.commit()
    rec = await db.get(Recording, rec.id)
    engine.recording_id = rec.id
    engine.recording_mono = time.monotonic()
    files = engine.set_recording_files(rec.id)
    if files:
        rec.files = files
        await db.commit()
    await engine.broadcast_status()
    return await _recording_out(db, rec)


@app.post("/api/recordings/stop", response_model=RecordingOut | None)
async def stop_recording(db: AsyncSession = Depends(get_db)):
    rid = engine.recording_id
    if rid is None:
        return None
    engine.recording_id = None
    engine.recording_mono = None
    engine.set_recording_files(None)
    rec = await db.get(Recording, rid)
    rec.ended_at = utcnow()
    await db.commit()
    await engine.broadcast_status()
    return await _recording_out(db, rec)


@app.get("/api/recordings/{rid}", response_model=RecordingOut)
async def get_recording(rid: int, db: AsyncSession = Depends(get_db)):
    rec = await db.get(Recording, rid)
    if not rec:
        raise HTTPException(404)
    return await _recording_out(db, rec)


@app.patch("/api/recordings/{rid}", response_model=RecordingOut)
async def update_recording(rid: int, body: RecordingPatch, db: AsyncSession = Depends(get_db)):
    rec = await db.get(Recording, rid)
    if not rec:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(rec, k, v)
    await db.commit()
    return await _recording_out(db, rec)


@app.delete("/api/recordings/{rid}")
async def delete_recording(rid: int, db: AsyncSession = Depends(get_db)):
    if rid == engine.recording_id:
        raise HTTPException(409, "Enregistrement en cours")
    await db.execute(delete(Observation).where(Observation.recording_id == rid))
    await db.execute(delete(Annotation).where(Annotation.recording_id == rid))
    await db.execute(delete(Recording).where(Recording.id == rid))
    await db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- annotations
@app.post("/api/recordings/current/annotations", response_model=AnnotationOut)
async def annotate(body: AnnotationIn, db: AsyncSession = Depends(get_db)):
    if engine.recording_id is None:
        raise HTTPException(409, "Aucun enregistrement en cours")
    a = Annotation(recording_id=engine.recording_id, label=body.label, note=body.note, ts=body.ts or utcnow())
    db.add(a)
    await db.commit()
    await db.refresh(a)
    out = AnnotationOut.model_validate(a)
    await engine.broadcast({"type": "annotation", "item": out.model_dump(mode="json")})
    return out


@app.get("/api/recordings/{rid}/annotations", response_model=list[AnnotationOut])
async def list_annotations(rid: int, db: AsyncSession = Depends(get_db)):
    return (await db.scalars(select(Annotation).where(Annotation.recording_id == rid).order_by(Annotation.ts))).all()


@app.delete("/api/annotations/{aid}")
async def delete_annotation(aid: int, db: AsyncSession = Depends(get_db)):
    a = await db.get(Annotation, aid)
    if not a:
        raise HTTPException(404)
    await db.delete(a)
    await db.commit()
    await engine.broadcast({"type": "annotation_deleted", "id": aid})
    return {"ok": True}


# ---------------------------------------------------------------- export
@app.get("/api/recordings/{rid}/export.csv")
async def export_csv(rid: int, db: AsyncSession = Depends(get_db)):
    """Observations + annotations dans un seul CSV trié par temps (pour pandas)."""
    obs = (await db.scalars(select(Observation).where(Observation.recording_id == rid).order_by(Observation.ts))).all()
    anns = (await db.scalars(select(Annotation).where(Annotation.recording_id == rid))).all()
    rows = [
        (o.ts, "obs", o.source, o.kind, o.mac, o.ssid, o.rssi, o.channel, o.freq_hz, o.power_db, o.frame_len, json.dumps(o.extra, separators=(",", ":")) if o.extra else "", "")
        for o in obs
    ] + [(a.ts, "annotation", "", a.label, "", "", "", "", "", "", "", "", a.note or "") for a in anns]
    rows.sort(key=lambda r: r[0])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ts", "type", "source", "kind", "mac", "ssid", "rssi", "channel", "freq_hz", "power_db", "frame_len", "extra", "note"])
    for r in rows:
        w.writerow([r[0].astimezone(timezone.utc).isoformat(), *r[1:]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="recording_{rid}.csv"'},
    )


# ---------------------------------------------------------------- live
@app.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    await ws.accept()
    engine.clients.add(ws)
    await ws.send_json({"type": "status", **engine.status()})
    try:
        while True:
            await ws.receive_text()  # ping éventuel du client
    except WebSocketDisconnect:
        pass
    finally:
        engine.clients.discard(ws)


@app.get("/")
async def root():
    return {"service": "hack54rt-backend", "docs": "/docs", "time": datetime.now(timezone.utc)}
