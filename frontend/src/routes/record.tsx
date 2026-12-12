import {
    Button,
    Checkbox,
    FormGroup,
    HTMLSelect,
    HTMLTable,
    InputGroup,
    Tag,
} from "@proteus-uikit/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { RfPeakChart, RssiChart, SpectrumChart } from "../components/LiveCharts";
import { Empty } from "../components/Empty";
import { notifyError } from "../components/toaster";
import {
    ANNOTATION_TYPES,
    annotationText,
    api,
    type Annotation,
    type CollectorInfo,
    type Drone,
    type Recording,
} from "../lib/api";
import { fmtDuration, fmtTime, PALETTE } from "../lib/chart";
import { clearLive, setAnnotations, useLive, type Device } from "../lib/live";

export function RecordPage() {
    const live = useLive();
    const qc = useQueryClient();
    const recordingId = live.status?.recording_id ?? null;
    const capturing = live.status?.capture.running ?? false;

    const collectorsQ = useQuery({
        queryKey: ["collectors", capturing],
        queryFn: () => api<CollectorInfo[]>("/api/collectors"),
    });
    const dronesQ = useQuery({ queryKey: ["drones"], queryFn: () => api<Drone[]>("/api/drones") });
    const currentQ = useQuery({
        queryKey: ["recording-current", recordingId],
        queryFn: () => api<Recording | null>("/api/recordings/current"),
    });
    const current = currentQ.data ?? null;

    // Recharger les annotations de l'enregistrement en cours (ex : après un refresh de page)
    useEffect(() => {
        if (recordingId == null) return;
        api<Annotation[]>(`/api/recordings/${recordingId}/annotations`).then(setAnnotations).catch(() => {});
    }, [recordingId]);

    // ---- formulaire ----
    const [name, setName] = useState("");
    const [droneId, setDroneId] = useState<number | null>(null);
    const [selectedCollectors, setSelectedCollectors] = useState<string[] | null>(null);
    const available = collectorsQ.data?.filter((c) => c.available) ?? [];
    const chosen = selectedCollectors ?? (available.some((c) => c.name !== "simulated")
        ? available.filter((c) => c.name !== "simulated").map((c) => c.name)
        : ["simulated"]);

    const invalidate = () => {
        qc.invalidateQueries({ queryKey: ["recording-current"] });
        qc.invalidateQueries({ queryKey: ["recordings"] });
        qc.invalidateQueries({ queryKey: ["collectors"] });
    };
    const startRec = useMutation({
        mutationFn: () =>
            api<Recording>("/api/recordings/start", {
                method: "POST",
                json: { name: name || null, drone_id: droneId, collectors: chosen },
            }),
        onSuccess: () => {
            setAnnotations([]);
            setName("");
            invalidate();
        },
        onError: notifyError,
    });
    const stopRec = useMutation({
        mutationFn: () => api("/api/recordings/stop", { method: "POST" }),
        onSuccess: invalidate,
        onError: notifyError,
    });
    const startCap = useMutation({
        mutationFn: () => api("/api/capture/start", { method: "POST", json: { collectors: chosen } }),
        onSuccess: invalidate,
        onError: notifyError,
    });
    const stopCap = useMutation({
        mutationFn: () => api("/api/capture/stop", { method: "POST" }),
        onSuccess: invalidate,
        onError: notifyError,
    });
    const annotate = useMutation({
        mutationFn: (body: { label: string; note?: string }) =>
            api<Annotation>("/api/recordings/current/annotations", { method: "POST", json: body }),
        onError: notifyError,
    });
    const delAnnotation = useMutation({
        mutationFn: (id: number) => api(`/api/annotations/${id}`, { method: "DELETE" }),
        onError: notifyError,
    });

    // ---- raccourcis clavier ----
    const [note, setNote] = useState("");
    useEffect(() => {
        const onKey = (e: KeyboardEvent) => {
            const el = e.target as HTMLElement;
            if (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return;
            if (e.metaKey || e.ctrlKey || e.altKey) return;
            const t = ANNOTATION_TYPES.find((a) => a.key === e.key.toLowerCase());
            if (t && recordingId != null) {
                e.preventDefault();
                annotate.mutate({ label: t.label, note: note || undefined });
                setNote("");
            }
        };
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [recordingId, note, annotate]);

    // ---- timer ----
    const [now, setNow] = useState(Date.now());
    useEffect(() => {
        const i = setInterval(() => setNow(Date.now()), 500);
        return () => clearInterval(i);
    }, []);
    const elapsed = current ? now - new Date(current.started_at).getTime() : 0;

    // ---- appareils ----
    const [filter, setFilter] = useState("");
    const [pinned, setPinned] = useState<string[]>([]);
    const droneMac = (current?.drone?.mac ?? dronesQ.data?.find((d) => d.id === droneId)?.mac ?? "").toLowerCase();
    const devices = useMemo(() => [...live.devices.values()], [live.version]); // eslint-disable-line react-hooks/exhaustive-deps
    const tRef = Math.max(0, ...devices.map((d) => d.lastSeen));
    const filtered = devices
        .filter((d) => !filter || d.mac.includes(filter.toLowerCase()) || d.ssid?.toLowerCase().includes(filter.toLowerCase()))
        .sort((a, b) => (b.lastRssi ?? -999) - (a.lastRssi ?? -999));
    const charted: Device[] = pinned.length
        ? pinned.map((m) => live.devices.get(m)).filter((d): d is Device => !!d)
        : [
              ...devices.filter((d) => droneMac && d.mac === droneMac),
              ...filtered.filter((d) => d.mac !== droneMac && tRef - d.lastSeen < 10_000).slice(0, 4),
          ];
    const togglePin = (mac: string) =>
        setPinned((p) => (p.includes(mac) ? p.filter((m) => m !== mac) : [...p, mac]));

    const recording = recordingId != null;

    return (
        <>
            <div className="page-header">
                <h1 className="pu6-title-md">Record</h1>
                {recording ? (
                    <Tag intent="danger" icon="record" large>
                        ENREGISTREMENT
                    </Tag>
                ) : capturing ? (
                    <Tag intent="primary" icon="feed" large>
                        LIVE (non enregistré)
                    </Tag>
                ) : (
                    <Tag minimal large>
                        À l'arrêt
                    </Tag>
                )}
                <span className="muted mono">{live.rate.toFixed(0)} obs/s</span>
            </div>

            <div className="grid grid-record">
                {/* ------------ colonne contrôle ------------ */}
                <div className="stack">
                    <section className="panel">
                        <h3 className="panel-title pu6-heading-xs">Enregistrement</h3>
                        {recording && current ? (
                            <>
                                <div className={`rec-timer on`}>{fmtDuration(elapsed)}</div>
                                <p className="muted">
                                    {current.name}
                                    {current.drone && <> · drone : {current.drone.name}</>}
                                    <br />
                                    capteurs : {current.collectors.join(", ")}
                                </p>
                                <Button
                                    intent="danger"
                                    icon="stop"
                                    text="Arrêter l'enregistrement"
                                    fill
                                    large
                                    loading={stopRec.isPending}
                                    onClick={() => stopRec.mutate()}
                                />
                            </>
                        ) : (
                            <>
                                <FormGroup label="Nom">
                                    <InputGroup
                                        placeholder="ex : Tello approche nord"
                                        value={name}
                                        onValueChange={setName}
                                    />
                                </FormGroup>
                                <FormGroup label="Drone de référence">
                                    <HTMLSelect
                                        fill
                                        value={droneId ?? ""}
                                        onChange={(e) => setDroneId(e.target.value ? Number(e.target.value) : null)}
                                    >
                                        <option value="">— aucun / inconnu —</option>
                                        {dronesQ.data?.map((d) => (
                                            <option key={d.id} value={d.id}>
                                                {d.name}
                                                {d.model ? ` (${d.model})` : ""}
                                            </option>
                                        ))}
                                    </HTMLSelect>
                                </FormGroup>
                                <FormGroup label="Capteurs">
                                    {collectorsQ.data?.map((c) => (
                                        <Checkbox
                                            key={c.name}
                                            disabled={!c.available}
                                            checked={chosen.includes(c.name)}
                                            onChange={() =>
                                                setSelectedCollectors(
                                                    chosen.includes(c.name)
                                                        ? chosen.filter((n) => n !== c.name)
                                                        : [...chosen, c.name],
                                                )
                                            }
                                            labelElement={
                                                <span>
                                                    {c.label}{" "}
                                                    {!c.available && <span className="muted">— {c.reason}</span>}
                                                    {c.running && (
                                                        <Tag minimal intent="success">
                                                            actif
                                                        </Tag>
                                                    )}
                                                </span>
                                            }
                                        />
                                    ))}
                                    {collectorsQ.isError && <span className="muted">Backend injoignable</span>}
                                </FormGroup>
                                <Button
                                    intent="primary"
                                    icon="record"
                                    text="Démarrer l'enregistrement"
                                    fill
                                    large
                                    disabled={!chosen.length}
                                    loading={startRec.isPending}
                                    onClick={() => startRec.mutate()}
                                />
                                <div className="row" style={{ marginTop: 8 }}>
                                    {capturing ? (
                                        <Button icon="pause" text="Couper le live" onClick={() => stopCap.mutate()} />
                                    ) : (
                                        <Button
                                            icon="feed"
                                            text="Live sans enregistrer"
                                            disabled={!chosen.length}
                                            onClick={() => startCap.mutate()}
                                        />
                                    )}
                                    <Button minimal icon="eraser" text="Vider l'affichage" onClick={clearLive} />
                                </div>
                            </>
                        )}
                    </section>

                    <section className="panel">
                        <h3 className="panel-title pu6-heading-xs">
                            Annotations
                            {!recording && <span className="muted pu6-caption">démarrer un enregistrement</span>}
                        </h3>
                        <div className="annot-grid">
                            {ANNOTATION_TYPES.map((t) => (
                                <Button
                                    key={t.label}
                                    icon={t.icon}
                                    disabled={!recording}
                                    onClick={() => {
                                        annotate.mutate({ label: t.label, note: note || undefined });
                                        setNote("");
                                    }}
                                >
                                    {t.text}
                                    <span className="kbd">{t.key.toUpperCase()}</span>
                                </Button>
                            ))}
                        </div>
                        <InputGroup
                            style={{ marginTop: 8 }}
                            placeholder="Note jointe à la prochaine annotation (optionnel)"
                            value={note}
                            onValueChange={setNote}
                            disabled={!recording}
                            onKeyDown={(e) => {
                                if (e.key === "Enter" && recording) {
                                    annotate.mutate({ label: "marker", note: note || undefined });
                                    setNote("");
                                }
                            }}
                        />
                        <ul className="timeline" style={{ marginTop: 12 }}>
                            {[...live.annotations].reverse().map((a) => (
                                <li key={a.id}>
                                    <span className="mono muted">{fmtTime(new Date(a.ts).getTime())}</span>
                                    <span>{annotationText(a.label)}</span>
                                    {a.note && <span className="muted">— {a.note}</span>}
                                    <span style={{ flex: 1 }} />
                                    <Button
                                        minimal
                                        small
                                        icon="cross"
                                        onClick={() => delAnnotation.mutate(a.id)}
                                    />
                                </li>
                            ))}
                        </ul>
                    </section>
                </div>

                {/* ------------ colonne visualisation ------------ */}
                <div className="stack">
                    <section className="panel">
                        <h3 className="panel-title pu6-heading-xs">
                            RSSI Wi-Fi (2 min)
                            <span className="muted pu6-caption">
                                    {pinned.length ? "Appareils épinglés" : "Drone + 4 plus forts"} · cliquer une ligne pour
                                épingler
                            </span>
                        </h3>
                        {charted.length ? (
                            <RssiChart devices={charted} annotations={live.annotations} />
                        ) : (
                            <Empty fill title="Aucune donnée" description="Lancer le live ou un enregistrement." />
                        )}
                    </section>

                    <div className="grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
                        <section className="panel">
                            <h3 className="panel-title pu6-heading-xs">Spectre RF (dernier sweep)</h3>
                            {live.rfSweep ? (
                                <SpectrumChart sweep={live.rfSweep} />
                            ) : (
                                <Empty fill description="Aucun sweep rtl_power" />
                            )}
                        </section>
                        <section className="panel">
                            <h3 className="panel-title pu6-heading-xs">Pic RF dans le temps</h3>
                            {live.rfPeak.length ? (
                                <RfPeakChart peaks={live.rfPeak} annotations={live.annotations} />
                            ) : (
                                <Empty fill description="Aucun sweep rtl_power" />
                            )}
                        </section>
                    </div>

                    <section className="panel">
                        <h3 className="panel-title pu6-heading-xs">
                            Émetteurs Wi-Fi vus ({devices.length})
                            <InputGroup
                                small
                                leftIcon="search"
                                placeholder="Filtrer MAC / SSID"
                                value={filter}
                                onValueChange={setFilter}
                            />
                        </h3>
                        <div className="table-wrap">
                            <HTMLTable compact interactive striped>
                                <thead>
                                    <tr>
                                        <th>MAC</th>
                                        <th>SSID</th>
                                        <th>Type</th>
                                        <th>Ch</th>
                                        <th>RSSI</th>
                                        <th>Max</th>
                                        <th>Trames</th>
                                        <th>Vu il y a</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {filtered.slice(0, 300).map((d) => {
                                        const ci = charted.findIndex((c) => c.mac === d.mac);
                                        return (
                                            <tr
                                                key={d.mac}
                                                className={`clickable ${pinned.includes(d.mac) ? "selected" : ""} ${
                                                    droneMac && d.mac === droneMac ? "is-drone" : ""
                                                }`}
                                                onClick={() => togglePin(d.mac)}
                                            >
                                                <td className="mono">
                                                    {ci >= 0 && (
                                                        <span
                                                            className="swatch"
                                                            style={{ background: PALETTE[ci % PALETTE.length] }}
                                                        />
                                                    )}
                                                    {d.mac}
                                                </td>
                                                <td>{d.ssid ?? <span className="muted">—</span>}</td>
                                                <td className="muted">{d.kind}</td>
                                                <td className="mono">{d.channel ?? ""}</td>
                                                <td className="mono">{d.lastRssi?.toFixed(0) ?? ""}</td>
                                                <td className="mono muted">{d.maxRssi?.toFixed(0) ?? ""}</td>
                                                <td className="mono">{d.count}</td>
                                                <td className="mono muted">{((tRef - d.lastSeen) / 1000).toFixed(0)} s</td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </HTMLTable>
                            {filtered.length === 0 && (
                                <Empty description={devices.length ? "Aucun résultat pour ce filtre" : "Aucun émetteur détecté"} />
                            )}
                        </div>
                    </section>
                </div>
            </div>
        </>
    );
}
