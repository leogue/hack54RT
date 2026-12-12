import { createRootRoute, createRoute, createRouter, redirect } from "@tanstack/react-router";
import { DataLayout } from "./components/DataLayout";
import { Layout } from "./components/Layout";
import { DronesPage } from "./routes/drones";
import { RecordPage } from "./routes/record";
import { RecordingsPage } from "./routes/recordings";

const rootRoute = createRootRoute({ component: Layout });

/** Ancienne URL -> nouvelle (garde les vieux liens / favoris valides). */
const redirectRoute = (path: string, to: "/data/record" | "/data/recordings" | "/data/drones") =>
    createRoute({
        getParentRoute: () => rootRoute,
        path,
        beforeLoad: () => {
            throw redirect({ to });
        },
    });

const dataRoute = createRoute({ getParentRoute: () => rootRoute, path: "/data", component: DataLayout });
const dataIndexRoute = createRoute({
    getParentRoute: () => dataRoute,
    path: "/",
    beforeLoad: () => {
        throw redirect({ to: "/data/record" });
    },
});
const recordRoute = createRoute({ getParentRoute: () => dataRoute, path: "/record", component: RecordPage });
const recordingsRoute = createRoute({ getParentRoute: () => dataRoute, path: "/recordings", component: RecordingsPage });
const dronesRoute = createRoute({ getParentRoute: () => dataRoute, path: "/drones", component: DronesPage });

const routeTree = rootRoute.addChildren([
    redirectRoute("/", "/data/record"),
    redirectRoute("/record", "/data/record"),
    redirectRoute("/recordings", "/data/recordings"),
    redirectRoute("/drones", "/data/drones"),
    dataRoute.addChildren([dataIndexRoute, recordRoute, recordingsRoute, dronesRoute]),
]);

export const router = createRouter({ routeTree });

declare module "@tanstack/react-router" {
    interface Register {
        router: typeof router;
    }
}
