import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { MobileHeader } from "@/shared/ui/shell";

describe("MobileHeader — ichki sahifa sarlavhasi", () => {
  it("orqaga, sarlavha, izoh, amal, qo'ng'iroq va profil bir qatorda", () => {
    render(
      <MemoryRouter>
        <MobileHeader
          title="To'lov kalendari"
          subtitle="Kunlik hisob va to'lov holati"
          back
          action={<button type="button">Joriy oy</button>}
          unread={2}
          notificationsTo="/seller/notifications"
          profileTo="/seller/profile"
          initials="HI"
        />
      </MemoryRouter>,
    );
    expect(screen.getByRole("button", { name: "Orqaga" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "To'lov kalendari" })).toBeInTheDocument();
    expect(screen.getByText("Kunlik hisob va to'lov holati")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Joriy oy" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Bildirishnomalar" })).toHaveTextContent("2");
    expect(screen.getByRole("link", { name: "Profil" })).toHaveTextContent("HI");
  });

  it("izohsiz — faqat sarlavha", () => {
    render(<MemoryRouter><MobileHeader title="Chek" back /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: "Chek" }).nextSibling).toBeNull();
  });
});
