/**
 * Foydalanuvchi 360° — bitta odam haqidagi hamma narsa bitta sahifada.
 *
 * Asosiy ma'lumot bitta so'rovdan (`GET /admin/users/{uuid}/`): profil,
 * rollar, shartnomalar, pattachi portfeli, kassir bozorlari, qarz, Telegram
 * tarixi, audit. Sotuvchining to'lovlari, naqd e'lonlari va murojaatlari
 * tab ochilganda alohida (sahifalangan) yuklanadi.
 *
 * Qarz frontendda HISOBLANMAYDI — backend `debt_for_user()` natijasi.
 */

import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { AuditDiff } from "@/components/AuditDiff";
import { ConfirmModal, useConfirm } from "@/components/ConfirmModal";
import { EntityHeader } from "@/components/EntityHeader";
import { MoneyCell } from "@/components/MoneyCell";
import { PermissionGate } from "@/components/PermissionGate";
import { StatGrid } from "@/components/StatGrid";
import { StatusBadge } from "@/components/StatusBadge";
import { useToast } from "@/components/Toast";
import {
  Badge,
  Button,
  Card,
  DetailList,
  EmptyState,
  Pagination,
  Section,
  Tabs,
  Table,
  TableSkeleton,
  Td,
  Th,
  Timeline,
  Tr,
} from "@/components/ui";
import { UserAuditPanel } from "@/features/audit/UserAuditPanel";
import { useAuth } from "@/features/auth/AuthProvider";
import { DebtTracePanel, PaymentCalendar } from "@/features/finance/DebtTrace";
import { SetPasswordModal } from "@/features/people/SetPasswordModal";
import { ROLE_LABEL, RoleAssignmentsPanel } from "@/features/security/RoleAssignments";
import { ApiError, api, qs } from "@/lib/api";
import { useUrlParam } from "@/lib/filters";
import { formatAgo, formatDate, formatDateTime, formatPhone } from "@/lib/format";
import { formatUzsShort } from "@/lib/money";
import type { Paginated, SellerControl, UserDetail } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type TabKey = "overview" | "roles" | "debt" | "calendar" | "payments" | "cash" | "support" | "notifications" | "telegram" | "audit";

const TELEGRAM_EVENT: Record<string, string> = {
  LINKED: "Telegram ulandi",
  UNLINKED_BY_ADMIN: "Admin uzdi",
  REBIND_BLOCKED: "Qayta ulanishga urinish bloklandi",
};

