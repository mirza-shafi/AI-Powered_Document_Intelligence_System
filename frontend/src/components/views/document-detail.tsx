"use client";

import { ExternalLink, GitCompare, RotateCw } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { HistoryTable } from "@/components/history-table";
import { Badge, SeverityBadge, StatusBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import {
  ConfirmDialog,
  Empty,
  ErrorState,
  LiveStatus,
  Loading,
  PageHeader,
  Pagination,
  Progress,
  Section,
  Table,
  Tabs,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import {
  api,
  apiUrl,
  ApiError,
  type DocumentDetail,
  type HistoryEvent,
  type InvoiceOut,
  type JobOut,
  type Page,
  type PageText,
} from "@/lib/api/client";
import { formatAmount, formatBytes, formatDate, formatDateTime, humanize, sourceRef } from "@/lib/format";

const ACTIVE = new Set(["queued", "processing"]);

export function DocumentDetailView() {
  const { id } = useParams<{ id: string }>();
  const [params, setParams] = useUrlParams();
  const tab = params.get("tab") ?? "invoices";
  const doc = useApi<DocumentDetail>(`/api/v1/documents/${id}`, {
    pollMs: 2000,
    keepPolling: (d) => ACTIVE.has(d.status),
  });
  const invoices = useApi<InvoiceOut[]>(`/api/v1/documents/${id}/invoices`);

  // Reload invoices when processing finishes.
  const status = doc.data?.status;
  const prev = useRef(status);
  const reloadInvoices = invoices.reload;
  useEffect(() => {
    if (prev.current && status && prev.current !== status && !ACTIVE.has(status)) reloadInvoices();
    prev.current = status;
  }, [status, reloadInvoices]);

  if (doc.error) return <ErrorState error={doc.error} onRetry={doc.reload} />;
  if (!doc.data) return <Loading label="Loading document" />;
  const d = doc.data;
  const active = ACTIVE.has(d.status);

  return (
    <div>
      <PageHeader
        title={d.original_filename}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={d.status} />
            <span>
              {d.file_type.toUpperCase()} · {formatBytes(d.size_bytes)} · {d.page_count ?? "—"} page(s) · uploaded{" "}
              {formatDateTime(d.created_at)}
            </span>
          </span>
        }
        actions={
          <>
            <a
              href={apiUrl(`/api/v1/documents/${d.id}/file`)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-sm hover:bg-muted"
            >
              <ExternalLink className="size-4" aria-hidden="true" /> Open original
            </a>
            <Link
              href={`/verification?left=${d.id}`}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-sm hover:bg-muted"
            >
              <GitCompare className="size-4" aria-hidden="true" /> Cross-verify
            </Link>
            <ReprocessButton doc={d} onDone={doc.reload} />
          </>
        }
      />
      <LiveStatus message={`Document status: ${humanize(d.status)}`} />

      {active && d.latest_job && (
        <div className="mb-4 flex items-center gap-3 rounded-md border px-3 py-2 text-sm">
          <span className="whitespace-nowrap">{humanize(d.latest_job.stage)}</span>
          <Progress value={d.latest_job.progress_pct} label="Processing progress" />
          <span className="w-10 text-right tabular-nums">{d.latest_job.progress_pct}%</span>
        </div>
      )}
      {d.error_message && (
        <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {d.error_code && <span className="mr-2 font-mono text-xs">{d.error_code}</span>}
          {d.error_message}
        </div>
      )}

      <dl className="mb-4 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        <Summary label="Invoices" value={d.invoice_count} />
        <Summary label="Need review" value={d.invoices_requiring_review} />
        <Summary label="Validation findings" value={d.validation_error_count} />
        <Summary
          label="Last job"
          value={d.latest_job ? `${humanize(d.latest_job.status)} (attempt ${d.latest_job.attempts})` : "—"}
        />
      </dl>

      <Tabs
        label="Document sections"
        value={tab}
        onChange={(t) => setParams({ tab: t === "invoices" ? null : t })}
        tabs={[
          {
            id: "invoices",
            label: `Invoices (${d.invoice_count})`,
            content: <InvoicesPanel state={invoices} />,
          },
          { id: "pages", label: `Pages (${d.pages.length})`, content: <PagesPanel doc={d} /> },
          { id: "original", label: "Original", content: <OriginalPanel doc={d} /> },
          { id: "history", label: "History", content: <HistoryPanel id={d.id} active={active} /> },
        ]}
      />
    </div>
  );
}

function Summary({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-md border px-3 py-1.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="font-medium tabular-nums">{value}</dd>
    </div>
  );
}

function ReprocessButton({ doc, onDone }: { doc: DocumentDetail; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<ApiError>();
  const [error, setError] = useState<ApiError>();

  async function run(force: boolean) {
    setBusy(true);
    setError(undefined);
    try {
      await api<JobOut>(`/api/v1/documents/${doc.id}/reprocess${force ? "?force=true" : ""}`, { method: "POST" });
      setConfirm(undefined);
      onDone();
    } catch (e) {
      const err = e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Reprocess failed");
      // These two need an explicit confirmation; the server message says what will be lost.
      if (!force && (err.code === "NOT_REPROCESSABLE" || err.code === "CORRECTIONS_EXIST")) setConfirm(err);
      else {
        setConfirm(undefined);
        setError(err);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button variant="outline" onClick={() => void run(false)} disabled={busy || ACTIVE.has(doc.status)}>
        <RotateCw aria-hidden="true" /> Reprocess
      </Button>
      {error && (
        <p role="alert" className="w-full text-sm text-destructive">
          {error.message}
        </p>
      )}
      <ConfirmDialog
        open={!!confirm}
        title="Reprocess this document?"
        confirmLabel="Reprocess anyway"
        busy={busy}
        onCancel={() => setConfirm(undefined)}
        onConfirm={() => void run(true)}
      >
        {confirm?.message}
      </ConfirmDialog>
    </>
  );
}

function InvoicesPanel({ state }: { state: ReturnType<typeof useApi<InvoiceOut[]>> }) {
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (!state.data) return <Loading label="Loading invoices" />;
  if (state.data.length === 0) return <Empty>No invoices extracted from this document.</Empty>;
  return (
    <div className="space-y-6">
      {state.data.map((inv) => (
        <InvoiceBlock key={inv.id} inv={inv} />
      ))}
    </div>
  );
}

function InvoiceBlock({ inv }: { inv: InvoiceOut }) {
  return (
    <article aria-labelledby={`inv-${inv.id}`} className="rounded-md border">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b bg-muted/40 px-3 py-2">
        <h3 id={`inv-${inv.id}`} className="text-sm font-semibold">
          Invoice {inv.invoice_number ?? <span className="text-muted-foreground">(no number)</span>}
          <span className="ml-2 font-normal text-muted-foreground">{sourceRef(inv)}</span>
        </h3>
        <div className="flex items-center gap-2">
          {inv.requires_review ? (
            <StatusBadge status="requires_review" />
          ) : (
            <Badge tone="success">Valid</Badge>
          )}
          <Link href={`/review?invoice=${inv.id}`} className="text-sm text-primary hover:underline">
            {inv.requires_review ? "Review and correct" : "Edit"}
          </Link>
        </div>
      </header>
      <div className="space-y-3 p-3">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm md:grid-cols-4">
          <KV k="Supplier" v={inv.supplier_name} />
          <KV k="Customer" v={inv.customer_name} />
          <KV k="Date" v={formatDate(inv.invoice_date)} />
          <KV k="Currency" v={inv.currency} />
          <KV k="Subtotal" v={formatAmount(inv.subtotal)} num />
          <KV k="Tax" v={formatAmount(inv.tax)} num />
          <KV k="Total" v={formatAmount(inv.total)} num />
          <KV k="Extracted by" v={inv.extraction_method === "llm" ? `LLM (${inv.llm_model})` : humanize(inv.extraction_method)} />
        </dl>
        {(inv.review_reasons ?? []).length > 0 && (
          <ul className="list-inside list-disc text-sm text-amber-900">
            {(inv.review_reasons ?? []).map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        )}
        {(inv.validation_errors ?? []).length > 0 && <FindingsTable inv={inv} />}
        {(inv.line_items ?? []).length > 0 && (
          <Table caption={`Line items of invoice ${inv.invoice_number ?? ""}`}>
            <thead>
              <tr>
                <Th>#</Th>
                <Th>Description</Th>
                <Th className="text-right">Qty</Th>
                <Th className="text-right">Unit price</Th>
                <Th className="text-right">Amount</Th>
                <Th>Source</Th>
              </tr>
            </thead>
            <tbody>
              {(inv.line_items ?? []).map((li) => (
                <Tr key={li.id}>
                  <Td className="tabular-nums">{li.line_number}</Td>
                  <Td>{li.description ?? "—"}</Td>
                  <Td className="text-right tabular-nums">{formatAmount(li.quantity)}</Td>
                  <Td className="text-right tabular-nums">{formatAmount(li.unit_price)}</Td>
                  <Td className="text-right tabular-nums">{formatAmount(li.amount)}</Td>
                  <Td className="text-xs text-muted-foreground">
                    {li.source_sheet ? `${li.source_sheet}, row ${li.source_row}` : li.source_page ? `p. ${li.source_page}` : "—"}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
    </article>
  );
}

export function FindingsTable({ inv }: { inv: Pick<InvoiceOut, "validation_errors" | "invoice_number"> }) {
  return (
    <Table caption={`Validation findings for invoice ${inv.invoice_number ?? ""}`}>
      <thead>
        <tr>
          <Th>Severity</Th>
          <Th>Rule</Th>
          <Th>Field</Th>
          <Th>Message</Th>
          <Th className="text-right">Expected</Th>
          <Th className="text-right">Actual</Th>
        </tr>
      </thead>
      <tbody>
        {(inv.validation_errors ?? []).map((e) => (
          <Tr key={e.id}>
            <Td>
              <SeverityBadge severity={e.severity} />
            </Td>
            <Td className="font-mono text-xs">{e.rule_code}</Td>
            <Td className="text-xs">{e.field ?? "—"}</Td>
            <Td>{e.message}</Td>
            <Td className="text-right tabular-nums">{e.expected ?? "—"}</Td>
            <Td className="text-right tabular-nums">{e.actual ?? "—"}</Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function KV({ k, v, num }: { k: string; v: React.ReactNode; num?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{k}</dt>
      <dd className={num ? "tabular-nums" : "truncate"}>{v ?? "—"}</dd>
    </div>
  );
}

function PagesPanel({ doc }: { doc: DocumentDetail }) {
  const [selected, setSelected] = useState<number>();
  const page = useApi<PageText>(selected ? `/api/v1/documents/${doc.id}/pages/${selected}` : null);
  if (doc.pages.length === 0) return <Empty>No pages extracted yet.</Empty>;
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Table caption="Pages">
        <thead>
          <tr>
            <Th>Page</Th>
            <Th>Method</Th>
            <Th className="text-right">Characters</Th>
            <Th className="text-right">OCR confidence</Th>
            <Th className="text-right">Time</Th>
            <Th>Problem</Th>
          </tr>
        </thead>
        <tbody>
          {doc.pages.map((p) => (
            <Tr key={p.page_number} className={selected === p.page_number ? "bg-blue-50/60" : undefined}>
              <Td>
                <button
                  type="button"
                  onClick={() => setSelected(p.page_number)}
                  aria-pressed={selected === p.page_number}
                  className="cursor-pointer text-primary hover:underline"
                >
                  {p.sheet_name ? `${p.page_number} (${p.sheet_name})` : p.page_number}
                </button>
              </Td>
              <Td>{humanize(p.method)}</Td>
              <Td className="text-right tabular-nums">{p.char_count}</Td>
              <Td className="text-right tabular-nums">
                {p.ocr_confidence === null ? "—" : `${(p.ocr_confidence * 100).toFixed(1)}%`}
              </Td>
              <Td className="text-right tabular-nums">{p.duration_ms === null ? "—" : `${p.duration_ms} ms`}</Td>
              <Td className="text-xs">{p.error_code ?? ""}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
      <Section title={selected ? `Text of page ${selected}` : "Page text"}>
        {!selected && <Empty>Choose a page to see its extracted text.</Empty>}
        {page.error && <ErrorState error={page.error} onRetry={page.reload} />}
        {selected && page.loading && <Loading />}
        {page.data && (
          <pre className="max-h-[32rem] overflow-auto rounded-md border bg-muted/30 p-3 font-mono text-xs whitespace-pre-wrap">
            {page.data.text || "(no text)"}
          </pre>
        )}
      </Section>
    </div>
  );
}

function OriginalPanel({ doc }: { doc: DocumentDetail }) {
  const url = apiUrl(`/api/v1/documents/${doc.id}/file`);
  if (doc.file_type === "pdf") {
    return (
      <iframe
        src={url}
        title={`Original document: ${doc.original_filename}`}
        className="h-[75vh] w-full rounded-md border"
      />
    );
  }
  if (doc.file_type === "jpg" || doc.file_type === "png") {
    return (
      // eslint-disable-next-line @next/next/no-img-element -- served by the API with its own headers, not optimisable
      <img src={url} alt={`Original image: ${doc.original_filename}`} className="max-h-[75vh] rounded-md border" />
    );
  }
  return (
    <Empty>
      {doc.file_type === "tiff"
        ? "Most browsers cannot display TIFF images inline."
        : "Spreadsheets are not previewed inline; the extracted sheet text is under Pages."}{" "}
      <a href={url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
        Open the original file
      </a>
      .
    </Empty>
  );
}

function HistoryPanel({ id, active }: { id: string; active: boolean }) {
  const [params, setParams] = useUrlParams();
  const page = pageParam(params);
  const history = useApi<Page<HistoryEvent>>(`/api/v1/documents/${id}/history?page=${page}&page_size=100`, {
    pollMs: active ? 2000 : undefined,
  });
  if (history.error) return <ErrorState error={history.error} onRetry={history.reload} />;
  if (!history.data) return <Loading />;
  if (history.data.total === 0) return <Empty>No history yet.</Empty>;
  return (
    <>
      <HistoryTable rows={history.data.items} />
      <Pagination page={page} pageSize={100} total={history.data.total} onPage={(p) => setParams({ page: String(p) })} />
    </>
  );
}
