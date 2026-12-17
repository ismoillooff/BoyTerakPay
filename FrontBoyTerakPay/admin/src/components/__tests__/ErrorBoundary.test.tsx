/**
 * Xato to'sig'i: bo'limdagi istisno oq ekran BERMASLIGI kerak.
 */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "@/components/ErrorBoundary";

function Boom({ fail }: { fail: boolean }) {
  if (fail) throw new Error("conservation is undefined");
  return <p>Bo'lim kontenti</p>;
}

describe("ErrorBoundary", () => {
  beforeEach(() => {
    // React yiqilgan daraxt haqida konsolga yozadi — testda shovqin qilmasin.
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("istisnoni tutadi va o'qiladigan holat ko'rsatadi", () => {
    render(
      <ErrorBoundary>
        <Boom fail />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Bo'limni ko'rsatib bo'lmadi");
    expect(screen.getByText("conservation is undefined")).toBeInTheDocument();
  });

  it("xato bo'lmasa kontentni o'zgartirmaydi", () => {
    render(
      <ErrorBoundary>
        <Boom fail={false} />
      </ErrorBoundary>,
    );
    expect(screen.getByText("Bo'lim kontenti")).toBeInTheDocument();
  });

  it("boshqa yo'lga o'tilganda (resetKey) xato tozalanadi", async () => {
    function Harness() {
      const [path, setPath] = useState("/payments");
      return (
        <>
          <button type="button" onClick={() => setPath("/cashbox")}>
            Boshqa bo'lim
          </button>
          <ErrorBoundary resetKey={path}>
            <Boom fail={path === "/payments"} />
          </ErrorBoundary>
        </>
      );
    }
    render(<Harness />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Boshqa bo'lim" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByText("Bo'lim kontenti")).toBeInTheDocument();
  });
});
