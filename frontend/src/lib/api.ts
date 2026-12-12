const KEY = "hack54.apiUrl";

export function getApiUrl(): string {
    return localStorage.getItem(KEY) || import.meta.env.VITE_API_URL || "http://localhost:8000";
}

export function setApiUrl(url: string) {
    localStorage.setItem(KEY, url.replace(/\/+$/, ""));
    window.location.reload();
}

export function wsUrl(path: string) {
    return getApiUrl().replace(/^http/, "ws") + path;
}

export async function api<T = unknown>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
    const { json, ...rest } = init ?? {};
    const res = await fetch(getApiUrl() + path, {
        ...rest,
        headers: json !== undefined ? { "content-type": "application/json", ...rest.headers } : rest.headers,
        body: json !== undefined ? JSON.stringify(json) : rest.body,
    });
    if (!res.ok) {
        let msg = `${res.status} ${res.statusText}`;
        try {
            const j = await res.json();
            if (j?.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
        } catch {
            /* corps vide */
        }
        throw new Error(msg);
    }
    return res.json() as Promise<T>;
}

// ---------- types ----------
export interface Drone {
    id: number;
    name: string;
    model: string | null;
    mac: string | null;
    notes: string | null;
    created_at: string;
}

export interface Recording {
    id: number;
    name: string;
    drone_id: number | null;
    drone: Drone | null;
    notes: string | null;
    collectors: string[];
    started_at: string;
    ended_at: string | null;
    files?: string[] | null;
    annotation_count: number;
    observation_count: number;
}

export interface Annotation {
    id: number;
    recording_id: number;
    ts: string;
    label: string;
    note: string | null;
}

export interface CollectorInfo {
    name: string;
    label: string;
    description: string;
    available: boolean;
    reason: string | null;
    running: boolean;
}

export interface Status {
    capture: { running: boolean; collectors: string[]; errors: Record<string, string> };
    recording_id: number | null;
    stats: { received: number; stored: number };
    wifi_channels?: number[] | null;
    server_time?: number;
    recording_elapsed?: number | null;
}

export interface Observation {
    ts: number;
    source: "wifi" | "rf" | "remoteid";
    kind?: string | null;
    mac?: string | null;
    ssid?: string | null;
    rssi?: number | null;
    channel?: number | null;
    freq_hz?: number | null;
    power_db?: number | null;
    frame_len?: number | null;
    extra?: { f0?: number; step?: number; bins?: number[]; [k: string]: unknown } | null;
}

// Étiquettes d'annotation + raccourcis clavier
export const ANNOTATION_TYPES = [
    { label: "drone_on", text: "Drone allumé", key: "1", icon: "power" },
    { label: "takeoff", text: "Décollage", key: "2", icon: "arrow-up" },
    { label: "in_flight", text: "En vol", key: "3", icon: "airplane" },
    { label: "landed", text: "Atterri", key: "4", icon: "arrow-down" },
    { label: "drone_off", text: "Drone éteint", key: "5", icon: "disable" },
    { label: "marker", text: "Marqueur", key: "m", icon: "flag" },
] as const;

export const annotationText = (label: string) => ANNOTATION_TYPES.find((a) => a.label === label)?.text ?? label;
