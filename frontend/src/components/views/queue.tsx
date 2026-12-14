"use client";

import Link from "next/link";

import { StatusBadge } from "@/components/ui/badges";
import { Empty, ErrorState, LiveStatus, Loading, PageHeader, Pagination, Progress, Table, Td, Th, Tr } from "@/components/ui/data";
import { Field, Select } from "@/components/ui/form";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type JobListItem, type Page } from "@/lib/api/client";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";

import { STATUSES } from "./documents-list";

const PAGE_SIZE = 25;

export function QueueView() {
  const [params, setParams] = useUrlParams();
  const status = params.get("status") ?? "";
  const page = pageParam(params);
  const jobs = useApi<Page<JobListItem>>(`/api/v1/jobs${qs({ status, page, page_size: PAGE_SIZE })}`, {
    pollMs: 2000,
    keepPolling: (p) => p.items.some((j) => j.status === "queued" || j.status === "processing"),
  });
  const active = jobs.data?.items.filter((j) => j.status === "queued" || j.status === "processing").length ?? 0;

  return (
    <div>
      <PageHeader
        title="Processing Queue"
        description="Background jobs with live progress. The list refreshes while jobs are running."
      />
      <LiveStatus message={jobs.data ? `${active} active job(s) on this page` : ""} />
      <div className="mb-3 flex items-end gap-3">
        <Field id="q-status" label="Status" className="w-44">
          {(a) => (
            <Select {...a} value={status} onChange={(e) => setParams({ status: e.target.value, page: null })}>
              <option value="">All</option>
              {STATUSES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </div>
      {jobs.error && <ErrorState error={jobs.error} onRetry={jobs.reload} />}
      {jobs.loading && !jobs.data && <Loading />}
      {jobs.data && jobs.data.total === 0 && <Empty>No jobs{status ? " with this status" : ""}.</Empty>}
      {jobs.data && jobs.data.total > 0 && (
        <>
          <Table caption="Processing jobs">
            <thead>
              <tr>
                <Th>Document</Th>
                <Th>Type</Th>
                <Th>Status</Th>
                <Th>Stage</Th>
                <Th className="w-36">Progress</Th>
                <Th className="text-right">Attempts</Th>
                <Th className="text-right">LLM calls</Th>
                <Th className="text-right">Tokens in/out</Th>
                <Th>Started</Th>
                <Th>Finished</Th>
                <Th>Error</Th>
              </tr>
            </thead>
            <tbody>
              {jobs.data.items.map((j) => (
                <Tr key={j.id}>
                  <Td className="max-w-64 truncate">
                    <Link href={`/documents/${j.document_id}`} className="text-primary hover:underline">
                      {j.document_filename}
                    </Link>
                  </Td>
                  <Td className="text-muted-foreground">{humanize(j.job_type)}</Td>
                  <Td>
                    <StatusBadge status={j.status} />
                  </Td>
                  <Td className="whitespace-nowrap text-muted-foreground">{humanize(j.stage)}</Td>
                  <Td>
                    <div className="flex items-center gap-2">
                      <Progress value={j.progress_pct} label={`Progress for ${j.document_filename}`} />
                      <span className="w-9 text-right text-xs tabular-nums">{j.progress_pct}%</span>
                    </div>
                  </Td>
                  <Td className="text-right tabular-nums">
                    {j.attempts}/{j.max_attempts}
                  </Td>
                  <Td className="text-right tabular-nums">{formatNumber(j.llm_requests)}</Td>
                  <Td className="text-right whitespace-nowrap tabular-nums">
                    {formatNumber(j.llm_tokens_in)} / {formatNumber(j.llm_tokens_out)}
                  </Td>
                  <Td className="whitespace-nowrap text-muted-foreground">{formatDateTime(j.started_at)}</Td>
                  <Td className="whitespace-nowrap text-muted-foreground">{formatDateTime(j.finished_at)}</Td>
                  <Td className="max-w-72 text-xs">
                    {j.error_code && <span className="font-mono">{j.error_code}</span>}
                    {j.error_message && <p className="text-muted-foreground">{j.error_message}</p>}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} total={jobs.data.total} onPage={(p) => setParams({ page: String(p) })} />
        </>
      )}
    </div>
  );
}
