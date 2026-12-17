import { ArrowRight, ChevronRight } from "lucide-react";
import Link from "next/link";

import { StatusBadge } from "@/components/ui/badges";
import { Table, Td, Th, Tr } from "@/components/ui/data";
import type { HistoryEvent, HistoryListItem } from "@/lib/api/client";
import { formatDateTime, formatStage, humanize } from "@/lib/format";
import { cn } from "@/lib/utils";

type Row = HistoryEvent & Partial<Pick<HistoryListItem, "document_id" | "document_filename">>;

const FAILURE = new Set(["stage_failed", "job_failed"]);

function value(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (Array.isArray(v)) return v.map(value).join(", ") || "—";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

/** Event details are small JSON objects; they render as text key/value pairs, never as HTML. */
function Details({ details, failure }: { details: Row["details"]; failure: boolean }) {
  const entries = Object.entries(details ?? {});
  if (!entries.length) return null;
  return (
    <details className="group mt-1" open={failure}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs font-medium text-secondary-foreground hover:text-foreground [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-3.5 transition-transform duration-200 group-open:rotate-90" aria-hidden="true" />
        {failure ? "Error log" : "Execution details"} ({entries.length})
      </summary>
      <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 rounded-md border bg-table-header px-3 py-2 text-xs">
        {entries.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted-foreground">{humanize(k)}</dt>
            <dd className="font-mono break-all text-secondary-foreground">{value(v)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

export function HistoryTable({ rows, showDocument }: { rows: Row[]; showDocument?: boolean }) {
  return (
    <Table caption="Processing history">
      <thead>
        <tr>
          <Th>Time</Th>
          {showDocument && <Th>Document</Th>}
          <Th>Event</Th>
          <Th className="hidden md:table-cell">Stage</Th>
          <Th>Status change</Th>
          <Th className="min-w-64">Details</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((e) => {
          const failure = FAILURE.has(e.event);
          return (
            <Tr key={e.id} className="[&>td]:align-top">
              <Td className="whitespace-nowrap text-muted-foreground">
                <time dateTime={e.created_at}>{formatDateTime(e.created_at)}</time>
              </Td>
              {showDocument && (
                <Td className="max-w-56">
                  <Link
                    href={`/documents/${e.document_id}`}
                    className="block truncate font-medium text-foreground hover:text-button-primary hover:underline"
                    title={e.document_filename}
                  >
                    {e.document_filename}
                  </Link>
                </Td>
              )}
              <Td className={cn("whitespace-nowrap font-medium", failure && "text-error-foreground")}>{humanize(e.event)}</Td>
              <Td className="hidden whitespace-nowrap text-secondary-foreground md:table-cell">{formatStage(e.stage)}</Td>
              <Td className="whitespace-nowrap">
                {e.to_status ? (
                  <span className="flex items-center gap-1">
                    {e.from_status && <StatusBadge status={e.from_status} />}
                    {e.from_status && (
                      <>
                        <ArrowRight className="size-3.5 text-muted-foreground" aria-hidden="true" />
                        <span className="sr-only">to</span>
                      </>
                    )}
                    <StatusBadge status={e.to_status} />
                  </span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </Td>
              <Td className="max-w-md">
                {e.message && <p className={cn("text-[13px]", failure && "text-error-foreground")}>{e.message}</p>}
                <Details details={e.details} failure={failure} />
                {!e.message && !Object.keys(e.details ?? {}).length && <span className="text-muted-foreground">—</span>}
              </Td>
            </Tr>
          );
        })}
      </tbody>
    </Table>
  );
}
