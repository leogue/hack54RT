import { useMemo } from "react";
import {
    Area,
    AreaChart,
    CartesianGrid,
    Line,
    LineChart,
    ReferenceLine,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from "recharts";
import { annotationText, type Annotation } from "../lib/api";
import { cssVar, fmtTime, PALETTE } from "../lib/chart";
import type { Device, LiveState } from "../lib/live";

const WINDOW = 120_000;

function useTheme() {
    return useMemo(
        () => ({
            axis: cssVar("--text-tertiary", "#8a94a6"),
            grid: cssVar("--border-subtle", "#2a3140"),
            bg: cssVar("--bg-3", "#1c2230"),
            text: cssVar("--text-primary", "#e6e9ef"),
            accent: cssVar("--accent", "#f0b726"),
            danger: cssVar("--status-danger", "#e76a6e"),
            info: cssVar("--interactive", "#4c90f0"),
        }),
        [],
    );
}

function annotationLines(annotations: Annotation[], color: string) {
    return annotations.map((a) => (
        <ReferenceLine
            key={a.id}
            x={new Date(a.ts).getTime()}
            stroke={color}
            strokeDasharray="4 3"
            label={{ value: annotationText(a.label), position: "insideTopLeft", fill: color, fontSize: 11 }}
        />
    ));
}

export function RssiChart({ devices, annotations }: { devices: Device[]; annotations: Annotation[] }) {
    const th = useTheme();
    const tMax = Math.max(0, ...devices.map((d) => d.lastSeen));
    const first = Math.min(...devices.map((d) => d.series[0]?.t ?? tMax));
    const tMin = Math.max(tMax - WINDOW, first);
    return (
        <div className="chart-wrap">
            <ResponsiveContainer>
                <LineChart margin={{ top: 8, right: 16, bottom: 0, left: -10 }}>
                    <CartesianGrid stroke={th.grid} strokeDasharray="2 4" />
                    <XAxis
                        dataKey="t"
                        type="number"
                        domain={[tMin, tMax]}
                        allowDataOverflow
                        tickFormatter={fmtTime}
                        stroke={th.axis}
                        fontSize={11}
                    />
                    <YAxis domain={[-100, -20]} stroke={th.axis} fontSize={11} unit=" dBm" width={70} />
                    <Tooltip
                        contentStyle={{ background: th.bg, border: "none", fontSize: 12 }}
                        labelFormatter={(t) => fmtTime(Number(t))}
                    />
                    {devices.map((d, i) => (
                        <Line
                            key={d.mac}
                            data={d.series.filter((p) => p.t >= tMin)}
                            dataKey="rssi"
                            name={d.ssid ? `${d.ssid} (${d.mac})` : d.mac}
                            stroke={PALETTE[i % PALETTE.length]}
                            dot={false}
                            strokeWidth={1.5}
                            isAnimationActive={false}
                        />
                    ))}
                    {annotationLines(
                        annotations.filter((a) => new Date(a.ts).getTime() >= tMin),
                        th.accent,
                    )}
                </LineChart>
            </ResponsiveContainer>
        </div>
    );
}

export function SpectrumChart({ sweep }: { sweep: LiveState["rfSweep"] }) {
    const th = useTheme();
    const data = useMemo(
        () => (sweep ? sweep.bins.map((v, i) => ({ f: (sweep.f0 + i * sweep.step) / 1e6, v })) : []),
        [sweep],
    );
    return (
        <div className="chart-wrap">
            <ResponsiveContainer>
                <AreaChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -10 }}>
                    <CartesianGrid stroke={th.grid} strokeDasharray="2 4" />
                    <XAxis
                        dataKey="f"
                        type="number"
                        domain={["dataMin", "dataMax"]}
                        ticks={niceTicks(data[0]?.f, data[data.length - 1]?.f)}
                        stroke={th.axis}
                        fontSize={11}
                        tickFormatter={(v) => `${Number(v).toFixed(0)} MHz`}
                    />
                    <YAxis domain={["auto", "auto"]} stroke={th.axis} fontSize={11} unit=" dB" width={60} />
                    <Tooltip
                        contentStyle={{ background: th.bg, border: "none", fontSize: 12 }}
                        labelFormatter={(f) => `${Number(f).toFixed(2)} MHz`}
                    />
                    <Area
                        dataKey="v"
                        stroke={th.info}
                        fill={th.info}
                        fillOpacity={0.2}
                        isAnimationActive={false}
                        dot={false}
                    />
                </AreaChart>
            </ResponsiveContainer>
        </div>
    );
}

export function RfPeakChart({ peaks, annotations }: { peaks: LiveState["rfPeak"]; annotations: Annotation[] }) {
    const th = useTheme();
    const tMax = peaks.length ? peaks[peaks.length - 1].t : 0;
    const tMin = Math.max(tMax - WINDOW, peaks[0]?.t ?? 0);
    const data = peaks.filter((p) => p.t >= tMin);
    return (
        <div className="chart-wrap">
            <ResponsiveContainer>
                <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -10 }}>
                    <CartesianGrid stroke={th.grid} strokeDasharray="2 4" />
                    <XAxis
                        dataKey="t"
                        type="number"
                        domain={[tMin, tMax]}
                        allowDataOverflow
                        tickFormatter={fmtTime}
                        stroke={th.axis}
                        fontSize={11}
                    />
                    <YAxis domain={["auto", "auto"]} stroke={th.axis} fontSize={11} unit=" dB" width={60} />
                    <Tooltip
                        contentStyle={{ background: th.bg, border: "none", fontSize: 12 }}
                        labelFormatter={(t) => fmtTime(Number(t))}
                        formatter={(v: number, _n, p) => [
                            `${v.toFixed(1)} dB @ ${(p.payload.freq / 1e6).toFixed(1)} MHz`,
                            "Pic",
                        ]}
                    />
                    <Line dataKey="power" stroke={th.info} dot={false} isAnimationActive={false} />
                    {annotationLines(
                        annotations.filter((a) => new Date(a.ts).getTime() >= tMin),
                        th.accent,
                    )}
                </LineChart>
            </ResponsiveContainer>
        </div>
    );
}

/** Graduations « rondes » (ex. tous les 200 MHz sur 400-1700 MHz). */
function niceTicks(min?: number, max?: number, target = 7): number[] | undefined {
    if (min == null || max == null || !(max > min)) return undefined;
    const raw = (max - min) / target;
    const mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
    const out: number[] = [];
    for (let v = Math.ceil(min / step) * step; v <= max; v += step) out.push(Math.round(v * 1000) / 1000);
    return out;
}
