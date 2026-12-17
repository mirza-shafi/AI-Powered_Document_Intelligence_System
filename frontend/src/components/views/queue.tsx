"use client";

import { ChevronDown, ChevronRight, Download, Eye, FilterX, ListOrdered, RefreshCw, RotateCw } from "lucide-react";
import Link from "next/link";
import { Fragment, useState } from "react";

import { useDocumentActions } from "@/components/document-actions";
import { StatusBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import {
  EmptyState,
  ErrorState,
  FilterBar,
  KV,
  LiveStatus,
  PageHeader,
  Pagination,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { Field, Select } from "@/components/ui/form";
import { Menu, RowActions } from "@/components/ui/overlay";
import { JobProgress } from "@/components/ui/processing";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type JobListItem, type Page } from "@/lib/api/client";
import { formatDateTime, formatDuration, formatNumber, formatShortDate, formatStage, humanize } from "@/lib/format";
import { cn } from "@/lib/utils";

import { STATUSES } from "./documents-list";

const PAGE_SIZE = 25;
const isActive = (j: JobListItem) => j.status === "queued" || j.status === "processing";

export function QueueView() {
  const [params, setParams] = useUrlParams();
  const status = params.get("status") ?? "";
  const page = pageParam(params);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const jobs = useApi<Page<JobListItem>>(`/api/v1/jobs${qs({ status, page, page_size: PAGE_SIZE })}`, {
    pollMs: 2000,
    keepPolling: (p) => p.items.some(isActive),
  });
  const actions = useDocumentActions(jobs.reload);
  const active = jobs.data?.items.filter(isActive).length ?? 0;

  function toggle(id: string) {
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHeader
        title="Processing Queue"
        description="Background jobs with their current stage and progress. The list updates on its own while jobs run."
        actions={
          <Button loading={jobs.loading} loadingText="Refreshing…" onClick={jobs.reload}>
            <RefreshCw aria-hidden="true" /> Refresh
          </Button>
        }
      />
      <LiveStatus message={jobs.data ? `${active} active job${active === 1 ? "" : "s"} on this page` : ""} />

      <FilterBar>
        <Field id="q-status" label="Status" className="w-48">
          {(a) => (
            <Select {...a} value={status} onChange={(e) => setParams({ status: e.target.value, page: null })}>
              <option value="">All statuses</option>
              {STATUSES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Button variant="ghost" disabled={!status} onClick={() => setParams({ status: null, page: null })}>
          <FilterX aria-hidden="true" /> Reset filters
        </Button>
        {active > 0 && (
          <p className="ml-auto flex h-10 items-center gap-2 text-xs text-info-foreground">
            <span className="size-2 rounded-full bg-info motion-safe:animate-pulse" aria-hidden="true" />
            {active} running · refreshing every 2 s
          </p>
        )}
      </FilterBar>

      {jobs.error && <ErrorState error={jobs.error} onRetry={jobs.reload} />}
      {!jobs.data && !jobs.error && <TableSkeleton cols={6} label="Loading jobs" />}
      {jobs.data && jobs.data.total === 0 && (
        <EmptyState icon={ListOrdered} title={status ? "No jobs with this status" : "No processing jobs yet"}>
          {status ? "Choose another status or reset the filter." : "Jobs appear here as soon as documents are uploaded."}
        </EmptyState>
      )}
      {jobs.data && jobs.data.total > 0 && (
        <>
          <Table caption="Processing jobs">
            <thead>
              <tr>
                <Th className="w-10">
                  <span className="sr-only">Details</span>
                </Th>
                <Th>Document</Th>
                <Th>Status</Th>
                <Th className="hidden md:table-cell">Stage</Th>
                <Th className="w-44">Progress</Th>
                <Th className="hidden lg:table-cell">Created</Th>
                <Th className="hidden lg:table-cell">Updated</Th>
                <Th className="hidden text-right xl:table-cell">Duration</Th>
                <Th className="w-12">
                  <span className="sr-only">Actions</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {jobs.data.items.map((j) => {
                const expanded = open.has(j.id);
                return (
                  <Fragment key={j.id}>
                    <Tr className={cn(expanded && "bg-table-row-hover", "[&>td]:border-b")}>
                      <Td>
                        <button
                          type="button"
                          onClick={() => toggle(j.id)}
                          aria-expanded={expanded}
                          aria-controls={`job-${j.id}`}
                          aria-label={`${expanded ? "Hide" : "Show"} details for ${j.document_filename}`}
                          className="flex size-7 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:bg-button-secondary-hover hover:text-foreground"
                        >
                          {expanded ? <ChevronDown className="size-4" aria-hidden="true" /> : <ChevronRight className="size-4" aria-hidden="true" />}
                        </button>
                      </Td>
                      <Td className="max-w-72">
                        <Link
                          href={`/documents/${j.document_id}`}
                          className="block truncate font-medium text-foreground hover:text-button-primary hover:underline"
                          title={j.document_filename}
                        >
                          {j.document_filename}
                        </Link>
                        {j.error_message && (
                          <p className="truncate text-xs text-error-foreground" title={j.error_message}>
                            {j.error_message}
                          </p>
                        )}
                      </Td>
                      <Td>
                        <StatusBadge status={j.status} />
                      </Td>
                      <Td className="hidden whitespace-nowrap text-secondary-foreground md:table-cell">{formatStage(j.stage)}</Td>
                      <Td>
                        <JobProgress job={j} showValue />
                      </Td>
                      <Td className="hidden whitespace-nowrap text-muted-foreground lg:table-cell">{formatShortDate(j.created_at)}</Td>
                      <Td className="hidden whitespace-nowrap text-muted-foreground lg:table-cell">{formatShortDate(j.updated_at)}</Td>
                      <Td className="hidden text-right whitespace-nowrap tabular-nums xl:table-cell">
                        {formatDuration(j.started_at, j.finished_at)}
                      </Td>
                      <Td>
                        <RowActions label={`Actions for ${j.document_filename}`}>
                          <Menu.LinkItem icon={Eye} href={`/documents/${j.document_id}`}>
                            View document
                          </Menu.LinkItem>
                          <Menu.Item
                            icon={Download}
                            onClick={() => void actions.download({ id: j.document_id, original_filename: j.document_filename })}
                          >
                            Download original
                          </Menu.Item>
                          <Menu.Item icon={ChevronDown} onClick={() => toggle(j.id)}>
                            {expanded ? "Hide details" : "Show details"}
                          </Menu.Item>
                          <Menu.Separator />
                          <Menu.Item
                            icon={RotateCw}
                            disabled={isActive(j) || actions.busy === j.document_id}
                            onClick={() => void actions.reprocess({ id: j.document_id, original_filename: j.document_filename })}
                          >
                            Retry processing
                          </Menu.Item>
                        </RowActions>
                      </Td>
                    </Tr>
                    {expanded && (
                      <tr id={`job-${j.id}`} className="bg-table-row-hover">
                        <td colSpan={9} className="border-b px-4 pt-1 pb-4 sm:px-14">
                          <JobDetails job={j} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} total={jobs.data.total} onPage={(p) => setParams({ page: String(p) })} />
        </>
      )}
      {actions.dialog}
    </div>
  );
}

function JobDetails({ job: j }: { job: JobListItem }) {
  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 xl:grid-cols-6">
        <KV k="Job ID" v={j.id} mono className="col-span-2" />
        <KV k="Job type" v={humanize(j.job_type)} />
        <KV k="Attempts" v={`${j.attempts} of ${j.max_attempts}`} />
        <KV k="Started" v={formatDateTime(j.started_at)} />
        <KV k="Finished" v={formatDateTime(j.finished_at)} />
        <KV k="Duration" v={formatDuration(j.started_at, j.finished_at)} />
        <KV k="LLM requests" v={formatNumber(j.llm_requests)} />
        <KV k="LLM retries" v={formatNumber(j.llm_retries)} />
        <KV k="Tokens in / out" v={`${formatNumber(j.llm_tokens_in)} / ${formatNumber(j.llm_tokens_out)}`} />
        <KV k="Rate-limited (429)" v={formatNumber(j.llm_429_count)} />
        <KV k="Last heartbeat" v={formatDateTime(j.heartbeat_at)} />
      </dl>
      {(j.error_code || j.error_message) && (
        <div className="rounded-md border border-error/25 bg-error-background px-3 py-2 text-[13px] text-error-foreground">
          {j.error_code && <p className="font-mono text-xs">{j.error_code}</p>}
          {j.error_message && <p>{j.error_message}</p>}
        </div>
      )}
    </div>
  );
}
