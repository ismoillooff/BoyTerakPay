/**
 * Sozlamalar va holat — tizim salomatligi, muhit bayroqlari, hisoblash,
 * zaxira va sessiya.
 *
 * Eng muhim savol: «bugungi hisoblanmalar to'liq yaratildimi?». Scheduler
 * jimgina to'xtasa boshqa hech qanday signal bo'lmaydi.
 *
 * Muhit bayroqlari FAQAT O'QISH: sozlamalar serverdagi `.env` da, sirlar
 * (kalitlar, tokenlar) bu sahifaga hech qachon kelmaydi — backend faqat
 * «yoqilganmi?» degan mantiqiy qiymatni qaytaradi.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import { ApiErrorState } from "@/components/ApiErrorState";
import { StatGrid } from "@/components/StatGrid";
import {
  Badge,
  InlineAlert,
  Input,
  KeyValueGrid,
  PageHeader,
  Section,
  Skeleton,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { formatAge, formatDateTime, todayIso } from "@/lib/format";
import { formatUzs } from "@/lib/money";
import type { BillingHealth } from "@/lib/types";
import { useApi } from "@/lib/useApi";

interface SystemHealth {
  healthy: boolean;
  database: { healthy: boolean };
  disk: { healthy: boolean; warning: boolean; used_percent: number; free_bytes: number };
  backup: { healthy: boolean; configured: boolean; fresh: boolean; checksum_and_integrity_valid: boolean; age_seconds: number | null; offsite_configured: boolean };
  billing: { healthy: boolean; missing_charges_count: number; generation_errors: number };
  payments: { stale_pending: number };
  notifications: { configured: boolean; healthy: boolean; pending: number; dead: number; stuck_processing: number; oldest_pending_age_seconds: number };
  environment: {
    debug: boolean;
    payme_enabled: boolean;
    payme_env: string;
    payme_fiscal_configured: boolean;
    click_enabled: boolean;
    click_env: string;
    mock_provider_enabled: boolean;
    telegram_notifications_enabled: boolean;
    offsite_backup_enabled: boolean;
    backup_configured: boolean;
    timezone: string;
    app_version: string | null;
  };
  checked_at: string;
}

function yesNo(value: boolean, good = true) {
  return <Badge value={value === good ? "SUCCESS" : "FAILURE"} label={value ? "yoqilgan" : "o'chiq"} />;
}

function SystemPanel() {
  const { data, loading, error, reload } = useApi<SystemHealth>("/admin/operations/system-health/");
  if (error) {
    return (
      <Section title="Tizim holati" className="mb-4">
        <ApiErrorState compact error={error} title="Tizim holati yuklanmadi" onRetry={reload} />
      </Section>
    );
  }
  const env = data?.environment;
  const checks: Array<{ label: string; ok: boolean | undefined; detail: string; href?: string }> = data
    ? [
        { label: "Ma'lumotlar bazasi", ok: data.database.healthy, detail: data.database.healthy ? "javob beradi" : "ulanib bo'lmadi" },
        { label: "Disk", ok: data.disk.healthy && !data.disk.warning, detail: `${data.disk.used_percent}% band · ${(data.disk.free_bytes / 1_073_741_824).toFixed(1)} GB bo'sh` },
        { label: "Hisoblash", ok: data.billing.healthy, detail: data.billing.healthy ? "bugungi hisoblanmalar to'liq" : `${data.billing.missing_charges_count} ta yo'q · ${data.billing.generation_errors} xato`, href: "/billing" },
        { label: "Osilgan to'lovlar", ok: data.payments.stale_pending === 0, detail: `${data.payments.stale_pending} ta PENDING`, href: "/payments?status=PENDING" },
        { label: "Telegram yetkazish", ok: data.notifications.healthy, detail: !data.notifications.configured ? "sozlanmagan" : `${data.notifications.pending} navbatda · ${data.notifications.dead} o'lgan${data.notifications.oldest_pending_age_seconds ? ` · eng eskisi ${formatAge(data.notifications.oldest_pending_age_seconds)}` : ""}`, href: "/notifications?tab=queue" },
        { label: "Zaxira", ok: data.backup.healthy, detail: !data.backup.configured ? "BACKUP_DIR sozlanmagan" : `${data.backup.fresh ? "yangi" : "eskirgan"} · ${data.backup.checksum_and_integrity_valid ? "checksum to'g'ri" : "checksum XATO"}` },
      ]
    : [];

  return (
    <div className="mb-4 grid gap-4 lg:grid-cols-2">
      <Section
        title="Tizim holati"
        description={data ? `Tekshirildi: ${formatDateTime(data.checked_at)}` : undefined}
        actions={data ? <Badge value={data.healthy ? "SUCCESS" : "FAILURE"} label={data.healthy ? "Hammasi joyida" : "E'tibor kerak"} /> : null}
      >
        {loading && !data ? (
          <Skeleton className="h-40" />
        ) : (
          <ul className="divide-y divide-[var(--color-line-soft)]">
            {checks.map((check) => (
              <li key={check.label} className="flex items-center justify-between gap-3 py-2">
                <span className="flex items-center gap-2 text-body">
                  <span className={`h-2 w-2 rounded-full ${check.ok ? "bg-[var(--color-success)]" : "bg-[var(--color-danger)]"}`} aria-hidden="true" />
                  {check.href ? <Link to={check.href} className="font-medium hover:text-[var(--color-brand)]">{check.label}</Link> : <span className="font-medium">{check.label}</span>}
                </span>
                <span className="text-right text-caption text-[var(--color-ink-muted)]">{check.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Section title="Muhit bayroqlari" description="Faqat o'qish — serverdagi .env dan. Sirlar bu yerga chiqmaydi.">
        {!env ? (
          <Skeleton className="h-40" />
        ) : (
          <>
            {env.debug ? <InlineAlert tone="danger" className="mb-2">DEBUG yoqilgan — productionda o'chirilishi shart.</InlineAlert> : null}
            {env.mock_provider_enabled ? <InlineAlert tone="danger" className="mb-2">MOCK provayder yoqilgan — pulsiz to'lov tasdiqlash mumkin!</InlineAlert> : null}
            <KeyValueGrid
              items={[
                { label: "Payme", value: <>{yesNo(env.payme_enabled)} <span className="ml-1 text-caption">{env.payme_env}</span></> },
                { label: "Payme fiskal (IKPU)", value: yesNo(env.payme_fiscal_configured) },
                { label: "Click", value: <>{yesNo(env.click_enabled)} <span className="ml-1 text-caption">{env.click_env}</span></> },
                { label: "Telegram bildirishnoma", value: yesNo(env.telegram_notifications_enabled) },
                { label: "Zaxira katalogi", value: yesNo(env.backup_configured) },
                { label: "Off-site zaxira", value: yesNo(env.offsite_backup_enabled) },
                { label: "MOCK provayder", value: yesNo(env.mock_provider_enabled, false) },
                { label: "DEBUG", value: yesNo(env.debug, false) },
                { label: "Vaqt mintaqasi", value: env.timezone },
                { label: "Versiya", value: env.app_version ?? "belgilanmagan", mono: true },
              ]}
            />
          </>
        )}
      </Section>
    </div>
  );
}

export function SettingsPage() {
  const { session, can } = useAuth();
  const [asOf, setAsOf] = useState(todayIso());
  const { data, loading, error, reload } = useApi<BillingHealth>(
    `/billing/health/?as_of=${asOf}`,
  );
  const { data: backup } = useApi<{
    configured: boolean; healthy: boolean; created_at?: string; age_seconds?: number;
    size_bytes?: number; checksum_valid?: boolean; fresh?: boolean; reason?: string;
  }>("/admin/operations/backup-health/");

  return (
    <>
      <PageHeader
        title="Sozlamalar va holat"
        description="Kunlik hisoblash, zaxira nusxa va joriy sessiya"
        actions={
          <label className="flex items-center gap-2 text-label text-[var(--color-ink-soft)]">
            Sana
            <Input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="w-44" />
          </label>
        }
      />

      {can("billing.health_view") ? <SystemPanel /> : null}

      {error ? (
        <Section title="Hisoblash holati" className="mb-4">
          <ApiErrorState compact error={error} title="Holatni yuklab bo'lmadi" onRetry={reload} />
        </Section>
      ) : data ? (
        <InlineAlert
          tone={data.healthy ? "success" : "danger"}
          className="mb-4"
          title={
            data.healthy
              ? "Hisoblash to'liq — barcha hisoblanmalar yaratilgan"
              : `Diqqat: ${data.missing_charges_count} ta hisoblanma yaratilmagan`
          }
        >
          {data.healthy ? null : (
            <>
              Server administratori hisoblashni qayta ishga tushirishi kerak:{" "}
              <code className="rounded-[var(--radius-badge)] bg-[var(--color-surface)] px-1.5 py-0.5 font-mono text-caption">
                manage.py generate_daily_charges --date={data.as_of}
              </code>
            </>
          )}
        </InlineAlert>
      ) : null}

      <StatGrid
        loading={loading}
        items={[
          { label: "Kutilgan shartnomalar", value: data?.today_expected_contracts ?? 0 },
          {
            label: "Yaratilgan hisoblanmalar",
            value: data?.today_generated_charges ?? 0,
            tone: data && data.missing_charges_count === 0 ? "positive" : "negative",
          },
          { label: "Jami summa", value: data ? `${formatUzs(data.today_total_payable_tiyin)} so'm` : "—" },
          {
            label: "Xatolar",
            value: data?.generation_errors ?? 0,
            tone: data && data.generation_errors === 0 ? "muted" : "negative",
            hint: data ? `${data.runs_today} ta yugurish` : undefined,
          },
        ]}
      />

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Section title="Oxirgi muvaffaqiyatli hisoblash">
          {loading ? (
            <Skeleton className="h-16" />
          ) : data?.last_successful_run ? (
            <KeyValueGrid
              items={[
                { label: "Hisob sanasi", value: data.last_successful_run.billing_date, numeric: true },
                { label: "Tugagan vaqt", value: formatDateTime(data.last_successful_run.finished_at), numeric: true },
                { label: "Yaratilgan", value: `${data.last_successful_run.charges_created} ta`, numeric: true },
              ]}
            />
          ) : (
            <InlineAlert tone="warning">Hali birorta muvaffaqiyatli yugurish yo'q.</InlineAlert>
          )}
        </Section>

        <Section
          title="Zaxira nusxa"
          actions={backup ? <Badge value={backup.healthy ? "SUCCESS" : "FAILURE"} label={backup.healthy ? "Sog'lom" : "Muammo"} /> : null}
        >
          {!backup ? (
            <Skeleton className="h-16" />
          ) : (
            <>
              {!backup.healthy ? (
                <InlineAlert tone="danger" className="mb-2">
                  {backup.reason || "Zaxira nusxa tekshiruvdan o'tmadi."}
                </InlineAlert>
              ) : null}
              <KeyValueGrid
                items={[
                  { label: "Oxirgi nusxa", value: backup.created_at ? formatDateTime(backup.created_at) : "—", numeric: true },
                  { label: "Yoshi", value: backup.age_seconds !== undefined ? `${Math.round(backup.age_seconds / 3600)} soat` : "—", numeric: true },
                  { label: "Hajm", value: backup.size_bytes ? `${(backup.size_bytes / 1_048_576).toFixed(1)} MB` : "—", numeric: true },
                  { label: "Checksum", value: backup.checksum_valid === undefined ? "—" : backup.checksum_valid ? "to'g'ri" : "XATO" },
                ]}
              />
            </>
          )}
        </Section>

        <Section title="Joriy sessiya">
          <KeyValueGrid
            items={[
              { label: "Foydalanuvchi", value: session?.user.full_name },
              { label: "Rollar", value: session?.roles.join(", ") },
              { label: "Ruxsatlar", value: `${session?.permissions.length ?? 0} ta`, numeric: true },
              {
                label: "Ko'rinadigan sektorlar",
                value: session?.scope.sector_ids.length ? session.scope.sector_ids.length : "barchasi",
                numeric: true,
              },
            ]}
          />
        </Section>
      </div>

      {data && data.missing_charges.length > 0 ? (
        <Section
          title="Yaratilmagan hisoblanmalar"
          description="Faol shartnoma bor, lekin shu sana uchun hisoblanma yo'q"
          className="mt-4"
          bodyClassName="p-0"
          actions={<Badge value="FAILURE" label={`${data.missing_charges.length} ta`} />}
        >
          <Table sticky>
            <thead>
              <tr>
                <Th>Savdo joyi</Th>
                <Th>Ijarachi</Th>
                <Th align="right">Shartnoma</Th>
              </tr>
            </thead>
            <tbody>
              {data.missing_charges.map((row) => (
                <Tr key={row.contract_id}>
                  <Td className="num font-medium">{row.market_place_code}</Td>
                  <Td>{row.tenant_name}</Td>
                  <Td align="right" className="text-[var(--color-ink-muted)]">
                    #{row.contract_id}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Section>
      ) : null}
    </>
  );
}
