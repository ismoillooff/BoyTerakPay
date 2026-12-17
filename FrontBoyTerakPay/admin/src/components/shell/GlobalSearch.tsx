/**
 * Global qidiruv (Ctrl/⌘ + K). Natijalar backendda guruhlanadi va har bir
 * guruh o'z ruxsati hamda qamrovi bilan cheklanadi.
 */

import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { Icon } from "@/components/Icon";
import { useAuth } from "@/features/auth/AuthProvider";
import type { SearchResponse } from "@/lib/analytics";
import { api, qs } from "@/lib/api";

export function GlobalSearch() {
  const { can } = useAuth();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(true);
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (open) window.setTimeout(() => input.current?.focus(), 0);
    else {
      setQuery("");
      setResult(null);
    }
  }, [open]);

  useEffect(() => {
    if (!open || query.trim().length < 2) {
      setResult(null);
      return undefined;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      api
        .get<SearchResponse>(`/admin/search/${qs({ q: query.trim() })}`, controller.signal)
        .then((data) => {
          setResult(data);
          setActive(0);
        })
        .catch(() => undefined)
        .finally(() => setLoading(false));
    }, 250);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [query, open]);

  if (!can("report.view")) return null;
  const flat = result?.groups.flatMap((g) => g.results) ?? [];

  function go(link: string) {
    setOpen(false);
    navigate(link);
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex h-8 w-full max-w-[18rem] items-center gap-2 rounded-[var(--radius-control)] border border-[var(--color-line)] bg-[var(--color-surface-muted)] px-2.5 text-[13px] text-[var(--color-ink-muted)] hover:border-[var(--color-line-strong)]"
        aria-label="Global qidiruv"
      >
        <Icon name="search" size={15} />
        <span className="hidden flex-1 text-left sm:inline">Qidirish…</span>
        <kbd className="hidden rounded border border-[var(--color-line)] bg-[var(--color-surface)] px-1 font-sans text-[10.5px] lg:inline">Ctrl K</kbd>
      </button>
      {open ? (
        <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[12vh]">
          <div className="absolute inset-0 bg-[rgb(14_23_38/0.35)]" onClick={() => setOpen(false)} aria-hidden="true" />
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Global qidiruv"
            className="animate-scale-in relative w-full max-w-xl overflow-hidden rounded-[var(--radius-card)] border border-[var(--color-line)] bg-[var(--color-surface)] shadow-[var(--shadow-pop)]"
          >
            <div className="flex items-center gap-2 border-b border-[var(--color-line)] px-3">
              <Icon name="search" size={16} className="text-[var(--color-ink-muted)]" />
              <input
                ref={input}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Escape") setOpen(false);
                  if (event.key === "ArrowDown") {
                    event.preventDefault();
                    setActive((a) => Math.min(a + 1, flat.length - 1));
                  }
                  if (event.key === "ArrowUp") {
                    event.preventDefault();
                    setActive((a) => Math.max(a - 1, 0));
                  }
                  if (event.key === "Enter" && flat[active]) go(flat[active].link);
                }}
                placeholder="Sotuvchi, pattachi, joy kodi, to'lov ID, topshiriq raqami…"
                aria-label="Qidiruv so'rovi"
                className="h-11 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[var(--color-ink-muted)]"
              />
              {loading ? <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[var(--color-line-strong)] border-t-[var(--color-brand)]" aria-hidden="true" /> : null}
            </div>
            <div className="scrollbar-thin max-h-[55vh] overflow-y-auto p-1.5">
              {query.trim().length < 2 ? (
                <p className="px-3 py-6 text-center text-[13px] text-[var(--color-ink-muted)]">Kamida 2 ta belgi kiriting</p>
              ) : result && result.groups.length === 0 && !loading ? (
                <p className="px-3 py-6 text-center text-[13px] text-[var(--color-ink-muted)]">Hech narsa topilmadi</p>
              ) : (
                result?.groups.map((group) => (
                  <div key={group.key} className="mb-1">
                    <p className="px-2.5 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-[0.04em] text-[var(--color-ink-muted)]">{group.label}</p>
                    {group.results.map((item) => {
                      const index = flat.indexOf(item);
                      return (
                        <button
                          key={`${group.key}-${item.link}-${item.title}`}
                          type="button"
                          onClick={() => go(item.link)}
                          onMouseEnter={() => setActive(index)}
                          className={`flex w-full items-center justify-between gap-3 rounded-md px-2.5 py-2 text-left ${
                            index === active ? "bg-[var(--color-brand-soft)]" : ""
                          }`}
                        >
                          <span className="min-w-0">
                            <span className="block truncate text-[13px] font-medium">{item.title}</span>
                            <span className="block truncate text-xs text-[var(--color-ink-muted)]">{item.subtitle}</span>
                          </span>
                          <Icon name="arrow-right" size={14} className="text-[var(--color-ink-muted)]" />
                        </button>
                      );
                    })}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