export function UserDetailPage({ backTo = "/users", backLabel = "Foydalanuvchilar" }: { backTo?: string; backLabel?: string }) {
  const { id = "" } = useParams();
  const { session, can } = useAuth();
  const toast = useToast();
  const { request, confirm, close } = useConfirm();
  const [tab, setTab] = useUrlParam("tab", "overview");
  const [passwordOpen, setPasswordOpen] = useState(false);
  const { data, initialLoading, error, reload } = useApi<UserDetail>(`/admin/users/${id}/`);

  if (error) {
    return (
      <Card>
        <ApiErrorState error={error} title="Foydalanuvchi topilmadi" onRetry={reload} />
      </Card>
    );
  }
  if (initialLoading || !data) {
    return (
      <Card>
        <TableSkeleton rows={6} />
      </Card>
    );
  }

  const isSelf = session?.user.public_id === data.public_id;
  const isSeller = data.tenants.length > 0;
  const tenantIds = data.tenants.map((t) => t.id);

  async function act(action: "suspend" | "reactivate" | "telegram-unlink", reason: string) {
    try {
      await api.post(`/admin/users/${id}/${action}/`, { reason });
      toast.success({ suspend: "Hisob bloklandi", reactivate: "Hisob tiklandi", "telegram-unlink": "Telegram uzildi" }[action]);
      reload();
    } catch (caught) {
      toast.error(caught instanceof ApiError ? caught.friendlyMessage : "Amal bajarilmadi.");
    }
  }

  const tabs: Array<{ value: TabKey; label: string; count?: number | null }> = [
    { value: "overview", label: "Umumiy" },
    { value: "roles", label: "Rollar", count: data.role_assignments.filter((r) => r.status === "ACTIVE").length },
    ...(isSeller
      ? ([
          { value: "debt", label: "Qarz izi" },
          { value: "calendar", label: "Kalendar" },
          { value: "payments", label: "To'lovlar" },
          { value: "cash", label: "Naqd e'lonlari" },
          { value: "support", label: "Murojaatlar" },
        ] as const)
      : []),
    ...(can("billing.health_view") ? [{ value: "notifications" as const, label: "Bildirishnomalar" }] : []),
    { value: "telegram", label: "Telegram", count: data.telegram_events.length },
    { value: "audit", label: "Audit", count: data.audit_timeline.length },
  ];

  return (
    <>
      <EntityHeader
        backTo={backTo}
        backLabel={backLabel}
        title={data.full_name}
        status={data.status}
        badges={<StatusBadge value={data.telegram_link_status} />}
        subtitle={`${formatPhone(data.phone_normalized)} · ${data.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "rol yo'q"}`}
        actions={
          isSelf ? (
            <Badge value="INFO" label="Bu sizning hisobingiz" tone="brand" />
          ) : (
            <>
              <PermissionGate permission="user.telegram_unlink">
                {data.telegram_link_status === "LINKED" ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      confirm({
                        title: "Telegram bog'lanishini uzish",
                        description: `${data.full_name} keyingi /start da telefon raqamini qayta tasdiqlaydi.`,
                        confirmLabel: "Uzish",
                        requireReason: true,
                        onConfirm: (reason) => act("telegram-unlink", reason),
                      })
                    }
                  >
                    Telegramni uzish
                  </Button>
                ) : null}
              </PermissionGate>
              <PermissionGate permission="user.update">
                {data.status === "SUSPENDED" || data.status === "TERMINATED" ? null : (
                  <Button size="sm" variant="secondary" onClick={() => setPasswordOpen(true)}>
                    {data.has_password ? "Parolni almashtirish" : "Parol o'rnatish"}
                  </Button>
                )}
              </PermissionGate>
              <PermissionGate permission="user.suspend">
                {data.status === "SUSPENDED" ? (
                  <Button size="sm" onClick={() => confirm({ title: "Hisobni tiklash", description: `${data.full_name} qayta kira oladi.`, confirmLabel: "Tiklash", onConfirm: () => act("reactivate", "") })}>
                    Tiklash
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() =>
                      confirm({
                        title: "Hisobni bloklash",
                        description: `${data.full_name} tizimga kira olmaydi va barcha admin sessiyalari darhol yopiladi.`,
                        confirmLabel: "Bloklash",
                        tone: "danger",
                        requireReason: true,
                        onConfirm: (reason) => act("suspend", reason),
                      })
                    }
                  >
                    Bloklash
                  </Button>
                )}
              </PermissionGate>
            </>
          )
        }
        facts={[
          { label: "Yaratilgan", value: formatDate(data.created_at) },
          { label: "Telegram ID", value: data.telegram_user_id ?? "—" },
          { label: "Telegram ulangan", value: data.telegram_linked_at ? formatDateTime(data.telegram_linked_at) : "—" },
          { label: "Brauzerdan kirish", value: data.has_password ? "Parol o'rnatilgan" : "Parol yo'q" },
          { label: "Panelga oxirgi kirish", value: data.last_login ? formatAgo(data.last_login) : "—" },
          {
            label: "Faol admin sessiyalari",
            value: data.active_sessions ? <Link className="text-[var(--color-brand)] hover:underline" to={`/sessions?q=${encodeURIComponent(data.full_name)}`}>{data.active_sessions} ta →</Link> : 0,
          },
        ]}
      />

      <SetPasswordModal
        open={passwordOpen}
        userPublicId={data.public_id}
        userName={data.full_name}
        hasPassword={data.has_password}
        onClose={() => setPasswordOpen(false)}
        onSaved={() => {
          toast.success(data.has_password ? "Parol almashtirildi" : "Parol o'rnatildi");
          reload();
        }}
      />

      <div className="mb-4">
        <Tabs label="Foydalanuvchi bo'limlari" tabs={tabs} value={tab as TabKey} onChange={setTab} />
      </div>

      {tab === "overview" ? <Overview data={data} /> : null}
      {tab === "roles" ? <RoleAssignmentsPanel userPublicId={data.public_id} isSelf={isSelf} /> : null}
      {tab === "debt" && isSeller ? <SellerDebt userId={data.public_id} tenantIds={tenantIds} /> : null}
      {tab === "calendar" && isSeller ? <SellerCalendar userId={data.public_id} tenantIds={tenantIds} /> : null}
      {tab === "notifications" ? <UserNotifications userId={data.public_id} /> : null}
      {tab === "payments" && isSeller ? <SellerPayments tenantIds={tenantIds} /> : null}
      {tab === "cash" && isSeller ? <SellerCash tenantIds={tenantIds} /> : null}
      {tab === "support" && isSeller ? <SellerSupport tenantIds={tenantIds} /> : null}
      {tab === "telegram" ? (
        <Section title="Telegram bog'lanish tarixi" description="Avtomatik qayta ulash taqiqlangan — har bir o'zgarish shu yerda">
          <Timeline
            empty="Hodisa yo'q"
            items={data.telegram_events.map((event) => ({
              at: event.created_at,
              title: TELEGRAM_EVENT[event.event_type] ?? event.event_type,
              actor: event.performed_by,
              tone: event.event_type === "LINKED" ? "success" : event.event_type === "REBIND_BLOCKED" ? "danger" : "warning",
              description: [event.telegram_user_id ? `ID ${event.telegram_user_id}` : null, event.reason || null].filter(Boolean).join(" · "),
            }))}
          />
        </Section>
      ) : null}
      {tab === "audit" ? (can("audit.view") ? <UserAuditPanel userId={data.public_id} /> : <UserAudit events={data.audit_timeline} />) : null}

      <ConfirmModal request={request} onClose={close} />
    </>
  );
}

