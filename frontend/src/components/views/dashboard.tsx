"use client";

import {
  Activity,
  AlertTriangle,
  BarChart3,
  FileStack,
  FileText,
  ListChecks,
  Receipt,
  RefreshCw,
  Upload,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { STATUS_META, SEVERITY_META, StatusBadge, Badge } from "@/components/ui/badges";
import { BarList, type Bar } from "@/components/ui/bar-list";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  EmptyState,
  ErrorState,
  MetricCard,
  PageHeader,
  Progress,
  Section,
  Skeleton,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { useApi } from "@/hooks/use-api";
import type { DashboardStats, JobListItem, Page } from "@/lib/api/client";
import { formatNumber, formatRelative, humanize } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATUS_ORDER = ["queued", "processing", "completed", "requires_review", "failed"];
const STATUS_BAR: Record<string, string> = {
  queued: "bg-muted-foreground",
  processing: "bg-info",
  completed: "bg-success",
  requires_review: "bg-warning",
  failed: "bg-error",
};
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
    <div className="mx-auto max-w-[1600px]">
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
              onClick={() => {
                stats.reload();
                jobs.reload();
              }}
            >
              {!refreshing && <RefreshCw aria-hidden="true" />} Refresh
            </Button>
            <Link href="/upload" className={buttonVariants({ variant: "primary" })}>
              <Upload aria-hidden="true" /> Upload Documents
            </Link>
          </>
        }
      />

      {stats.error && (
        <div className="mb-6">
          <ErrorState error={stats.error} onRetry={stats.reload} />
        </div>
      )}
      {!stats.data && !stats.error && <DashboardSkeleton />}
      {stats.data && <Kpis s={stats.data} />}

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        {stats.data && <StatusSection s={stats.data} />}
        {stats.data && <MethodSection s={stats.data} />}
        {stats.data && <UsageSection s={stats.data} />}
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-5">
        {stats.data && <FindingsSection s={stats.data} />}
        <RecentJobs state={jobs} />
      </div>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div role="status" className="grid grid-cols-2 gap-4 md:grid-cols-3 2xl:grid-cols-6">
      <span className="sr-only">Loading overview…</span>
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="rounded-lg border bg-card p-4">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="mt-3 h-7 w-16" />
        </div>
      ))}
    </div>
  );
}

