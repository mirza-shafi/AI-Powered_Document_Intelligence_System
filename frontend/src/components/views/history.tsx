"use client";

import { FilterX, History as HistoryIcon, RefreshCw } from "lucide-react";

import { HistoryTable } from "@/components/history-table";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, FilterBar, PageHeader, Pagination, TableSkeleton } from "@/components/ui/data";
import { Field, Select } from "@/components/ui/form";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type HistoryListItem, type Page } from "@/lib/api/client";
import { humanize } from "@/lib/format";

const PAGE_SIZE = 50;
// Event names written by the backend (services/jobs.py, services/corrections.py).
const EVENTS = [
  "job_queued",
  "job_started",
  "stage_started",
  "stage_completed",
  "stage_failed",
  "job_retry_scheduled",
  "job_completed",
  "job_requires_review",
  "job_failed",
  "invoice_corrected",
  "invoice_revalidated",
];

export function HistoryView() {
  const [params, setParams] = useUrlParams();
  const event = params.get("event") ?? "";
  const page = pageParam(params);
  const history = useApi<Page<HistoryListItem>>(`/api/v1/history${qs({ event, page, page_size: PAGE_SIZE })}`);

  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHeader
        title="Processing History"
        description="Every status change, processing stage and manual correction, newest first."
        actions={
          <Button loading={history.loading} loadingText="Refreshing…" onClick={history.reload}>
            <RefreshCw aria-hidden="true" /> Refresh
          </Button>
        }
      />
      <FilterBar>
        <Field id="h-event" label="Event" className="w-60">
          {(a) => (
            <Select {...a} value={event} onChange={(e) => setParams({ event: e.target.value, page: null })}>
              <option value="">All events</option>
              {EVENTS.map((ev) => (
                <option key={ev} value={ev}>
                  {humanize(ev)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Button variant="ghost" disabled={!event} onClick={() => setParams({ event: null, page: null })}>
          <FilterX aria-hidden="true" /> Reset filters
        </Button>
      </FilterBar>
      {history.error && <ErrorState error={history.error} onRetry={history.reload} />}
      {!history.data && !history.error && <TableSkeleton cols={5} label="Loading history" />}
      {history.data && history.data.total === 0 && (
        <EmptyState icon={HistoryIcon} title={event ? "No events of this type" : "No processing history yet"}>
          {event ? "Choose another event type or reset the filter." : "Events are recorded as documents are processed and corrected."}
        </EmptyState>
      )}
      {history.data && history.data.total > 0 && (
        <>
          <HistoryTable rows={history.data.items} showDocument />
          <Pagination page={page} pageSize={PAGE_SIZE} total={history.data.total} onPage={(p) => setParams({ page: String(p) })} />
        </>
      )}
    </div>
  );
}
