/**
 * Rol biriktirmalari paneli — ko'rish, berish, bekor qilish.
 *
 * Qaysi rolni berish mumkinligini BACKEND aytadi (`assignable`): admin faqat
 * o'zida BOR ruxsatlardan tashkil topgan rolni bera oladi. UI bu ro'yxatni
 * faqat ko'rsatadi — tekshiruv `services_admin_roles.grant_role` da.
 */

import { useState, type FormEvent } from "react";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { MarketSelect, SectorSelect } from "@/components/LookupSelect";
import { PermissionGate } from "@/components/PermissionGate";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Button,
  EmptyState,
  Field,
  Input,
  Section,
  Select,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { RoleAssignmentRow, RoleCatalog } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export const ROLE_LABEL: Record<string, string> = {
  OWNER: "Egasi",
  SUPER_ADMIN: "Bosh administrator",
  MARKET_ADMIN: "Bozor administratori",
  FINANCE_ADMIN: "Moliya administratori",
  CASHIER: "Kassir",
  SECTOR_MANAGER: "Sektor boshqaruvchisi",
  COLLECTOR: "Pattachi",
  SELLER: "Sotuvchi",
  AUDITOR: "Auditor",
};

export const SCOPE_LABEL: Record<string, string> = {
  ORGANIZATION: "Tashkilot",
  MARKET: "Bozor",
  SECTOR: "Sektor",
  SELF: "O'zi",
};

