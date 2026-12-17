/**
 * Qayta ishlatiladigan jadval: server sahifalash, saralash (URL `sort`),
 * yuklanish/bo'sh/xato holatlari, qator bosilishi (klaviatura bilan ham),
 * pul ustunlari o'ngga tekislangan.
 *
 * Holatlar farqlanadi: umuman ma'lumot yo'q (EmptyState) ≠ filtr natija
 * bermadi (NoResults + «Tozalash») ≠ ruxsat yo'q (403 → NoPermission).
 */

import type { ReactNode } from "react";

import { Icon } from "@/components/Icon";
import { ApiErrorState } from "@/components/ApiErrorState";
import { EmptyState, NoResults, Pagination, Table, TableSkeleton, Td, Th, Tr } from "@/components/ui";
import type { ApiError } from "@/lib/api";

export interface Column<T> {
  key: string;
  header: ReactNode;
  render: (row: T) => ReactNode;
  align?: "left" | "right" | "center";
  /** Backend `sort` kaliti. Berilsa sarlavha bosiladigan bo'ladi. */
  sortKey?: string;
  className?: string;
  headerClassName?: string;
  /** Uzun matnni bitta qatorga qisqartirish (to'liq matn — hover'da). */
  truncate?: boolean;
  /** `truncate` uchun maksimal kenglik. */
  maxWidth?: string;
  /** Ustun kengligi (masalan, "8rem" yoki "20%"). */
  width?: string;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  loading,
  error,
  onRetry,
  onRowClick,
  emptyTitle = "Natija topilmadi",
  emptyDescription = "Filtrlarni o'zgartirib ko'ring.",
  sort,
  onSort,
  pagination,
  sticky = false,
  caption,
  footer,
  filtersActive = false,
  onResetFilters,
  selectedKey,
  emptyAction,
}: {
  columns: Array<Column<T>>;
  rows: T[] | null | undefined;
  rowKey: (row: T, index: number) => string;
  loading?: boolean;
  error?: ApiError | null;
  onRetry?: () => void;
  onRowClick?: (row: T) => void;
  emptyTitle?: string;
  emptyDescription?: string;
  sort?: string;
  onSort?: (sort: string) => void;
  pagination?: { count: number; page: number; pageSize: number; onChange: (page: number) => void };
  sticky?: boolean;
  caption?: string;
  footer?: ReactNode;
  /** Qidiruv/filtr qo'llangan — bo'sh natija «filtr bo'yicha yo'q» deb ko'rsatiladi. */
  filtersActive?: boolean;
  onResetFilters?: () => void;
  /** Drawer'da ochilgan qatorning kaliti — belgilanadi. */
  selectedKey?: string | null;
  emptyAction?: ReactNode;
}) {
  if (error) return <ApiErrorState error={error} onRetry={onRetry} />;
  if (!rows) return loading ? <TableSkeleton /> : null;
  if (!rows.length) {
    return filtersActive ? (
      <NoResults onReset={onResetFilters} />
    ) : (
      <EmptyState title={emptyTitle} description={emptyDescription} action={emptyAction} />
    );
  }

  const current = sort ?? "";
  const activeKey = current.replace(/^-/, "");
  const descending = current.startsWith("-");

  return (
    <div className={loading ? "opacity-60 transition-opacity" : "transition-opacity"} aria-busy={loading || undefined}>
      <Table sticky={sticky}>
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        <thead>
          <tr>
            {columns.map((column) => {
              const sortable = Boolean(column.sortKey && onSort);
              const active = sortable && activeKey === column.sortKey;
              return (
                <Th
                  key={column.key}
                  align={column.align}
                  className={column.headerClassName}
                  aria-sort={active ? (descending ? "descending" : "ascending") : sortable ? "none" : undefined}
                  width={column.width}
                >
                  {sortable ? (
                    <button
                      type="button"
                      onClick={() => onSort?.(active && !descending ? `-${column.sortKey}` : `${column.sortKey}`)}
                      className={`inline-flex items-center gap-1 uppercase tracking-[0.04em] hover:text-[var(--color-ink-soft)] ${
                        active ? "text-[var(--color-ink)]" : ""
                      }`}
                    >
                      {column.header}
                      {active ? <span className="sr-only">{descending ? " (kamayish)" : " (o'sish)"}</span> : null}
                      <Icon
                        name={active ? (descending ? "arrow-down" : "arrow-up") : "chevron-down"}
                        size={11}
                        strokeWidth={2.2}
                        className={active ? "" : "opacity-40"}
                      />
                    </button>
                  ) : (
                    column.header
                  )}
                </Th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const key = rowKey(row, index);
            return (
              <Tr key={key} onClick={onRowClick ? () => onRowClick(row) : undefined} selected={selectedKey === key}>
                {columns.map((column) => (
                  <Td key={column.key} align={column.align} className={column.className}>
                    {column.truncate ? (
                      <div className="truncate" style={{ maxWidth: column.maxWidth ?? "18rem" }}>
                        {column.render(row)}
                      </div>
                    ) : (
                      column.render(row)
                    )}
                  </Td>
                ))}
              </Tr>
            );
          })}
        </tbody>
      </Table>
      {footer}
      {pagination ? <Pagination {...pagination} /> : null}
    </div>
  );
}
