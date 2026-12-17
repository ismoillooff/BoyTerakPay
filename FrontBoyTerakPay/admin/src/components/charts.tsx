/**
 * Grafiklar — inline SVG, tashqi kutubxonasiz.
 *
 * QAROR (docs/admin-panel-2.md → «Grafik kutubxonasi»): recharts/echarts
 * bundle'ga 100–300 KB qo'shardi; bu yerda kerakli to'plam — chiziq/maydon,
 * guruhlangan/ustma-ust ustun, donut, sparkline va reyting chiziqlari. Barchasi:
 *   • o'lchami konteynerga moslashadi (ResizeObserver);
 *   • hover/fokus tooltip va seriyalarni yoqish/o'chirish;
 *   • ekran o'quvchi uchun yashirin jadval (matnli muqobil);
 *   • bir xil semantik ranglar (kanal ranglari tokenlarda).
 *
 * Grafik HECH QANDAY moliyaviy hisob qilmaydi — faqat backend bergan
 * butun sonlarni chizadi.
 */

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";

import { formatUzs, formatUzsShort } from "@/lib/money";

export interface Series {
  key: string;
  label: string;
  color: string;
  values: number[];
  /** Chiziq grafigida ostini bo'yash. */
  area?: boolean;
  dashed?: boolean;
}

type Formatter = (value: number) => string;

const moneyShort: Formatter = (v) => formatUzsShort(v);
const moneyFull: Formatter = (v) => `${formatUzs(v)} so'm`;

