/**
 * Brauzerda (Telegram'siz) kirish: «Telegram orqali oching» xatosi o'rniga
 * telefon + parol oynasi, sessiya tab ichida saqlanadi, chiqish ishlaydi.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider, useAuth, useAuthActions } from "@/features/auth/AuthProvider";
import { LoginPage } from "@/features/auth/LoginPage";
import { api } from "@/shared/api/client";

const session = {
  access_token: "tok-1",
  token_type: "Bearer",
  expires_in: 3600,
  user: { public_id: "u1", full_name: "Javlon Karimov" },
  panels: ["collector"],
  roles: ["COLLECTOR"],
  seller: null,
  collector: null,
};

function json(value: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(value), { status, headers: { "Content-Type": "application/json" } }),
  );
}

function Probe() {
  const auth = useAuth();
  const { mode, exit } = useAuthActions();
  if (auth.status === "login") return <LoginPage notice={auth.notice} />;
  if (auth.status !== "authenticated") return <p>{auth.status}</p>;
  return (
    <div>
      <p>Salom, {auth.session.user.full_name}</p>
      <p>rejim: {mode}</p>
      <button type="button" onClick={exit}>Chiqish</button>
      <button type="button" onClick={() => void api.get("/auth/me/").catch(() => undefined)}>
        Tekshir
      </button>
    </div>
  );
}

function renderApp() {
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  );
}

describe("brauzerda kirish (Telegram'siz)", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    window.sessionStorage.clear();
    // telegram-web-app.js brauzerda ham obyekt yaratadi, lekin initData bo'sh.
    window.Telegram = { WebApp: { initData: "" } as never };
    fetchMock = vi.fn((url: string, init?: RequestInit) => {
      if (url.endsWith("/auth/miniapp/login/")) {
        const body = JSON.parse(String(init?.body));
        if (
          (body.phone === "+998907654321" && body.password === "Bozor-Parol-2026!") ||
          (body.phone === "user" && body.password === "user1234")
        ) {
          return json(session);
        }
        return json(
          { error: { code: "authentication_failed", message: "Telefon raqam yoki parol noto'g'ri." } },
          401,
        );
      }
      if (url.endsWith("/auth/me/")) {
        return json({ error: { code: "authentication_failed", message: "Parol o'zgartirilgan." } }, 401);
      }
      return json({});
    });
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    delete window.Telegram;
  });

  it("Telegram xatosi o'rniga kirish oynasini ko'rsatadi va initData yubormaydi", () => {
    renderApp();
    expect(screen.getByRole("heading", { name: "Boyterak Pay" })).toBeInTheDocument();
    expect(screen.getByLabelText("Telefon raqam")).toBeInTheDocument();
    expect(screen.queryByText(/Telegram orqali oching/)).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("telefon + parol bilan kiradi va sessiyani tab uchun saqlaydi", async () => {
    const user = userEvent.setup();
    renderApp();

    const submit = screen.getByRole("button", { name: "Kirish" });
    expect(submit).toBeDisabled();

    await user.type(screen.getByLabelText("Telefon raqam"), "907654321");
    expect(screen.getByLabelText("Telefon raqam")).toHaveValue("90 765 43 21");
    await user.type(screen.getByLabelText("Parol"), "Bozor-Parol-2026!");
    await user.click(submit);

    expect(await screen.findByText("Salom, Javlon Karimov")).toBeInTheDocument();
    expect(screen.getByText("rejim: browser")).toBeInTheDocument();
    expect(window.sessionStorage.getItem("boyterak:miniapp:session")).toContain("tok-1");
    expect(window.localStorage.getItem("boyterak:miniapp:session")).toBeNull();
  });

  it("login rejimida matnli login (user) o'zgarishsiz yuboriladi", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.click(screen.getByRole("button", { name: "Login bilan kirish" }));
    await user.type(screen.getByLabelText("Login"), "user");
    await user.type(screen.getByLabelText("Parol"), "user1234");
    await user.click(screen.getByRole("button", { name: "Kirish" }));
    expect(await screen.findByText("Salom, Javlon Karimov")).toBeInTheDocument();
    const body = JSON.parse(String(fetchMock.mock.calls[0][1].body));
    expect(body.phone).toBe("user");
  });

  it("noto'g'ri parolda backend xabarini ko'rsatadi", async () => {
    const user = userEvent.setup();
    renderApp();
    await user.type(screen.getByLabelText("Telefon raqam"), "907654321");
    await user.type(screen.getByLabelText("Parol"), "xato");
    await user.click(screen.getByRole("button", { name: "Kirish" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Telefon raqam yoki parol noto'g'ri.");
  });

  it("to'liq raqam qo'yib yuborilsa ham +998 prefiksini ikki marta qo'shmaydi", async () => {
    const user = userEvent.setup();
    renderApp();
    const phone = screen.getByLabelText("Telefon raqam");
    await user.click(phone);
    await user.paste("+998 90 765 43 21");
    expect(phone).toHaveValue("90 765 43 21");
  });

  it("sahifa yangilanganda saqlangan sessiyadan davom etadi", () => {
    window.sessionStorage.setItem(
      "boyterak:miniapp:session",
      JSON.stringify({ session, expiresAt: Date.now() + 3_600_000 }),
    );
    renderApp();
    expect(screen.getByText("Salom, Javlon Karimov")).toBeInTheDocument();
  });

  it("muddati o'tgan saqlangan sessiyani tashlab yuboradi", () => {
    window.sessionStorage.setItem(
      "boyterak:miniapp:session",
      JSON.stringify({ session, expiresAt: Date.now() - 1 }),
    );
    renderApp();
    expect(screen.getByLabelText("Telefon raqam")).toBeInTheDocument();
    expect(window.sessionStorage.getItem("boyterak:miniapp:session")).toBeNull();
  });

  it("chiqish sessiyani o'chiradi va kirish oynasiga qaytaradi", async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      "boyterak:miniapp:session",
      JSON.stringify({ session, expiresAt: Date.now() + 3_600_000 }),
    );
    renderApp();
    await user.click(screen.getByRole("button", { name: "Chiqish" }));
    expect(screen.getByLabelText("Telefon raqam")).toBeInTheDocument();
    expect(window.sessionStorage.getItem("boyterak:miniapp:session")).toBeNull();
  });

  it("token rad etilsa (401) kirish oynasiga sabab bilan qaytaradi", async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      "boyterak:miniapp:session",
      JSON.stringify({ session, expiresAt: Date.now() + 3_600_000 }),
    );
    renderApp();
    await user.click(screen.getByRole("button", { name: "Tekshir" }));
    await waitFor(() => expect(screen.getByLabelText("Telefon raqam")).toBeInTheDocument());
    expect(screen.getByRole("alert")).toHaveTextContent("Sessiya muddati tugadi");
  });
});

describe("Telegram ichida", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    delete window.Telegram;
  });

  it("avvalgidek initData bilan avtomatik kiradi, kirish oynasi chiqmaydi", async () => {
    window.Telegram = { WebApp: { initData: "query_id=1&hash=abc" } as never };
    const fetchMock = vi.fn(() => json(session));
    vi.stubGlobal("fetch", fetchMock);

    renderApp();
    expect(await screen.findByText("Salom, Javlon Karimov")).toBeInTheDocument();
    expect(screen.getByText("rejim: telegram")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/auth/telegram/miniapp/"),
      expect.anything(),
    );
    expect(screen.queryByLabelText("Telefon raqam")).not.toBeInTheDocument();
  });
});
