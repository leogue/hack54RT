import "@proteus-uikit/core/lib/css/proteus.css";
import "@proteus-uikit/icons/lib/css/proteus-icons.css";
import "./styles.css";

import { ProteusProvider } from "@proteus-uikit/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import React from "react";
import ReactDOM from "react-dom/client";
import { startLive } from "./lib/live";
import { router } from "./router";

const queryClient = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } } });
startLive();

ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
        <ProteusProvider>
            <QueryClientProvider client={queryClient}>
                <RouterProvider router={router} />
            </QueryClientProvider>
        </ProteusProvider>
    </React.StrictMode>,
);