// ---------------------------------------------------------------- o'lcham
function useWidth<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    const node = ref.current;
    if (!node) return undefined;
    setWidth(node.clientWidth || 640);
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver((entries) => {
      const next = Math.round(entries[0]?.contentRect.width ?? 0);
      if (next > 0) setWidth(next);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}

function niceMax(value: number): number {
  if (value <= 0) return 1;
  const exponent = Math.pow(10, Math.floor(Math.log10(value)));
  const fraction = value / exponent;
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 2.5 ? 2.5 : fraction <= 5 ? 5 : 10;
  return nice * exponent;
}

function ticks(max: number, count = 4): number[] {
  return Array.from({ length: count + 1 }, (_, index) => Math.round((max / count) * index));
}

// ---------------------------------------------------------------- legenda
export function ChartLegend({
  items,
  hidden,
  onToggle,
}: {
  items: Array<{ key?: string; color: string; label: string; value?: string }>;
  hidden?: Set<string>;
  onToggle?: (key: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-[var(--color-ink-soft)]">
      {items.map((item) => {
        const key = item.key ?? item.label;
        const off = hidden?.has(key);
        const body = (
          <>
            <span
              className="h-2.5 w-2.5 rounded-[3px]"
              style={{ background: off ? "transparent" : item.color, boxShadow: `inset 0 0 0 1.5px ${item.color}` }}
              aria-hidden="true"
            />
            <span className={off ? "line-through opacity-60" : ""}>{item.label}</span>
            {item.value ? <span className="num font-medium text-[var(--color-ink)]">{item.value}</span> : null}
          </>
        );
        return onToggle ? (
          <button
            key={key}
            type="button"
            aria-pressed={!off}
            onClick={() => onToggle(key)}
            className="flex min-h-6 items-center gap-1.5 rounded px-0.5 hover:text-[var(--color-ink)]"
          >
            {body}
          </button>
        ) : (
          <span key={key} className="flex items-center gap-1.5">
            {body}
          </span>
        );
      })}
    </div>
  );
}

export function useSeriesToggle(initialHidden: string[] = []) {
  const [hidden, setHidden] = useState<Set<string>>(() => new Set(initialHidden));
  const toggle = useCallback((key: string) => {
    setHidden((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);
  return { hidden, toggle };
}

// ---------------------------------------------------------------- matnli muqobil
function DataTableFallback({
  caption,
  labels,
  series,
  format,
}: {
  caption: string;
  labels: string[];
  series: Series[];
  format: Formatter;
}) {
  // `sr-only` ni <table> ga EMAS, o'ramga beramiz: jadval `width: 1px` ni
  // hisobga olmaydi va mobil ekranni 200+px gorizontal siljitardi.
  return (
    <div className="sr-only">
    <table>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Davr</th>
          {series.map((s) => (
            <th key={s.key} scope="col">{s.label}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {labels.map((label, index) => (
          <tr key={label + index}>
            <th scope="row">{label}</th>
            {series.map((s) => (
              <td key={s.key}>{format(s.values[index] ?? 0)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
    </div>
  );
}

function Tooltip({
  x,
  width,
  title,
  rows,
}: {
  x: number;
  width: number;
  title: string;
  rows: Array<{ color: string; label: string; value: string }>;
}) {
  const left = Math.min(Math.max(x - 90, 0), Math.max(width - 190, 0));
  return (
    <div
      className="pointer-events-none absolute top-1 z-10 w-[190px] rounded-md border border-[var(--color-line)] bg-[var(--color-surface)] px-2.5 py-2 text-xs shadow-[var(--shadow-pop)]"
      style={{ left }}
    >
      <p className="mb-1 font-medium text-[var(--color-ink)]">{title}</p>
      {rows.map((row) => (
        <p key={row.label} className="flex items-center justify-between gap-3 text-[var(--color-ink-soft)]">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm" style={{ background: row.color }} aria-hidden="true" />
            {row.label}
          </span>
          <span className="num font-medium text-[var(--color-ink)]">{row.value}</span>
        </p>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- chiziq / maydon
const PAD = { top: 12, right: 12, bottom: 24, left: 56 };

export function LineChart({
  labels,
  tooltipLabels,
  series,
  height = 240,
  ariaLabel,
  format = moneyShort,
  tooltipFormat = moneyFull,
  onPointClick,
  hidden,
}: {
  labels: string[];
  tooltipLabels?: string[];
  series: Series[];
  height?: number;
  ariaLabel: string;
  format?: Formatter;
  tooltipFormat?: Formatter;
  onPointClick?: (index: number) => void;
  hidden?: Set<string>;
}) {
  const { ref, width } = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const visible = series.filter((s) => !hidden?.has(s.key));
  const count = labels.length;
  const max = niceMax(Math.max(1, ...visible.flatMap((s) => s.values)));
  const innerW = Math.max(width - PAD.left - PAD.right, 10);
  const innerH = height - PAD.top - PAD.bottom;
  const x = (index: number) => PAD.left + (count <= 1 ? innerW / 2 : (index / (count - 1)) * innerW);
  const y = (value: number) => PAD.top + innerH - (Math.max(value, 0) / max) * innerH;
  const every = Math.max(1, Math.ceil(count / Math.max(2, Math.floor(innerW / 64))));

  function pick(clientX: number, rect: DOMRect) {
    const relative = clientX - rect.left - PAD.left;
    const index = count <= 1 ? 0 : Math.round((relative / innerW) * (count - 1));
    setActive(Math.min(Math.max(index, 0), count - 1));
  }
  function onKey(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === "ArrowRight") setActive((a) => Math.min((a ?? -1) + 1, count - 1));
    else if (event.key === "ArrowLeft") setActive((a) => Math.max((a ?? count) - 1, 0));
    else if (event.key === "Enter" && active !== null) onPointClick?.(active);
    else return;
    event.preventDefault();
  }

  return (
    <div ref={ref} className="relative w-full">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={ariaLabel}
        tabIndex={0}
        onKeyDown={onKey}
        onMouseMove={(event) => pick(event.clientX, event.currentTarget.getBoundingClientRect())}
        onMouseLeave={() => setActive(null)}
        onBlur={() => setActive(null)}
        onClick={() => active !== null && onPointClick?.(active)}
        className={`block outline-none ${onPointClick ? "cursor-pointer" : ""}`}
      >
        {ticks(max).map((tick) => (
          <g key={tick}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(tick)} y2={y(tick)} stroke="var(--color-line-soft)" />
            <text x={PAD.left - 8} y={y(tick) + 3.5} textAnchor="end" fontSize="10.5" fill="var(--color-ink-muted)" className="num">
              {format(tick)}
            </text>
          </g>
        ))}
        {labels.map((label, index) =>
          index % every === 0 || index === count - 1 ? (
            <text key={index} x={x(index)} y={height - 6} textAnchor="middle" fontSize="10.5" fill="var(--color-ink-muted)" className="num">
              {label}
            </text>
          ) : null,
        )}
        {visible.map((s) => {
          const points = s.values.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`).join(" ");
          return (
            <g key={s.key}>
              {s.area && count > 1 ? (
                <polygon points={`${x(0)},${y(0)} ${points} ${x(count - 1)},${y(0)}`} fill={s.color} opacity="0.08" />
              ) : null}
              {count > 1 ? (
                <polyline
                  points={points}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={s.key === "total" ? 2.2 : 1.8}
                  strokeDasharray={s.dashed ? "4 4" : undefined}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              ) : (
                <circle cx={x(0)} cy={y(s.values[0] ?? 0)} r="3.5" fill={s.color} />
              )}
            </g>
          );
        })}
        {active !== null ? (
          <g>
            <line x1={x(active)} x2={x(active)} y1={PAD.top} y2={PAD.top + innerH} stroke="var(--color-line-strong)" strokeDasharray="3 3" />
            {visible.map((s) => (
              <circle key={s.key} cx={x(active)} cy={y(s.values[active] ?? 0)} r="3.5" fill="var(--color-surface)" stroke={s.color} strokeWidth="2" />
            ))}
          </g>
        ) : null}
      </svg>
      {active !== null ? (
        <Tooltip
          x={x(active)}
          width={width}
          title={(tooltipLabels ?? labels)[active]}
          rows={visible.map((s) => ({ color: s.color, label: s.label, value: tooltipFormat(s.values[active] ?? 0) }))}
        />
      ) : null}
      <DataTableFallback caption={ariaLabel} labels={tooltipLabels ?? labels} series={visible} format={tooltipFormat} />
    </div>
  );
}

// ---------------------------------------------------------------- ustunli
export function BarChart({
  labels,
  tooltipLabels,
  series,
  mode = "grouped",
  height = 240,
  ariaLabel,
  format = moneyShort,
  tooltipFormat = moneyFull,
  onBarClick,
  hidden,
  extraTooltip,
}: {
  labels: string[];
  tooltipLabels?: string[];
  series: Series[];
  mode?: "grouped" | "stacked";
  height?: number;
  ariaLabel: string;
  format?: Formatter;
  tooltipFormat?: Formatter;
  onBarClick?: (index: number) => void;
  hidden?: Set<string>;
  extraTooltip?: (index: number) => Array<{ color: string; label: string; value: string }>;
}) {
  const { ref, width } = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const visible = series.filter((s) => !hidden?.has(s.key));
  const count = labels.length;
  const totals = labels.map((_, i) =>
    mode === "stacked" ? visible.reduce((sum, s) => sum + Math.max(s.values[i] ?? 0, 0), 0) : Math.max(0, ...visible.map((s) => s.values[i] ?? 0)),
  );
  const max = niceMax(Math.max(1, ...totals));
  const innerW = Math.max(width - PAD.left - PAD.right, 10);
  const innerH = height - PAD.top - PAD.bottom;
  const slot = innerW / Math.max(count, 1);
  const barArea = Math.min(slot * 0.72, 56);
  const y = (value: number) => PAD.top + innerH - (Math.max(value, 0) / max) * innerH;
  const every = Math.max(1, Math.ceil(count / Math.max(2, Math.floor(innerW / 64))));

  function onKey(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === "ArrowRight") setActive((a) => Math.min((a ?? -1) + 1, count - 1));
    else if (event.key === "ArrowLeft") setActive((a) => Math.max((a ?? count) - 1, 0));
    else if (event.key === "Enter" && active !== null) onBarClick?.(active);
    else return;
    event.preventDefault();
  }

  return (
    <div ref={ref} className="relative w-full">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={ariaLabel}
        tabIndex={0}
        onKeyDown={onKey}
        onMouseLeave={() => setActive(null)}
        onBlur={() => setActive(null)}
        className="block outline-none"
      >
        {ticks(max).map((tick) => (
          <g key={tick}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(tick)} y2={y(tick)} stroke="var(--color-line-soft)" />
            <text x={PAD.left - 8} y={y(tick) + 3.5} textAnchor="end" fontSize="10.5" fill="var(--color-ink-muted)" className="num">
              {format(tick)}
            </text>
          </g>
        ))}
        {labels.map((label, index) => {
          const cx = PAD.left + slot * index + slot / 2;
          let stackTop = 0;
          const groupW = barArea / Math.max(visible.length, 1);
          return (
            <g
              key={index}
              onMouseEnter={() => setActive(index)}
              onClick={() => onBarClick?.(index)}
              className={onBarClick ? "cursor-pointer" : ""}
            >
              <rect x={PAD.left + slot * index} y={PAD.top} width={slot} height={innerH} fill={active === index ? "var(--color-surface-sunken)" : "transparent"} opacity="0.6" />
              {visible.map((s, si) => {
                const value = Math.max(s.values[index] ?? 0, 0);
                if (mode === "stacked") {
                  const top = y(stackTop + value);
                  const h = y(stackTop) - top;
                  stackTop += value;
                  return <rect key={s.key} x={cx - barArea / 2} y={top} width={barArea} height={Math.max(h, 0)} fill={s.color} rx={si === visible.length - 1 ? 2 : 0} />;
                }
                const top = y(value);
                return (
                  <rect
                    key={s.key}
                    x={cx - barArea / 2 + si * groupW + 1}
                    y={top}
                    width={Math.max(groupW - 2, 1.5)}
                    height={Math.max(PAD.top + innerH - top, value > 0 ? 1 : 0)}
                    fill={s.color}
                    rx="2"
                  />
                );
              })}
              {index % every === 0 || index === count - 1 ? (
                <text x={cx} y={height - 6} textAnchor="middle" fontSize="10.5" fill="var(--color-ink-muted)" className="num">
                  {label}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
      {active !== null ? (
        <Tooltip
          x={PAD.left + slot * active + slot / 2}
          width={width}
          title={(tooltipLabels ?? labels)[active]}
          rows={[
            ...visible.map((s) => ({ color: s.color, label: s.label, value: tooltipFormat(s.values[active] ?? 0) })),
            ...(extraTooltip ? extraTooltip(active) : []),
          ]}
        />
      ) : null}
      <DataTableFallback caption={ariaLabel} labels={tooltipLabels ?? labels} series={visible} format={tooltipFormat} />
    </div>
  );
}

// ---------------------------------------------------------------- donut
export function Donut({
  segments,
  centerLabel,
  centerValue,
  ariaLabel,
  onSegmentClick,
  size = 168,
}: {
  segments: Array<{ key: string; label: string; value: number; color: string }>;
  centerLabel: string;
  centerValue: ReactNode;
  ariaLabel: string;
  onSegmentClick?: (key: string) => void;
  size?: number;
}) {
  const total = segments.reduce((sum, s) => sum + Math.max(s.value, 0), 0);
  const radius = size / 2 - 12;
  const circumference = 2 * Math.PI * radius;
  const [hover, setHover] = useState<string | null>(null);
  let offset = 0;
  const titleId = useId();
  return (
    <div className="relative mx-auto" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-labelledby={titleId}>
        <title id={titleId}>{ariaLabel}</title>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--color-surface-sunken)" strokeWidth="16" />
        {total > 0
          ? segments.map((segment) => {
              const fraction = Math.max(segment.value, 0) / total;
              const length = fraction * circumference;
              const dash = `${Math.max(length - (fraction < 1 ? 2 : 0), 0)} ${circumference}`;
              const element = (
                <circle
                  key={segment.key}
                  cx={size / 2}
                  cy={size / 2}
                  r={radius}
                  fill="none"
                  stroke={segment.color}
                  strokeWidth={hover === segment.key ? 20 : 16}
                  strokeDasharray={dash}
                  strokeDashoffset={-offset}
                  transform={`rotate(-90 ${size / 2} ${size / 2})`}
                  className={`transition-[stroke-width] duration-150 ${onSegmentClick ? "cursor-pointer" : ""}`}
                  onMouseEnter={() => setHover(segment.key)}
                  onMouseLeave={() => setHover(null)}
                  onClick={() => onSegmentClick?.(segment.key)}
                >
                  <title>{`${segment.label}: ${formatUzs(segment.value)} so'm`}</title>
                </circle>
              );
              offset += length;
              return element;
            })
          : null}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-[11px] text-[var(--color-ink-muted)]">{centerLabel}</span>
        <span className="num text-[15px] font-semibold">{centerValue}</span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- sparkline
export function Sparkline({
  values,
  color = "var(--color-brand)",
  height = 32,
  ariaLabel,
}: {
  values: number[] | null | undefined;
  color?: string;
  height?: number;
  ariaLabel?: string;
}) {
  const points = useMemo(() => {
    if (!values || values.length < 2) return null;
    const max = Math.max(...values);
    const min = Math.min(...values, 0);
    const span = max - min || 1;
    return values.map((value, index) => ({
      x: (index / (values.length - 1)) * 100,
      y: 100 - ((value - min) / span) * 86 - 7,
    }));
  }, [values]);
  if (!points) return <div style={{ height }} aria-hidden="true" />;
  const line = points.map((p) => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
  return (
    <svg
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      style={{ height, width: "100%" }}
      role={ariaLabel ? "img" : undefined}
      aria-label={ariaLabel}
      aria-hidden={ariaLabel ? undefined : true}
    >
      <polygon points={`0,100 ${line} 100,100`} fill={color} opacity="0.1" />
      <polyline points={line} fill="none" stroke={color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  );
}

// ---------------------------------------------------------------- reyting
export function RankBars({
  data,
  ariaLabel,
  format = moneyShort,
  color = "var(--color-brand)",
}: {
  data: Array<{ key?: string; label: string; sublabel?: string; value: number; valueLabel?: string; onClick?: () => void }>;
  ariaLabel: string;
  format?: Formatter;
  color?: string;
}) {
  const max = Math.max(...data.map((d) => d.value), 1);
  return (
    <ul className="space-y-2.5" aria-label={ariaLabel}>
      {data.map((row) => {
        const body = (
          <>
            <div className="mb-1 flex items-baseline justify-between gap-3">
              <span className="truncate text-[13px] font-medium">
                {row.label}
                {row.sublabel ? <span className="ml-2 text-xs font-normal text-[var(--color-ink-muted)]">{row.sublabel}</span> : null}
              </span>
              <span className="num shrink-0 text-[13px] text-[var(--color-ink-soft)]">{row.valueLabel ?? format(row.value)}</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-[var(--color-surface-sunken)]">
              <div className="h-full rounded-full transition-[width] duration-500" style={{ width: `${(Math.max(row.value, 0) / max) * 100}%`, background: color }} />
            </div>
          </>
        );
        return (
          <li key={row.key ?? row.label}>
            {row.onClick ? (
              <button type="button" onClick={row.onClick} className="block w-full rounded text-left hover:opacity-80">
                {body}
              </button>
            ) : (
              body
            )}
          </li>
        );
      })}
    </ul>
  );
}

// ---------------------------------------------------------------- grafik ramkasi
export function ChartState({
  loading,
  error,
  empty,
  onRetry,
  height = 240,
  emptyText = "Tanlangan davrda ma'lumot yo'q",
  children,
}: {
  loading?: boolean;
  error?: { friendlyMessage: string } | null;
  empty?: boolean;
  onRetry?: () => void;
  height?: number;
  emptyText?: string;
  children: ReactNode;
}) {
  if (error) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 text-center" style={{ height }} role="alert">
        <p className="text-[13px] font-medium">Grafikni yuklab bo'lmadi</p>
        <p className="text-xs text-[var(--color-ink-muted)]">{error.friendlyMessage}</p>
        {onRetry ? (
          <button type="button" onClick={onRetry} className="text-xs font-medium text-[var(--color-brand)] hover:underline">
            Qayta urinish
          </button>
        ) : null}
      </div>
    );
  }
  if (loading) return <div className="skeleton w-full" style={{ height }} aria-busy="true" aria-label="Grafik yuklanmoqda" />;
  if (empty) {
    return (
      <div className="flex items-center justify-center text-[13px] text-[var(--color-ink-muted)]" style={{ height }}>
        {emptyText}
      </div>
    );
  }
  return <>{children}</>;
}
