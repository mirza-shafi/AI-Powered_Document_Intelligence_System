import Link from "next/link";

import { cn } from "@/lib/utils";

export type Bar = {
  key: string;
  label: React.ReactNode;
  /** Plain-text name for the accessible description and tooltip. */
  name: string;
  value: number;
  href?: string;
  /** A token-based background class, e.g. "bg-brand-primary" or "bg-warning". */
  barClass?: string;
};

/**
 * Horizontal bars for a handful of categories. Each row carries its name and exact count as text,
 * so the bar length is never the only signal; rows with `href` link to the filtered list.
 */
export function BarList({ bars, label, max }: { bars: Bar[]; label: string; max?: number }) {
  const top = Math.max(1, max ?? Math.max(...bars.map((b) => b.value)));
  const total = bars.reduce((n, b) => n + b.value, 0);
  return (
    <ul aria-label={label} className="space-y-3">
      {bars.map((b) => {
        const pct = (b.value / top) * 100;
        const share = total ? Math.round((b.value / total) * 100) : 0;
        const row = (
          <>
            <div className="flex items-center justify-between gap-3 text-[13px]">
              <span className="min-w-0 truncate">{b.label}</span>
              <span className="shrink-0 font-semibold tabular-nums">
                {b.value.toLocaleString("en-US")}
                <span className="ml-1.5 text-xs font-normal text-muted-foreground">{share}%</span>
              </span>
            </div>
            <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-table-header" aria-hidden="true">
              <div
                className={cn("h-full rounded-full transition-[width] duration-300", b.barClass ?? "bg-brand-primary")}
                style={{ width: `${b.value === 0 ? 0 : Math.max(pct, 1.5)}%` }}
              />
            </div>
          </>
        );
        const title = `${b.name}: ${b.value} (${share}%)`;
        return (
          <li key={b.key}>
            {b.href ? (
              <Link
                href={b.href}
                title={`${title}. Open the filtered list`}
                className="-mx-2 block rounded-md px-2 py-1 transition-colors duration-150 hover:bg-table-row-hover"
              >
                {row}
              </Link>
            ) : (
              <div title={title} className="-mx-2 px-2 py-1">
                {row}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
