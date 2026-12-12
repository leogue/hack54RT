import { Alert, Button, EditableText, FormGroup, HTMLTable, InputGroup } from "@proteus-uikit/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Empty } from "../components/Empty";
import { notifyError } from "../components/toaster";
import { api, type Drone } from "../lib/api";

const EMPTY = { name: "", model: "", mac: "", notes: "" };

export function DronesPage() {
    const qc = useQueryClient();
    const dronesQ = useQuery({ queryKey: ["drones"], queryFn: () => api<Drone[]>("/api/drones") });
    const [form, setForm] = useState(EMPTY);
    const [toDelete, setToDelete] = useState<Drone | null>(null);
    const refresh = () => qc.invalidateQueries({ queryKey: ["drones"] });

    const create = useMutation({
        mutationFn: () =>
            api<Drone>("/api/drones", {
                method: "POST",
                json: {
                    name: form.name,
                    model: form.model || null,
                    mac: form.mac ? form.mac.toLowerCase() : null,
                    notes: form.notes || null,
                },
            }),
        onSuccess: () => {
            setForm(EMPTY);
            refresh();
        },
        onError: notifyError,
    });
    const patch = useMutation({
        mutationFn: ({ id, ...body }: Partial<Drone> & { id: number }) =>
            api(`/api/drones/${id}`, { method: "PATCH", json: body }),
        onSuccess: refresh,
        onError: notifyError,
    });
    const del = useMutation({
        mutationFn: (id: number) => api(`/api/drones/${id}`, { method: "DELETE" }),
        onSuccess: refresh,
        onError: notifyError,
    });

    const field = (k: keyof typeof EMPTY) => ({
        value: form[k],
        onValueChange: (v: string) => setForm((f) => ({ ...f, [k]: v })),
    });
    const editable = (d: Drone, k: "name" | "model" | "mac" | "notes", mono = false) => (
        <EditableText
            className={mono ? "mono" : undefined}
            defaultValue={d[k] ?? ""}
            placeholder="—"
            onConfirm={(v) => v !== (d[k] ?? "") && patch.mutate({ id: d.id, [k]: v || (k === "name" ? d.name : null) })}
        />
    );

    return (
        <>
            <div className="page-header">
                <h1 className="pu6-title-md">Drones de référence</h1>
            </div>
            <div className="grid grid-record">
                <section className="panel">
                    <h3 className="panel-title pu6-heading-xs">Ajouter un drone</h3>
                    <FormGroup label="Nom" labelInfo="(requis)">
                        <InputGroup placeholder="ex : Tello #1" {...field("name")} />
                    </FormGroup>
                    <FormGroup label="Modèle">
                        <InputGroup placeholder="ex : DJI Tello, Mavic 3, FPV 5''" {...field("model")} />
                    </FormGroup>
                    <FormGroup label="MAC Wi-Fi" helperText="Si connue : mise en évidence dans le live">
                        <InputGroup className="mono" placeholder="60:60:1f:xx:xx:xx" {...field("mac")} />
                    </FormGroup>
                    <FormGroup label="Notes">
                        <InputGroup placeholder="radio, fréquences, télépilote…" {...field("notes")} />
                    </FormGroup>
                    <Button
                        intent="primary"
                        icon="add"
                        text="Ajouter"
                        disabled={!form.name.trim()}
                        loading={create.isPending}
                        onClick={() => create.mutate()}
                    />
                </section>
                <section className="panel">
                    {!dronesQ.data?.length ? (
                        <Empty title="Aucun drone" description="Ajoutez les drones du 54e RT." />
                    ) : (
                        <HTMLTable compact striped style={{ width: "100%" }}>
                            <thead>
                                <tr>
                                    <th>Nom</th>
                                    <th>Modèle</th>
                                    <th>MAC</th>
                                    <th>Notes</th>
                                    <th />
                                </tr>
                            </thead>
                            <tbody>
                                {dronesQ.data.map((d) => (
                                    <tr key={d.id}>
                                        <td>{editable(d, "name")}</td>
                                        <td>{editable(d, "model")}</td>
                                        <td>{editable(d, "mac", true)}</td>
                                        <td>{editable(d, "notes")}</td>
                                        <td>
                                            <Button
                                                minimal
                                                small
                                                icon="trash"
                                                intent="danger"
                                                onClick={() => setToDelete(d)}
                                            />
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </HTMLTable>
                    )}
                </section>
            </div>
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
                Supprimer le drone « {toDelete?.name} » ? Les enregistrements liés seront conservés (sans drone).
            </Alert>
        </>
    );
}
