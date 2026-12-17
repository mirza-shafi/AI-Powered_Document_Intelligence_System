"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { formatShare } from "@/lib/format";
import { cn } from "@/lib/utils";

/*
 * Small dependency-free charts for the overview. Colors come from token classes only
 * (stroke-*, bg-*). Every chart also renders its numbers as text (legend, value labels and a
 * screen-reader table), so color and shape are never the only way to read it. Both charts size
 * from their container with CSS, so they follow the sidebar when it expands or collapses.
 */

export type Slice = {
  key: string;
  label: string;
  value: number;
  /** Token stroke class for the ring segment, e.g. "stroke-success". */
  strokeClass: string;
  /** Token background class for the legend swatch, e.g. "bg-success". */
  swatchClass: string;
  href?: string;
};

type Tip = { x: number; y: number; text: string };

/** Hover tooltip state. Positions are relative to the nearest [data-chart-box] ancestor. */
function useTooltip() {
  const [tip, setTip] = useState<Tip | null>(null);
  const show = useCallback((e: React.PointerEvent, text: string) => {
    const box = (e.currentTarget as Element).closest("[data-chart-box]");
    if (!box) return;
    const r = box.getBoundingClientRect();
    setTip({ x: e.clientX - r.left, y: e.clientY - r.top, text });
  }, []);
  const hide = useCallback(() => setTip(null), []);
  return { tip, show, hide };
}

function ChartTip({ tip }: { tip: Tip | null }) {
  if (!tip) return null;
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded-md bg-brand-primary px-2 py-1 text-xs font-medium whitespace-nowrap text-button-primary-text shadow-popover"
      style={{ left: tip.x, top: tip.y - 10 }}
    >
      {tip.text}
    </div>
  );
}

/**
 * Donut for a part-to-whole split. Shares are value / total, where `total` is the API's own
 * total (not the largest category). Zero-value slices draw nothing but stay in the legend.
 */
