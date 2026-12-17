import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { KassirBankDepositsPage } from "@/features/kassir/CashboxPages";
import { KassirHandoversPage } from "@/features/kassir/HandoverPages";
import { KassirLayout } from "@/features/kassir/KassirLayout";

const auth = vi.hoisted(() => ({ roles: ["CASHIER"] as string[] }));
vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({
    hasRole: (...r: string[]) => r.some((x) => auth.roles.includes(x)),
    can: () => true,
    session: { user: { full_name: "Kassir Aliyev" } },
    logout: vi.fn(),
  }),
}));

const handover = {
  public_id: "h1", reference: "HO-000123", status: "PENDING", amount_tiyin: 100_000_000, counted_amount_tiyin: null,
  mismatch_tiyin: null, collector_name: "Javlon Karimov", collector_phone_masked: "+998 ** *** 21", sector_name: "A sektor",
  market_name: "Boyterak", payment_count: 3, business_date: "2026-09-21", created_at: "2026-09-21T08:00:00Z",
  confirmed_at: null, disputed_at: null, cashier_name: null, dispute_note: "", note: "",
};

let posts: Array<{ url: string; body: Record<string, unknown> }>;
function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}
beforeEach(() => {
  posts = [];
  auth.roles = ["CASHIER"];
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (init?.method === "POST") {
      posts.push({ url, body: JSON.parse(String(init.body || "{}")) });
      return json({ ...handover, status: "CONFIRMED" });
    }
    if (url.includes("/cashier/handovers/")) return json({ count: 1, next: null, previous: null, results: [handover] });
    if (url.includes("/cashier/bank-deposits/")) return json({ count: 0, next: null, previous: null, results: [], balance_tiyin: 50_000_000 });
    if (url.includes("/cashier/dashboard/")) return json({ pending: { count: 1 }, disputed: { count: 0 }, unread_notifications: 0 });
    return json({ count: 0, results: [] });
  }));
});

function renderAt(path: string, element: JSX.Element) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes><Route path="/kassir" element={<KassirLayout />}><Route path="*" element={element} /><Route index element={element} /></Route></Routes>
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe("Kassir paneli", () => {
  it("kassir bo'lmagan foydalanuvchi ruxsat yo'q holatini ko'radi", () => {
    auth.roles = ["FINANCE_ADMIN"];
    renderAt("/kassir", <p>ichki</p>);
    expect(screen.getByText("Kassir paneli faqat kassirlar uchun")).toBeInTheDocument();
    expect(screen.queryByText("ichki")).not.toBeInTheDocument();
  });

  it("qabul qilish: modalda pattachi va summa, izoh bilan /accept/ ga yuboradi", async () => {
    renderAt("/kassir/handovers", <KassirHandoversPage />);
    await userEvent.click(await screen.findByRole("button", { name: "HO-000123 ni qabul qilish" }));
    const dialog = await screen.findByRole("dialog", { name: "Topshiriqni qabul qilish" });
    expect(within(dialog).getByText("Javlon Karimov")).toBeInTheDocument();
    expect(within(dialog).getByText(/1 000 000/)).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText(/Izoh/), "Sanab olindi");
    await userEvent.click(within(dialog).getByRole("button", { name: "Qabul qilish" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].url).toContain("/cashier/handovers/h1/accept/");
    expect(posts[0].body).toEqual({ cashier_note: "Sanab olindi" });
    expect(await screen.findByText(/HO-000123 qabul qilindi/)).toBeInTheDocument();
  });

  it("nizo: sabab va izoh majburiy, farq avtomatik, summa tiyinda yuboriladi", async () => {
    renderAt("/kassir/handovers", <KassirHandoversPage />);
    await userEvent.click(await screen.findByRole("button", { name: "HO-000123 bo'yicha nizo ochish" }));
    const dialog = await screen.findByRole("dialog", { name: "Nizo ochish" });
    const submit = within(dialog).getByRole("button", { name: "Nizo ochish" });
    await userEvent.type(within(dialog).getByLabelText(/Haqiqatda sanalgan summa/), "950000");
    expect(within(dialog).getByText(/−50 000/)).toBeInTheDocument();
    expect(submit).toBeDisabled();
    await userEvent.selectOptions(within(dialog).getByLabelText(/Nizo sababi/), "AMOUNT_MISMATCH");
    expect(submit).toBeDisabled();
    await userEvent.type(within(dialog).getByLabelText(/^Izoh/), "50 ming kam");
    await userEvent.click(submit);
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].url).toContain("/cashier/handovers/h1/dispute/");
    expect(posts[0].body).toEqual({ counted_amount_tiyin: 95_000_000, reason: "AMOUNT_MISMATCH", note: "50 ming kam" });
  });

  it("bankka topshirish: kassa qoldig'idan oshsa yuborilmaydi", async () => {
    renderAt("/kassir/bank-deposits", <KassirBankDepositsPage />);
    await screen.findByText(/Kassada: 500 000/);
    await userEvent.type(screen.getByLabelText(/Summa \(so'm\)/), "600000");
    await userEvent.type(screen.getByLabelText(/Hujjat/), "PKO-1");
    await userEvent.type(screen.getByLabelText(/Kimga topshirildi/), "Xalq banki");
    expect(screen.getByText(/undan ko'p topshirib bo'lmaydi/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /topshirish/i })).toBeDisabled();
    await userEvent.clear(screen.getByLabelText(/Summa \(so'm\)/));
    await userEvent.type(screen.getByLabelText(/Summa \(so'm\)/), "400000");
    await userEvent.click(screen.getByRole("button", { name: /400 000.*topshirish/ }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].body).toMatchObject({ amount_tiyin: 40_000_000, document_reference: "PKO-1", recipient: "Xalq banki" });
    expect(typeof posts[0].body.idempotency_key).toBe("string");
  });
});
