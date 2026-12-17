import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { TodayHero } from "../pages/HomePage";

vi.mock("@/features/seller/SellerContext", () => ({
  useSeller: () => ({ unread: 0, me: null, shops: [], contract: "c-1" }),
}));

const dashboard = (status: string, todayDue: number, previous = 0) =>
  ({
    today: { status, amount_tiyin: 5_000_000 },
    debt: { today_due_tiyin: todayDue, previous_debt_tiyin: previous, total_due_tiyin: todayDue + previous },
  }) as never;

function renderHero(data: never, extra: object = {}) {
  return render(
    <MemoryRouter>
      <TodayHero data={data} onCash={() => undefined} onPayProvider={() => undefined} {...extra} />
    </MemoryRouter>,
  );
}

const amountText = () => document.querySelector(".home-amount")?.textContent?.replace(/\s/g, "");

describe("Bosh sahifa — «Bugungi to'lov» kartasi", () => {
  it("to'langan kun — summa 0 so'm", () => {
    renderHero(dashboard("PAID", 0));
    expect(amountText()).toBe("0so'm");
    expect(screen.getByText("To'langan")).toBeInTheDocument();
  });

  it("to'lanmagan kun — to'lanishi kerak summa", () => {
    renderHero(dashboard("UNPAID", 5_000_000));
    expect(amountText()).toBe("50000so'm");
  });

  it("qisman to'langan — qolgan summa", () => {
    renderHero(dashboard("PARTIAL", 2_000_000));
    expect(amountText()).toBe("20000so'm");
  });

  it("hisoblanmagan kun — 0 so'm", () => {
    renderHero(dashboard("NO_CHARGE", 0));
    expect(amountText()).toBe("0so'm");
  });
});
