"use client";

import {
  Activity,
  AlertTriangle,
  BarChart3,
  Cpu,
  FileSpreadsheet,
  FileStack,
  FileText,
  Image as ImageIcon,
  ListChecks,
  Receipt,
  RefreshCw,
  Upload,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { SEVERITY_META, StatusBadge } from "@/components/ui/badges";
import { Button, buttonVariants } from "@/components/ui/button";
import { ColumnChart, DonutChart, type Slice } from "@/components/ui/charts";
import { EmptyState, ErrorState, MetricCard, PageHeader, Section, Table, TableSkeleton, Td, Th, Tr } from "@/components/ui/data";
import { ProcessingIndicator } from "@/components/ui/processing";
import { DASHBOARD_GRID, DashboardSkeleton } from "@/components/ui/skeletons";
import { useApi } from "@/hooks/use-api";
import type { DashboardStats, JobListItem, Page } from "@/lib/api/client";
import { formatDateTime, formatNumber, formatRelative, humanize } from "@/lib/format";
import { cn, isPlainRowClick } from "@/lib/utils";

const STATUS_ORDER = ["queued", "processing", "completed", "requires_review", "failed"] as const;
const STATUS_CHART: Record<string, { label: string; stroke: string; swatch: string }> = {
  queued: { label: "Queued", stroke: "stroke-neutral-status", swatch: "bg-neutral-status" },
  processing: { label: "Processing", stroke: "stroke-info", swatch: "bg-info" },
  completed: { label: "Completed", stroke: "stroke-success", swatch: "bg-success" },
  requires_review: { label: "Needs review", stroke: "stroke-warning", swatch: "bg-warning" },
  failed: { label: "Failed", stroke: "stroke-error", swatch: "bg-error" },
};
const METHOD_ORDER = ["digital", "ocr", "spreadsheet"];
const METHOD_LABELS: Record<string, string> = { digital: "Digital text", ocr: "OCR", spreadsheet: "Spreadsheet" };
const ACTIVE = (j: JobListItem) => j.status === "queued" || j.status === "processing";

export function DashboardView() {
  // Background refresh only while jobs are running; the Refresh button always works.
  const stats = useApi<DashboardStats>("/api/v1/stats", { pollMs: 5000, keepPolling: (s) => s.active_jobs > 0 });
  const jobs = useApi<Page<JobListItem>>("/api/v1/jobs?page_size=8", {
    pollMs: 5000,
    keepPolling: (p) => p.items.some(ACTIVE),
  });
  const refreshing = stats.loading || jobs.loading;

  return (
    <div className="@container mx-auto max-w-[1600px]">
      <PageHeader
        title="Overview"
        description="Document processing, validation and review activity across the workspace."
        actions={
          <>
            {stats.updatedAt && (
              <span className="hidden text-xs text-muted-foreground sm:inline">
                Updated {stats.updatedAt.toLocaleTimeString("en-GB")}
              </span>
            )}
            <Button
              loading={refreshing}
              loadingText="Refreshing…"
              onClick={() => {
                stats.reload();
                jobs.reload();
              }}
            >
              <RefreshCw aria-hidden="true" /> Refresh
            </Button>
            <Link href="/upload" className={buttonVariants({ variant: "primary" })}>
              <Upload aria-hidden="true" /> Upload Documents
            </Link>
          </>
        }
      />

      {/* A failed refresh keeps the last figures on screen, with the error and a retry above them. */}
      {stats.error && (
        <div className="mb-4">
          <ErrorState error={stats.error} onRetry={stats.reload} />
        </div>
      )}
      {!stats.data && !stats.error && <DashboardSkeleton header={false} />}
      {stats.data && (
        <>
          <Kpis s={stats.data} />
          <div className={DASHBOARD_GRID.charts}>
            <StatusSection s={stats.data} />
            <MethodSection s={stats.data} />
            <UsageSection s={stats.data} />
          </div>
          <div className={DASHBOARD_GRID.lower}>
            <RecentJobs state={jobs} />
            <FindingsSection s={stats.data} />
          </div>
        </>
      )}
    </div>
  );
}

function Kpis({ s }: { s: DashboardStats }) {
  return (
    <div className={DASHBOARD_GRID.kpis}>
      <MetricCard label="Total Documents" value={formatNumber(s.documents_total)} icon={FileText} tone="info" href="/documents" />
      {/* There is no page-level list to filter, so this card is not a link. */}
      <MetricCard label="Pages Processed" value={formatNumber(s.pages_total)} icon={FileStack} tone="info" />
      <MetricCard label="Total Invoices" value={formatNumber(s.invoices_total)} icon={Receipt} tone="accent" href="/search?tab=invoices" />
      <MetricCard
        label="Invoices Needing Review"
        value={formatNumber(s.invoices_requiring_review)}
        icon={AlertTriangle}
        tone="warning"
        href="/review"
      />
      <MetricCard
        label="Active Jobs"
        value={formatNumber(s.active_jobs)}
        icon={Activity}
        tone="success"
        href="/queue"
        hint={s.active_jobs > 0 ? "Queued or processing" : undefined}
      />
      {/* Red only when something actually failed; a zero count stays neutral. */}
      <MetricCard
        label="Failed Jobs"
        value={formatNumber(s.failed_jobs)}
        icon={XCircle}
        tone={s.failed_jobs > 0 ? "danger" : "neutral"}
        href="/queue?status=failed"
      />
    </div>
  );
}

function StatusSection({ s }: { s: DashboardStats }) {
  const byStatus = Object.fromEntries(s.documents_by_status.map((x) => [x.status, x.count]));
  const slices: Slice[] = STATUS_ORDER.map((st) => ({
    key: st,
    label: STATUS_CHART[st].label,
    value: byStatus[st] ?? 0,
    strokeClass: STATUS_CHART[st].stroke,
    swatchClass: STATUS_CHART[st].swatch,
    href: `/documents?status=${st}`,
  }));
  return (
    <Section title="Document status" description={`${formatNumber(s.documents_total)} documents in total`}>
      {s.documents_total === 0 ? (
        <EmptyState icon={FileText} title="No documents yet" action={<UploadLink />} className="border-0 py-6">
          Uploaded documents and their processing status appear here.
        </EmptyState>
      ) : (
        <DonutChart slices={slices} total={s.documents_total} label="Documents by status" centerLabel="Documents" />
      )}
    </Section>
  );
}

function MethodSection({ s }: { s: DashboardStats }) {
  // Only the methods the API returns: known ones in a fixed order, anything else after them.
  const known = METHOD_ORDER.flatMap((m) => s.pages_by_method.filter((x) => x.status === m));
  const rest = s.pages_by_method.filter((x) => !METHOD_ORDER.includes(x.status));
  const columns = [...known, ...rest].map((m) => ({
    key: m.status,
    label: METHOD_LABELS[m.status] ?? humanize(m.status),
    value: m.count,
  }));
  return (
    <Section title="Pages by extraction method" description={`${formatNumber(s.pages_total)} pages processed`}>
      {columns.length === 0 ? (
        <EmptyState icon={BarChart3} title="No pages processed" className="border-0 py-6">
          Digital, OCR and spreadsheet page counts appear once documents are processed.
        </EmptyState>
      ) : (
        <ColumnChart columns={columns} label="Pages by extraction method" unit="pages" />
      )}
    </Section>
  );
}

function UsageSection({ s }: { s: DashboardStats }) {
  const rows: [string, number, string?][] = [
    ["LLM requests", s.llm_requests],
    ["Input tokens", s.llm_tokens_in],
    ["Output tokens", s.llm_tokens_out],
    ["Rate-limited responses", s.llm_429_count, "HTTP 429 responses from the LLM provider"],
    ["Verification runs", s.verification_runs],
    ["Search passages indexed", s.embedded_chunks],
  ];
  return (
    <Section title="LLM usage and search" description="Totals across all processing jobs" className={DASHBOARD_GRID.usage}>
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border bg-border">
        {rows.map(([k, v, title]) => (
          <div key={k} className="bg-card px-3 py-2.5" title={title}>
            <dt className="text-xs leading-4 text-muted-foreground">{k}</dt>
            <dd className="mt-0.5 text-[15px] font-semibold text-foreground tabular-nums">{formatNumber(v)}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}

function FindingsSection({ s }: { s: DashboardStats }) {
  const rows = [...s.validation_errors_by_rule].sort((a, b) => b.count - a.count);
  const total = rows.reduce((n, r) => n + r.count, 0);
  return (
    <Section
      title="Validation findings by rule"
      description={rows.length ? `${formatNumber(total)} findings` : undefined}
      className={DASHBOARD_GRID.findings}
      flush
      actions={
        <Link href="/review" className={buttonVariants({ size: "sm" })}>
          <ListChecks aria-hidden="true" /> View Review
        </Link>
      }
    >
      {rows.length === 0 ? (
        <div className="p-4">
          <EmptyState icon={ListChecks} title="No validation findings" className="border-0 py-6">
            Rule results appear here after invoices are extracted and validated.
          </EmptyState>
        </div>
      ) : (
        // The review list cannot be filtered by rule, so these rows are not links.
        <Table caption="Validation findings by rule" bordered={false}>
          <thead>
            <tr>
              <Th>Rule</Th>
              <Th>Severity</Th>
              <Th className="text-right">Findings</Th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const sev = SEVERITY_META[r.severity] ?? SEVERITY_META.info;
              const Icon = sev.icon;
              return (
                <Tr key={`${r.rule_code}-${r.severity}`}>
                  <Td className="max-w-56">
                    <span className="block truncate font-medium" title={r.rule_code}>
                      {humanize(r.rule_code)}
                    </span>
                  </Td>
                  <Td>
                    <span className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap text-secondary-foreground">
                      <Icon
                        aria-hidden="true"
                        className={cn(
                          "size-4",
                          r.severity === "error" ? "text-error" : r.severity === "warning" ? "text-warning" : "text-muted-foreground",
                        )}
                      />
                      {sev.label}
                    </span>
                  </Td>
                  <Td className="text-right font-semibold tabular-nums">{formatNumber(r.count)}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </Section>
  );
}

function fileIcon(name: string) {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  if (["csv", "xlsx", "xls"].includes(ext)) return FileSpreadsheet;
  if (["jpg", "jpeg", "png", "tif", "tiff"].includes(ext)) return ImageIcon;
  return FileText;
}

function RecentJobs({ state }: { state: ReturnType<typeof useApi<Page<JobListItem>>> }) {
  const router = useRouter();
  return (
    <Section
      title="Recent processing jobs"
      description={state.data ? `Latest ${state.data.items.length} of ${formatNumber(state.data.total)}` : undefined}
      className={DASHBOARD_GRID.jobs}
      flush
      actions={
        <Link href="/queue" className={buttonVariants({ size: "sm" })}>
          <Cpu aria-hidden="true" /> View All Jobs
        </Link>
      }
    >
      {state.error && (
        <div className="p-4">
          <ErrorState error={state.error} onRetry={state.reload} />
        </div>
      )}
      {!state.data && !state.error && (
        <div className="p-4">
          <TableSkeleton rows={5} cols={4} label="Loading jobs" />
        </div>
      )}
      {state.data && state.data.items.length === 0 && (
        <div className="p-4">
          <EmptyState icon={Activity} title="No processing jobs" action={<UploadLink />} className="border-0 py-6">
            Each upload starts a background job that shows up here.
          </EmptyState>
        </div>
      )}
      {state.data && state.data.items.length > 0 && (
        <Table caption="Recent processing jobs" bordered={false}>
          <thead>
            <tr>
              <Th>Document</Th>
              <Th>Status</Th>
              <Th className="hidden w-48 sm:table-cell">Progress</Th>
              <Th className="text-right">Updated</Th>
            </tr>
          </thead>
          <tbody>
            {state.data.items.map((j) => {
              const Icon = fileIcon(j.document_filename);
              return (
                <Tr
                  key={j.id}
                  className="cursor-pointer"
                  // The filename link is the keyboard path; a row click is a mouse convenience.
                  onClick={(e) => {
                    if (isPlainRowClick(e, "a")) router.push(`/documents/${j.document_id}`);
                  }}
                >
                  <Td className="max-w-64">
                    <span className="flex min-w-0 items-center gap-2">
                      <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      <Link
                        href={`/documents/${j.document_id}`}
                        className="truncate font-medium text-foreground hover:text-button-primary hover:underline"
                        title={j.document_filename}
                      >
                        {j.document_filename}
                      </Link>
                    </span>
                  </Td>
                  <Td>
                    <StatusBadge status={j.status} />
                  </Td>
                  <Td className="hidden sm:table-cell">
                    <ProcessingIndicator job={j} />
                  </Td>
                  <Td className="text-right whitespace-nowrap text-muted-foreground">
                    <time dateTime={j.updated_at} title={formatDateTime(j.updated_at)}>
                      {formatRelative(j.updated_at)}
                    </time>
                  </Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </Section>
  );
}

function UploadLink() {
  return (
    <Link href="/upload" className={buttonVariants({ variant: "primary", size: "sm" })}>
      <Upload aria-hidden="true" /> Upload Documents
    </Link>
  );
}
