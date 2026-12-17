import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { Layout } from "@/app/Layout";
import { PlannedPage } from "@/app/PlannedPage";

const auth = vi.hoisted(() => ({
  can: vi.fn<(permission: string) => boolean>(() => true),
  hasRole: () => false,
  logout: vi.fn(),
  session: { user: { full_name: "Aziz", phone_normalized: "+998900000000" }, roles: ["SUPER_ADMIN"], permissions: [] },
}));
vi.mock("@/features/auth/AuthProvider", () => ({ useAuth: () => auth }));

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/collectors/:id" element={<p>Pattachi sahifasi</p>} />
          <Route path="*" element={<p>Topilmadi</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

function menu() {
  return screen.getAllByRole("navigation", { name: "Asosiy menyu" })[0];
}

describe("Layout", () => {
  beforeEach(() => {
    auth.can.mockImplementation(() => true);
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ count: 0, results: [] }), { headers: { "Content-Type": "application/json" } }))));
  });

  it("detal sahifada breadcrumbs: guruh › bo'lim › tafsilot", () => {
    renderAt("/collectors/abc");
    const crumbs = screen.getByRole("navigation", { name: "Joylashuv" });
    expect(within(crumbs).getByText("Odamlar")).toBeInTheDocument();
    expect(within(crumbs).getByRole("link", { name: "Pattachilar" })).toBeInTheDocument();
    expect(within(crumbs).getByText("Tafsilot")).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Pattachi sahifasi")).toBeInTheDocument();
  });

  it("PlannedPage: foydali holat, endpoint foydalanuvchiga ko'rinmaydi", () => {
    render(
      <MemoryRouter>
        <PlannedPage
          item={{
            to: "/x",
            label: "Yangi bo'lim",
            icon: "report",
            group: "finance",
            planned: { description: "Tavsif", capabilities: ["Imkoniyat"], alternatives: [{ label: "Hisobotlar", href: "/reports" }], endpoint: "GET /admin/x/" },
          }}
        />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: "Yangi bo'lim" })).toBeInTheDocument();
    expect(screen.getByText("Bo'lim tayyorlanmoqda")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Hisobotlar" })).toHaveAttribute("href", "/reports");
    expect(screen.queryByText(/\/admin\//)).not.toBeInTheDocument();
  });

  it("ruxsatsiz bo'limlar menyuda ko'rinmaydi", () => {
    auth.can.mockImplementation((p) => p !== "cashbox.view");
    renderAt("/collectors/abc");
    expect(within(menu()).queryByText("Kassirlar")).not.toBeInTheDocument();
    expect(within(menu()).getByText("Sotuvchilar")).toBeInTheDocument();
  });

  it("ruxsatli bolasi qolmagan guruh butunlay ko'rinmaydi", () => {
    auth.can.mockImplementation((p) => p !== "billing.health_view");
    renderAt("/collectors/abc");
    expect(within(menu()).queryByRole("button", { name: /Tizim/ })).not.toBeInTheDocument();
  });

  it("kundalik bo'limlar doim ro'yxatda, qolganlari yig'ilgan guruhda", async () => {
    renderAt("/collectors/abc");
    // Pinned: hech narsa ochmasdan ko'rinadi.
    expect(within(menu()).getByRole("link", { name: /Solishtirish/ })).toBeInTheDocument();
    // Guruh yopiq — ichidagi havola qulay daraxtda yo'q.
    const group = within(menu()).getByRole("button", { name: /Bozor tuzilmasi/ });
    expect(group).toHaveAttribute("aria-expanded", "false");
    expect(within(menu()).queryByRole("link", { name: "Bozorlar" })).not.toBeInTheDocument();

    await userEvent.click(group);
    expect(group).toHaveAttribute("aria-expanded", "true");
    expect(within(menu()).getByRole("link", { name: "Bozorlar" })).toBeInTheDocument();
  });

  it("joriy sahifa guruh ichida bo'lsa, guruh o'zi ochiladi", () => {
    renderAt("/markets");
    expect(within(menu()).getByRole("button", { name: /Bozor tuzilmasi/ })).toHaveAttribute("aria-expanded", "true");
    expect(within(menu()).getByRole("link", { name: "Bozorlar" })).toBeInTheDocument();
  });

  it("yig'ilgan guruh sarlavhasida ichki badge'lar jamlanadi", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        const body = url.includes("/operations/summary/")
          ? { stale_payments: 82, pending_handovers: 1, open_disputes: 2, open_support: 0, open_issues: 0 }
          : { count: 0, results: [] };
        return Promise.resolve(new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } }));
      }),
    );
    renderAt("/collectors/abc");
    // Pinned havolada o'z badge'i.
    await waitFor(() => expect(within(menu()).getByRole("link", { name: /Solishtirish/ })).toHaveTextContent("82"));
    // Yopiq "Naqd nazorati" da topshirishlar (1) + nizolar (2).
    expect(within(menu()).getByRole("button", { name: /Naqd nazorati/ })).toHaveTextContent("3");
  });
});
