import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CashDeclareSheet } from "../components/CashDeclareSheet";
import { SellerCashDeclarationsPage } from "../pages/CashDeclarationsPage";
import { Sheet } from "@/shared/ui/sheet";
import { Toaster } from "@/shared/ui/toast";

vi.mock("@/features/seller/SellerContext", () => ({
  useSeller: () => ({ contract: "c-1", shop: { market_place_code: "A-001", collector: { full_name: "Hayotbek Patta" } } }),
}));
vi.mock("@/features/seller/components/SellerShell", () => ({
  Page: ({ title, children }: { title: string; children: React.ReactNode }) => <main><h1>{title}</h1>{children}</main>,
  Stack: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const debt = { today_due_tiyin: 5_000_000, total_due_tiyin: 29_600_000, previous_debt_tiyin: 24_600_000 } as never;
const row = (status: string, extra: object = {}) => ({
  public_id: `id-${status}`, status, amount_tiyin: 5_000_000, market_place_code: "A-001", collector_name: "Hayotbek Patta",
  declared_at: "2026-09-21T10:00:00Z", resolved_at: null, rejection_reason: "", ...extra,
});
function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}
const list = (pending: object[], results: object[] = pending) =>
  ({ count: results.length, next: null, previous: null, results, summary: { pending_count: pending.length, pending_amount_tiyin: 5_000_000 * pending.length, pending } });

function renderSheet() {
  return render(
    <MemoryRouter>
      <Toaster />
      <CashDeclareSheet open onClose={() => undefined} debt={debt} onDeclared={() => undefined} />
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("Kutilayotgan va tasdiqlangan so'rovlar adashmaydi", () => {
  it("tasdiqlangan so'rov «Oxirgi ko'rib chiqilganlar» da «Tasdiqlandi» bo'lib chiqadi", async () => {
    const body = list([row("WAITING_COLLECTOR_CONFIRMATION")]);
    (body.summary as Record<string, unknown>).recent_resolved = [row("COLLECTOR_CONFIRMED")];
    vi.stubGlobal("fetch", vi.fn(() => json(body)));
    renderSheet();
    const dialog = await screen.findByRole("dialog", { name: "So'rov yuborildi" });
    const rows = within(dialog).getAllByTestId("cash-request-row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("Kutilmoqda")).toBeInTheDocument();
    expect(within(dialog).getByText("Oxirgi ko'rib chiqilganlar")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Tasdiqlandi")).toBeInTheDocument();
    expect(within(rows[1]).queryByText("So'rovni qaytarib olish")).not.toBeInTheDocument();
  });

  it("kutilayotgan so'rovni ikki bosqichda qaytarib oladi", async () => {
    const posts: string[] = [];
    let pending = [row("WAITING_COLLECTOR_CONFIRMATION")];
    vi.stubGlobal("fetch", vi.fn((url: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        posts.push(String(url));
        pending = [];
        return json(row("CANCELLED"));
      }
      return json(list(pending));
    }));
    renderSheet();
    const dialog = await screen.findByRole("dialog", { name: "So'rov yuborildi" });
    await userEvent.click(within(dialog).getByRole("button", { name: "So'rovni qaytarib olish" }));
    expect(posts).toHaveLength(0);
    await userEvent.click(within(dialog).getByRole("button", { name: "Ha, qaytarib olish" }));
    expect(await screen.findByText("So'rov qaytarib olindi.")).toBeInTheDocument();
    expect(posts).toEqual([expect.stringContaining("/cash-declarations/id-WAITING_COLLECTOR_CONFIRMATION/cancel/")]);
    // Kutilayotgan qolmadi — forma qaytadi.
    expect(await screen.findByRole("button", { name: "Naqd berdim" })).toBeInTheDocument();
  });
});

describe("Naqd berdim — takroriy so'rovga yo'l yo'q", () => {
  it("yuboradi, «Yuborilmoqda...» ko'rsatadi, toast chiqaradi", async () => {
    let release: (value: Response) => void = () => undefined;
    const posts: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return new Promise<Response>((resolve) => { release = resolve; });
      }
      return json(list([]));
    }));
    renderSheet();
    const submit = await screen.findByRole("button", { name: "Naqd berdim" });
    await userEvent.click(submit);
    expect(await screen.findByRole("button", { name: /Yuborilmoqda\.\.\./ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: /Yuborilmoqda\.\.\./ })); // ikkinchi bosish — e'tiborsiz
    release(new Response(JSON.stringify(row("WAITING_COLLECTOR_CONFIRMATION")), { status: 201, headers: { "Content-Type": "application/json" } }));
    expect(await screen.findByText("So'rov pattachiga yuborildi.")).toBeInTheDocument();
    expect(posts).toHaveLength(1);
    expect(posts[0]).toMatchObject({ amount_tiyin: 5_000_000, contract: "c-1" });
  });

  it("kutilayotgan so'rov bor bo'lsa — forma emas, «So'rov yuborildi» va ogohlantirish", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(list([row("WAITING_COLLECTOR_CONFIRMATION")]))));
    renderSheet();
    const dialog = await screen.findByRole("dialog", { name: "So'rov yuborildi" });
    expect(within(dialog).getByText("Avval yuborilgan naqd so'rovingiz pattachi tomonidan ko'rib chiqilmoqda.")).toBeInTheDocument();
    expect(within(dialog).getByText("Kutilmoqda")).toBeInTheDocument();
    expect(within(dialog).getByText("Jami 1 ta so'rov kutilmoqda")).toBeInTheDocument();
    expect(within(dialog).getByText(/Pattachi: Hayotbek Patta/)).toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Naqd berdim" })).not.toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "So'rovlarim" })).toHaveAttribute("href", "/seller/payments/cash-declarations");
    expect(within(dialog).getByRole("button", { name: "Naqd to'ladim" })).toBeInTheDocument();
  });

  it("«Naqd to'ladim» — summa formasi, qo'shimcha so'rov belgisi bilan yuboriladi", async () => {
    const posts: Array<Record<string, unknown>> = [];
    vi.stubGlobal("fetch", vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return json(row("WAITING_COLLECTOR_CONFIRMATION"), 201);
      }
      return json(list([row("WAITING_COLLECTOR_CONFIRMATION")]));
    }));
    renderSheet();
    await userEvent.click(await screen.findByRole("button", { name: "Naqd to'ladim" }));
    expect(await screen.findByText(/Avvalgi 1 ta so'rovingiz hali pattachi tasdig'ini kutmoqda/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Boshqa summa" }));
    await userEvent.type(screen.getByLabelText("Summa (so'm)"), "20000");
    await userEvent.click(screen.getByRole("button", { name: "Naqd berdim" }));
    expect(await screen.findByText("So'rov pattachiga yuborildi.")).toBeInTheDocument();
    expect(posts).toHaveLength(1);
    expect(posts[0]).toMatchObject({ amount_tiyin: 2_000_000, additional: true });
  });

  it("server 409 qaytarsa (boshqa qurilmadan yuborilgan) — holat API'dan yangilanadi", async () => {
    let pending = false;
    vi.stubGlobal("fetch", vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        pending = true;
        return json({ error: { code: "cash_declaration_pending", message: "Avval yuborilgan naqd so'rovingiz pattachi tomonidan ko'rib chiqilmoqda." } }, 409);
      }
      return json(list(pending ? [row("WAITING_COLLECTOR_CONFIRMATION")] : []));
    }));
    renderSheet();
    await userEvent.click(await screen.findByRole("button", { name: "Naqd berdim" }));
    expect(await screen.findByRole("dialog", { name: "So'rov yuborildi" })).toBeInTheDocument();
  });

  it("yuborilgach ota sahifa qarzni qayta yuklasa ham — «kutilmoqda» ekrani qoladi, forma qaytmaydi", async () => {
    let pending: object[] = [];
    vi.stubGlobal("fetch", vi.fn((_: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        pending = [row("WAITING_COLLECTOR_CONFIRMATION")];
        return json(pending[0], 201);
      }
      return json(list(pending));
    }));
    const view = (d: typeof debt) => (
      <MemoryRouter>
        <Toaster />
        <CashDeclareSheet open onClose={() => undefined} debt={d} onDeclared={() => undefined} />
      </MemoryRouter>
    );
    const { rerender } = render(view(debt));
    await userEvent.click(await screen.findByRole("button", { name: "Naqd berdim" }));
    expect(await screen.findByRole("dialog", { name: "Pattachi tasdig'i kutilmoqda" })).toBeInTheDocument();
    // HomePage `onDeclared` da dashboard'ni qayta yuklaydi — `debt` YANGI obyekt.
    rerender(view({ ...(debt as object) } as never));
    expect(screen.getByRole("dialog", { name: "Pattachi tasdig'i kutilmoqda" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Naqd berdim" })).not.toBeInTheDocument();
  });

  it("qayta ochilganda eski nusxa (pending=0) bilan forma chiqmaydi — server javobi kutiladi", async () => {
    // Oyna avval «kutilayotgan yo'q» holatida ochilib yopilgan; so'ng so'rov
    // boshqa qurilmadan yuborilgan. Qayta ochilgandagi GET sekin: shu
    // oraliqda eski nusxa «Naqd berdim» tugmasini faol ko'rsatmasligi kerak.
    let pending: object[] = [];
    let releaseGet: (() => void) | null = null;
    let slowGets = false;
    vi.stubGlobal("fetch", vi.fn(() => {
      const body = list(pending);
      if (!slowGets) return json(body);
      return new Promise<Response>((resolve) => {
        releaseGet = () => resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
      });
    }));
    const view = (open: boolean) => (
      <MemoryRouter>
        <Toaster />
        <CashDeclareSheet open={open} onClose={() => undefined} debt={debt} onDeclared={() => undefined} />
      </MemoryRouter>
    );
    const { rerender } = render(view(true));
    expect(await screen.findByRole("button", { name: "Naqd berdim" })).toBeEnabled();

    rerender(view(false));
    pending = [row("WAITING_COLLECTOR_CONFIRMATION")];
    slowGets = true;
    rerender(view(true));
    // Server javobi kelguncha — faqat skeleton, yuborish tugmasi YO'Q.
    expect(screen.getByRole("dialog", { name: "Naqd berdim" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Naqd berdim" })).not.toBeInTheDocument();
    await vi.waitFor(() => expect(releaseGet).not.toBeNull());
    releaseGet!();
    expect(await screen.findByRole("dialog", { name: "So'rov yuborildi" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Naqd berdim" })).not.toBeInTheDocument();
  });
});

describe("Naqd so'rovlarim", () => {
  it("holat, rang va bekor qilish sababini ko'rsatadi", async () => {
    vi.stubGlobal("fetch", vi.fn(() => json(list([], [
      row("WAITING_COLLECTOR_CONFIRMATION"),
      row("COLLECTOR_CONFIRMED"),
      row("DISPUTED", { rejection_reason: "WRONG_AMOUNT", rejection_reason_label: "Noto'g'ri summa", rejection_note: "Kam edi" }),
    ]))));
    render(<MemoryRouter><SellerCashDeclarationsPage /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Naqd so'rovlarim" })).toBeInTheDocument();
    const pendingChip = await screen.findByText("Kutilmoqda", { selector: "span" });
    expect(pendingChip.className).toContain("--color-partial");
    expect(screen.getByText("Tasdiqlandi", { selector: "span" }).className).toContain("--color-paid");
    expect(screen.getByText("Bekor qilindi", { selector: "span" }).className).toContain("--color-unpaid");
    expect(screen.getByText("Sabab: Noto'g'ri summa")).toBeInTheDocument();
    expect(screen.getByText("Kam edi")).toBeInTheDocument();
    expect(screen.getAllByText(/Pattachi: Hayotbek Patta/).length).toBe(3);
  });
});

describe("Pastki menyu va sheet qatlamlari", () => {
  it("sheet menyudan yuqorida, tugma iOS safe-area bilan", () => {
    render(<Sheet open onClose={() => undefined} title="QR" footer={<button type="button">QR yaratish</button>}>x</Sheet>);
    const overlay = screen.getByRole("dialog", { name: "QR" }).parentElement!;
    expect(overlay.className).toContain("z-[var(--z-sheet)]");
    const footer = screen.getByRole("button", { name: "QR yaratish" }).parentElement!;
    expect(footer.getAttribute("style")).toContain("var(--safe-bottom)");
  });
});
