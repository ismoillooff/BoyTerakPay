/**
 * Savdo joyi almashtirgich.
 *
 * Bir nechta savdo joyi bo'lgan sotuvchi uchun MAJBURIY va ko'zga
 * tashlanadigan bo'lishi kerak: aks holda u ikkinchi joyining qarzini
 * umuman ko'rmaydi.
 *
 * Ikki eksport:
 *   `ShopSheet`    — faqat tanlov varag'i (sarlavhadagi kontekst chipi
 *                    uni ochadi — bosh ekranda alohida tugma kerak emas);
 *   `ShopSwitcher` — o'z tugmasi bilan (ichki ekranlar uchun).
 */

import { useState } from "react";

import { useSeller } from "@/features/seller/SellerContext";
import { Icon } from "@/shared/ui/icons";
import { Money } from "@/shared/ui/money";
import { Sheet } from "@/shared/ui/sheet";

export function ShopSheet({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { shops, shop, setContract } = useSeller();

  return (
    <Sheet open={open} onClose={onClose} title="Savdo joyini tanlang">
      <ul className="space-y-2 pb-2">
        {shops.map((item) => {
          const selected = item.contract_public_id === shop?.contract_public_id;
          return (
            <li key={item.contract_public_id}>
              <button
                type="button"
                onClick={() => {
                  setContract(item.contract_public_id);
                  onClose();
                }}
                className={`flex min-h-[60px] w-full items-center gap-3 rounded-[var(--radius-card)] px-4 text-left transition active:scale-[0.99] ${
                  selected
                    ? "bg-[var(--color-accent-soft)] ring-1 ring-inset ring-[var(--color-accent)]"
                    : "bg-[var(--color-surface-2)]"
                }`}
              >
                <span className="min-w-0 flex-1">
                  <span className="block text-[15px] font-bold">
                    {item.market_place_code}
                  </span>
                  <span className="block truncate text-[12px] text-[var(--color-text-2)]">
                    {item.sector_name} · {item.market_name}
                  </span>
                </span>
                <Money tiyin={item.daily_rate_tiyin} size="md" />
                {selected ? (
                  <Icon
                    name="check"
                    size={18}
                    className="shrink-0 text-[var(--color-accent)]"
                  />
                ) : null}
              </button>
            </li>
          );
        })}
      </ul>
    </Sheet>
  );
}

export function ShopSwitcher() {
  const { shops, shop } = useSeller();
  const [open, setOpen] = useState(false);

  if (shops.length <= 1) {
    return shop ? (
      <span className="text-[13px] text-[var(--color-text-2)]">
        {shop.sector_name} · {shop.market_name}
      </span>
    ) : null;
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex min-h-[34px] items-center gap-1 rounded-full bg-[var(--color-surface-2)] px-3 text-[13px] font-semibold text-[var(--color-text-2)] transition active:scale-95"
      >
        {shop?.market_place_code ?? "Savdo joyi"}
        <Icon name="chevron-down" size={15} />
      </button>

      <ShopSheet open={open} onClose={() => setOpen(false)} />
    </>
  );
}
