import {
    Alert,
    AnchorButton,
    Button,
    Drawer,
    DrawerSize,
    EditableText,
    FormGroup,
    HTMLSelect,
    HTMLTable,
    InputGroup,
    Tag,
    TextArea,
} from "@proteus-uikit/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Empty } from "../components/Empty";
import { notifyError } from "../components/toaster";
import { annotationText, api, getApiUrl, type Annotation, type Drone, type Recording } from "../lib/api";
import { fmtDate, fmtDuration, fmtTime } from "../lib/chart";

export function RecordingsPage() {
    const qc = useQueryClient();
    const recsQ = useQuery({ queryKey: ["recordings"], queryFn: () => api<Recording[]>("/api/recordings") });
    const dronesQ = useQuery({ queryKey: ["drones"], queryFn: () => api<Drone[]>("/api/drones") });
    const [openId, setOpenId] = useState<number | null>(null);
    const [toDelete, setToDelete] = useState<Recording | null>(null);
    const [filter, setFilter] = useState("");

    const patch = useMutation({
        mutationFn: ({ id, ...body }: { id: number; name?: string; drone_id?: number | null; notes?: string }) =>
            api<Recording>(`/api/recordings/${id}`, { method: "PATCH", json: body }),
        onSuccess: () => qc.invalidateQueries({ queryKey: ["recordings"] }),
        onError: notifyError,
    });
    const del = useMutation({
        mutationFn: (id: number) => api(`/api/recordings/${id}`, { method: "DELETE" }),
        onSuccess: () => qc.invalidateQueries({ queryKey: ["recordings"] }),
        onError: notifyError,
    });

    const recs = (recsQ.data ?? []).filter(
        (r) =>
            !filter ||
            r.name.toLowerCase().includes(filter.toLowerCase()) ||
            r.drone?.name.toLowerCase().includes(filter.toLowerCase()),
    );
    const open = recsQ.data?.find((r) => r.id === openId) ?? null;

    return (
        <>
            <div className="page-header">
                <h1 className="pu6-title-md">Enregistrements</h1>
                <InputGroup leftIcon="search" placeholder="Filtrer nom / drone" value={filter} onValueChange={setFilter} />
                <Button minimal icon="refresh" onClick={() => recsQ.refetch()} />
            </div>
            <section className="panel">
                {recsQ.isError ? (
                    <Empty title="Backend injoignable" description={String(recsQ.error)} />
                ) : !recs.length ? (
                    <Empty title="Aucun enregistrement" />
                ) : (
                    <HTMLTable compact interactive striped style={{ width: "100%" }}>
                        <thead>
                            <tr>
                                <th>#</th>
                                <th>Nom</th>
                                <th>Drone</th>
                                <th>Début</th>
                                <th>Durée</th>
                                <th>Capteurs</th>
                                <th>Annot.</th>
                                <th>Obs.</th>
                                <th />
                            </tr>
                        </thead>
                        <tbody>
                            {recs.map((r) => (
                                <tr key={r.id}>
                                    <td className="mono muted">{r.id}</td>
                                    <td onClick={(e) => e.stopPropagation()}>
                                        <EditableText
                                            defaultValue={r.name}
                                            onConfirm={(name) => name !== r.name && patch.mutate({ id: r.id, name })}
                                        />
                                    </td>
                                    <td>
                                        <HTMLSelect
                                            minimal
                                            value={r.drone_id ?? ""}
                                            onChange={(e) =>
                                                patch.mutate({
                                                    id: r.id,
                                                    drone_id: e.target.value ? Number(e.target.value) : null,
                                                })
                                            }
                                        >
                                            <option value="">—</option>
                                            {dronesQ.data?.map((d) => (
                                                <option key={d.id} value={d.id}>
                                                    {d.name}
                                                </option>
                                            ))}
                                        </HTMLSelect>
                                    </td>
                                    <td className="mono">{fmtDate(r.started_at)}</td>
                                    <td className="mono">
                                        {r.ended_at ? (
                                            fmtDuration(new Date(r.ended_at).getTime() - new Date(r.started_at).getTime())
                                        ) : (
                                            <Tag intent="danger" minimal>
                                                en cours
                                            </Tag>
                                        )}
                                    </td>
                                    <td className="muted">{r.collectors.join(", ")}</td>
                                    <td className="mono">{r.annotation_count}</td>
                                    <td className="mono">{r.observation_count.toLocaleString("fr-FR")}</td>
                                    <td style={{ whiteSpace: "nowrap" }}>
                                        <Button minimal small icon="eye-open" onClick={() => setOpenId(r.id)} />
                                        <AnchorButton
                                            minimal
                                            small
                                            icon="download"
                                            href={`${getApiUrl()}/api/recordings/${r.id}/export.csv`}
                                        />
                                        <Button
                                            minimal
                                            small
                                            icon="trash"
                                            intent="danger"
                                            disabled={!r.ended_at}
                                            onClick={() => setToDelete(r)}
                                        />
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </HTMLTable>
                )}
            </section>

            <Drawer
                isOpen={open != null}
                onClose={() => setOpenId(null)}
                title={open?.name}
                icon="database"
                size={DrawerSize.SMALL}
            >
                {open && <RecordingDetail rec={open} onSaveNotes={(notes) => patch.mutate({ id: open.id, notes })} />}
            </Drawer>

            <Alert
                isOpen={toDelete != null}
                intent="danger"
                icon="trash"
                confirmButtonText="Supprimer"
                cancelButtonText="Annuler"
                onCancel={() => setToDelete(null)}
                onConfirm={() => {
                    if (toDelete) del.mutate(toDelete.id);
                    setToDelete(null);
                }}
            >
                Supprimer « {toDelete?.name} » et ses {toDelete?.observation_count} observations ?
            </Alert>
        </>
    );
}

function RecordingDetail({ rec, onSaveNotes }: { rec: Recording; onSaveNotes: (n: string) => void }) {
    const annQ = useQuery({
        queryKey: ["annotations", rec.id],
        queryFn: () => api<Annotation[]>(`/api/recordings/${rec.id}/annotations`),
    });
    const [notes, setNotes] = useState(rec.notes ?? "");
    useEffect(() => setNotes(rec.notes ?? ""), [rec.id, rec.notes]);
    const t0 = new Date(rec.started_at).getTime();
    return (
        <div style={{ padding: 16, overflow: "auto" }}>
            <p className="muted">
                {fmtDate(rec.started_at)} → {rec.ended_at ? fmtDate(rec.ended_at) : "en cours"}
                <br />
                Drone : {rec.drone ? `${rec.drone.name}${rec.drone.mac ? ` (${rec.drone.mac})` : ""}` : "—"}
            </p>
            <FormGroup label="Notes">
                <TextArea fill rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} />
            </FormGroup>
            <Button text="Enregistrer les notes" onClick={() => onSaveNotes(notes)} disabled={notes === (rec.notes ?? "")} />
            <h4 className="pu6-heading-xs" style={{ marginTop: 24 }}>
                Annotations
            </h4>
            <ul className="timeline" style={{ maxHeight: "none" }}>
                {annQ.data?.map((a) => {
                    const t = new Date(a.ts).getTime();
                    return (
                        <li key={a.id}>
                            <span className="mono muted">{fmtTime(t)}</span>
                            <span className="mono">T+{fmtDuration(t - t0)}</span>
                            <span>{annotationText(a.label)}</span>
                            {a.note && <span className="muted">— {a.note}</span>}
                        </li>
                    );
                })}
                {annQ.data?.length === 0 && <li className="muted">Aucune annotation</li>}
            </ul>
        </div>
    );
}
