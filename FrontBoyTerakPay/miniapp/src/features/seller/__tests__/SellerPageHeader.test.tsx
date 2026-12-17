import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { Page } from "../components/SellerShell";

vi.mock("@/features/seller/SellerContext", () => ({
  useSeller: () => ({ unread: 2, me: { user: { full_name: "Hayotbek Ismoilov" } }, shops: [], contract: undefined }),
}));

describe("Sotuvchi ichki sahifasi — bosh sahifa kabi brend sarlavhasi", () => {
  it("brend sarlavhasi + [←] nomi / izoh / amal", async () => {
    render(
      <MemoryRouter initialEntries={["/seller/payments/calendar"]}>
        <Routes>
          <Route path="/seller/payments" element={<p>To'lovlar sahifasi</p>} />
          <Route
            path="/seller/payments/calendar"
            element={
              <Page title="To'lov kalendari" subtitle="Kunlik hisob" back backTo="/seller/payments" action={<button type="button">Joriy oy</button>}>
                <p>kontent</p>
              </Page>
            }
          />
        </Routes>
      </MemoryRouter>,
    );
    // Bosh sahifadagi bilan bir xil brend sarlavhasi.
    expect(screen.getByRole("link", { name: "Boyterak Pay bosh sahifasi" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Bildirishnomalar, 2 ta o'qilmagan" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Profil" })).toHaveTextContent("HI");
    // Sahifa sarlavha qatori.
    expect(screen.getByRole("heading", { level: 1, name: "To'lov kalendari" })).toBeInTheDocument();
    expect(screen.getByText("Kunlik hisob")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Joriy oy" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Orqaga" }));
    expect(screen.getByText("To'lovlar sahifasi")).toBeInTheDocument();
  });

  it("maxsus `header` berilsa sarlavha qatori chiqmaydi (bosh sahifa)", () => {
    render(<MemoryRouter><Page title="Bosh" header={<header>maxsus</header>}><p>x</p></Page></MemoryRouter>);
    expect(screen.queryByRole("heading", { level: 1 })).not.toBeInTheDocument();
    expect(screen.getByText("maxsus")).toBeInTheDocument();
  });
});
