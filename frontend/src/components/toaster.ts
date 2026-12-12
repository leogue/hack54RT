import { OverlayToaster, Position, type Toaster } from "@proteus-uikit/core";

let toaster: Promise<Toaster> | null = null;
function get() {
    toaster ??= OverlayToaster.create({ position: Position.BOTTOM_RIGHT });
    return toaster;
}

export const notifyError = (e: unknown) =>
    get().then((t) => t.show({ intent: "danger", icon: "error", message: e instanceof Error ? e.message : String(e) }));
export const notifyOk = (message: string) => get().then((t) => t.show({ intent: "success", icon: "tick", message }));