function Kpis({ s }: { s: DashboardStats }) {
  return (
    <div className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 md:grid-cols-3 2xl:grid-cols-6">
      <MetricCard label="Total Documents" value={formatNumber(s.documents_total)} icon={FileText} href="/documents" />
      <MetricCard label="Pages Processed" value={formatNumber(s.pages_total)} icon={FileStack} />
      <MetricCard label="Total Invoices" value={formatNumber(s.invoices_total)} icon={Receipt} href="/search?tab=invoices" />
      <MetricCard
        label="Invoices Needing Review"
        value={formatNumber(s.invoices_requiring_review)}
        icon={AlertTriangle}
        tone={s.invoices_requiring_review > 0 ? "warning" : "neutral"}
        href="/review"
      />
      <MetricCard
        label="Active Jobs"
        value={formatNumber(s.active_jobs)}
        icon={Activity}
        tone={s.active_jobs > 0 ? "info" : "neutral"}
        href="/queue"
        hint={s.active_jobs > 0 ? "Queued or processing" : undefined}
      />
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
  const bars: Bar[] = STATUS_ORDER.map((st) => {
    const meta = STATUS_META[st];
    return {
      key: st,
      name: meta.label,
      label: <StatusBadge status={st} />,
      value: byStatus[st] ?? 0,
      href: `/documents?status=${st}`,
      barClass: STATUS_BAR[st],
    };
  });
  return (
    <Section title="Document status" description={`${formatNumber(s.documents_total)} documents`}>
      {s.documents_total === 0 ? (
        <EmptyState icon={FileText} title="No documents yet" action={<UploadLink />}>
          Uploaded documents and their processing status appear here.
        </EmptyState>
      ) : (
        <BarList bars={bars} label="Documents by status" />
      )}
    </Section>
  );
}

function MethodSection({ s }: { s: DashboardStats }) {
  const bars: Bar[] = s.pages_by_method.map((m) => ({
    key: m.status,
    name: METHOD_LABELS[m.status] ?? humanize(m.status),
    label: METHOD_LABELS[m.status] ?? humanize(m.status),
    value: m.count,
  }));
  return (
    <Section title="Pages by extraction method" description={`${formatNumber(s.pages_total)} pages`}>
      {bars.length === 0 ? (
        <EmptyState icon={BarChart3} title="No pages processed">
          Digital, OCR and spreadsheet page counts appear once documents are processed.
        </EmptyState>
      ) : (
        <BarList bars={bars} label="Pages by extraction method" />
      )}
    </Section>
  );
}

function UsageSection({ s }: { s: DashboardStats }) {
  const rows: [string, React.ReactNode][] = [
    ["LLM requests", formatNumber(s.llm_requests)],
    ["Tokens in", formatNumber(s.llm_tokens_in)],
    ["Tokens out", formatNumber(s.llm_tokens_out)],
    ["Rate-limited responses (429)", formatNumber(s.llm_429_count)],
    ["Verification runs", formatNumber(s.verification_runs)],
    ["Search passages indexed", formatNumber(s.embedded_chunks)],
  ];
  return (
    <Section title="LLM usage and search" description="Totals across all processing jobs">
      <dl className="divide-y">
        {rows.map(([k, v]) => (
          <div key={k} className="flex items-center justify-between gap-3 py-2 text-[13px] first:pt-0 last:pb-0">
            <dt className="text-secondary-foreground">{k}</dt>
            <dd className="font-semibold tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
    </Section>
  );
}

function FindingsSection({ s }: { s: DashboardStats }) {
  const bars: Bar[] = s.validation_errors_by_rule.map((r) => {
    const sev = SEVERITY_META[r.severity] ?? SEVERITY_META.info;
    return {
      key: `${r.rule_code}-${r.severity}`,
      name: `${humanize(r.rule_code)} (${sev.label})`,
      label: (
        <span className="flex min-w-0 items-center gap-2">
          <Badge tone={sev.tone} icon={sev.icon}>
            {sev.label}
          </Badge>
          <span className="truncate">{humanize(r.rule_code)}</span>
        </span>
      ),
      value: r.count,
      barClass: r.severity === "error" ? "bg-error" : r.severity === "warning" ? "bg-warning" : "bg-muted-foreground",
    };
  });
  return (
    <Section
      title="Validation findings by rule"
      className="xl:col-span-2"
      actions={
        <Link href="/review" className={buttonVariants({ size: "sm" })}>
          <ListChecks aria-hidden="true" /> View Review
        </Link>
      }
    >
      {bars.length === 0 ? (
        <EmptyState icon={ListChecks} title="No validation findings">
          Rule results appear here after invoices are extracted and validated.
        </EmptyState>
      ) : (
        <BarList bars={bars} label="Validation findings by rule" />
      )}
    </Section>
  );
}

function RecentJobs({ state }: { state: ReturnType<typeof useApi<Page<JobListItem>>> }) {
  const router = useRouter();
  return (
    <Section
      title="Recent processing jobs"
      className="xl:col-span-3"
      flush
      actions={
        <Link href="/queue" className={buttonVariants({ size: "sm" })}>
          View All Jobs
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
          <TableSkeleton rows={4} cols={4} label="Loading jobs" />
        </div>
      )}
      {state.data && state.data.items.length === 0 && (
        <div className="p-4">
          <EmptyState icon={Activity} title="No processing jobs" action={<UploadLink />}>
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
              <Th className="hidden sm:table-cell">Stage</Th>
              <Th className="w-36">Progress</Th>
              <Th className="text-right">Created</Th>
            </tr>
          </thead>
          <tbody>
            {state.data.items.map((j) => (
              <Tr
                key={j.id}
                className="cursor-pointer"
                // The filename link is the keyboard path; a row click is a mouse convenience.
                onClick={(e) => {
                  if (!(e.target as HTMLElement).closest("a")) router.push(`/documents/${j.document_id}`);
                }}
              >
                <Td className="max-w-56">
                  <Link
                    href={`/documents/${j.document_id}`}
                    className="block truncate font-medium text-foreground hover:text-button-primary hover:underline"
                    title={j.document_filename}
                  >
                    {j.document_filename}
                  </Link>
                </Td>
                <Td>
                  <StatusBadge status={j.status} />
                </Td>
                <Td className="hidden whitespace-nowrap text-muted-foreground sm:table-cell">{humanize(j.stage)}</Td>
                <Td>
                  <JobProgress job={j} />
                </Td>
                <Td className="text-right whitespace-nowrap text-muted-foreground">
                  <time dateTime={j.created_at}>{formatRelative(j.created_at)}</time>
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </Section>
  );
}

/** The job's own persisted percentage. A queued job has not started, so it says so instead of animating. */
export function JobProgress({ job, showValue }: { job: JobListItem; showValue?: boolean }) {
  const label = `Progress for ${job.document_filename}`;
  if (job.status === "queued") return <span className="text-xs whitespace-nowrap text-muted-foreground">Waiting in queue</span>;
  return (
    <div className="flex items-center gap-2">
      <Progress value={job.progress_pct} label={label} />
      {showValue && (
        <span className={cn("w-9 shrink-0 text-right text-xs tabular-nums", "text-secondary-foreground")}>
          {job.progress_pct}%
        </span>
      )}
    </div>
  );
}

function UploadLink() {
  return (
    <Link href="/upload" className={buttonVariants({ variant: "primary", size: "sm" })}>
      <Upload aria-hidden="true" /> Upload Documents
    </Link>
  );
}
