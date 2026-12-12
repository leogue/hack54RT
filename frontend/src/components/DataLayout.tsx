import { Tab, Tabs } from "@proteus-uikit/core";
import { Outlet, useNavigate, useRouterState } from "@tanstack/react-router";
import { useLive } from "../lib/live";

const TABS = [
    { id: "/data/record", label: "Record" },
    { id: "/data/recordings", label: "Enregistrements" },
    { id: "/data/drones", label: "Drones" },
] as const;

type TabPath = (typeof TABS)[number]["id"];

/** Page « Données » : onglets Record / Enregistrements / Drones (l'onglet actif est dans l'URL). */
export function DataLayout() {
    const navigate = useNavigate();
    const path = useRouterState({ select: (s) => s.location.pathname });
    const live = useLive();
    const recording = live.status?.recording_id != null;
    const active = TABS.find((t) => path === t.id || path.startsWith(`${t.id}/`))?.id ?? TABS[0].id;

    return (
        <>
            <div className="data-tabs">
                <Tabs id="data-tabs" large selectedTabId={active} onChange={(id) => navigate({ to: id as TabPath })}>
                    {TABS.map((t) => (
                        <Tab
                            key={t.id}
                            id={t.id}
                            title={
                                <span className="data-tab-title">
                                    {t.label}
                                    {t.id === "/data/record" && recording && <span className="tab-rec-dot" />}
                                </span>
                            }
                        />
                    ))}
                </Tabs>
            </div>
            <Outlet />
        </>
    );
}
