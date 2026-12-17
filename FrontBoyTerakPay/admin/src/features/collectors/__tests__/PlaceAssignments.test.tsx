import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/Toast";
import { AssignedPlacesSection } from "@/features/collectors/PlaceAssignments";

vi.mock("@/features/auth/AuthProvider", () => ({ useAuth: () => ({ can: () => true }) }));
vi.mock("@/lib/lookups", () => ({ useLookups: () => ({ lookups: { markets: [] }, sectorsOf: () => [] }) }));

const ME = "11111111-1111-1111-1111-111111111111";
const OTHER = "22222222-2222-2222-2222-222222222222";
const place = (code: string, extra: object) => ({
  public_id: `p-${code}`, code, status: "OCCUPIED", sector: { id: 1, code: "A", name: "A" }, market_name: "Boyterak",
  seller_name: `Sotuvchi ${code}`, daily_rate_tiyin: 5_000_000, assigned_at: null, ...extra,
});

function json(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

describe("Joy biriktirish", () => {
  let posts: Array<{ url: string; body: unknown }>;
  beforeEach(() => {
    posts = [];
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (init?.method === "POST") {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return json({ assigned: ["A-001"], moved: ["A-002"], unchanged: [] }, 201);
      }
      if (url.includes("/place-assignments/")) {
        return json({ count: 3, page: 1, page_size: 50, results: [
          place("A-001", { collector: null, source: "NONE" }),
          place("A-002", { collector: { public_id: OTHER, full_name: "Boshqa Pattachi" }, source: "PLACE" }),
          place("A-003", { collector: { public_id: ME, full_name: "Men" }, source: "PLACE" }),
        ] });
      }
      return json({ count: 0, results: [] });
    }));
  });

  it("boshqa pattachidan ko'chirishda sabab so'raydi va tanlanganlarni yuboradi", async () => {
    render(<MemoryRouter><ToastProvider><AssignedPlacesSection collectorId={ME} collectorName="Men" onChanged={() => undefined} /></ToastProvider></MemoryRouter>);
    await userEvent.click((await screen.findAllByRole("button", { name: "Joy biriktirish" }))[0]);
    const dialog = await screen.findByRole("dialog", { name: "Joy biriktirish" });

    // Shu pattachidagi joy tanlab bo'lmaydi.
    expect(within(dialog).getByLabelText("A-003 joyini tanlash")).toBeDisabled();

    await userEvent.click(await within(dialog).findByLabelText("A-001 joyini tanlash"));
    await userEvent.click(within(dialog).getByLabelText("A-002 joyini tanlash"));
    const submit = within(dialog).getByRole("button", { name: "2 ta joyni biriktirish" });
    expect(submit).toBeDisabled(); // sabab kiritilmagan
    await userEvent.type(within(dialog).getByLabelText(/Ko'chirish sababi/), "Qayta taqsimlash");
    expect(submit).toBeEnabled();
    await userEvent.click(submit);

    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].url).toContain(`/admin/collectors/${ME}/places/`);
    expect(posts[0].body).toEqual({ place_ids: ["p-A-001", "p-A-002"], reason: "Qayta taqsimlash" });
    expect(await screen.findByText(/1 ta joy biriktirildi, 1 tasi boshqa pattachidan ko'chirildi/)).toBeInTheDocument();
  });
});
