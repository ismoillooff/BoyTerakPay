/**
 * Audit kanali: hodisa admin paneldan, Mini App'dan, Telegram botdan,
 * provayder callback'idan yoki fon vazifasidan kelganini ko'rsatadi.
 */

/** Hodisa qaysi kanaldan kelgani — backend `metadata.channel` (core/context.py). */
export const AUDIT_CHANNEL_OPTIONS = [
  { value: "admin", label: "Admin panel" },
  { value: "miniapp", label: "Mini App" },
  { value: "telegram_bot", label: "Telegram bot" },
  { value: "provider", label: "To'lov provayderi" },
  { value: "system", label: "Tizim (fon vazifa)" },
  { value: "django_admin", label: "Django admin" },
];
const CHANNEL_LABEL = new Map(AUDIT_CHANNEL_OPTIONS.map((c) => [c.value, c.label]));

export function ChannelBadge({ channel }: { channel?: string | null }) {
  if (!channel) return null;
  return (
    <span className="mt-0.5 inline-block rounded-[var(--radius-badge)] bg-[var(--color-surface-muted)] px-1.5 py-px text-[10.5px] font-medium text-[var(--color-ink-soft)]">
      {CHANNEL_LABEL.get(channel) ?? channel}
    </span>
  );
}

