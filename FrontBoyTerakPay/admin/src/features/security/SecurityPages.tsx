/**
 * Xavfsizlik: monitoring, admin sessiyalari va rollar.
 *
 * Ma'lumot ilgari ham bor edi (audit jurnali), lekin «kecha nechta
 * muvaffaqiyatsiz kirish bo'ldi?» degan savolga javob beradigan joy yo'q
 * edi. Bu sahifalar FAQAT O'QIYDI — yagona istisno: sessiyani yopish va rol
 * berish/bekor qilish (ikkalasi ham sabab bilan va auditga yoziladi).
 *
 * IP manzillar ataylab maskalanmaydi — bu aynan xavfsizlik ma'lumoti.
 */

import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { PermissionGate } from "@/components/PermissionGate";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  SearchInput,
  Section,
  Segmented,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Toolbar,
  Tr,
} from "@/components/ui";
import { ROLE_LABEL, SCOPE_LABEL } from "@/features/security/RoleAssignments";
import { ApiError, api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatAgo, formatDateTime, formatPhone } from "@/lib/format";
import type { AdminAccountRow, AdminSessionRow, RoleCatalog, SecurityEvent, SecurityOverview } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const ACTION_LABEL: Record<string, string> = {
  ADMIN_LOGIN_FAILED: "Kirish rad etildi",
  ADMIN_LOGIN_LOCKED: "Hisob qulflandi",
  ACCESS_DENIED_SUSPENDED: "Bloklangan hisob kirmoqchi bo'ldi",
  ACCOUNT_REBIND_ATTEMPT: "Telegram qayta ulash urinishi",
  CONTACT_REJECTED_FOREIGN: "Begona kontakt",
  MINI_APP_AUTH_FAILED: "Mini App auth rad etildi",
  PAYMENT_REVERSED: "To'lov reversal",
  CASHBOX_ADJUSTED: "Kassa tuzatildi",
  ROLE_GRANTED: "Rol berildi",
  ROLE_REVOKED: "Rol bekor qilindi",
  USER_SUSPENDED: "Hisob bloklandi",
  TELEGRAM_UNLINKED: "Telegram uzildi",
  DAILY_CHARGE_CANCELLED: "Hisoblanma bekor qilindi",
  PAYMENT_CORRECTION_APPLIED: "To'lovga tuzatish",
};

function reasonOf(event: SecurityEvent): string {
  const meta = event.metadata ?? {};
  const parts = [meta.reason, meta.login_masked, meta.target_user].filter((v) => typeof v === "string" && v);
  return parts.join(" · ") || "—";
}

