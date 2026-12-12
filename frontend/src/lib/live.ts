import { useSyncExternalStore } from "react";
import { type Annotation, type Observation, type Status, wsUrl } from "./api";

const MAX_POINTS = 600; // par appareil
const WINDOW_MS = 5 * 60_000;

export interface Device {
    mac: string;
    ssid: string | null;
    kind: string | null;
    channel: number | null;
    lastRssi: number | null;
    maxRssi: number | null;
    count: number;
    firstSeen: number;
    lastSeen: number;
    series: { t: number; rssi: number }[];
}

/** Drone vu en Remote ID (ASTM Wi-Fi / BLE ou signalement français). Champs du dernier message. */
export interface RemoteIdDrone {
    key: string; // identifiant RID, sinon MAC
    mac: string | null;
    kind: string | null; // wifi_beacon | fr_beacon | ble
    rssi: number | null;
    lastSeen: number;
    count: number;
    fields: Record<string, unknown>;
}

export interface LiveState {
    connected: boolean;
    status: Status | null;
    statusAt: number; // Date.now() à la réception du dernier statut
    devices: Map<string, Device>;
    remoteIds: Map<string, RemoteIdDrone>;
    rfSweep: { f0: number; step: number; bins: number[]; t: number } | null;
    rfPeak: { t: number; power: number; freq: number }[];
    annotations: Annotation[];
    rate: number; // observations / s
    version: number;
}

let state: LiveState = {
    connected: false,
    status: null,
    statusAt: 0,
    devices: new Map(),
    remoteIds: new Map(),
    rfSweep: null,
    rfPeak: [],
    annotations: [],
    rate: 0,
    version: 0,
};

const listeners = new Set<() => void>();
function emit(patch: Partial<LiveState>) {
    state = { ...state, ...patch, version: state.version + 1 };
    listeners.forEach((l) => l());
}

let ws: WebSocket | null = null;
let started = false;
let rateWindow: { t: number; n: number }[] = [];

function ingest(items: Observation[]) {
    const devices = state.devices;
    let rfSweep = state.rfSweep;
    let rfPeak = state.rfPeak;
    const now = Date.now();
    for (const o of items) {
        const t = o.ts * 1000;
        if (o.source === "wifi" && o.mac) {
            let d = devices.get(o.mac);
            if (!d) {
                d = {
                    mac: o.mac,
                    ssid: null,
                    kind: null,
                    channel: null,
                    lastRssi: null,
                    maxRssi: null,
                    count: 0,
                    firstSeen: t,
                    lastSeen: t,
                    series: [],
                };
                devices.set(o.mac, d);
            }
            d.count++;
            d.lastSeen = t;
            if (o.ssid) d.ssid = o.ssid;
            if (o.kind && (o.kind === "beacon" || !d.kind || d.kind === "data")) d.kind = o.kind;
            if (o.channel) d.channel = o.channel;
            if (o.rssi != null) {
                d.lastRssi = o.rssi;
                d.maxRssi = d.maxRssi == null ? o.rssi : Math.max(d.maxRssi, o.rssi);
                d.series.push({ t, rssi: o.rssi });
                if (d.series.length > MAX_POINTS) d.series.splice(0, d.series.length - MAX_POINTS);
            }
        } else if (o.source === "remoteid") {
            const f = (o.extra ?? {}) as Record<string, unknown>;
            const key = (typeof f.id === "string" && f.id) || o.mac || "?";
            const prev = state.remoteIds.get(key);
            // Les messages ODID arrivent séparément (Basic ID, Location...) : on fusionne
            const fields = { ...(prev?.fields ?? {}) };
            for (const [k, v] of Object.entries(f)) if (v != null) fields[k] = v;
            state.remoteIds.set(key, {
                key,
                mac: o.mac ?? prev?.mac ?? null,
                kind: o.kind ?? null,
                rssi: o.rssi ?? prev?.rssi ?? null,
                lastSeen: t,
                count: (prev?.count ?? 0) + 1,
                fields,
            });
        } else if (o.source === "rf") {
            if (o.extra?.bins && o.extra.f0 != null && o.extra.step != null) {
                rfSweep = { f0: o.extra.f0, step: o.extra.step, bins: o.extra.bins, t };
            }
            if (o.power_db != null) {
                rfPeak = [...rfPeak, { t, power: o.power_db, freq: o.freq_hz ?? 0 }].filter(
                    (p) => p.t > now - WINDOW_MS,
                );
            }
        }
    }
    rateWindow.push({ t: now, n: items.length });
    rateWindow = rateWindow.filter((r) => r.t > now - 5000);
    const rate = rateWindow.reduce((s, r) => s + r.n, 0) / 5;
    emit({ devices, rfSweep, rfPeak, rate, remoteIds: state.remoteIds });
}

function connect() {
    ws = new WebSocket(wsUrl("/ws/live"));
    ws.onopen = () => emit({ connected: true });
    ws.onclose = () => {
        emit({ connected: false });
        setTimeout(connect, 1500);
    };
    ws.onerror = () => ws?.close();
    ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "status") {
            const { type: _t, ...status } = msg;
            const prev = state.status?.recording_id;
            const patch: Partial<LiveState> = { status: status as Status, statusAt: Date.now() };
            if (status.recording_id !== prev && status.recording_id != null) patch.annotations = [];
            emit(patch);
        } else if (msg.type === "observations") {
            ingest(msg.items as Observation[]);
        } else if (msg.type === "annotation") {
            const a = msg.item as Annotation;
            if (!state.annotations.some((x) => x.id === a.id)) emit({ annotations: [...state.annotations, a] });
        } else if (msg.type === "annotation_deleted") {
            emit({ annotations: state.annotations.filter((a) => a.id !== msg.id) });
        }
    };
}

export function startLive() {
    if (started) return;
    started = true;
    connect();
}

export function clearLive() {
    state.devices.clear();
    state.remoteIds.clear();
    emit({ devices: state.devices, remoteIds: state.remoteIds, rfSweep: null, rfPeak: [] });
}

export function setAnnotations(annotations: Annotation[]) {
    emit({ annotations });
}

export function useLive(): LiveState {
    return useSyncExternalStore(
        (l) => {
            listeners.add(l);
            return () => listeners.delete(l);
        },
        () => state,
    );
}
