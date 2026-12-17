/**
 * Muammo bildirish (26-bo'lim).
 *
 * Kategoriyalar ro'yxati BACKENDdan keladi (`/collector/issues/meta/`) —
 * ro'yxat ikki joyda saqlansa, vaqt o'tib ular bir-biridan uzoqlashardi.
 */

import { useEffect, useState } from "react";

import { collectorApi, paths } from "@/features/collector/api";
import type { IssueMeta } from "@/features/collector/types";
import { newIdempotencyKey } from "@/shared/lib/idempotency";
import { useAction, useResource } from "@/shared/lib/useResource";
import { haptic } from "@/shared/telegram/webapp";
import { Icon } from "@/shared/ui/icons";
import { Button } from "@/shared/ui/primitives";
import { Sheet } from "@/shared/ui/sheet";
import { InlineError } from "@/shared/ui/states";

export function IssueSheet({
  open,
  onClose,
  marketPlace,
  marketPlaceCode,
  onCreated,
}: {
  open: boolean;
  onClose: () => void;
  marketPlace?: string;
  marketPlaceCode?: string;
  onCreated?: () => void;
}) {
  const meta = useResource<IssueMeta>(open ? paths.issuesMeta() : null);
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [key, setKey] = useState(() => newIdempotencyKey("issue"));

  useEffect(() => {
    if (!open) return;
    setCategory("");
    setDescription("");
    setKey(newIdempotencyKey("issue"));
  }, [open]);

  const create = useAction(async () => {
    const result = await collectorApi.createIssue({
      category,
      description,
      market_place: marketPlace,
      idempotency_key: key,
    });
    haptic("success");
    onCreated?.();
    onClose();
    return result;
  });

  return (
    <Sheet
      open={open}
      onClose={onClose}
      dismissable={!create.pending}
      title="Muammo bildirish"
      subtitle={marketPlaceCode}
      footer={
        <>
          {create.error ? (
            <InlineError
              message={create.error.message}
              requestId={create.error.requestId}
            />
          ) : null}
          <Button
            disabled={!category}
            loading={create.pending}
            onClick={() => void create.run()}
          >
            Yuborish
          </Button>
        </>
      }
    >
      <div className="space-y-2 pb-2">
        {meta.loading ? (
          <div className="skeleton h-40 rounded-[14px]" />
        ) : (
          (meta.data?.categories ?? []).map((option) => {
            const selected = category === option.value;
            return (
              <label key={option.value} className={`col-option ${selected ? "is-selected" : ""}`}>
                <input
                  type="radio"
                  name="issue-category"
                  value={option.value}
                  checked={selected}
                  onChange={() => setCategory(option.value)}
                  className="sr-only"
                />
                <span className="text-[15px] font-semibold">{option.label}</span>
                <span className="col-option-mark" aria-hidden="true">
                  {selected ? <Icon name="check" size={13} /> : null}
                </span>
              </label>
            );
          })
        )}

        <textarea
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          rows={4}
          maxLength={1000}
          placeholder="Qisqacha tavsif (ixtiyoriy)"
          aria-label="Muammo tavsifi"
          className="w-full rounded-[14px] bg-[var(--color-card)] px-4 py-3 text-[15px] outline-none ring-1 ring-inset ring-[var(--color-border)] focus:ring-2 focus:ring-[var(--color-accent)]"
        />
      </div>
    </Sheet>
  );
}
