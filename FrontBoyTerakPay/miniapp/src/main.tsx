import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "@/app/App";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { isPublicRoute, PublicApp } from "@/public/PublicApp";
import { initScript } from "@/shared/lib/script";
import { initializeTelegram } from "@/shared/telegram/webapp";
import "@/styles/index.css";

initializeTelegram();
initScript();

const container = document.getElementById("root");
if (!container) throw new Error("#root topilmadi");

/*
 * Ikkita kirish yo'li bitta bundle'da:
 *
 *   /app/…            — Mini App: Telegram ichida initData bilan, brauzerda
 *                       (app.boyterak.uz/app/) telefon + parol bilan kirish;
 *   /pay/… /payment/… — OCHIQ sahifalar (QR va to'lov natijasi).
 *
 * Ochiq sahifalar `AuthProvider` dan TASHQARIDA render qilinadi: ular
 * Telegram tashqarisida, oddiy brauzerda ham ochilishi kerak. Auth oqimini
 * u yerda ishga tushirish kirish oynasini chiqarardi va to'lovdan qaytgan
 * foydalanuvchi natijani ko'rmasdi.
 */
createRoot(container).render(
  <StrictMode>
    {isPublicRoute(window.location.pathname) ? (
      <PublicApp />
    ) : (
      /* Mini App `/app/` ostida joylashgan */
      <BrowserRouter basename="/app">
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    )}
  </StrictMode>,
);
