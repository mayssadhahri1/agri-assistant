import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";
import { FournisseurAuth } from "./lib/auth";
import { FournisseurLangue } from "./lib/i18n";
import { FournisseurTheme } from "./lib/theme";

const client = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 15_000 } },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <FournisseurLangue>
        <FournisseurTheme>
          <FournisseurAuth>
            <BrowserRouter>
              <App />
            </BrowserRouter>
          </FournisseurAuth>
        </FournisseurTheme>
      </FournisseurLangue>
    </QueryClientProvider>
  </StrictMode>,
);