// ================================================================ monitoring
export function SecurityPage() {
  const [hours, setHours] = useUrlParam("hours", "24");
  const [tab, setTab] = useUrlParam("tab", "logins");
  const { data, initialLoading, error, reload, refreshing } = useApi<SecurityOverview>(
    `/admin/security/overview/${qs({ hours })}`,
    { refreshMs: 2 * 60 * 1000 },
  );
  const s = data?.summary;

  return (
    <>
      <PageHeader
        title="Xavfsizlik monitoringi"
        description="Kirish urinishlari, qulflashlar, Telegram hodisalari, rad etilgan callback'lar va yuqori xavfli amallar."
        actions={
          <>
            <Segmented
              label="Davr"
              value={hours}
              onChange={setHours}
              options={[{ value: "1", label: "1 soat" }, { value: "24", label: "24 soat" }, { value: "168", label: "7 kun" }, { value: "720", label: "30 kun" }]}
            />
            <Button variant="secondary" size="sm" icon="refresh" loading={refreshing} onClick={reload}>Yangilash</Button>
          </>
        }
      />

      {error ? (
        <Card className="mb-4"><ApiErrorState error={error} title="Monitoring yuklanmadi" onRetry={reload} /></Card>
      ) : null}

      <StatGrid
        loading={initialLoading}
        columns={6}
        className="mb-4"
        items={[
          { label: "Muvaffaqiyatsiz kirish", value: s?.failed_logins ?? 0, tone: s?.failed_logins ? "warning" : "positive" },
          { label: "Qulflangan hisob", value: s?.lockouts ?? 0, tone: s?.lockouts ? "negative" : "positive", info: "5 ta noto'g'ri paroldan keyin hisob 15 daqiqaga qulflanadi." },
          { label: "Faol sessiya", value: s?.active_sessions ?? 0, href: "/sessions" },
          { label: "Bloklangan kirish", value: s?.blocked_access_attempts ?? 0, tone: s?.blocked_access_attempts ? "warning" : "muted" },
          { label: "Telegram rebind", value: s?.rebind_attempts ?? 0, tone: s?.rebind_attempts ? "warning" : "muted" },
          { label: "Rad etilgan callback", value: s?.rejected_webhooks ?? 0, tone: s?.rejected_webhooks ? "negative" : "muted" },
        ]}
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="min-w-0 space-y-3 xl:col-span-2">
          <Tabs
            label="Xavfsizlik hodisalari"
            value={tab}
            onChange={setTab}
            tabs={[
              { value: "logins", label: "Kirish urinishlari", count: data?.failed_logins.length },
              { value: "sensitive", label: "Xavfli amallar", count: data?.sensitive_actions.length },
              { value: "identity", label: "Telegram / identity", count: data?.identity_events.length },
              { value: "webhooks", label: "Callback'lar", count: data?.rejected_webhooks.length },
            ]}
          />
          {tab === "webhooks" ? (
            <Card padded={false}>
              {initialLoading ? <TableSkeleton rows={4} /> : !data?.rejected_webhooks.length ? <EmptyState compact title="Rad etilgan callback yo'q" /> : (
                <Table>
                  <thead><tr><Th>Vaqt</Th><Th>Provayder</Th><Th>Operatsiya</Th><Th>Holat</Th><Th align="right">Kod</Th><Th>IP</Th></tr></thead>
                  <tbody>
                    {data.rejected_webhooks.map((w, i) => (
                      <Tr key={i}>
                        <Td className="num whitespace-nowrap text-xs">{formatDateTime(w.received_at)}</Td>
                        <Td><StatusBadge value={w.provider} /></Td>
                        <Td>{w.operation ?? "—"}</Td>
                        <Td><StatusBadge value={w.processing_status} /></Td>
                        <Td align="right" className="num">{w.response_code}</Td>
                        <Td className="num text-xs">{w.remote_ip ?? "—"}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              )}
            </Card>
          ) : (
            <EventTable
              loading={initialLoading}
              events={(tab === "sensitive" ? data?.sensitive_actions : tab === "identity" ? data?.identity_events : data?.failed_logins) ?? []}
              empty={tab === "sensitive" ? "Xavfli amal qayd etilmagan" : tab === "identity" ? "Identity hodisasi yo'q" : "Muvaffaqiyatsiz kirish yo'q"}
            />
          )}
        </div>
        <Section title="Eng ko'p urinish qilgan IP" description="Muvaffaqiyatsiz kirishlar bo'yicha" bodyClassName="p-0">
          {!data?.failed_login_by_ip.length ? (
            <EmptyState compact title="Urinish yo'q" />
          ) : (
            <ul className="divide-y divide-[var(--color-line-soft)]">
              {data.failed_login_by_ip.map((row) => (
                <li key={row.ip_address} className="flex items-center justify-between px-4 py-2.5 text-[13px]">
                  <span className="num font-mono text-[12.5px]">{row.ip_address}</span>
                  <Badge value="IP" label={`${row.count} ta`} tone={row.count >= 5 ? "danger" : "warning"} />
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </>
  );
}

function EventTable({ events, loading, empty }: { events: SecurityEvent[]; loading: boolean; empty: string }) {
  return (
    <Card padded={false}>
      {loading ? <TableSkeleton rows={5} /> : !events.length ? <EmptyState compact title={empty} /> : (
        <Table sticky>
          <thead><tr><Th>Vaqt</Th><Th>Hodisa</Th><Th>Kim</Th><Th>Tafsilot</Th><Th>IP</Th></tr></thead>
          <tbody>
            {events.map((event) => (
              <Tr key={event.id}>
                <Td className="num whitespace-nowrap text-xs">{formatDateTime(event.created_at)}</Td>
                <Td>
                  <span className="flex items-center gap-1.5">
                    <StatusBadge value={event.outcome} />
                    <span className="font-medium">{ACTION_LABEL[event.action] ?? event.action}</span>
                  </span>
                </Td>
                <Td className="text-xs">{event.actor_label ?? "—"}{event.actor_role ? <span className="ml-1 text-[var(--color-ink-muted)]">({event.actor_role})</span> : null}</Td>
                <Td className="text-xs">{reasonOf(event)}</Td>
                <Td className="num font-mono text-[11.5px]">{event.ip_address ?? "—"}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  );
}

// ================================================================ sessiyalar
function deviceOf(agent: string | null): string {
  if (!agent) return "—";
  const browser = /Edg\//.test(agent) ? "Edge" : /Chrome\//.test(agent) ? "Chrome" : /Firefox\//.test(agent) ? "Firefox" : /Safari\//.test(agent) ? "Safari" : "Brauzer";
  const os = /Windows/.test(agent) ? "Windows" : /Android/.test(agent) ? "Android" : /iPhone|iPad/.test(agent) ? "iOS" : /Mac OS/.test(agent) ? "macOS" : /Linux/.test(agent) ? "Linux" : "";
  return os ? `${browser} · ${os}` : browser;
}

export function SessionsPage() {
  const toast = useToast();
  const { request, confirm, close } = useConfirm();
  const [includeRevoked, setIncludeRevoked] = useUrlParam("revoked");
  const [search, setSearch] = useUrlParam("q");
  const { data, initialLoading, error, reload } = useApi<{ count: number; results: AdminSessionRow[] }>(
    `/admin/sessions/${qs({ include_revoked: includeRevoked === "1" ? 1 : undefined })}`,
  );

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (data?.results ?? []).filter((row) => !q || row.user_name.toLowerCase().includes(q) || (row.ip_address ?? "").includes(q));
  }, [data, search]);

  function revoke(row: AdminSessionRow) {
    confirm({
      title: "Sessiyani yopish",
      description: `${row.user_name} · ${deviceOf(row.user_agent)} · ${row.ip_address ?? "IP yo'q"}. Keyingi so'rovda qaytadan kirishi kerak bo'ladi.`,
      confirmLabel: "Yopish",
      tone: "danger",
      requireReason: true,
      onConfirm: async (reason) => {
        try {
          await api.post(`/admin/sessions/${encodeURIComponent(row.jti)}/revoke/`, { reason });
          toast.success("Sessiya yopildi");
          reload();
        } catch (caught) {
          toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Sessiya yopilmadi.");
        }
      },
    });
  }

  return (
    <>
      <PageHeader
        title="Admin sessiyalari"
        description="Panelga kim, qaysi qurilmadan kirgan. Access token qisqa (30 daq), refresh sessiyasi server tomonda yopiladi."
      />
      <Card padded={false}>
        <Toolbar
          end={
            <Segmented
              label="Holat"
              value={includeRevoked === "1" ? "all" : "active"}
              onChange={(value) => setIncludeRevoked(value === "all" ? "1" : "")}
              options={[{ value: "active", label: "Faol" }, { value: "all", label: "Yopilganlar bilan" }]}
            />
          }
        >
          <SearchInput className="min-w-[14rem] flex-1" placeholder="Xodim yoki IP" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
        </Toolbar>
        {error ? (
          <ApiErrorState error={error} title="Sessiyalar yuklanmadi" onRetry={reload} />
        ) : initialLoading ? (
          <TableSkeleton />
        ) : !rows.length ? (
          <EmptyState title="Sessiya topilmadi" />
        ) : (
          <Table sticky>
            <thead><tr><Th>Xodim</Th><Th>Qurilma</Th><Th>IP</Th><Th>Kirgan</Th><Th>Oxirgi faollik</Th><Th>Tugaydi</Th><Th align="right" /></tr></thead>
            <tbody>
              {rows.map((row) => (
                <Tr key={row.jti}>
                  <Td>
                    <Link to={`/users/${row.user_public_id}`} className="font-medium hover:text-[var(--color-brand)]">{row.user_name}</Link>
                    {row.is_self ? <span className="ml-1.5"><Badge value="SELF" label="siz" tone="brand" /></span> : null}
                    {row.user_status !== "ACTIVE" ? <span className="ml-1.5"><StatusBadge value={row.user_status} /></span> : null}
                  </Td>
                  <Td className="text-xs"><span title={row.user_agent ?? undefined}>{deviceOf(row.user_agent)}</span></Td>
                  <Td className="num font-mono text-[11.5px]">{row.ip_address ?? "—"}</Td>
                  <Td className="num text-xs">{formatDateTime(row.created_at)}</Td>
                  <Td className="text-xs">{formatAgo(row.last_used_at)}</Td>
                  <Td className="num text-xs">{row.revoked_at ? <StatusBadge value="REVOKED" /> : formatDateTime(row.expires_at)}</Td>
                  <Td align="right">
                    {!row.revoked_at && !row.is_self ? (
                      <PermissionGate permission="user.suspend">
                        <Button size="xs" variant="ghost" onClick={() => revoke(row)}>Yopish</Button>
                      </PermissionGate>
                    ) : null}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      <ConfirmModal request={request} onClose={close} />
    </>
  );
}

// ================================================================ rollar
export function RolesPage() {
  const navigate = useNavigate();
  const [tab, setTab] = useUrlParam("tab", "admins");
  const [search, setSearch] = useUrlParam("q");
  const admins = useApi<{ count: number; results: AdminAccountRow[] }>(tab === "admins" ? "/admin/security/admins/" : null);
  const catalog = useApi<RoleCatalog>("/admin/roles/");

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (admins.data?.results ?? []).filter((row) => !q || row.full_name.toLowerCase().includes(q) || row.phone_normalized.includes(q));
  }, [admins.data, search]);

  return (
    <>
      <PageHeader
        title="Adminlar va rollar"
        description="Kim panelga kira oladi va nima qila oladi. Rol berish foydalanuvchi sahifasining «Rollar» bo'limida — admin faqat o'zida bor ruxsatlardan tashkil topgan rolni bera oladi."
      />
      <div className="mb-4">
        <Tabs
          label="Bo'lim"
          value={tab}
          onChange={setTab}
          tabs={[{ value: "admins", label: "Boshqaruv hisoblari", count: admins.data?.count }, { value: "matrix", label: "Ruxsat matritsasi" }]}
        />
      </div>

      {tab === "admins" ? (
        <Card padded={false}>
          <Toolbar>
            <SearchInput className="min-w-[14rem] flex-1" placeholder="Ism yoki telefon" aria-label="Qidirish" value={search} onChange={(e) => setSearch(e.target.value)} />
          </Toolbar>
          {admins.error ? (
            <ApiErrorState error={admins.error} title="Ro'yxat yuklanmadi" onRetry={admins.reload} />
          ) : admins.initialLoading ? (
            <TableSkeleton />
          ) : !rows.length ? (
            <EmptyState title="Boshqaruv hisobi topilmadi" />
          ) : (
            <Table sticky>
              <thead><tr><Th>Xodim</Th><Th>Rollar va qamrov</Th><Th>Holat</Th><Th>Oxirgi kirish</Th><Th align="right">Sessiyalar</Th></tr></thead>
              <tbody>
                {rows.map((row) => (
                  <Tr key={row.public_id} onClick={() => navigate(`/users/${row.public_id}?tab=roles`)}>
                    <Td>
                      <span className="block font-medium">{row.full_name}</span>
                      <span className="num block text-xs text-[var(--color-ink-muted)]">{formatPhone(row.phone_normalized)}</span>
                    </Td>
                    <Td>
                      <span className="flex flex-wrap gap-1">
                        {row.roles.map((r) => (
                          <Badge key={r.id} value={r.role} label={`${ROLE_LABEL[r.role] ?? r.role} · ${r.scope_label}`} tone="neutral" />
                        ))}
                      </span>
                    </Td>
                    <Td><StatusBadge value={row.status} /></Td>
                    <Td className="text-xs">{formatAgo(row.last_login)}</Td>
                    <Td align="right" className="num">{row.active_sessions || "—"}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      ) : (
        <PermissionMatrix catalog={catalog.data} loading={catalog.initialLoading} error={catalog.error} onRetry={catalog.reload} />
      )}
    </>
  );
}

function PermissionMatrix({ catalog, loading, error, onRetry }: { catalog: RoleCatalog | null; loading: boolean; error: ApiError | null; onRetry: () => void }) {
  if (error) return <Card><ApiErrorState error={error} title="Matritsa yuklanmadi" onRetry={onRetry} /></Card>;
  if (loading || !catalog) return <Card><TableSkeleton /></Card>;
  const assignable = new Set(catalog.assignable);
  return (
    <Card padded={false}>
      <p className="border-b border-[var(--color-line)] px-4 py-3 text-xs text-[var(--color-ink-muted)]">
        Manba: <code>apps/roles/constants.py → ROLE_PERMISSIONS</code>. Belgilangan rollarni siz bera olasiz. Menyu ruxsatga qarab yashirinadi, lekin haqiqiy cheklov backendda.
      </p>
      <Table sticky>
        <thead>
          <tr>
            <Th>Ruxsat</Th>
            {catalog.roles.map((role) => (
              <Th key={role.role} align="center">
                <span className="block whitespace-nowrap">{role.label}</span>
                <span className="block text-[10.5px] font-normal normal-case text-[var(--color-ink-muted)]">
                  {SCOPE_LABEL[role.scope_level]}{assignable.has(role.role) ? " · ✓" : ""}
                </span>
              </Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {catalog.permissions.map((perm) => (
            <Tr key={perm.value}>
              <Td>
                <span className="block text-[12.5px] font-medium">{perm.label}</span>
                <code className="text-[11px] text-[var(--color-ink-muted)]">{perm.value}</code>
              </Td>
              {catalog.roles.map((role) => {
                const has = role.permissions.includes(perm.value);
                return (
                  <Td key={role.role} align="center">
                    {has ? <span className="text-[var(--color-success)]" aria-label="bor">●</span> : <span className="text-[var(--color-line-strong)]" aria-label="yo'q">·</span>}
                  </Td>
                );
              })}
            </Tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}
