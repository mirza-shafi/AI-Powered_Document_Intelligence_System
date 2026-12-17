import { Loader2 } from "lucide-react";

import { Skeleton, TableSkeleton } from "@/components/ui/data";
import { cn } from "@/lib/utils";

/*
 * Loading placeholders shaped like the pages they stand in for, so content does not jump when
 * data arrives. Used as route `loading.tsx` / Suspense fallbacks and for each view's first fetch.
 * Background refreshes keep the data on screen and show a busy button instead.
 */

/** Overview grid, shared by the dashboard and its skeleton so both lay out identically. */
export const DASHBOARD_GRID = {
  // Container queries: the columns follow the content width, which changes with the sidebar.
  kpis: "grid grid-cols-1 gap-4 @min-[21rem]:grid-cols-2 @min-[38rem]:grid-cols-3 @min-[60rem]:grid-cols-6",
  charts: "mt-4 grid grid-cols-1 gap-4 @min-[44rem]:grid-cols-2 @min-[68rem]:grid-cols-3",
  usage: "@min-[44rem]:col-span-2 @min-[68rem]:col-span-1",
  lower: "mt-4 grid grid-cols-1 gap-4 @min-[64rem]:grid-cols-5",
  jobs: "@min-[64rem]:col-span-3",
  findings: "@min-[64rem]:col-span-2",
};

/** Small brand spinner for inline waits. */
export function LoadingSpinner({ label, className }: { label?: string; className?: string }) {
  return (
    <span role={label ? "status" : undefined} className={cn("inline-flex items-center gap-2 text-sm text-muted-foreground", className)}>
      <Loader2 className="size-4 text-button-primary motion-safe:animate-spin" aria-hidden="true" />
      {label && <span>{label}…</span>}
    </span>
  );
}

function Status({ label }: { label: string }) {
  return <span className="sr-only">{label}…</span>;
}

export function PageHeaderSkeleton({ actions = 2 }: { actions?: number }) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
      <div>
        <Skeleton className="h-7 w-48" />
        <Skeleton className="mt-2 h-3.5 w-80 max-w-[70vw]" />
      </div>
      <div className="flex gap-2">
        {Array.from({ length: actions }, (_, i) => (
          <Skeleton key={i} className="h-[38px] w-28" />
        ))}
      </div>
    </div>
  );
}

function PanelSkeleton({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={cn("min-w-0 rounded-lg border bg-card shadow-card", className)}>
      <div className="flex min-h-[52px] items-center border-b px-4">
        <Skeleton className="h-4 w-40" />
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

export function KpiSkeletons() {
  return (
    <div className={DASHBOARD_GRID.kpis}>
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="flex min-h-[108px] flex-col justify-between rounded-lg border bg-card p-4 shadow-card">
          <Skeleton className="h-3.5 w-24" />
          <div className="flex items-end justify-between">
            <Skeleton className="h-8 w-16" />
            <Skeleton className="size-9" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function DashboardSkeleton({ header = true }: { header?: boolean }) {
  return (
    <div role="status" className="@container mx-auto max-w-[1600px]">
      <Status label="Loading overview" />
      {header && <PageHeaderSkeleton />}
      <KpiSkeletons />
      <div className={DASHBOARD_GRID.charts}>
        <PanelSkeleton>
          <div className="flex items-center gap-6">
            <div className="skeleton size-[136px] shrink-0 rounded-full" aria-hidden="true" />
            <div className="flex-1 space-y-3">
              {Array.from({ length: 5 }, (_, i) => (
                <Skeleton key={i} className="h-3.5 w-full" />
              ))}
            </div>
          </div>
        </PanelSkeleton>
        <PanelSkeleton>
          <div className="flex h-[188px] items-end justify-around gap-4 border-b px-6">
            {[60, 85, 35].map((h, i) => (
              <Skeleton key={i} className="w-12 rounded-b-none" style={{ height: `${h}%` }} />
            ))}
          </div>
        </PanelSkeleton>
        <PanelSkeleton className={DASHBOARD_GRID.usage}>
          <div className="grid grid-cols-2 gap-3">
            {Array.from({ length: 6 }, (_, i) => (
              <div key={i}>
                <Skeleton className="h-3 w-20" />
                <Skeleton className="mt-2 h-5 w-14" />
              </div>
            ))}
          </div>
        </PanelSkeleton>
      </div>
      <div className={DASHBOARD_GRID.lower}>
        <PanelSkeleton className={DASHBOARD_GRID.jobs}>
          <TableRowsSkeleton rows={5} cols={4} />
        </PanelSkeleton>
        <PanelSkeleton className={DASHBOARD_GRID.findings}>
          <div className="space-y-3">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="flex items-center gap-3">
                <Skeleton className="size-4 rounded-full" />
                <Skeleton className="h-3.5 flex-1" />
                <Skeleton className="h-3.5 w-8" />
              </div>
            ))}
          </div>
        </PanelSkeleton>
      </div>
    </div>
  );
}

function TableRowsSkeleton({ rows, cols }: { rows: number; cols: number }) {
  return (
    <div className="space-y-3.5">
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} className="flex items-center gap-4">
          {Array.from({ length: cols }, (_, c) => (
            <Skeleton key={c} className={cn("h-3.5", c === 0 ? "w-1/3" : "flex-1")} />
          ))}
        </div>
      ))}
    </div>
  );
}

