/**
 * `useUrlParam` — bir hodisada ketma-ket chaqirilgan setterlar bir-birini
 * bekor qilmasligi kerak (sana oralig'i: from + to; filtr + sahifa; bozor → sektor).
 */

import { act, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { useUrlParam, useUrlPatch } from "@/lib/filters";

function Probe() {
  const [, setFrom] = useUrlParam("date_from");
  const [, setTo] = useUrlParam("date_to");
  const [, setMarket] = useUrlParam("market");
  const [, setSector] = useUrlParam("sector");
  const [, setPage] = useUrlParam("page", "1");
  const patch = useUrlPatch();
  const location = useLocation();
  return (
    <>
      <output data-testid="search">{location.search}</output>
      <button type="button" onClick={() => { setFrom("2026-10-01"); setTo("2026-10-05"); }}>range</button>
      <button type="button" onClick={() => { setMarket("2"); setSector(""); }}>market</button>
      <button type="button" onClick={() => { setMarket("3"); setPage("1"); }}>market-page</button>
      <button type="button" onClick={() => { patch({ view: "places" }); setSector("9"); }}>mixed</button>
    </>
  );
}

function renderAt(url: string) {
  render(
    <MemoryRouter initialEntries={[url]}>
      <Probe />
    </MemoryRouter>,
  );
  const params = () => new URLSearchParams(screen.getByTestId("search").textContent ?? "");
  const click = async (name: string) => {
    await act(async () => {
      screen.getByRole("button", { name }).click();
      await Promise.resolve();
    });
  };
  return { params, click };
}

describe("useUrlParam — ketma-ket setterlar", () => {
  it("sana oralig'ining ikkala chegarasi saqlanadi", async () => {
    const { params, click } = renderAt("/charges?status=PAID&page=3");
    await click("range");
    expect(params().get("date_from")).toBe("2026-10-01");
    expect(params().get("date_to")).toBe("2026-10-05");
    expect(params().get("status")).toBe("PAID");
    // Filtr o'zgarsa sahifa boshiga qaytadi.
    expect(params().get("page")).toBeNull();
  });

  it("bozor almashganda sektor tozalanadi, bozor yo'qolmaydi", async () => {
    const { params, click } = renderAt("/charges?market=1&sector=5");
    await click("market");
    expect(params().get("market")).toBe("2");
    expect(params().get("sector")).toBeNull();
  });

  it("filtr + setPage birga ishlaydi", async () => {
    const { params, click } = renderAt("/work-queue?page=4");
    await click("market-page");
    expect(params().get("market")).toBe("3");
    expect(params().get("page")).toBe("1");
  });

  it("useUrlPatch va useUrlParam aralash chaqirilganda ham", async () => {
    const { params, click } = renderAt("/daily-payments?status=OPEN");
    await click("mixed");
    expect(params().get("view")).toBe("places");
    expect(params().get("sector")).toBe("9");
    expect(params().get("status")).toBe("OPEN");
  });
});