export function RoleAssignmentsPanel({ userPublicId, isSelf }: { userPublicId: string; isSelf: boolean }) {
  const toast = useToast();
  const { request, confirm, close } = useConfirm();
  const [showRevoked, setShowRevoked] = useState(false);
  const list = useApi<{ results: RoleAssignmentRow[]; assignable: string[] }>(`/admin/users/${userPublicId}/roles/`);
  const catalog = useApi<RoleCatalog>("/admin/roles/");

  const rows = (list.data?.results ?? []).filter((row) => showRevoked || row.status === "ACTIVE");
  const assignable = new Set(list.data?.assignable ?? []);

  function revoke(row: RoleAssignmentRow) {
    confirm({
      title: `${row.role_label} rolini bekor qilish`,
      description: `Qamrov: ${row.scope_label}. Foydalanuvchining barcha admin sessiyalari ham yopiladi. Tarix saqlanadi.`,
      confirmLabel: "Bekor qilish",
      tone: "danger",
      requireReason: true,
      onConfirm: async (reason) => {
        try {
          await api.post(`/admin/users/${userPublicId}/roles/${row.id}/revoke/`, { reason });
          toast.success("Rol bekor qilindi");
          list.reload();
        } catch (caught) {
          toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Amal bajarilmadi.");
        }
      },
    });
  }

  return (
    <Section
      title="Rollar va qamrov"
      description="Har bir rol aniq qamrovga bog'langan. Bekor qilingan biriktirma o'chirilmaydi."
      bodyClassName="p-0"
      actions={
        <label className="flex items-center gap-1.5 text-xs text-[var(--color-ink-soft)]">
          <input type="checkbox" checked={showRevoked} onChange={(e) => setShowRevoked(e.target.checked)} />
          Bekor qilinganlar
        </label>
      }
    >
      {list.error ? (
        <ApiErrorState compact error={list.error} title="Rollar yuklanmadi" onRetry={list.reload} />
      ) : list.initialLoading ? (
        <TableSkeleton rows={3} />
      ) : !rows.length ? (
        <EmptyState compact title="Faol rol yo'q" description="Bu hisob hech qayerga kira olmaydi." />
      ) : (
        <Table>
          <thead>
            <tr>
              <Th>Rol</Th>
              <Th>Qamrov</Th>
              <Th>Holat</Th>
              <Th>Berilgan</Th>
              <Th>Kim bergan</Th>
              <Th align="right" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <Tr key={row.id}>
                <Td>
                  <span className="font-medium">{row.role_label}</span>
                  {row.note ? <span className="block text-xs text-[var(--color-ink-muted)]">{row.note}</span> : null}
                </Td>
                <Td>
                  <span className="text-xs text-[var(--color-ink-muted)]">{SCOPE_LABEL[row.scope_level]}:</span> {row.scope_label}
                </Td>
                <Td><StatusBadge value={row.status} /></Td>
                <Td className="num text-xs">
                  {formatDate(row.valid_from)}
                  {row.valid_to ? ` → ${formatDate(row.valid_to)}` : ""}
                </Td>
                <Td className="text-xs">{row.granted_by ?? "tizim"}{row.revoked_by ? ` · olib tashladi: ${row.revoked_by}` : ""}</Td>
                <Td align="right">
                  {row.status === "ACTIVE" && !isSelf && assignable.has(row.role) ? (
                    <PermissionGate permission="role.assign">
                      <Button size="xs" variant="ghost" onClick={() => revoke(row)}>Bekor qilish</Button>
                    </PermissionGate>
                  ) : null}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}

      {!isSelf ? (
        <PermissionGate permission="role.assign">
          <GrantRoleForm
            userPublicId={userPublicId}
            catalog={catalog.data}
            assignable={list.data?.assignable ?? []}
            onGranted={list.reload}
          />
        </PermissionGate>
      ) : (
        <p className="border-t border-[var(--color-line)] px-4 py-3 text-xs text-[var(--color-ink-muted)]">
          O'z rollaringizni o'zgartira olmaysiz — bu boshqa administrator tomonidan qilinadi.
        </p>
      )}
      <ConfirmModal request={request} onClose={close} />
    </Section>
  );
}

function GrantRoleForm({
  userPublicId,
  catalog,
  assignable,
  onGranted,
}: {
  userPublicId: string;
  catalog: RoleCatalog | null;
  assignable: string[];
  onGranted: () => void;
}) {
  const toast = useToast();
  const [role, setRole] = useState("");
  const [marketId, setMarketId] = useState("");
  const [sectorId, setSectorId] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const level = catalog?.roles.find((r) => r.role === role)?.scope_level;
  const selectable = assignable.filter((r) => !catalog?.self_service_roles.includes(r));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (!role) return;
    if (level === "MARKET" && !marketId) return setError("Bozorni tanlang.");
    if (level === "SECTOR" && !sectorId) return setError("Sektorni tanlang.");
    setBusy(true);
    try {
      await api.post(`/admin/users/${userPublicId}/roles/`, {
        role,
        market_id: level === "MARKET" ? Number(marketId) : undefined,
        sector_id: level === "SECTOR" ? Number(sectorId) : undefined,
        note,
      });
      toast.success(`${ROLE_LABEL[role] ?? role} roli berildi`);
      setRole("");
      setMarketId("");
      setSectorId("");
      setNote("");
      onGranted();
    } catch (caught) {
      setError(caught instanceof ApiError ? (caught.kind === "validation" ? caught.message : caught.friendlyMessage) : "Rol berilmadi.");
    } finally {
      setBusy(false);
    }
  }

  if (!selectable.length) {
    return (
      <p className="border-t border-[var(--color-line)] px-4 py-3 text-xs text-[var(--color-ink-muted)]">
        Siz bera oladigan rol yo'q — admin faqat o'zida mavjud ruxsatlardan tashkil topgan rolni bera oladi.
      </p>
    );
  }

  return (
    <form onSubmit={submit} className="grid gap-3 border-t border-[var(--color-line)] p-4 md:grid-cols-[1fr_1fr_1fr_auto] md:items-end">
      <Field label="Yangi rol">
        <Select value={role} onChange={(e) => setRole(e.target.value)} aria-label="Rol">
          <option value="">Tanlang</option>
          {selectable.map((value) => (
            <option key={value} value={value}>{ROLE_LABEL[value] ?? value}</option>
          ))}
        </Select>
      </Field>
      {level === "MARKET" ? (
        <Field label="Bozor"><MarketSelect value={marketId} onChange={setMarketId} allLabel="Tanlang" /></Field>
      ) : level === "SECTOR" ? (
        <Field label="Sektor"><SectorSelect value={sectorId} onChange={setSectorId} allLabel="Tanlang" /></Field>
      ) : level === "ORGANIZATION" ? (
        <p className="pb-2 text-xs text-[var(--color-ink-muted)]">Tashkilot darajasidagi rol — sizning tashkilotingizga beriladi.</p>
      ) : (
        <span />
      )}
      <Field label="Izoh">
        <Input value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder="Nega beriladi" />
      </Field>
      <Button type="submit" loading={busy} disabled={!role}>Rol berish</Button>
      {error ? <p role="alert" className="text-[13px] text-[var(--color-danger)] md:col-span-4">{error}</p> : null}
    </form>
  );
}