/** List pages (Documents, Queue, History): header, a filter row and table rows. */
export function ListPageSkeleton({ label, filters = 3, cols = 6 }: { label: string; filters?: number; cols?: number }) {
  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHeaderSkeleton />
      <div className="mb-4 flex flex-wrap gap-3">
        {Array.from({ length: filters }, (_, i) => (
          <Skeleton key={i} className="h-[38px] w-40" />
        ))}
      </div>
      <TableSkeleton rows={8} cols={cols} label={label} />
    </div>
  );
}

/** Document preview area while the file or its page list loads. */
export function DocumentPreviewSkeleton({ className }: { className?: string }) {
  return (
    <div role="status" className={cn("flex min-h-[420px] flex-col rounded-lg border bg-card", className)}>
      <Status label="Loading document preview" />
      <div className="flex h-11 items-center gap-2 border-b px-3">
        <Skeleton className="h-6 w-24" />
        <Skeleton className="ml-auto h-6 w-32" />
      </div>
      <div className="flex flex-1 items-center justify-center bg-table-header p-6">
        <div className="skeleton aspect-[1/1.3] w-full max-w-[320px] rounded-sm" aria-hidden="true" />
      </div>
    </div>
  );
}

/** Labelled field placeholders (extracted invoice fields, review form). */
export function FieldsSkeleton({ count = 8 }: { count?: number }) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      {Array.from({ length: count }, (_, i) => (
        <div key={i}>
          <Skeleton className="h-3 w-20" />
          <Skeleton className="mt-2 h-[38px] w-full" />
        </div>
      ))}
    </div>
  );
}

export function DocumentDetailSkeleton() {
  return (
    <div role="status" className="mx-auto max-w-[1600px]">
      <Status label="Loading document" />
      <PageHeaderSkeleton actions={3} />
      <div className="mb-4 grid grid-cols-2 gap-4 md:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="rounded-lg border bg-card p-4">
            <Skeleton className="h-3 w-20" />
            <Skeleton className="mt-2 h-5 w-24" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <DocumentPreviewSkeleton />
        <PanelSkeleton>
          <FieldsSkeleton />
        </PanelSkeleton>
      </div>
    </div>
  );
}

export function ReviewSkeleton() {
  return (
    <div role="status" className="mx-auto max-w-[1800px]">
      <Status label="Loading review" />
      <PageHeaderSkeleton actions={0} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[26rem_minmax(0,1fr)]">
        <PanelSkeleton>
          <TableRowsSkeleton rows={8} cols={3} />
        </PanelSkeleton>
        <PanelSkeleton>
          <FieldsSkeleton />
        </PanelSkeleton>
      </div>
    </div>
  );
}

/** Generic page placeholder: header and one content panel (Upload, Verification, Search, Guide). */
export function PageSkeleton({ label, panels = 1 }: { label: string; panels?: number }) {
  return (
    <div role="status" className="mx-auto max-w-[1600px]">
      <Status label={label} />
      <PageHeaderSkeleton actions={0} />
      <div className="space-y-4">
        {Array.from({ length: panels }, (_, i) => (
          <PanelSkeleton key={i}>
            <TableRowsSkeleton rows={4} cols={3} />
          </PanelSkeleton>
        ))}
      </div>
    </div>
  );
}
