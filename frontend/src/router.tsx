import { createRootRoute, createRoute, createRouter, redirect } from "@tanstack/react-router";
import { Layout } from "./components/Layout";
import { DronesPage } from "./routes/drones";
import { RecordPage } from "./routes/record";
import { RecordingsPage } from "./routes/recordings";

const rootRoute = createRootRoute({ component: Layout });

const indexRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/",
    beforeLoad: () => {
        throw redirect({ to: "/record" });
    },
});
const recordRoute = createRoute({ getParentRoute: () => rootRoute, path: "/record", component: RecordPage });
const recordingsRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/recordings",
    component: RecordingsPage,
});
const dronesRoute = createRoute({ getParentRoute: () => rootRoute, path: "/drones", component: DronesPage });

const routeTree = rootRoute.addChildren([indexRoute, recordRoute, recordingsRoute, dronesRoute]);

export const router = createRouter({ routeTree });

declare module "@tanstack/react-router" {
    interface Register {
        router: typeof router;
    }
}
