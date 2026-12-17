import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CashConfirmationDetailPage } from "../pages/CashConfirmationDetailPage";

// Sarlavha pattachi kontekstiga bog'liq — bu test uchun ahamiyatsiz.
vi.mock("@/features/collector/components/CollectorHeader", () => ({ CollectorHeader: () => null }));

const ID = "0b9f2a4c-1d2e-4f3a-9b8c-7d6e5f4a3b2c";
const declaration = {
  public_id: ID, status: "WAITING_COLLECTOR_CONFIRMATION", amount_tiyin: 5_000_000,
  market_place_code: "A-024", tenant_name: "Ali Valiyev", declared_by: "Ali Valiyev",
  declared_at: "2026-09-21T09:00:00Z", source: "SELLER", rejection_note: "",
};

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

// Telegram «ILOVADA KO'RISH» -> /app/collector/cash-confirmations/<uuid> (basename /app).
function renderDeepLink() {
  return render(
    <MemoryRouter initialEntries={[`/collector/cash-confirmations/${ID}`]}>
      <Routes>
        <Route path="/collector/cash-confirmations/:publicId" element={<CashConfirmationDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Naqd e'loni deep link", () => {
  let calls: Array<{ url: string; method: string }>;
  beforeEach(() => { calls = []; });
  afterEach(() => vi.unstubAllGlobals());

  it("tafsilotni ochadi va tasdiqlash tugmalarini ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), method: init?.method ?? "GET" });
      if (init?.method === "POST") return json({ ...declaration, status: "COLLECTOR_CONFIRMED" });
      return json(declaration);
    }));
    renderDeepLink();
    expect(await screen.findByText("A-024")).toBeInTheDocument();
    expect(calls[0].url).toContain(`/collector/cash-confirmations/${ID}/`);
    expect(screen.getByRole("button", { name: "Qabul qildim" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Olmadim" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Qabul qildim" }));
    const confirmButtons = await screen.findAllByRole("button", { name: /qabul/i });
    await userEvent.click(confirmButtons[confirmButtons.length - 1]);
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url.endsWith(`/cash-confirmations/${ID}/confirm/`))).toBe(true));
  });

  it("begona yoki mavjud bo'lmagan e'lon — topilmadi holati", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json({ error: { code: "not_found", message: "Topilmadi" } }, 404)));
    renderDeepLink();
    expect(await screen.findByText("E'lon topilmadi")).toBeInTheDocument();
  });
});
