"use client";

import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Inbox,
  Loader2,
  RefreshCw,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef } from "react";

import { Button } from "@/components/ui/button";
import type { ApiError } from "@/lib/api/client";
import { cn } from "@/lib/utils";

// --- surfaces ----------------------------------------------------------------------------------

export function Card({ className, ...props }: React.ComponentProps<"div">) {
  return <div className={cn("rounded-lg border bg-card shadow-card", className)} {...props} />;
}

/** A titled card. The heading is an h2 so every page has a clean outline under its h1. */
export function Section({
  title,
  description,
  actions,
  children,
  className,
  bodyClassName,
  flush,
}: {
  title: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  /** Let a table run edge to edge instead of sitting inside the card padding. */
  flush?: boolean;
}) {
  const id = `sec-${useId().replace(/:/g, "")}`;
  return (
    <section aria-labelledby={id} className={cn("min-w-0 rounded-lg border bg-card shadow-card", className)}>
      <div className="flex min-h-[52px] flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <div className="min-w-0">
          <h2 id={id} className="text-[15px] leading-6 font-semibold">
            {title}
          </h2>
          {description && <p className="mt-0.5 text-xs text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      <div className={cn(flush ? "" : "p-4", bodyClassName)}>{children}</div>
    </section>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  meta,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  meta?: React.ReactNode;
}) {
  return (
    <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
      <div className="min-w-0">
        <h1 id="page-title" className="text-2xl leading-8 font-semibold break-words">
          {title}
        </h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{description}</p>}
        {meta && <div className="mt-2">{meta}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** Filters sit in one row above the data they filter, wrapping on narrow screens. */
export function FilterBar({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("mb-4 flex flex-wrap items-end gap-3", className)}>{children}</div>;
}

// --- metrics -----------------------------------------------------------------------------------

const METRIC_TONES = {
  neutral: "bg-table-header text-muted-foreground",
  info: "bg-info-background text-info",
  accent: "bg-brand-accent/15 text-button-primary",
  success: "bg-success-background text-success",
  warning: "bg-warning-background text-warning",
  danger: "bg-error-background text-error",
} as const;

export type MetricTone = keyof typeof METRIC_TONES;

/**
 * One KPI: a tinted icon, the label and the value. The value always uses the text color, so a
 * count is never alarming by color alone. With `href` the whole card is a link to the filtered
 * list; without it the card is static, so nothing looks clickable that is not.
 */
export function MetricCard({
  label,
  value,
  icon: Icon,
  tone = "neutral",
  href,
  hint,
}: {
  label: string;
  value: React.ReactNode;
  icon: LucideIcon;
  tone?: MetricTone;
  href?: string;
  hint?: string;
}) {
  // Label on its own row (full width, so long labels wrap instead of being cut off),
  // value and icon on the row below.
  const body = (
    <>
      <p className="text-[13px] leading-[18px] font-medium text-secondary-foreground">{label}</p>
      <div className="mt-auto flex items-end justify-between gap-2">
        <div className="flex min-w-0 items-baseline gap-2">
          <p className="text-[30px] leading-9 font-semibold tracking-tight tabular-nums">{value}</p>
          {hint && <p className="truncate text-xs text-muted-foreground">{hint}</p>}
        </div>
        <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-md", METRIC_TONES[tone])}>
          <Icon className="size-[18px]" aria-hidden="true" />
        </span>
      </div>
    </>
  );
  const base = "flex min-h-[108px] flex-col gap-2 rounded-lg border bg-card p-4 shadow-card";
  if (!href) return <div className={base}>{body}</div>;
  return (
    <Link
      href={href}
      className={cn(
        base,
        "transition-[border-color,background-color] duration-150 hover:border-brand-primary/30 hover:bg-table-row-hover active:bg-button-secondary-hover",
      )}
    >
      {body}
    </Link>
  );
}

// --- tables ------------------------------------------------------------------------------------

/** Wide tables scroll horizontally inside their own box instead of breaking the page layout. */
export function Table({
  className,
  caption,
  children,
  bordered = true,
  ...props
}: React.ComponentProps<"table"> & { caption?: string; bordered?: boolean }) {
  return (
    // `relative` keeps absolutely positioned children (sr-only header labels) inside the scroll box,
    // otherwise they widen the page on narrow screens.
    <div className={cn("relative overflow-x-auto", bordered && "rounded-lg border bg-card")}>
      <table className={cn("w-full border-collapse text-[13px]", className)} {...props}>
        {caption && <caption className="sr-only">{caption}</caption>}
        {children}
      </table>
    </div>
  );
}

export function Th({ className, ...props }: React.ComponentProps<"th">) {
  return (
    <th
      scope="col"
      className={cn(
        "h-9 border-b bg-table-header px-3 text-left text-xs font-semibold whitespace-nowrap text-secondary-foreground",
        className,
      )}
      {...props}
    />
  );
}

export function Td({ className, ...props }: React.ComponentProps<"td">) {
  return <td className={cn("border-b px-3 py-2 align-middle", className)} {...props} />;
}

export function Tr({ className, ...props }: React.ComponentProps<"tr">) {
  return (
    <tr
      className={cn("transition-colors duration-100 hover:bg-table-row-hover [&:last-child>td]:border-b-0", className)}
      {...props}
    />
  );
}

// --- states ------------------------------------------------------------------------------------

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
      <Loader2 className="size-4 motion-safe:animate-spin" aria-hidden="true" />
      {label}…
    </div>
  );
}

export function Skeleton({ className, style }: { className?: string; style?: React.CSSProperties }) {
  return <div aria-hidden="true" className={cn("skeleton rounded-md", className)} style={style} />;
}

/** Placeholder rows shaped like the table that is loading. */
export function TableSkeleton({ rows = 6, cols = 5, label = "Loading" }: { rows?: number; cols?: number; label?: string }) {
  return (
    <div role="status" className="overflow-hidden rounded-lg border bg-card">
      <span className="sr-only">{label}…</span>
      <div className="h-9 border-b bg-table-header" />
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="flex items-center gap-4 border-b px-3 py-3 last:border-b-0">
          {Array.from({ length: cols }, (_, c) => (
            <Skeleton key={c} className={cn("h-3.5", c === 0 ? "w-1/4" : "flex-1")} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError | Error; onRetry?: () => void }) {
  const code = "code" in error ? (error as ApiError).code : undefined;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-start gap-3 rounded-lg border border-error/25 bg-error-background p-3 text-sm text-error-foreground"
    >
      <AlertCircle className="mt-0.5 size-[18px] shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="font-medium">{error.message}</p>
        {code && <p className="mt-0.5 font-mono text-xs opacity-80">{code}</p>}
      </div>
      {onRetry && (
        <Button size="sm" onClick={onRetry}>
          <RefreshCw aria-hidden="true" /> Try again
        </Button>
      )}
    </div>
  );
}

/** Empty state: a quiet icon, one line of explanation, and an action when there is a sensible next step. */
export function EmptyState({
  icon: Icon = Inbox,
  title,
  children,
  action,
  className,
}: {
  icon?: LucideIcon;
  title?: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed bg-card px-6 py-10 text-center",
        className,
      )}
    >
      <span className="flex size-10 items-center justify-center rounded-full bg-table-header text-muted-foreground">
        <Icon className="size-5" aria-hidden="true" />
      </span>
      {title && <p className="text-sm font-semibold">{title}</p>}
      {children && <div className="max-w-md text-sm text-muted-foreground">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

/** Compact inline empty state for small panels. */
export function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-dashed bg-card px-4 py-5 text-sm text-muted-foreground">
      <Inbox className="size-4 shrink-0" aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}

/** Determinate progress for a real percentage; `value` undefined shows an honest indeterminate bar. */
export function Progress({ value, label }: { value?: number; label: string }) {
  if (value === undefined) {
    return (
      <div role="progressbar" aria-label={label} className="relative h-1.5 w-full min-w-16 overflow-hidden rounded-full bg-disabled">
        <div className="progress-indeterminate absolute inset-y-0 left-0 w-2/5 rounded-full bg-info" />
      </div>
    );
  }
  const v = Math.max(0, Math.min(100, Math.round(value)));
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={v}
      className="h-1.5 w-full min-w-16 overflow-hidden rounded-full bg-disabled"
    >
      <div className="h-full rounded-full bg-info transition-[width] duration-300" style={{ width: `${v}%` }} />
    </div>
  );
}

// --- pagination --------------------------------------------------------------------------------

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (p: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total === 0) return null;
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-2 pt-3 text-xs text-muted-foreground">
      <span className="tabular-nums">
        Showing {from}–{to} of {total}
      </span>
      <div className="flex items-center gap-1">
        <Button size="icon-sm" disabled={page <= 1} onClick={() => onPage(1)} aria-label="First page">
          <ChevronsLeft aria-hidden="true" />
        </Button>
        <Button size="icon-sm" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">
          <ChevronLeft aria-hidden="true" />
        </Button>
        <span className="px-2 tabular-nums" aria-current="page">
          Page {page} of {pages}
        </span>
        <Button size="icon-sm" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">
          <ChevronRight aria-hidden="true" />
        </Button>
        <Button size="icon-sm" disabled={page >= pages} onClick={() => onPage(pages)} aria-label="Last page">
          <ChevronsRight aria-hidden="true" />
        </Button>
      </div>
    </nav>
  );
}

