/**
 * To'lov usulini tanlash.
 *
 * Faqat backend «sozlangan» deb qaytargan provayderlar ko'rsatiladi —
 * ishlamaydigan tugma ko'rsatilmaydi. Hech bir provayder ulanmagan
 * bo'lsa aniq sabab yoziladi.
 */

import type { PaymentProvider } from "@/features/payments/api";
import { PROVIDER_META } from "@/features/payments/api";

export function ProviderPicker({
  providers,
  onPick,
  busyProvider,
  disabled,
  selectedProvider,
}: {
  providers: PaymentProvider[];
  onPick: (provider: PaymentProvider) => void;
  busyProvider?: PaymentProvider | null;
  disabled?: boolean;
  selectedProvider?: PaymentProvider | null;
}) {
  if (providers.length === 0) {
    return (
      <p className="rounded-xl bg-[var(--color-surface-2)] p-4 text-center text-sm text-[var(--color-muted)]">
        Online to'lov hozircha ulanmagan. Naqd to'lovdan foydalaning.
      </p>
    );
  }

  return (
    <div className="space-y-2">
      <p className="text-sm font-semibold">To'lov usuli</p>
      {providers.map((provider) => {
        const meta = PROVIDER_META[provider];
        const busy = busyProvider === provider;
        const isSelected = selectedProvider === provider;
        return (
          <button
            key={provider}
            type="button"
            disabled={disabled || Boolean(busyProvider)}
            onClick={() => onPick(provider)}
            style={{ backgroundColor: meta.accent, color: meta.text }}
            className={`flex w-full items-center justify-center gap-2 rounded-xl px-4 py-4 text-base font-bold transition active:scale-[0.99] disabled:opacity-60 ${
              isSelected ? "ring-2 ring-offset-2 ring-emerald-600 shadow-md" : ""
            }`}
          >
            {busy ? "Ochilmoqda…" : isSelected ? `${meta.label} orqali to'lash` : meta.label}
          </button>
        );
      })}
    </div>
  );
}
