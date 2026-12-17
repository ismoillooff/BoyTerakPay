/**
 * CSV eksport tugmasi.
 *
 * Eksport JORIY filtrlar bilan serverda yaratiladi (`?export=csv`) va qamrov,
 * ruxsat hamda formula-injection himoyasi backendda. Tugma faqat faylni
 * yuklab beradi va xatoni toast bilan ko'rsatadi.
 */

import { useState } from "react";

import { useToast } from "@/components/Toast";
import { Button } from "@/components/ui";
import { ApiError, api } from "@/lib/api";

/** Mavjud query string'ga `export=csv` qo'shadi (`page` olib tashlanadi). */
export function exportPath(path: string): string {
  const [base, query = ""] = path.split("?");
  const params = new URLSearchParams(query);
  params.delete("page");
  params.delete("page_size");
  params.set("export", "csv");
  return `${base}?${params.toString()}`;
}

export function ExportButton({
  path,
  filename,
  label = "CSV",
  raw = false,
}: {
  /** Ro'yxat endpointi (joriy filtrlar bilan). */
  path: string;
  filename: string;
  label?: string;
  /** `path` allaqachon to'liq eksport manzili bo'lsa (masalan `.csv` endpoint). */
  raw?: boolean;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  async function run() {
    setBusy(true);
    try {
      await api.download(raw ? path : exportPath(path), filename);
    } catch (caught) {
      toast.error(caught instanceof ApiError && caught.kind === "forbidden" ? "Eksport uchun ruxsat yo'q." : "Eksport yuklanmadi.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Button variant="secondary" size="sm" icon="download" loading={busy} onClick={() => void run()}>
      {label}
    </Button>
  );
}
