/**
 * Mini App xato to'sig'i: render istisnosi oq ekran bermasligi kerak.
 */
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "@/shared/ui/ErrorBoundary";

function Boom({ fail }: { fail: boolean }) {
  if (fail) throw new Error("dashboard is undefined");
  return <p>Panel kontenti</p>;
}

describe("ErrorBoundary", () => {
  beforeEach(() => {
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("istisnoni tutadi va qayta urinish tugmasini beradi", () => {
    render(
      <ErrorBoundary>
        <Boom fail />
      </ErrorBoundary>,
    );
    expect(screen.getByText("Ekranni ko'rsatib bo'lmadi")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Qayta urinish" })).toBeInTheDocument();
  });

  it("xato bo'lmasa kontent o'zgarmaydi", () => {
    render(
      <ErrorBoundary>
        <Boom fail={false} />
      </ErrorBoundary>,
    );
    expect(screen.getByText("Panel kontenti")).toBeInTheDocument();
  });
});
