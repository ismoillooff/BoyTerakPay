import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SellerShopPage } from "../pages/ShopPage";
import { SellerContext, type SellerContextValue } from "../SellerContext";
import type { SellerMe, SellerShop } from "../types";
import type { RateHistoryRow } from "../api";

const mockMe: SellerMe = {
  user: {
    public_id: "user-1",
    full_name: "Hayotbek Aliyev",
    phone_normalized: "+998901234567",
    status: "ACTIVE",
  },
  telegram: { linked: true, username: "hayotbek", linked_at: "2024-01-01" },
  markets: [{ tenant_id: 1, market_name: "Boyterak bozori" }],
  roles: ["SELLER"],
  shops: [],
};

const mockShopData: SellerShop & { rate_history: RateHistoryRow[] } = {
  contract_public_id: "contract-uuid-12345678",
  market_place_id: 101,
  market_place_code: "A-001",
  market_place_status: "OCCUPIED",
  sector_code: "A",
  sector_name: "A sektor",
  market_name: "Boyterak bozori",
  daily_rate_tiyin: 5000000, // 50 000 so'm
  start_date: "2024-08-31",
  end_date: null,
  contract_status: "ACTIVE",
  collector: {
    full_name: "Hayotbek Patta",
    phone: "+998907654321",
  },
  rate_history: [
    {
      amount_tiyin: 5000000,
      valid_from: "2024-09-01",
      valid_to: null,
      is_current: true,
      reason: "Bozor kengashi qarori",
    },
    {
      amount_tiyin: 4000000,
      valid_from: "2024-01-01",
      valid_to: "2024-08-31",
      is_current: false,
      reason: "Boshlang'ich tarif",
    },
  ],
};

function jsonResponse(value: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(value), {
      status,
      headers: { "Content-Type": "application/json" },
    })
  );
}

function renderWithContext(contextOverrides: Partial<SellerContextValue> = {}) {
  const defaultContext: SellerContextValue = {
    me: mockMe,
    contract: "contract-uuid-12345678",
    setContract: vi.fn(),
    shops: [mockShopData],
    unread: 3,
    setUnread: vi.fn(),
    reload: vi.fn(),
    loading: false,
    error: null,
    shop: mockShopData,
    ...contextOverrides,
  };

  return render(
    <MemoryRouter initialEntries={["/seller/shop"]}>
      <SellerContext.Provider value={defaultContext}>
        <Routes>
          <Route path="/seller/shop" element={<SellerShopPage />} />
        </Routes>
      </SellerContext.Provider>
    </MemoryRouter>
  );
}

describe("SellerShopPage (Savdo Joyim)", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/seller/shops/contract-uuid-12345678/")) {
          return jsonResponse(mockShopData);
        }
        return jsonResponse({});
      })
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders header with brand, unread badge, and user initials", async () => {
    renderWithContext();
    expect(await screen.findByText("Savdo joyim")).toBeInTheDocument();
    expect(screen.getByText("Sotuvchilar uchun")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument(); // unread count
    expect(screen.getByText("HA")).toBeInTheDocument(); // Hayotbek Aliyev initials
  });

  it("renders PlaceHero with marketplace code, location, and daily rent", async () => {
    renderWithContext();
    expect(await screen.findByText("A-001")).toBeInTheDocument();
    expect(screen.getByText("A sektor · Boyterak bozori")).toBeInTheDocument();
    expect(screen.getByText("Kunlik ijara")).toBeInTheDocument();
    expect(screen.getAllByText("50 000 so'm").length).toBeGreaterThanOrEqual(1);
  });

  it("renders 2x2 contract overview information grid", async () => {
    renderWithContext();
    expect(await screen.findByText("Joy holati va shartnoma")).toBeInTheDocument();
    expect(screen.getByText("Amalda")).toBeInTheDocument();
    expect(screen.getByText("Savdo qilish mumkin")).toBeInTheDocument();
    expect(screen.getByText("Boshlangan sana")).toBeInTheDocument();
    expect(screen.getByText("31 avgust 2024")).toBeInTheDocument();
    expect(screen.getByText("Tugash sanasi")).toBeInTheDocument();
    expect(screen.getByText("Muddatsiz")).toBeInTheDocument();
    expect(screen.getByText("Joy holati")).toBeInTheDocument();
    expect(screen.getByText("Band")).toBeInTheDocument();
  });

  it("renders collector contact card with real tel link and avatar", async () => {
    renderWithContext();
    expect(await screen.findByText("Pattachi ma’lumotlari")).toBeInTheDocument();
    expect(screen.getByText("Hayotbek Patta")).toBeInTheDocument();
    expect(screen.getByText("+998907654321")).toBeInTheDocument();
    expect(screen.getByText("Naqd to‘lovni shu pattachiga topshirasiz.")).toBeInTheDocument();

    const callLink = screen.getByLabelText("Pattachiga qo'ng'iroq qilish: Hayotbek Patta");
    expect(callLink).toHaveAttribute("href", "tel:+998907654321");
  });

  it("renders tariff section and history rows with current and previous badges", async () => {
    renderWithContext();
    expect(await screen.findByText("Tarif ma’lumotlari")).toBeInTheDocument();
    expect(screen.getByText("Tarif tarixi")).toBeInTheDocument();
    expect(screen.getByText("Joriy")).toBeInTheDocument();
    expect(screen.getByText("Oldingi")).toBeInTheDocument();
    expect(screen.getByText("Bozor kengashi qarori")).toBeInTheDocument();
    expect(screen.getByText("Boshlang'ich tarif")).toBeInTheDocument();
  });

  it("renders empty state when contract is missing", () => {
    renderWithContext({ contract: undefined });
    expect(screen.getByText("Savdo joyi yo'q")).toBeInTheDocument();
    expect(
      screen.getByText("Faol shartnomangiz topilmadi. Bozor ma'muriyatiga murojaat qiling.")
    ).toBeInTheDocument();
  });

  it("renders gracefully with a long place code like A-001-125", async () => {
    const longCodeShop = {
      ...mockShopData,
      market_place_code: "A-001-125",
    };
    vi.stubGlobal(
      "fetch",
      vi.fn(() => jsonResponse(longCodeShop))
    );

    renderWithContext();
    expect(await screen.findByText("A-001-125")).toBeInTheDocument();
  });
});
