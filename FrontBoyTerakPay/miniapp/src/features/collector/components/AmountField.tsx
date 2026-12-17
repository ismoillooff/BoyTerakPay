/**
 * Summa kiritish maydoni — so'mda.
 *
 * Foydalanuvchi SO'M yozadi, serverga TIYIN ketadi. Konvertatsiya butun
 * son arifmetikasi bilan (× 100) bajariladi — float ishlatilmaydi
 * (53-bo'lim, ADR-0002).
 *
 * Faqat raqam qabul qilinadi: bozorda tez yozganda tasodifiy belgi
 * kiritilsa, summa jimgina buzilmasligi kerak.
 */

import { formatUzs } from "@/shared/lib/money";

const TIYIN_IN_SOM = 100;

export function somToTiyin(text: string): number {
  const digits = text.replace(/\D/g, "");
  if (!digits) return 0;
  return Number(digits) * TIYIN_IN_SOM;
}

export function tiyinToSomText(tiyin: number): string {
  return String(Math.trunc(tiyin / TIYIN_IN_SOM));
}

export function AmountField({
  value,
  onChange,
  max,
  autoFocus = false,
}: {
  value: string;
  onChange: (value: string) => void;
  max?: number;
  autoFocus?: boolean;
}) {
  const tiyin = somToTiyin(value);
  const tooMuch = max !== undefined && tiyin > max;

  return (
    <div>
      <label
        htmlFor="collector-amount"
        className="mb-1.5 block text-[13px] font-medium text-[var(--color-muted)]"
      >
        Summa (so'm)
      </label>
      <input
        id="collector-amount"
        // `inputMode=numeric` telefonda RAQAMLI klaviaturani ochadi —
        // bozorda bu bir necha soniya tejaydi.
        inputMode="numeric"
        autoComplete="off"
        autoFocus={autoFocus}
        value={value}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, ""))}
        placeholder="0"
        className="w-full rounded-[14px] bg-[var(--color-card)] ring-1 ring-inset ring-[var(--color-border)] px-4 py-3.5 text-[22px] font-bold tabular-nums outline-none ring-1 ring-inset ring-[var(--color-border)] focus:ring-2 focus:ring-[var(--color-accent)]"
      />
      {tooMuch ? (
        <p className="mt-1.5 text-[12px] font-medium text-[var(--color-unpaid)]">
          Jami qarzdan ko'p: {formatUzs(max ?? 0)}
        </p>
      ) : null}
    </div>
  );
}
