/**
 * Sektor almashtirgich (44-bo'lim).
 *
 * Faqat bir nechta sektorga biriktirilgan pattachiga ko'rinadi — bitta
 * sektorli holatda tugma keraksiz shovqin bo'lardi.
 *
 * Ro'yxat backend bergan biriktirmalardan yig'iladi; boshqa sektorni
 * bu yerdan ham, URL orqali ham tanlab bo'lmaydi.
 */

import { useState } from "react";

import { useCollector } from "@/features/collector/CollectorContext";
import { Sheet } from "@/shared/ui/sheet";
import { Icon } from "@/shared/ui/icons";

export function SectorSwitcher() {
  const { sectors, sector, setSector } = useCollector();
  const [open, setOpen] = useState(false);

  if (sectors.length <= 1) {
    const only = sectors[0];
    return only ? (
      <span className="text-[13px] text-[var(--color-muted)]">
        {only.sector_name}
      </span>
    ) : null;
  }

  const active = sectors.find((item) => item.sector_public_id === sector);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={`Sektorni almashtirish: ${active ? active.sector_name : "Barcha sektorlar"}`}
        className="col-sector-switch"
      >
        <span>{active ? active.sector_code : "Barchasi"}</span>
        <Icon name="chevron-down" size={15} />
      </button>

      <Sheet open={open} onClose={() => setOpen(false)} title="Sektor tanlash">
        <ul className="space-y-2 pb-2">
          <li>
            <SectorOption
              label="Barcha sektorlar"
              hint={`${sectors.length} ta sektor`}
              selected={!sector}
              onSelect={() => {
                setSector(undefined);
                setOpen(false);
              }}
            />
          </li>
          {sectors.map((item) => (
            <li key={item.sector_public_id}>
              <SectorOption
                label={item.sector_name}
                hint={item.market_name}
                selected={item.sector_public_id === sector}
                onSelect={() => {
                  setSector(item.sector_public_id);
                  setOpen(false);
                }}
              />
            </li>
          ))}
        </ul>
      </Sheet>
    </>
  );
}

function SectorOption({
  label,
  hint,
  selected,
  onSelect,
}: {
  label: string;
  hint: string;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button type="button" onClick={onSelect} aria-pressed={selected} className="col-option">
      <span className="min-w-0">
        <span className="block text-[15px] font-semibold">{label}</span>
        <span className="block text-[12px] text-[var(--color-muted)]">{hint}</span>
      </span>
      <span className="col-option-mark" aria-hidden="true">
        {selected ? <Icon name="check" size={13} /> : null}
      </span>
    </button>
  );
}
