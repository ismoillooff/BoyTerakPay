/**
 * Foydalanuvchilar jadvali.
 *
 * Sotuvchilar, pattachilar va umumiy ro'yxat bitta komponentdan foydalanadi —
 * ular faqat rol filtri bilan farq qiladi.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { ExportButton } from "@/components/ExportButton";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Pagination,
  SearchInput,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError, api, qs } from "@/lib/api";
import { useGlobalFilters } from "@/lib/filters";
import { formatDateTime, formatPhone } from "@/lib/format";
import type { Paginated, UserRow } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const PAGE_SIZE = 25;

export function UsersTable({
  role,
  emptyTitle,
  createLink,
  createLabel,
  detailBase = "/users",
}: {
  role?: string;
  emptyTitle: string;
  createLink?: string;
  createLabel?: string;
  /** Qator bosilganda ochiladigan 360° sahifa asosi. */
  detailBase?: string;
}) {
  const { can } = useAuth();
  const toast = useToast();
  const { request, confirm, close } = useConfirm();

  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [telegram, setTelegram] = useState("");
  const [tradeType, setTradeType] = useState("");
  const [collector, setCollector] = useState("");
  const [debt, setDebt] = useState("");
  const [page, setPage] = useState(1);

  // Sotuvchilar sahifasida global bozor/sektor filtri ham qo'llanadi
  // (backend faqat qamrov ichida toraytiradi).
  const isSeller = role === "SELLER";
  const { filters } = useGlobalFilters();
  const sellerParams = isSeller
    ? {
        market: filters.market || undefined,
        sector: filters.sector || undefined,
        trade_type: tradeType.trim() || undefined,
        collector: collector || undefined,
        debt: debt || undefined,
      }
    : {};

  const listPath = `/admin/users/${qs({ search, role, status, telegram, ...sellerParams })}`;
  const path = `/admin/users/${qs({ search, role, status, telegram, ...sellerParams, page })}`;
  const { data, initialLoading, error, reload } = useApi<Paginated<UserRow>>(path);
  const collectors = useApi<{ results: Array<{ public_id: string; full_name: string }> }>(
    isSeller ? `/admin/analytics/collectors/${qs({ page_size: 200, market: filters.market || undefined, sector: filters.sector || undefined })}` : null,
  );

  function resetPage<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setPage(1);
    };
  }

  async function runAction(
    user: UserRow,
    action: "suspend" | "reactivate" | "telegram-unlink",
    reason: string,
  ) {
    try {
      await api.post(`/admin/users/${user.public_id}/${action}/`, { reason });
      toast.success(
        {
          suspend: `${user.full_name} bloklandi`,
          reactivate: `${user.full_name} tiklandi`,
          "telegram-unlink": `${user.full_name} Telegramdan uzildi`,
        }[action],
      );
      reload();
    } catch (caught) {
      toast.error(
        caught instanceof ApiError ? caught.friendlyMessage : "Amal bajarilmadi.",
      );
    }
  }

  return (
    <>
      <Card padded={false}>
        <div className="flex flex-wrap items-center gap-3 border-b border-[var(--color-line)] p-4">
          <SearchInput
            placeholder="Ism, telefon, savdo joyi yoki Telegram ID"
            value={search}
            onChange={(e) => resetPage(setSearch)(e.target.value)}
            className="min-w-[16rem] flex-1"
            aria-label="Qidirish"
          />
          <Select
            value={status}
            onChange={(e) => resetPage(setStatus)(e.target.value)}
            className="w-44"
            aria-label="Holat"
          >
            <option value="">Barcha holatlar</option>
            <option value="ACTIVE">Faol</option>
            <option value="INVITED">Taklif qilingan</option>
            <option value="SUSPENDED">Bloklangan</option>
          </Select>
          <Select
            value={telegram}
            onChange={(e) => resetPage(setTelegram)(e.target.value)}
            className="w-44"
            aria-label="Telegram"
          >
            <option value="">Telegram: barchasi</option>
            <option value="linked">Ulangan</option>
            <option value="unlinked">Ulanmagan</option>
          </Select>
          {isSeller ? (
            <>
              <SearchInput
                placeholder="Savdo turi"
                value={tradeType}
                onChange={(e) => resetPage(setTradeType)(e.target.value)}
                className="w-40"
                aria-label="Savdo turi"
              />
              <Select
                value={collector}
                onChange={(e) => resetPage(setCollector)(e.target.value)}
                className="w-48"
                aria-label="Pattachi"
              >
                <option value="">Pattachi: barchasi</option>
                {(collectors.data?.results ?? []).map((row) => (
                  <option key={row.public_id} value={row.public_id}>{row.full_name}</option>
                ))}
              </Select>
              <Select
                value={debt}
                onChange={(e) => resetPage(setDebt)(e.target.value)}
                className="w-40"
                aria-label="Qarz"
              >
                <option value="">Qarz: barchasi</option>
                <option value="has">Qarzdorlar</option>
                <option value="none">Qarzsizlar</option>
              </Select>
              <ExportButton path={listPath} filename="sotuvchilar.csv" />
            </>
          ) : null}
        </div>

        {initialLoading ? <TableSkeleton /> : null}

        {error ? (
          <ApiErrorState error={error} title="Ro'yxatni yuklab bo'lmadi" onRetry={reload} />
        ) : null}

        {data && data.results.length === 0 ? (
          <EmptyState
            title={emptyTitle}
            description="Qidiruv shartlarini o'zgartiring yoki yangi hisob qo'shing."
            action={
              createLink && can("user.create") ? (
                <Link to={createLink}>
                  <Button>{createLabel}</Button>
                </Link>
              ) : undefined
            }
          />
        ) : null}

        {data && data.results.length > 0 ? (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Ism</Th>
                  <Th>Telefon</Th>
                  <Th>Rol</Th>
                  <Th>Savdo joyi</Th>
                  <Th>Holat</Th>
                  <Th>Telegram</Th>
                  <Th align="right">Amallar</Th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((user) => (
                  <Tr key={user.public_id}>
                    <Td>
                      <Link to={`${detailBase}/${user.public_id}`} className="font-medium hover:text-[var(--color-brand)] hover:underline">
                        {user.full_name}
                      </Link>
                    </Td>
                    <Td className="num whitespace-nowrap">
                      {formatPhone(user.phone_normalized)}
                    </Td>
                    <Td>
                      <span className="text-[var(--color-ink-soft)]">
                        {user.roles.join(", ") || "—"}
                      </span>
                    </Td>
                    <Td className="num">{user.places.join(", ") || "—"}</Td>
                    <Td>
                      <Badge value={user.status} />
                    </Td>
                    <Td>
                      <div className="flex items-center gap-2">
                        <Badge value={user.telegram_link_status} />
                        {user.telegram_linked_at ? (
                          <span className="num whitespace-nowrap text-[11px] text-[var(--color-ink-muted)]">
                            {formatDateTime(user.telegram_linked_at)}
                          </span>
                        ) : null}
                      </div>
                    </Td>
                    <Td align="right">
                      <div className="flex justify-end gap-1">
                        {can("user.telegram_unlink") &&
                        user.telegram_link_status === "LINKED" ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              confirm({
                                title: "Telegram bog'lanishini uzish",
                                description: `${user.full_name} keyingi /start da telefon raqamini qayta tasdiqlaydi.`,
                                confirmLabel: "Uzish",
                                requireReason: true,
                                onConfirm: (reason) =>
                                  runAction(user, "telegram-unlink", reason),
                              })
                            }
                          >
                            Telegramni uzish
                          </Button>
                        ) : null}

                        {can("user.suspend") ? (
                          user.status === "SUSPENDED" ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                confirm({
                                  title: "Hisobni tiklash",
                                  description: `${user.full_name} qayta kira oladi.`,
                                  confirmLabel: "Tiklash",
                                  onConfirm: () => runAction(user, "reactivate", ""),
                                })
                              }
                            >
                              Tiklash
                            </Button>
                          ) : (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() =>
                                confirm({
                                  title: "Hisobni bloklash",
                                  description: `${user.full_name} tizimga kira olmaydi va barcha sessiyalari darhol yopiladi.`,
                                  confirmLabel: "Bloklash",
                                  tone: "danger",
                                  requireReason: true,
                                  onConfirm: (reason) =>
                                    runAction(user, "suspend", reason),
                                })
                              }
                            >
                              Bloklash
                            </Button>
                          )
                        ) : null}
                      </div>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <Pagination
              count={data.count}
              page={page}
              pageSize={PAGE_SIZE}
              onChange={setPage}
            />
          </>
        ) : null}
      </Card>

      <ConfirmModal request={request} onClose={close} />
    </>
  );
}
