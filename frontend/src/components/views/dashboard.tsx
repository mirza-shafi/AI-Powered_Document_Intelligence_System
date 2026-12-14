"use client";

import Link from "next/link";

import { StatusBadge } from "@/components/ui/badges";
import { Empty, ErrorState, Loading, PageHeader, Progress, Section, Stat, Table, Td, Th, Tr } from "@/components/ui/data";
import { useApi } from "@/hooks/use-api";
import type { DashboardStats, JobListItem, Page } from "@/lib/api/client";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";

const STATUS_ORDER = ["queued", "processing", "completed", "requires_review", "failed"];

export function DashboardView() {
  // Refresh while jobs are running; stop when the queue is idle.
  const stats = useApi<DashboardStats>("/api/v1/stats", { pollMs: 5000, keepPolling: (s) => s.active_jobs > 0 });
  const jobs = useApi<Page<JobListItem>>("/api/v1/jobs?page_size=8", {
    pollMs: 5000,
    keepPolling: (p) => p.items.some((j) => j.status === "queued" || j.status === "processing"),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard" description="Counts come straight from the database." />
      {stats.error && <ErrorState error={stats.error} onRetry={stats.reload} />}
      {stats.loading && !stats.data && <Loading />}
      {stats.data && <StatsBody s={stats.data} />}

      <Section
        title="Recent jobs"
        actions={
          <Link href="/queue" className="text-sm text-primary hover:underline">
            Open queue
          </Link>
        }
      >
        {jobs.error && <ErrorState error={jobs.error} onRetry={jobs.reload} />}
        {jobs.data && jobs.data.items.length === 0 && (
          <Empty>
            No documents yet. <Link href="/upload" className="text-primary hover:underline">Upload documents</Link> to
            start.
          </Empty>
        )}
        {jobs.data && jobs.data.items.length > 0 && (
          <Table caption="Recent processing jobs">
            <thead>
              <tr>
                <Th>Document</Th>
                <Th>Status</Th>
                <Th>Stage</Th>
                <Th className="w-40">Progress</Th>
                <Th>Created</Th>
              </tr>
            </thead>
            <tbody>
              {jobs.data.items.map((j) => (
                <Tr key={j.id}>
                  <Td>
                    <Link href={`/documents/${j.document_id}`} className="text-primary hover:underline">
                      {j.document_filename}
                    </Link>
                  </Td>
                  <Td>
                    <StatusBadge status={j.status} />
                  </Td>
                  <Td className="text-muted-foreground">{humanize(j.stage)}</Td>
                  <Td>
                    <Progress value={j.progress_pct} label={`Progress for ${j.document_filename}`} />
                  </Td>
                  <Td className="whitespace-nowrap text-muted-foreground">{formatDateTime(j.created_at)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </div>
  );
}

function StatsBody({ s }: { s: DashboardStats }) {
  const byStatus = Object.fromEntries(s.documents_by_status.map((x) => [x.status, x.count]));
  return (
    <>
      <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Documents" value={formatNumber(s.documents_total)} />
        <Stat label="Pages" value={formatNumber(s.pages_total)} />
        <Stat label="Invoices" value={formatNumber(s.invoices_total)} />
        <Stat
          label="Invoices needing review"
          value={
            s.invoices_requiring_review > 0 ? (
              <Link href="/review" className="text-primary hover:underline">
                {formatNumber(s.invoices_requiring_review)}
              </Link>
            ) : (
              "0"
            )
          }
        />
        <Stat label="Active jobs" value={formatNumber(s.active_jobs)} />
        <Stat label="Failed jobs" value={formatNumber(s.failed_jobs)} />
      </dl>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Section title="Documents by status">
          <Table caption="Documents by status">
            <tbody>
              {STATUS_ORDER.map((st) => (
                <Tr key={st}>
                  <Td>
                    <Link href={`/documents?status=${st}`} className="hover:underline">
                      <StatusBadge status={st} />
                    </Link>
                  </Td>
                  <Td className="text-right tabular-nums">{formatNumber(byStatus[st] ?? 0)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Section>

        <Section title="Pages by method">
          {s.pages_by_method.length === 0 ? (
            <Empty>No pages processed yet.</Empty>
          ) : (
            <Table caption="Pages by extraction method">
              <tbody>
                {s.pages_by_method.map((m) => (
                  <Tr key={m.status}>
                    <Td>{humanize(m.status)}</Td>
                    <Td className="text-right tabular-nums">{formatNumber(m.count)}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </Section>

        <Section title="LLM usage and search">
          <Table caption="LLM usage and search index">
            <tbody>
              <Tr>
                <Td>LLM requests</Td>
                <Td className="text-right tabular-nums">{formatNumber(s.llm_requests)}</Td>
              </Tr>
              <Tr>
                <Td>Tokens in / out</Td>
                <Td className="text-right tabular-nums">
                  {formatNumber(s.llm_tokens_in)} / {formatNumber(s.llm_tokens_out)}
                </Td>
              </Tr>
              <Tr>
                <Td>Rate-limited (429)</Td>
                <Td className="text-right tabular-nums">{formatNumber(s.llm_429_count)}</Td>
              </Tr>
              <Tr>
                <Td>Verification runs</Td>
                <Td className="text-right tabular-nums">{formatNumber(s.verification_runs)}</Td>
              </Tr>
              <Tr>
                <Td>Search chunks indexed</Td>
                <Td className="text-right tabular-nums">{formatNumber(s.embedded_chunks)}</Td>
              </Tr>
            </tbody>
          </Table>
        </Section>
      </div>

      <Section title="Validation findings by rule">
        {s.validation_errors_by_rule.length === 0 ? (
          <Empty>No validation findings.</Empty>
        ) : (
          <Table caption="Validation findings by rule">
            <thead>
              <tr>
                <Th>Rule</Th>
                <Th>Severity</Th>
                <Th className="text-right">Count</Th>
              </tr>
            </thead>
            <tbody>
              {s.validation_errors_by_rule.map((r) => (
                <Tr key={`${r.rule_code}-${r.severity}`}>
                  <Td className="font-mono text-xs">{r.rule_code}</Td>
                  <Td className="text-muted-foreground">{humanize(r.severity)}</Td>
                  <Td className="text-right tabular-nums">{formatNumber(r.count)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </Section>
    </>
  );
}
