import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SellerTicketPage } from "../pages/TicketDetailPage";

vi.mock("@/features/seller/SellerContext", () => ({
  useSeller: () => ({ unread: 0, me: { user: { full_name: "Hayotbek Ismoilov" } }, shops: [], contract: "c-1" }),
}));

const msg = (id: string, role: string, body: string, at: string, label = "") =>
  ({ public_id: id, author_role: role, author_label: label, body, created_at: at });

const ticket = (overrides: object = {}) => ({
  public_id: "t-1", reference: "REQ-1002", category: "MARKET_PLACE", subject: "Savdo joyi bo'yicha", status: "ANSWERED",
  market_place_code: "A-001", created_at: "2026-09-16T15:11:00Z", is_open: true,
  messages: [
    msg("m1", "SELLER", "Salom", "2026-09-16T15:11:00Z"),
    msg("m2", "SELLER", "Yordam kerak", "2026-09-16T15:12:00Z"),
    msg("m3", "ADMIN", "Ishingiz hal qilindi", "2026-09-16T15:20:00Z", "Bosh administrator"),
    msg("m4", "ADMIN", "Yana savol bo'lsa yozing", "2026-09-17T09:00:00Z", "Bosh administrator"),
  ],
  ...overrides,
});

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

function renderChat() {
  return render(
    <MemoryRouter initialEntries={["/seller/support/t-1"]}>
      <Routes><Route path="/seller/support/:publicId" element={<SellerTicketPage />} /></Routes>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("Murojaat yozishmasi — yangi chat dizayni", () => {
  it("kun ajratgichi, guruhlangan xabarlar, muallif faqat guruh boshida", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(ticket())));
    renderChat();
    const log = await screen.findByRole("log", { name: "Xabarlar yozishmasi" });
    expect(within(log).getByText("16 sentabr")).toBeInTheDocument();
    expect(within(log).getByText("17 sentabr")).toBeInTheDocument();
    // m3 va m4 turli kunda — muallif har ikkala guruh boshida.
    expect(within(log).getAllByText("Bosh administrator", { selector: ".tc-author" })).toHaveLength(2);
    const rows = log.querySelectorAll(".tc-row");
    expect(rows[0].className).toContain("is-mine");
    expect(rows[0].className).toContain("is-first");
    expect(rows[0].className).not.toContain("is-last");
    expect(rows[1].className).toContain("is-last");
    expect(screen.getByText("Javob berildi")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Savdo joyi bo'yicha" })).toBeInTheDocument();
  });

  it("yuborish: bo'sh matnda tugma o'chiq, yuborgach maydon tozalanadi", async () => {
    const posts: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return json({ public_id: "m5" }, 201);
      }
      return json(ticket());
    }));
    renderChat();
    const send = await screen.findByRole("button", { name: "Yuborish" });
    expect(send).toBeDisabled();
    const box = screen.getByRole("textbox", { name: "Javob xabari" });
    await userEvent.type(box, "  Rahmat  ");
    await userEvent.click(send);
    expect(posts).toEqual([{ body: "Rahmat" }]);
    expect(box).toHaveValue("");
  });

  it("fokusda pastki menyu yashiriladi (kb-open), Enter — yuboradi", async () => {
    const posts: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return json({ public_id: "m5" }, 201);
      }
      return json(ticket());
    }));
    const { unmount } = renderChat();
    const box = await screen.findByRole("textbox", { name: "Javob xabari" });
    await userEvent.click(box);
    expect(document.documentElement.classList.contains("kb-open")).toBe(true);
    await userEvent.type(box, "Salom{Enter}");
    expect(posts).toEqual([{ body: "Salom" }]);
    await act(async () => box.blur());
    expect(document.documentElement.classList.contains("kb-open")).toBe(false);
    await userEvent.click(box);
    unmount();
    expect(document.documentElement.classList.contains("kb-open")).toBe(false);
  });

  it("yopilgan murojaat — yozish maydoni yo'q", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(ticket({ is_open: false, status: "CLOSED" }))));
    renderChat();
    expect(await screen.findByText(/Murojaat yopilgan/)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.getByText("Yopilgan")).toBeInTheDocument();
  });
});
