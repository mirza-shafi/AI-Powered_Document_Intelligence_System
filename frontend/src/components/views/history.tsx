"use client";

import { HistoryTable } from "@/components/history-table";
import { Empty, ErrorState, Loading, PageHeader, Pagination } from "@/components/ui/data";
import { Field, Select } from "@/components/ui/form";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type HistoryListItem, type Page } from "@/lib/api/client";
import { humanize } from "@/lib/format";

const PAGE_SIZE = 50;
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
];

export function HistoryView() {
  const [params, setParams] = useUrlParams();
  const event = params.get("event") ?? "";
  const page = pageParam(params);
  const history = useApi<Page<HistoryListItem>>(`/api/v1/history${qs({ event, page, page_size: PAGE_SIZE })}`);

  return (
    <div>
      <PageHeader title="Processing History" description="Every status change, stage and correction, newest first." />
      <div className="mb-3 flex items-end gap-3">
        <Field id="h-event" label="Event" className="w-56">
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
      </div>
      {history.error && <ErrorState error={history.error} onRetry={history.reload} />}
      {history.loading && !history.data && <Loading />}
      {history.data && history.data.total === 0 && <Empty>No history yet.</Empty>}
      {history.data && history.data.total > 0 && (
        <>
          <HistoryTable rows={history.data.items} showDocument />
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={history.data.total}
            onPage={(p) => setParams({ page: String(p) })}
          />
        </>
      )}
    </div>
  );
}
