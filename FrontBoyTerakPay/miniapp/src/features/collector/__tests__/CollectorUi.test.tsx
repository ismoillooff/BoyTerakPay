/**
 * Pattachi UI regressiyasi: savdo joyi kartasi va dock hook'i.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ShopCard } from "@/features/collector/components/ShopCard";
import type { ShopRow } from "@/features/collector/types";
import { useDockNav } from "@/shared/ui/shell";

const shop: ShopRow = {
  market_place_public_id: "shop-1",
  market_place_code: "A-024-KIYIM",
  collection_order: 1,
  sector_code: "A",
  sector_name: "A sektor",
  market_name: "Bozor",
  contract_public_id: "c-1",
  tenant_name: "Abdurahmonov Muhammadali",
  tenant_phone: "+998901234567",
  daily_rate_tiyin: 5_000_000,
  today_amount_tiyin: 5_000_000,
  today_due_tiyin: 5_000_000,
  previous_debt_tiyin: 99_994_999_900,
  total_due_tiyin: 99_999_999_900,
  today_status: "UNPAID",
  today_charge_public_id: "ch-1",
  unpaid_charge_count: 3,
  oldest_unpaid_date: "2026-09-10",
  overdue_days: 5,
  visit_result: null,
  has_open_qr: true,
  has_waiting_cash: true,
  place_status: "OCCUPIED",
} as ShopRow;

describe("ShopCard", () => {
  it("«To'lov olish» havola ICHIDA emas va faqat varaqni ochadi", async () => {
    const onCollect = vi.fn();
    render(
      <MemoryRouter>
        <ShopCard shop={shop} onCollect={onCollect} />
      </MemoryRouter>,
    );
    const button = screen.getByRole("button", { name: /To'lov olish — A-024-KIYIM/ });
    expect(button.closest("a")).toBeNull();
    expect(screen.getByRole("link").getAttribute("href")).toBe("/collector/shops/shop-1");
    expect(screen.getByText("999 999 999 so'm")).toBeInTheDocument();
    await userEvent.click(button);
    expect(onCollect).toHaveBeenCalledWith(shop);
  });

  it("qarz yo'q bo'lsa to'lov tugmasi ko'rsatilmaydi", () => {
    render(
      <MemoryRouter>
        <ShopCard shop={{ ...shop, total_due_tiyin: 0, today_status: "PAID" }} onCollect={() => undefined} />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("useDockNav", () => {
  function Dock() {
    useDockNav();
    return null;
  }

  it("dock ko'rinayotganda html.has-dock-nav qo'yadi va yopilganda olib tashlaydi", () => {
    const view = render(<Dock />);
    expect(document.documentElement.classList.contains("has-dock-nav")).toBe(true);
    view.unmount();
    expect(document.documentElement.classList.contains("has-dock-nav")).toBe(false);
  });
});
