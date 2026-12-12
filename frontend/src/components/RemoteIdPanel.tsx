import { HTMLTable } from "@proteus-uikit/core";
import type { RemoteIdDrone } from "../lib/live";
import { Empty } from "./Empty";

const SOURCE: Record<string, string> = { wifi_beacon: "Wi-Fi", fr_beacon: "Wi-Fi FR", ble: "BLE", nan: "Wi-Fi NAN" };
const UA: Record<string, string> = {
    multirotor: "multirotor", aeroplane: "avion", helicopter: "hélico", hybrid_lift: "hybride", glider: "planeur",
};

const num = (v: unknown, d = 0) => (typeof v === "number" ? v.toFixed(d) : "—");
const pos = (lat: unknown, lon: unknown) =>
    typeof lat === "number" && typeof lon === "number" ? `${lat.toFixed(5)}, ${lon.toFixed(5)}` : "—";

/** Tableau des drones reçus en Remote ID (ASTM F3411 Wi-Fi/BLE, signalement électronique français). */
export function RemoteIdPanel({ drones, now }: { drones: RemoteIdDrone[]; now: number }) {
    const rows = [...drones].sort((a, b) => b.lastSeen - a.lastSeen);
    return (
        <section className="panel">
            <h3 className="panel-title pu6-heading-xs">
                Remote ID ({rows.length})
                <span className="muted pu6-caption">ASTM F3411 Wi-Fi / BLE · signalement FR</span>
            </h3>
            {rows.length ? (
                <div className="table-wrap">
                    <HTMLTable compact striped>
                        <thead>
                            <tr>
                                <th>Identifiant</th>
                                <th>Type</th>
                                <th>Via</th>
                                <th>MAC</th>
                                <th>RSSI</th>
                                <th>Position</th>
                                <th>Alt / haut.</th>
                                <th>Vitesse</th>
                                <th>Pilote</th>
                                <th>Vu il y a</th>
                            </tr>
                        </thead>
                        <tbody>
                            {rows.map((d) => {
                                const f = d.fields;
                                return (
                                    <tr key={d.key}>
                                        <td className="mono" title={[f.self_id, f.operator_id].filter(Boolean).join(" · ")}>
                                            {String(f.id ?? "—")}
                                        </td>
                                        <td className="muted">{UA[String(f.ua_type)] ?? String(f.ua_type ?? "—")}</td>
                                        <td className="muted">{SOURCE[d.kind ?? ""] ?? d.kind}</td>
                                        <td className="mono muted">{d.mac ?? "—"}</td>
                                        <td className="mono">{num(d.rssi)}</td>
                                        <td className="mono">{pos(f.lat, f.lon)}</td>
                                        <td className="mono">
                                            {num(f.alt_geo)} / {num(f.height)} m
                                        </td>
                                        <td className="mono">
                                            {num(f.speed, 1)} m/s{typeof f.direction === "number" ? ` · ${f.direction.toFixed(0)}°` : ""}
                                        </td>
                                        <td className="mono">{pos(f.op_lat, f.op_lon)}</td>
                                        <td className="mono muted">{Math.max(0, (now - d.lastSeen) / 1000).toFixed(0)} s</td>
                                    </tr>
                                );
                            })}
                        </tbody>
                    </HTMLTable>
                </div>
            ) : (
                <Empty description="Aucun Remote ID reçu" />
            )}
        </section>
    );
}
