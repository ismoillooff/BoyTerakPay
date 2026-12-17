import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { DataTable } from "@/components/DataTable";
import { Breadcrumbs, Field, Input, KeyValueGrid, Modal, Switch } from "@/components/ui";
import { ApiError } from "@/lib/api";

const columns = [{ key: "name", header: "Ism", render: (row: { name: string }) => row.name }];

describe("DataTable holatlari", () => {
  it("filtr faol va natija bo'sh — NoResults va tozalash tugmasi", async () => {
    const reset = vi.fn();
    render(<DataTable columns={columns} rows={[]} rowKey={(r) => r.name} filtersActive onResetFilters={reset} />);
    expect(screen.getByText("Tanlangan filtrlar bo'yicha natija yo'q")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Filtrlarni tozalash/ }));
    expect(reset).toHaveBeenCalled();
  });

  it("filtrsiz bo'sh — EmptyState", () => {
    render(<DataTable columns={columns} rows={[]} rowKey={(r) => r.name} emptyTitle="Sotuvchi yo'q" />);
    expect(screen.getByText("Sotuvchi yo'q")).toBeInTheDocument();
  });

  it("403 — ruxsat yo'q holati, texnik xato emas", () => {
    render(<DataTable columns={columns} rows={null} rowKey={(r) => r.name} error={new ApiError("forbidden", "x", 403)} />);
    expect(screen.getByText("Bu bo'limga ruxsatingiz yo'q")).toBeInTheDocument();
  });

  it("server xatosi — qayta urinish tugmasi", async () => {
    const retry = vi.fn();
    render(<DataTable columns={columns} rows={null} rowKey={(r) => r.name} error={new ApiError("server", "x", 500)} onRetry={retry} />);
    await userEvent.click(screen.getByRole("button", { name: /Qayta urinish/ }));
    expect(retry).toHaveBeenCalled();
  });

  it("saralanadigan ustun aria-sort beradi, tanlangan qator belgilanadi", () => {
    render(
      <DataTable
        columns={[{ ...columns[0], sortKey: "name" }]}
        rows={[{ name: "Ali" }, { name: "Vali" }]}
        rowKey={(r) => r.name}
        sort="-name"
        onSort={() => undefined}
        onRowClick={() => undefined}
        selectedKey="Vali"
      />,
    );
    expect(screen.getByRole("columnheader")).toHaveAttribute("aria-sort", "descending");
    expect(screen.getByText("Vali").closest("tr")).toHaveAttribute("aria-selected", "true");
  });
});

describe("Forma a11y", () => {
  it("Field xatoni maydonga aria orqali ulaydi", () => {
    render(
      <Field label="Telefon" error="Noto'g'ri raqam" required>
        <Input />
      </Field>,
    );
    const input = screen.getByLabelText(/Telefon/);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Noto'g'ri raqam");
  });

  it("Switch role=switch va holatni bildiradi", async () => {
    const change = vi.fn();
    render(<Switch checked={false} onChange={change} label="SMS xabar" />);
    const sw = screen.getByRole("switch", { name: "SMS xabar" });
    expect(sw).toHaveAttribute("aria-checked", "false");
    await userEvent.click(sw);
    expect(change).toHaveBeenCalledWith(true);
  });
});

describe("Qatlam va navigatsiya", () => {
  it("Modal Esc bilan yopiladi va sarlavha bilan nomlanadi", async () => {
    const close = vi.fn();
    render(<Modal open onClose={close} title="Tahrirlash">Mazmun</Modal>);
    expect(screen.getByRole("dialog", { name: "Tahrirlash" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(close).toHaveBeenCalled();
  });

  it("Breadcrumbs oxirgi bo'g'in aria-current=page", () => {
    render(
      <MemoryRouter>
        <Breadcrumbs items={[{ label: "Odamlar" }, { label: "Pattachilar", to: "/collectors" }, { label: "Tafsilot" }]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Pattachilar" })).toHaveAttribute("href", "/collectors");
    expect(screen.getByText("Tafsilot")).toHaveAttribute("aria-current", "page");
  });

  it("KeyValueGrid bo'sh qiymatni tire bilan ko'rsatadi", () => {
    render(<KeyValueGrid items={[{ label: "Shartnoma", value: null }]} />);
    expect(screen.getByText("—")).toBeInTheDocument();
  });
});
