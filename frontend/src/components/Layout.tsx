import { Button, Dialog, DialogBody, DialogFooter, FormGroup, Icon, InputGroup, Tooltip } from "@proteus-uikit/core";
import type { IconName } from "@proteus-uikit/icons";
import { Link, Outlet } from "@tanstack/react-router";
import { useState } from "react";
import { getApiUrl, setApiUrl } from "../lib/api";
import { useLive } from "../lib/live";

const NAV: { to: "/record" | "/recordings" | "/drones"; icon: IconName; label: string }[] = [
    { to: "/record", icon: "record", label: "Record (live)" },
    { to: "/recordings", icon: "database", label: "Enregistrements" },
    { to: "/drones", icon: "drone", label: "Drones" },
];

const RAIL_TIP = { offset: { enabled: true, options: { offset: [0, 8] as [number, number] } } };

export function Layout() {
    const live = useLive();
    const [settingsOpen, setSettingsOpen] = useState(false);
    const recording = live.status?.recording_id != null;

    return (
        <div className="app">
            <nav className="rail">
                {NAV.map((n) => (
                    <Tooltip key={n.to} content={n.label} placement="right" compact minimal modifiers={RAIL_TIP}>
                        <Link to={n.to} className="rail-item" activeProps={{ className: "active" }}>
                            <Icon icon={n.icon} size={16} />
                            {n.to === "/record" && recording && <span className="rail-rec-dot" />}
                        </Link>
                    </Tooltip>
                ))}
                <div className="rail-spacer" />
                <Tooltip
                    content={live.connected ? `Backend connecté (${getApiUrl()})` : `Backend injoignable (${getApiUrl()})`}
                    placement="right"
                    compact
                    minimal
                    modifiers={RAIL_TIP}
                >
                    <span className={`conn-dot ${live.connected ? "ok" : "ko"}`} />
                </Tooltip>
                <Tooltip content="Réglages" placement="right" compact minimal modifiers={RAIL_TIP}>
                    <button className="rail-item" onClick={() => setSettingsOpen(true)}>
                        <Icon icon="cog" size={16} />
                    </button>
                </Tooltip>
            </nav>
            <main className="content">
                <Outlet />
            </main>
            <SettingsDialog isOpen={settingsOpen} onClose={() => setSettingsOpen(false)} />
        </div>
    );
}

function SettingsDialog({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
    const [url, setUrl] = useState(getApiUrl());
    return (
        <Dialog isOpen={isOpen} onClose={onClose} title="Réglages" icon="cog">
            <DialogBody>
                <FormGroup
                    label="URL du backend de capture"
                    helperText="Ex : http://raspberrypi.local:8000 ou http://192.168.1.42:8000"
                >
                    <InputGroup value={url} onValueChange={setUrl} leftIcon="link" />
                </FormGroup>
            </DialogBody>
            <DialogFooter
                actions={
                    <>
                        <Button text="Annuler" onClick={onClose} />
                        <Button intent="primary" text="Enregistrer" onClick={() => setApiUrl(url)} />
                    </>
                }
            />
        </Dialog>
    );
}