function Overview({ data }: { data: UserDetail }) {
  const navigate = useNavigate();
  return (
    <div className="space-y-4">
      {data.finance ? (
        <StatGrid
          columns={5}
          items={[
            { label: "Joriy qarz", value: formatUzsShort(data.finance.outstanding_tiyin), tone: data.finance.outstanding_tiyin > 0 ? "negative" : "positive", info: "Hisoblangan − taqsimlangan to'lovlar (backend hisoblaydi)." },
            { label: "Avans", value: formatUzsShort(data.finance.available_credit_tiyin), tone: "muted" },
            { label: "To'lanmagan kunlar", value: data.finance.unpaid_charge_count },
            { label: "Kechikish", value: data.finance.overdue_days ? `${data.finance.overdue_days} kun` : "—", tone: data.finance.overdue_days > 7 ? "negative" : "default" },
            { label: "Tasdiqlangan to'lovlar", value: data.finance.confirmed_payment_count, hint: data.finance.last_payment_at ? `oxirgisi ${formatAgo(data.finance.last_payment_at)}` : "hali to'lov yo'q" },
          ]}
        />
      ) : null}

      {data.seller_control ? <SellerControlSection control={data.seller_control} sellerId={data.public_id} /> : null}

      {data.contracts.length ? (
        <Section title="Shartnomalar" bodyClassName="p-0">
          <Table>
            <thead>
              <tr>
                <Th>Joy</Th>
                <Th>Bozor / sektor</Th>
                <Th>Savdo turi</Th>
                <Th align="right">Kunlik tarif</Th>
                <Th>Davr</Th>
                <Th>Holat</Th>
              </tr>
            </thead>
            <tbody>
              {data.contracts.map((c) => (
                <Tr key={c.public_id} onClick={() => navigate(`/contracts/${c.public_id}`)}>
                  <Td className="num font-medium">{c.market_place}</Td>
                  <Td>{c.market} · {c.sector}</Td>
                  <Td className="text-xs">{c.trade_type || "—"}</Td>
                  <Td align="right"><MoneyCell tiyin={c.daily_rate_tiyin} /></Td>
                  <Td className="num text-xs">{formatDate(c.start_date)} → {c.end_date ? formatDate(c.end_date) : "muddatsiz"}</Td>
                  <Td><StatusBadge value={c.status} /></Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Section>
      ) : null}

      {data.collector ? (
        <Section
          title="Pattachi portfeli"
          description={`${data.collector.active_sectors} ta faol sektor`}
          actions={<Link to={`/collectors/${data.public_id}`} className="text-xs font-medium text-[var(--color-brand)] hover:underline">Pattachi 360° →</Link>}
          bodyClassName="p-0"
        >
          <Table>
            <thead>
              <tr><Th>Sektor</Th><Th>Bozor</Th><Th>Holat</Th><Th>Davr</Th></tr>
            </thead>
            <tbody>
              {data.collector.assignments.map((a) => (
                <Tr key={a.id}>
                  <Td><span className="font-medium">{a.sector}</span> <span className="text-xs text-[var(--color-ink-muted)]">{a.sector_name}</span></Td>
                  <Td>{a.market}</Td>
                  <Td><StatusBadge value={a.status} /></Td>
                  <Td className="num text-xs">{formatDate(a.valid_from)}{a.valid_to ? ` → ${formatDate(a.valid_to)}` : ""}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Section>
      ) : null}

      {data.cashier ? (
        <Section
          title="Kassir"
          actions={<Link to={`/cashiers/${data.public_id}`} className="text-xs font-medium text-[var(--color-brand)] hover:underline">Kassir 360° →</Link>}
        >
          <DetailList columns={2} items={[{ label: "Bozorlar", value: data.cashier.markets.map((m) => m.name).join(", ") }]} />
        </Section>
      ) : null}

      {data.tenants.length ? (
        <Section title="Ijarachi profillari" description="Bir shaxs turli bozorlarda alohida ijarachi bo'lishi mumkin">
          <DetailList
            columns={3}
            items={data.tenants.map((t) => ({ label: t.market, value: <>{t.display_name} <StatusBadge value={t.status} /></> }))}
          />
        </Section>
      ) : null}

      {data.notes ? (
        <Section title="Izoh">
          <p className="whitespace-pre-wrap text-[13px]">{data.notes}</p>
        </Section>
      ) : null}

      {!data.finance && !data.collector && !data.cashier && !data.contracts.length ? (
        <Card>
          <EmptyState compact title="Operatsion bog'lanish yo'q" description="Bu hisob sotuvchi, pattachi yoki kassir emas. Rollarini «Rollar» bo'limida ko'ring." />
        </Card>
      ) : null}
    </div>
  );
}

const DECLARATION_ORDER: Array<{ status: string; label: string; tone: "warning" | "positive" | "negative" | "muted" }> = [
  { status: "WAITING_COLLECTOR_CONFIRMATION", label: "Kutilmoqda", tone: "warning" },
  { status: "COLLECTOR_CONFIRMED", label: "Tasdiqlandi", tone: "positive" },
  { status: "DISPUTED", label: "Nizoli", tone: "negative" },
  { status: "REJECTED", label: "Rad etildi", tone: "negative" },
  { status: "CANCELLED", label: "Bekor qilindi", tone: "muted" },
];

/**
 * Sotuvchi nazorati: bugungi hisoblanma, har joyning mas'ul pattachisi, to'lov
 * kanallari va «Naqd berdim» so'rovlari holati. Raqamlar backenddan — qamrov
 * bilan cheklangan (boshqa bozordagi ijara bu yerga qo'shilmaydi).
 */
function SellerControlSection({ control, sellerId }: { control: SellerControl; sellerId: string }) {
  const channels = control.payments.by_channel;
  const declarations = control.cash_declarations;
  const waiting = declarations.WAITING_COLLECTOR_CONFIRMATION;
  return (
    <>
      <StatGrid
        columns={6}
        items={[
          {
            label: "Bugungi hisoblanma",
            value: formatUzsShort(control.today_charge_tiyin),
            hint: `${control.today_charge_count} ta joy · ${formatDate(control.as_of)}`,
            tone: "debt",
          },
          { label: "Naqd (tasdiqlangan)", value: formatUzsShort(channels.cash.confirmed_tiyin), hint: `${channels.cash.confirmed_count} ta`, tone: "cash", href: `/sellers/${sellerId}?tab=payments` },
          { label: "QR", value: formatUzsShort(channels.qr.confirmed_tiyin), hint: `${channels.qr.confirmed_count} ta`, tone: "online" },
          { label: "Online", value: formatUzsShort(channels.online.confirmed_tiyin), hint: `${channels.online.confirmed_count} ta`, tone: "online" },
          {
            label: "Bekor qilingan (reversal)",
            value: formatUzsShort(control.payments.reversed.tiyin),
            hint: `${control.payments.reversed.count} ta`,
            tone: control.payments.reversed.count ? "warning" : "muted",
          },
          {
            label: "«Naqd berdim» kutilmoqda",
            value: waiting?.count ?? 0,
            hint: waiting?.tiyin ? formatUzsShort(waiting.tiyin) : "yo'q",
            tone: waiting?.count ? "warning" : "muted",
            href: `/sellers/${sellerId}?tab=cash`,
          },
        ]}
      />

      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <Section title="Savdo joylari va mas'ul pattachi" description="Naqd so'rovi shu pattachiga yo'naltiriladi" bodyClassName="p-0">
          {control.places.length ? (
            <Table>
              <thead>
                <tr>
                  <Th>Joy</Th>
                  <Th>Bozor / sektor</Th>
                  <Th>Savdo turi</Th>
                  <Th align="right">Patta (kunlik)</Th>
                  <Th>Pattachi</Th>
                </tr>
              </thead>
              <tbody>
                {control.places.map((place) => (
                  <Tr key={place.contract_public_id}>
                    <Td className="num font-medium">
                      <Link className="hover:underline" to={`/contracts/${place.contract_public_id}`}>{place.market_place}</Link>
                    </Td>
                    <Td>{place.market} · {place.sector}</Td>
                    <Td className="text-xs">{place.trade_type || "—"}</Td>
                    <Td align="right"><MoneyCell tiyin={place.daily_rate_tiyin} /></Td>
                    <Td>
                      {place.collector ? (
                        <Link className="text-[var(--color-brand)] hover:underline" to={`/collectors/${place.collector.public_id}`}>
                          {place.collector.full_name}
                        </Link>
                      ) : (
                        <Badge value="WARNING" label="Biriktirilmagan" tone="warning" />
                      )}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          ) : (
            <EmptyState compact title="Faol savdo joyi yo'q" />
          )}
        </Section>

        <Section title="«Naqd berdim» so'rovlari" description="Holat bo'yicha, barcha davr">
          <dl className="space-y-2 text-[13px]">
            {DECLARATION_ORDER.map((row) => {
              const item = declarations[row.status] ?? { count: 0, tiyin: 0 };
              return (
                <div key={row.status} className="flex items-center justify-between gap-3">
                  <dt>
                    <Link className="hover:underline" to={`/sellers/${sellerId}?tab=cash&status=${row.status}`}>{row.label}</Link>
                  </dt>
                  <dd className="num flex items-center gap-2">
                    <span className="font-semibold">{item.count}</span>
                    <span className="text-xs text-[var(--color-ink-muted)]">{item.tiyin ? formatUzsShort(item.tiyin) : ""}</span>
                  </dd>
                </div>
              );
            })}
          </dl>
        </Section>
      </div>
    </>
  );
}

/** Sotuvchining bir nechta ijarachi profili bo'lishi mumkin — tanlagich. */
function useTenantPicker(tenantIds: number[]) {
  const [tenant, setTenant] = useState(String(tenantIds[0] ?? ""));
  const picker =
    tenantIds.length > 1 ? (
      <select className="h-8 rounded-[var(--radius-control)] border border-[var(--color-line)] px-2 text-[13px]" value={tenant} onChange={(e) => setTenant(e.target.value)} aria-label="Ijarachi profili">
        {tenantIds.map((tid) => <option key={tid} value={tid}>Profil #{tid}</option>)}
      </select>
    ) : null;
  return { tenant, picker };
}

interface RelatedRow {
  public_id: string;
  [key: string]: unknown;
}

function RelatedTable({
  title,
  endpoint,
  params,
  columns,
  link,
  actions,
  empty,
}: {
  title: string;
  endpoint: string;
  params: Record<string, string | number | undefined>;
  columns: Array<{ label: string; render: (row: RelatedRow) => ReactNode; align?: "right" }>;
  link?: (row: RelatedRow) => string;
  actions?: ReactNode;
  empty: string;
}) {
  const navigate = useNavigate();
  const [page, setPage] = useState(1);
  const { data, initialLoading, error, reload } = useApi<Paginated<RelatedRow>>(`${endpoint}${qs({ ...params, page })}`);
  return (
    <Section title={title} actions={actions} bodyClassName="p-0">
      {error ? (
        <ApiErrorState compact error={error} title="Yuklanmadi" onRetry={reload} />
      ) : initialLoading ? (
        <TableSkeleton rows={4} />
      ) : !data?.results.length ? (
        <EmptyState compact title={empty} />
      ) : (
        <>
          <Table>
            <thead>
              <tr>{columns.map((c) => <Th key={c.label} align={c.align}>{c.label}</Th>)}</tr>
            </thead>
            <tbody>
              {data.results.map((row) => (
                <Tr key={row.public_id} onClick={link ? () => navigate(link(row)) : undefined}>
                  {columns.map((c) => <Td key={c.label} align={c.align}>{c.render(row)}</Td>)}
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination count={data.count} page={page} pageSize={25} onChange={setPage} />
        </>
      )}
    </Section>
  );
}

const text = (value: unknown) => (value === null || value === undefined || value === "" ? "—" : String(value));

const PAYMENT_STATUS_OPTIONS = [
  { value: "", label: "Barcha holatlar" },
  { value: "CONFIRMED", label: "Tasdiqlangan" },
  { value: "PENDING", label: "Kutilmoqda" },
  { value: "REVERSED", label: "Bekor qilingan" },
  { value: "FAILED", label: "Muvaffaqiyatsiz" },
];
const PAYMENT_CHANNEL_OPTIONS = [
  { value: "", label: "Barcha usullar" },
  { value: "cash", label: "Naqd" },
  { value: "qr", label: "QR" },
  { value: "online", label: "Online" },
];
const DECLARATION_STATUS_OPTIONS = [
  { value: "", label: "Barcha holatlar" },
  ...DECLARATION_ORDER.map((row) => ({ value: row.status, label: row.label })),
];

function FilterSelect({ label, value, options, onChange }: { label: string; value: string; options: Array<{ value: string; label: string }>; onChange: (value: string) => void }) {
  return (
    <select
      className="h-8 rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface)] px-2 text-[13px]"
      value={value}
      aria-label={label}
      onChange={(event) => onChange(event.target.value)}
    >
      {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
    </select>
  );
}

/** QR/online/naqd — backend `method`/`source` maydonlariga moslashtirilgan filtr. */
function channelParams(channel: string): Record<string, string | undefined> {
  if (channel === "cash") return { method: "CASH" };
  if (channel === "qr") return { source: "QR_SESSION" };
  if (channel === "online") return { method: "ONLINE", source: "SELLER_ONLINE" };
  return {};
}

function SellerPayments({ tenantIds }: { tenantIds: number[] }) {
  const { tenant, picker } = useTenantPicker(tenantIds);
  const [status, setStatus] = useUrlParam("pstatus", "");
  const [channel, setChannel] = useUrlParam("pchannel", "");
  return (
    <RelatedTable
      title="To'lovlar"
      endpoint="/admin/payments/"
      params={{ seller: tenant, status: status || undefined, ...channelParams(channel) }}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <FilterSelect label="To'lov usuli" value={channel} options={PAYMENT_CHANNEL_OPTIONS} onChange={setChannel} />
          <FilterSelect label="To'lov holati" value={status} options={PAYMENT_STATUS_OPTIONS} onChange={setStatus} />
          {picker}
        </div>
      }
      empty="To'lov yo'q"
      link={(row) => `/payments/${row.public_id}`}
      columns={[
        { label: "Vaqt", render: (r) => formatDateTime(text(r.created_at)) },
        { label: "Joy", render: (r) => text(r.market_place_code) },
        { label: "Usul", render: (r) => <StatusBadge value={text(r.provider ?? r.method)} /> },
        { label: "Manba", render: (r) => <StatusBadge value={text(r.source)} /> },
        { label: "Summa", align: "right", render: (r) => <MoneyCell tiyin={Number(r.amount_tiyin)} /> },
        { label: "Holat", render: (r) => <StatusBadge value={text(r.status)} /> },
      ]}
    />
  );
}

function SellerCash({ tenantIds }: { tenantIds: number[] }) {
  const { tenant, picker } = useTenantPicker(tenantIds);
  const [status, setStatus] = useUrlParam("status", "");
  return (
    <RelatedTable
      title="Naqd e'lonlari"
      endpoint="/admin/cash/"
      params={{ seller: tenant, status: status || undefined }}
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <FilterSelect label="So'rov holati" value={status} options={DECLARATION_STATUS_OPTIONS} onChange={setStatus} />
          {picker}
        </div>
      }
      empty="Naqd e'loni yo'q"
      link={(row) => `/cash/${row.public_id}`}
      columns={[
        { label: "Vaqt", render: (r) => formatDateTime(text(r.declared_at)) },
        { label: "Joy", render: (r) => text(r.shop) },
        { label: "Pattachi", render: (r) => text(r.collector) },
        { label: "Summa", align: "right", render: (r) => <MoneyCell tiyin={Number(r.amount_tiyin)} /> },
        { label: "Holat", render: (r) => <StatusBadge value={text(r.status)} /> },
      ]}
    />
  );
}

function SellerSupport({ tenantIds }: { tenantIds: number[] }) {
  const { tenant, picker } = useTenantPicker(tenantIds);
  return (
    <RelatedTable
      title="Murojaatlar"
      endpoint="/admin/support/"
      params={{ seller: tenant }}
      actions={picker}
      empty="Murojaat yo'q"
      link={(row) => `/support/${row.public_id}`}
      columns={[
        { label: "Raqam", render: (r) => <span className="num font-medium">{text(r.reference)}</span> },
        { label: "Mavzu", render: (r) => text(r.subject) },
        { label: "Oxirgi xabar", render: (r) => formatDateTime(text(r.last_message_at)) },
        { label: "Operator", render: (r) => text(r.assigned_to) },
        { label: "Holat", render: (r) => <StatusBadge value={text(r.status)} /> },
      ]}
    />
  );
}

function SellerDebt({ userId, tenantIds }: { userId: string; tenantIds: number[] }) {
  const { tenant, picker } = useTenantPicker(tenantIds);
  return (
    <>
      {picker ? <div className="mb-3">{picker}</div> : null}
      <DebtTracePanel key={tenant} endpoint={`/admin/sellers/${userId}/debt-trace/`} extra={tenantIds.length > 1 ? { tenant } : {}} exportName="sotuvchi-qarz-izi.csv" />
    </>
  );
}

function SellerCalendar({ userId, tenantIds }: { userId: string; tenantIds: number[] }) {
  const { tenant, picker } = useTenantPicker(tenantIds);
  return (
    <>
      {picker ? <div className="mb-3">{picker}</div> : null}
      <PaymentCalendar endpoint={`/admin/sellers/${userId}/debt-trace/`} extra={tenantIds.length > 1 ? { tenant } : {}} />
    </>
  );
}

function UserNotifications({ userId }: { userId: string }) {
  return (
    <RelatedTable
      title="Bildirishnomalar"
      endpoint="/admin/notifications/queue/"
      params={{ recipient: userId }}
      empty="Bildirishnoma yuborilmagan"
      columns={[
        { label: "Yaratildi", render: (r) => formatDateTime(text(r.created_at)) },
        { label: "Tur", render: (r) => <code className="text-xs">{text(r.kind)}</code> },
        { label: "Telegram", render: (r) => <StatusBadge value={text(r.telegram_status)} /> },
        { label: "Urinish", align: "right", render: (r) => text(r.attempt_count) },
        { label: "Yuborildi", render: (r) => (r.sent_at ? formatDateTime(text(r.sent_at)) : "—") },
        { label: "O'qildi", render: (r) => (r.read_at ? formatDateTime(text(r.read_at)) : "—") },
        { label: "Xato", render: (r) => <span className="line-clamp-1 max-w-[16rem] text-xs text-[var(--color-danger)]">{r.error ? text(r.error) : ""}</span> },
      ]}
    />
  );
}

function UserAudit({ events }: { events: UserDetail["audit_timeline"] }) {
  const [open, setOpen] = useState<number | null>(null);
  if (!events.length) {
    return <Card><EmptyState compact title="Audit hodisasi yo'q" /></Card>;
  }
  return (
    <Section title="Audit izi" description="Shu hisob ustida va shu hisob tomonidan bajarilgan amallar" bodyClassName="p-0">
      <ul className="divide-y divide-[var(--color-line-soft)]">
        {events.map((event, index) => {
          const hasDiff = Boolean(event.before || event.after);
          return (
            <li key={`${event.created_at}-${index}`} className="px-4 py-2.5">
              <button
                type="button"
                className="flex w-full flex-wrap items-center justify-between gap-2 text-left"
                onClick={() => setOpen(open === index ? null : index)}
                aria-expanded={open === index}
                disabled={!hasDiff}
              >
                <span className="flex items-center gap-2 text-[13px]">
                  <StatusBadge value={event.outcome} />
                  <span className="font-medium">{event.action}</span>
                  <span className="text-xs text-[var(--color-ink-muted)]">{event.actor_label ?? "tizim"}</span>
                </span>
                <span className="num text-xs text-[var(--color-ink-muted)]">
                  {formatDateTime(event.created_at)} {hasDiff ? (open === index ? "▾" : "▸") : ""}
                </span>
              </button>
              {open === index ? (
                <div className="mt-2 rounded-[var(--radius-control)] border border-[var(--color-line)] px-3">
                  <AuditDiff before={event.before} after={event.after} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

/** `/sellers/:id` — xuddi shu 360°, orqaga havola sotuvchilar ro'yxatiga. */
export function Seller360Page() {
  return <UserDetailPage backTo="/sellers" backLabel="Sotuvchilar" />;
}