export function DonutChart({
  slices,
  total,
  label,
  centerLabel,
}: {
  slices: Slice[];
  total: number;
  label: string;
  centerLabel: string;
}) {
  const size = 136;
  const stroke = 16;
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const drawn = slices.filter((s) => s.value > 0);
  // A 2px surface gap between neighbouring segments, none when one slice fills the ring.
  const gap = drawn.length > 1 ? 2 : 0;
  const tip = useTooltip();
  const [active, setActive] = useState<string | null>(null);

  // Each segment starts where the previous ones end (a running sum of their lengths).
  const lengths = drawn.map((s) => (s.value / total) * c);
  const arcs = drawn.map((s, i) => ({
    s,
    dash: Math.max(lengths[i] - gap, 0.5),
    offset: lengths.slice(0, i).reduce((a, b) => a + b, 0),
  }));

  return (
    <figure aria-label={label} className="flex flex-wrap items-center gap-x-4 gap-y-4">
      <div data-chart-box className="relative mx-auto shrink-0 sm:mx-0" onPointerLeave={tip.hide}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true" className="-rotate-90">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} className="stroke-table-header" />
          {arcs.map(({ s, dash, offset: o }) => (
            <circle
              key={s.key}
              cx={size / 2}
              cy={size / 2}
              r={r}
              fill="none"
              strokeWidth={active === s.key ? stroke + 4 : stroke}
              strokeDasharray={`${dash} ${c - dash}`}
              strokeDashoffset={-o}
              className={cn(s.strokeClass, "transition-[stroke-width,opacity] duration-150", active && active !== s.key && "opacity-40")}
              onPointerMove={(e) => {
                setActive(s.key);
                tip.show(e, `${s.label}: ${s.value.toLocaleString("en-US")} (${formatShare(s.value, total)})`);
              }}
              onPointerLeave={() => setActive(null)}
            />
          ))}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center" aria-hidden="true">
          <span className="text-2xl leading-7 font-semibold tabular-nums">{total.toLocaleString("en-US")}</span>
          <span className="text-xs text-muted-foreground">{centerLabel}</span>
        </div>
        <ChartTip tip={tip.tip} />
      </div>

      <ul className="min-w-36 flex-1 space-y-0.5">
        {slices.map((s) => {
          const row = (
            <>
              <span aria-hidden="true" className={cn("size-2.5 shrink-0 rounded-sm", s.swatchClass)} />
              <span className="min-w-0 flex-1 truncate text-secondary-foreground">{s.label}</span>
              <span className="font-semibold tabular-nums">{s.value.toLocaleString("en-US")}</span>
              <span className="w-8 text-right text-xs text-muted-foreground tabular-nums">{formatShare(s.value, total)}</span>
            </>
          );
          const cls = cn(
            "flex items-center gap-2 rounded-md px-1.5 py-1.5 text-[13px] transition-colors duration-150",
            active === s.key && "bg-table-row-hover",
          );
          const hover = {
            onPointerEnter: () => s.value > 0 && setActive(s.key),
            onPointerLeave: () => setActive(null),
          };
          return (
            <li key={s.key}>
              {s.href ? (
                <Link
                  href={s.href}
                  {...hover}
                  className={cn(cls, "hover:bg-table-row-hover")}
                  aria-label={`${s.label}: ${s.value} of ${total} (${formatShare(s.value, total)}). Open the filtered list`}
                >
                  {row}
                </Link>
              ) : (
                <div {...hover} className={cls}>
                  {row}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </figure>
  );
}

export type Column = { key: string; label: string; value: number };

/** A round axis maximum (1, 2, 2.5, 5 x 10^n) with `ticks` even steps. */
export function niceScale(max: number, ticks = 4): { top: number; step: number } {
  if (max <= 0) return { top: ticks, step: 1 };
  const raw = max / ticks;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  // Counts are whole numbers, so never use a fractional step.
  const whole = Math.max(1, Math.ceil(step));
  return { top: whole * Math.ceil(max / whole), step: whole };
}

/**
 * Vertical bars with the value above each bar, a light grid and axis labels. Bars stretch with the
 * container; their height is a percentage of a round axis maximum.
 */
export function ColumnChart({
  columns,
  label,
  unit,
  barClass = "bg-brand-primary",
}: {
  columns: Column[];
  label: string;
  /** Plural unit for tooltips and the screen-reader table, e.g. "pages". */
  unit: string;
  barClass?: string;
}) {
  const max = Math.max(0, ...columns.map((c) => c.value));
  const { top, step } = niceScale(max);
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step);
  const total = columns.reduce((n, c) => n + c.value, 0);
  const tip = useTooltip();
  const [active, setActive] = useState<string | null>(null);

  return (
    <figure aria-label={label}>
      <table className="sr-only">
        <caption>{label}</caption>
        <thead>
          <tr>
            <th scope="col">Category</th>
            <th scope="col">{unit}</th>
          </tr>
        </thead>
        <tbody>
          {columns.map((c) => (
            <tr key={c.key}>
              <th scope="row">{c.label}</th>
              <td>{c.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div aria-hidden="true" className="flex gap-2">
        {/* y axis */}
        <div className="relative mt-5 h-36 w-8 shrink-0 text-right text-[11px] text-muted-foreground tabular-nums">
          {ticks.map((t) => (
            <span key={t} className="absolute right-0 translate-y-1/2" style={{ bottom: `${(t / top) * 100}%` }}>
              {t.toLocaleString("en-US")}
            </span>
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <div data-chart-box className="relative mt-5 h-36 border-b border-border" onPointerLeave={tip.hide}>
            {ticks.slice(1).map((t) => (
              <div key={t} className="absolute inset-x-0 border-t border-dashed border-border" style={{ bottom: `${(t / top) * 100}%` }} />
            ))}
            <div className="absolute inset-0 flex items-end justify-around gap-3 px-2">
              {columns.map((c) => {
                const h = (c.value / top) * 100;
                return (
                  <div
                    key={c.key}
                    className="relative flex h-full w-full max-w-24 flex-col items-center justify-end"
                    onPointerMove={(e) => {
                      setActive(c.key);
                      tip.show(e, `${c.label}: ${c.value.toLocaleString("en-US")} ${unit} (${formatShare(c.value, total)})`);
                    }}
                    onPointerLeave={() => setActive(null)}
                  >
                    {/* The value sits above the bar, outside its height, so every bar keeps its true proportion. */}
                    <div
                      className={cn(
                        "relative w-3/5 max-w-14 rounded-t-[4px] transition-[height,opacity] duration-300",
                        barClass,
                        active && active !== c.key && "opacity-60",
                      )}
                      style={{ height: c.value === 0 ? 0 : `max(${h}%, 2px)` }}
                    >
                      <span className="absolute bottom-full left-1/2 mb-1 -translate-x-1/2 text-xs font-semibold text-foreground tabular-nums">
                        {c.value.toLocaleString("en-US")}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
            <ChartTip tip={tip.tip} />
          </div>
          <div className="flex justify-around gap-3 px-2 pt-1.5">
            {columns.map((c) => (
              <span key={c.key} className="w-full max-w-24 truncate text-center text-xs text-secondary-foreground" title={c.label}>
                {c.label}
              </span>
            ))}
          </div>
        </div>
      </div>
    </figure>
  );
}
