import Link from "next/link";

import { StatusBadge } from "@/components/ui/badges";
import { Table, Td, Th, Tr } from "@/components/ui/data";
import type { HistoryEvent, HistoryListItem } from "@/lib/api/client";
import { formatDateTime, humanize } from "@/lib/format";

type Row = HistoryEvent & Partial<Pick<HistoryListItem, "document_id" | "document_filename">>;

/** Event details are small JSON objects; show them as key: value pairs, never as raw HTML. */
function Details({ details }: { details: Row["details"] }) {
  if (!details) return null;
  return (
    <dl className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground">
      {Object.entries(details).map(([k, v]) => (
        <div key={k} className="flex gap-1">
          <dt>{humanize(k)}:</dt>
          <dd className="font-mono text-foreground/80">{Array.isArray(v) ? v.join(", ") || "—" : String(v)}</dd>
        </div>
      ))}
    </dl>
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
          <Th>Stage</Th>
          <Th>Status change</Th>
          <Th>Details</Th>
        </tr>
      </thead>
      <tbody>
        {rows.map((e) => (
          <Tr key={e.id}>
            <Td className="whitespace-nowrap text-muted-foreground">{formatDateTime(e.created_at)}</Td>
            {showDocument && (
              <Td className="max-w-56 truncate">
                <Link href={`/documents/${e.document_id}`} className="text-primary hover:underline">
                  {e.document_filename}
                </Link>
              </Td>
            )}
            <Td className="whitespace-nowrap">{humanize(e.event)}</Td>
            <Td className="whitespace-nowrap text-muted-foreground">{humanize(e.stage)}</Td>
            <Td className="whitespace-nowrap">
              {e.to_status ? (
                <span className="flex items-center gap-1">
                  {e.from_status && <StatusBadge status={e.from_status} />}
                  {e.from_status && <span aria-label="to">→</span>}
                  <StatusBadge status={e.to_status} />
                </span>
              ) : (
                "—"
              )}
            </Td>
            <Td className="max-w-md">
              {e.message && <p className="text-sm">{e.message}</p>}
              <Details details={e.details} />
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
