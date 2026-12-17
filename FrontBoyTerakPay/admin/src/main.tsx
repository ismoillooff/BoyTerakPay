import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "@/app/App";
import { ToastProvider } from "@/components/Toast";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { LookupsProvider } from "@/lib/lookups";
import "@/styles/index.css";

const container = document.getElementById("root");
if (!container) throw new Error("#root topilmadi");

createRoot(container).render(
  <StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <LookupsProvider>
            <App />
          </LookupsProvider>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