// --- tabs --------------------------------------------------------------------------------------

/** WAI-ARIA tabs with arrow/Home/End keys. Only the selected panel is mounted. */
export function Tabs({
  label,
  tabs,
  value,
  onChange,
  className,
}: {
  label: string;
  tabs: { id: string; label: React.ReactNode; content: React.ReactNode }[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
}) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  function onKey(e: React.KeyboardEvent, i: number) {
    let next: number | null = null;
    if (e.key === "ArrowRight") next = (i + 1) % tabs.length;
    else if (e.key === "ArrowLeft") next = (i - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = tabs.length - 1;
    if (next === null) return;
    e.preventDefault();
    onChange(tabs[next].id);
    refs.current[tabs[next].id]?.focus();
  }
  const current = tabs.find((t) => t.id === value) ?? tabs[0];
  return (
    <div className={className}>
      <div role="tablist" aria-label={label} className="mb-4 flex gap-1 overflow-x-auto border-b">
        {tabs.map((t, i) => (
          <button
            key={t.id}
            ref={(el) => {
              refs.current[t.id] = el;
            }}
            type="button"
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={t.id === current.id}
            aria-controls={`panel-${t.id}`}
            tabIndex={t.id === current.id ? 0 : -1}
            onClick={() => onChange(t.id)}
            onKeyDown={(e) => onKey(e, i)}
            className={cn(
              "-mb-px cursor-pointer border-b-2 px-3 py-2 text-[13px] font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-offset-[-2px]",
              t.id === current.id
                ? "border-brand-accent text-foreground"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${current.id}`} aria-labelledby={`tab-${current.id}`} tabIndex={0} className="min-w-0">
        {current.content}
      </div>
    </div>
  );
}

// --- confirm dialog ------------------------------------------------------------------------------

/** Native <dialog>: the browser traps focus, handles Escape and returns focus to the opener. */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  onConfirm,
  onCancel,
  busy,
  busyLabel,
  destructive,
}: {
  open: boolean;
  title: string;
  children: React.ReactNode;
  confirmLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
  /** Label while the confirmed request is in flight, e.g. "Reprocessing…". */
  busyLabel?: string;
  destructive?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal?.();
    if (!open && d.open) d.close?.();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onCancel();
      }}
      className="confirm-dialog m-auto w-[calc(100%-2rem)] max-w-md rounded-lg border bg-card p-5 text-foreground shadow-popover backdrop:bg-brand-primary/40"
    >
      <h2 id={titleId} className="text-base font-semibold">
        {title}
      </h2>
      <div className="mt-2 text-sm text-secondary-foreground">{children}</div>
      <div className="mt-5 flex justify-end gap-2">
        <Button onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button variant={destructive ? "danger" : "primary"} onClick={onConfirm} loading={busy} loadingText={busyLabel}>
          {confirmLabel}
        </Button>
      </div>
    </dialog>
  );
}

/** One polite live region per page area for async status changes (not one per badge). */
export function LiveStatus({ message }: { message: string }) {
  return (
    <p role="status" aria-live="polite" className="sr-only">
      {message}
    </p>
  );
}

/** Key/value pair for detail panels. */
export function KV({ k, v, mono, className }: { k: string; v: React.ReactNode; mono?: boolean; className?: string }) {
  return (
    <div className={cn("min-w-0", className)}>
      <dt className="text-xs text-muted-foreground">{k}</dt>
      <dd className={cn("mt-0.5 text-sm break-words", mono && "font-mono text-xs")}>{v ?? "—"}</dd>
    </div>
  );
}
