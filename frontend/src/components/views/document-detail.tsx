"use client";

import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Download,
  FileSearch,
  FileX,
  GitCompare,
  ListChecks,
  PencilLine,
  Quote,
  RefreshCw,
  RotateCw,
  Table2,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ACTIVE_STATUSES, useDocumentActions } from "@/components/document-actions";
import { DocumentViewer } from "@/components/document-viewer";
import { HistoryTable } from "@/components/history-table";
import { useBreadcrumbLabel, useDocumentTitle } from "@/components/shell/shell-state";
import { Badge, SeverityBadge, StatusBadge } from "@/components/ui/badges";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Empty,
  EmptyState,
  ErrorState,
  KV,
  LiveStatus,
  Loading,
  PageHeader,
  Pagination,
  Progress,
  Skeleton,
  Table,
  Tabs,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { FieldsSkeleton } from "@/components/ui/skeletons";
import { useApi } from "@/hooks/use-api";
import { pageParam, useOptimisticParam, useUrlParams } from "@/hooks/use-url-params";
import type { DocumentDetail, HistoryEvent, InvoiceOut, Page, PageText } from "@/lib/api/client";
import { formatAmount, formatBytes, formatDate, formatDateTime, formatShortDate, formatStage, humanize, sourceRef } from "@/lib/format";
import { cn, isUuid } from "@/lib/utils";

type Evidence = { page?: number | null; snippet?: string; sheet?: string | null; row?: number | null };

const FIELD_ROWS: { key: keyof InvoiceOut; label: string; amount?: boolean }[] = [
  { key: "invoice_number", label: "Invoice number" },
  { key: "invoice_date", label: "Invoice date" },
  { key: "supplier_name", label: "Supplier" },
  { key: "customer_name", label: "Customer" },
  { key: "currency", label: "Currency" },
  { key: "subtotal", label: "Subtotal", amount: true },
  { key: "tax", label: "Tax", amount: true },
  { key: "total", label: "Total", amount: true },
];

export function DocumentDetailView() {
  const { id } = useParams<{ id: string }>();
  const [params, setParams] = useUrlParams();
  const [tab, setTab] = useOptimisticParam(params.get("tab") ?? "data");
  const [viewerPage, setViewerPage] = useOptimisticParam(pageParam(params));
  // A malformed id is never sent to the API; it shows the not-found state below.
  const validId = isUuid(id);
  const base = validId ? `/api/v1/documents/${encodeURIComponent(id)}` : null;
  const doc = useApi<DocumentDetail>(base, {
    pollMs: 2000,
    keepPolling: (d) => ACTIVE_STATUSES.has(d.status),
  });
  const invoicePage = pageParam(params, "ipage");
  const invoiceList = useApi<Page<InvoiceOut>>(
    base && `${base}/invoices?page=${invoicePage}&page_size=${INVOICE_PAGE_SIZE}`,
  );
  const invoices: InvoicesState = {
    ...invoiceList,
    onPage: (p) => setParams({ ipage: p === 1 ? null : String(p) }),
  };
  const actions = useDocumentActions(doc.reload);
  useBreadcrumbLabel(doc.data?.original_filename);
  useDocumentTitle(doc.data?.original_filename);

  // Reload invoices when processing finishes.
  const status = doc.data?.status;
  const prev = useRef(status);
  const reloadInvoices = invoices.reload;
  useEffect(() => {
    if (prev.current && status && prev.current !== status && !ACTIVE_STATUSES.has(status)) reloadInvoices();
    prev.current = status;
  }, [status, reloadInvoices]);

  if (!validId) {
    return (
      <div className="mx-auto max-w-3xl">
        <PageHeader title="Document details" />
        <EmptyState
          icon={FileX}
          title="Document not found"
          action={
            <Link href="/documents" className={buttonVariants()}>
              Back to documents
            </Link>
          }
        >
          This link does not point to a valid document.
        </EmptyState>
      </div>
    );
  }
  if (doc.error && !doc.data) {
    return (
      <div className="mx-auto max-w-3xl">
        <PageHeader title="Document details" />
        <ErrorState error={doc.error} onRetry={doc.reload} />
      </div>
    );
  }
  if (!doc.data) return <DetailSkeleton />;
  const d = doc.data;
  const active = ACTIVE_STATUSES.has(d.status);
  const goToPage = (p: number) => {
    setViewerPage(p);
    setParams({ page: p > 1 ? String(p) : null });
  };

  return (
    <div className="mx-auto max-w-[1800px]">
      <PageHeader
        title={d.original_filename}
        meta={
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <StatusBadge status={d.status} />
            <span className="font-medium uppercase">{d.file_type}</span>
            <span>{formatBytes(d.size_bytes)}</span>
            <span>
              {d.page_count ?? "—"} page{d.page_count === 1 ? "" : "s"}
            </span>
            <span>Uploaded {formatShortDate(d.created_at)}</span>
          </div>
        }
        actions={
          <>
            <Button
              loading={doc.loading || invoices.loading}
              loadingText="Refreshing…"
              onClick={() => {
                doc.reload();
                invoices.reload();
              }}
            >
              <RefreshCw aria-hidden="true" /> Refresh
            </Button>
            <Link href={`/verification?left=${d.id}`} className={buttonVariants()}>
              <GitCompare aria-hidden="true" /> Cross-verify
            </Link>
            <Button onClick={() => void actions.reprocess(d)} disabled={active} loading={actions.busy === d.id}
              loadingText="Retrying…"
            >
              <RotateCw aria-hidden="true" /> Retry processing
            </Button>
            <Button
              variant="primary"
              loading={actions.downloading === d.id}
              loadingText="Preparing download…"
              onClick={() => void actions.download(d)}
            >
              <Download aria-hidden="true" /> Download
            </Button>
          </>
        }
      />
      <LiveStatus message={`Document status: ${humanize(d.status)}`} />

      {active && d.latest_job && (
        <div className="mb-4 flex flex-wrap items-center gap-3 rounded-lg border border-info/25 bg-info-background px-4 py-3 text-[13px] text-info-foreground">
          <span className="font-medium">
            {d.status === "queued" ? "Waiting in queue" : `Processing: ${formatStage(d.latest_job.stage)}`}
          </span>
          {d.status === "processing" && (
            <div className="flex min-w-48 flex-1 items-center gap-2">
              <Progress value={d.latest_job.progress_pct} label="Processing progress" />
              <span className="w-10 text-right tabular-nums">{d.latest_job.progress_pct}%</span>
            </div>
          )}
        </div>
      )}
      {d.error_message && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2 rounded-lg border border-warning/30 bg-warning-background px-4 py-3 text-[13px] text-warning-foreground"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <p>
            {d.error_code && <span className="mr-2 font-mono text-xs">{d.error_code}</span>}
            {d.error_message}
          </p>
        </div>
      )}

      <dl className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Summary label="Invoices extracted" value={d.invoice_count} />
        <Summary label="Invoices needing review" value={d.invoices_requiring_review} warn={d.invoices_requiring_review > 0} />
        <Summary label="Validation findings" value={d.validation_error_count} />
        <Summary
          label="Last job"
          value={d.latest_job ? `${humanize(d.latest_job.status)} · attempt ${d.latest_job.attempts}` : "—"}
        />
      </dl>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="xl:sticky xl:top-[88px] xl:self-start">
          <DocumentViewer
            doc={d}
            page={Math.min(viewerPage, Math.max(1, d.page_count ?? 1))}
            onPageChange={goToPage}
            onDownload={() => void actions.download(d)}
            className="h-[70vh] xl:h-[calc(100dvh-112px)]"
          />
        </div>
        <div className="min-w-0 rounded-lg border bg-card p-4 sm:p-5">
          <Tabs
            label="Extracted information"
            value={tab}
            onChange={(t) => {
              setTab(t);
              setParams({ tab: t === "data" ? null : t, hpage: null });
            }}
            tabs={[
              {
                id: "data",
                label: `Extracted Data (${d.invoice_count})`,
                content: <DataPanel state={invoices} onGoToPage={goToPage} />,
              },
              { id: "tables", label: "Extracted Tables", content: <TablesPanel state={invoices} onGoToPage={goToPage} /> },
              {
                id: "validation",
                label: `Validation (${d.validation_error_count})`,
                content: <ValidationPanel state={invoices} onGoToPage={goToPage} />,
              },
              { id: "processing", label: "Processing Details", content: <ProcessingPanel doc={d} onGoToPage={goToPage} /> },
              { id: "history", label: "History", content: <HistoryPanel id={d.id} active={active} /> },
            ]}
          />
        </div>
      </div>
      {actions.dialog}
    </div>
  );
}

function DetailSkeleton() {
  return (
    <div role="status" className="mx-auto max-w-[1800px]">
      <span className="sr-only">Loading document…</span>
      <Skeleton className="h-8 w-80" />
      <Skeleton className="mt-3 h-4 w-64" />
      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-16" />
        ))}
      </div>
      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Skeleton className="h-[60vh]" />
        <Skeleton className="h-[60vh]" />
      </div>
    </div>
  );
}

function Summary({ label, value, warn }: { label: string; value: React.ReactNode; warn?: boolean }) {
  return (
    <div className={cn("rounded-lg border bg-card px-4 py-3", warn && "border-warning/40")}>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={cn("mt-0.5 text-base font-semibold tabular-nums", warn && "text-warning-foreground")}>{value}</dd>
    </div>
  );
}

/** Invoices are paginated by the API; a long document shows them in pages of this size. */
const INVOICE_PAGE_SIZE = 50;

type InvoicesState = ReturnType<typeof useApi<Page<InvoiceOut>>> & { onPage: (page: number) => void };

function InvoiceStates({ state, children }: { state: InvoicesState; children: (inv: InvoiceOut[]) => React.ReactNode }) {
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (!state.data) {
    return (
      <div role="status">
        <span className="sr-only">Loading invoices…</span>
        <FieldsSkeleton count={6} />
      </div>
    );
  }
  if (state.data.items.length === 0) {
    return (
      <EmptyState icon={FileSearch} title="No invoices extracted">
        Nothing was extracted from this document yet. If processing failed, retry it from the header.
      </EmptyState>
    );
  }
  return (
    <>
      {children(state.data.items)}
      {state.data.total > state.data.page_size && (
        <div className="mt-3">
          <Pagination page={state.data.page} pageSize={state.data.page_size} total={state.data.total} onPage={state.onPage} />
        </div>
      )}
    </>
  );
}

/** A page/sheet reference that moves the viewer to that page. */
function SourceButton({ page, label, onGoToPage }: { page: number | null | undefined; label: string; onGoToPage: (p: number) => void }) {
  if (!page) return <span className="text-xs text-muted-foreground">{label}</span>;
  return (
    <button
      type="button"
      onClick={() => onGoToPage(page)}
      className="cursor-pointer text-xs font-medium whitespace-nowrap text-button-primary hover:underline"
      title={`Show page ${page} in the viewer`}
    >
      {label}
    </button>
  );
}

function InvoiceHeader({ inv, onGoToPage }: { inv: InvoiceOut; onGoToPage: (p: number) => void }) {
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-2">
      <span className="font-semibold">Invoice {inv.invoice_number ?? <span className="text-muted-foreground">(no number)</span>}</span>
      <SourceButton page={inv.page_start} label={sourceRef(inv)} onGoToPage={onGoToPage} />
      {inv.requires_review ? (
        <StatusBadge status="requires_review" />
      ) : (
        <Badge tone="success" icon={CheckCircle2}>
          Valid
        </Badge>
      )}
    </div>
  );
}

function DataPanel({ state, onGoToPage }: { state: InvoicesState; onGoToPage: (p: number) => void }) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  return (
    <InvoiceStates state={state}>
      {(invoices) => (
        <div className="space-y-3">
          {invoices.length > 1 && (
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setCollapsed(new Set())}>
                Expand all
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setCollapsed(new Set(invoices.map((i) => i.id)))}>
                Collapse all
              </Button>
            </div>
          )}
          {invoices.map((inv) => {
            const open = !collapsed.has(inv.id);
            const evidence = (inv.field_evidence ?? {}) as Record<string, Evidence>;
            return (
              <article key={inv.id} aria-label={`Invoice ${inv.invoice_number ?? "without number"}`} className="rounded-lg border">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b bg-table-header px-3 py-2">
                  <button
                    type="button"
                    aria-label={`${open ? "Collapse" : "Expand"} invoice ${inv.invoice_number ?? ""}`.trim()}
                    aria-expanded={open}
                    aria-controls={`inv-body-${inv.id}`}
                    onClick={() =>
                      setCollapsed((prev) => {
                        const next = new Set(prev);
                        if (open) next.add(inv.id);
                        else next.delete(inv.id);
                        return next;
                      })
                    }
                    className="flex size-7 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:bg-button-secondary-hover hover:text-foreground"
                  >
                    <ChevronDown className={cn("size-4 shrink-0 transition-transform duration-200", !open && "-rotate-90")} aria-hidden="true" />
                  </button>
                  <div className="min-w-0 flex-1">
                    <InvoiceHeader inv={inv} onGoToPage={onGoToPage} />
                  </div>
                  <Link href={`/review?invoice=${inv.id}`} className={buttonVariants({ size: "sm" })}>
                    <PencilLine aria-hidden="true" /> {inv.requires_review ? "Review and correct" : "Edit fields"}
                  </Link>
                </div>
                {open && (
                  <div id={`inv-body-${inv.id}`} className="space-y-3 p-3">
                    {(inv.review_reasons ?? []).length > 0 && (
                      <ul className="list-inside list-disc rounded-md border border-warning/30 bg-warning-background px-3 py-2 text-[13px] text-warning-foreground">
                        {inv.review_reasons.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    )}
                    <dl className="divide-y rounded-md border">
                      {FIELD_ROWS.map((f) => {
                        const raw = inv[f.key] as string | null;
                        const ev = evidence[f.key as string];
                        return (
                          <div key={f.key} className="grid grid-cols-[9rem_minmax(0,1fr)] gap-3 px-3 py-2 sm:grid-cols-[10rem_minmax(0,1fr)_auto]">
                            <dt className="text-xs text-muted-foreground">{f.label}</dt>
                            <dd className={cn("text-[13px] font-medium break-words", f.amount && "tabular-nums")}>
                              {raw === null || raw === "" ? (
                                <span className="font-normal text-muted-foreground">Not found</span>
                              ) : f.amount ? (
                                formatAmount(raw, inv.currency)
                              ) : f.key === "invoice_date" ? (
                                formatDate(raw)
                              ) : (
                                raw
                              )}
                              {ev?.snippet && (
                                <p className="mt-1 flex gap-1 text-xs font-normal text-muted-foreground">
                                  <Quote className="mt-0.5 size-3 shrink-0" aria-hidden="true" />
                                  <span className="line-clamp-2 break-all">{ev.snippet}</span>
                                </p>
                              )}
                            </dd>
                            <dd className="col-span-2 sm:col-span-1 sm:text-right">
                              {ev && (ev.page || ev.sheet) && (
                                <SourceButton
                                  page={ev.page}
                                  label={ev.sheet ? `${ev.sheet}, row ${ev.row ?? "—"}` : `p. ${ev.page}`}
                                  onGoToPage={onGoToPage}
                                />
                              )}
                            </dd>
                          </div>
                        );
                      })}
                    </dl>
                    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                      <KV
                        k="Extraction method"
                        v={inv.extraction_method === "llm" ? `LLM (${inv.llm_model ?? "model not recorded"})` : humanize(inv.extraction_method)}
                      />
                      <KV k="Prompt version" v={inv.prompt_version ?? "—"} />
                      <KV k="Record version" v={inv.version} />
                    </dl>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </InvoiceStates>
  );
}

function TablesPanel({ state, onGoToPage }: { state: InvoicesState; onGoToPage: (p: number) => void }) {
  return (
    <InvoiceStates state={state}>
      {(invoices) => (
        <div className="space-y-5">
          {invoices.map((inv) => (
            <div key={inv.id} className="space-y-2">
              <InvoiceHeader inv={inv} onGoToPage={onGoToPage} />
              {(inv.line_items ?? []).length === 0 ? (
                <Empty>No line items were extracted for this invoice.</Empty>
              ) : (
                <Table caption={`Line items of invoice ${inv.invoice_number ?? ""}`}>
                  <thead>
                    <tr>
                      <Th className="w-10">#</Th>
                      <Th>Description</Th>
                      <Th className="text-right">Qty</Th>
                      <Th className="text-right">Unit price</Th>
                      <Th className="text-right">Amount</Th>
                      <Th>Source</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {inv.line_items.map((li) => (
                      <Tr key={li.id}>
                        <Td className="tabular-nums text-muted-foreground">{li.line_number}</Td>
                        <Td className="min-w-40">{li.description ?? "—"}</Td>
                        <Td className="text-right tabular-nums">{formatAmount(li.quantity)}</Td>
                        <Td className="text-right tabular-nums">{formatAmount(li.unit_price)}</Td>
                        <Td className="text-right font-medium tabular-nums">{formatAmount(li.amount)}</Td>
                        <Td>
                          {li.source_sheet ? (
                            <span className="text-xs text-muted-foreground">
                              {li.source_sheet}, row {li.source_row}
                            </span>
                          ) : (
                            <SourceButton page={li.source_page} label={li.source_page ? `p. ${li.source_page}` : "—"} onGoToPage={onGoToPage} />
                          )}
                        </Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              )}
            </div>
          ))}
        </div>
      )}
    </InvoiceStates>
  );
}

function ValidationPanel({ state, onGoToPage }: { state: InvoicesState; onGoToPage: (p: number) => void }) {
  return (
    <InvoiceStates state={state}>
      {(invoices) => {
        const withFindings = invoices.filter((i) => (i.validation_errors ?? []).length > 0);
        if (withFindings.length === 0) {
          return (
            <EmptyState icon={ListChecks} title="No validation findings">
              Every extracted invoice passed the validation rules.
            </EmptyState>
          );
        }
        return (
          <div className="space-y-5">
            {withFindings.map((inv) => (
              <div key={inv.id} className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <InvoiceHeader inv={inv} onGoToPage={onGoToPage} />
                  <Link href={`/review?invoice=${inv.id}`} className={buttonVariants({ size: "sm" })}>
                    <PencilLine aria-hidden="true" /> Correct in review
                  </Link>
                </div>
                <FindingsTable inv={inv} />
              </div>
            ))}
          </div>
        );
      }}
    </InvoiceStates>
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
          <Th className="min-w-48">Finding</Th>
          <Th className="text-right">Expected</Th>
          <Th className="text-right">Extracted</Th>
        </tr>
      </thead>
      <tbody>
        {(inv.validation_errors ?? []).map((e) => (
          <Tr key={e.id}>
            <Td>
              <SeverityBadge severity={e.severity} />
            </Td>
            <Td className="text-xs whitespace-nowrap">{humanize(e.rule_code)}</Td>
            <Td className="text-xs">{e.field ? humanize(e.field) : "—"}</Td>
            <Td>{e.message}</Td>
            <Td className="text-right tabular-nums">{e.expected ?? "—"}</Td>
            <Td className="text-right tabular-nums">{e.actual ?? "—"}</Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function ProcessingPanel({ doc, onGoToPage }: { doc: DocumentDetail; onGoToPage: (p: number) => void }) {
  const [selected, setSelected] = useState<number>();
  const page = useApi<PageText>(selected ? `/api/v1/documents/${encodeURIComponent(doc.id)}/pages/${selected}` : null);
  const job = doc.latest_job;
  return (
    <div className="space-y-5">
      {job && (
        <dl className="grid grid-cols-2 gap-3 rounded-md border p-3 sm:grid-cols-3">
          <KV k="Latest job" v={humanize(job.job_type)} />
          <KV k="Status" v={<StatusBadge status={job.status} />} />
          <KV k="Attempts" v={`${job.attempts} of ${job.max_attempts}`} />
          <KV k="Started" v={formatDateTime(job.started_at)} />
          <KV k="Finished" v={formatDateTime(job.finished_at)} />
          <KV k="LLM requests / tokens" v={`${job.llm_requests} / ${job.llm_tokens_in + job.llm_tokens_out}`} />
          <KV k="Document SHA-256" v={doc.sha256} mono className="col-span-2 sm:col-span-3" />
        </dl>
      )}
      {doc.pages.length === 0 ? (
        <Empty>No pages extracted yet.</Empty>
      ) : (
        <Table caption="Pages">
          <thead>
            <tr>
              <Th>Page</Th>
              <Th>Method</Th>
              <Th className="text-right">Characters</Th>
              <Th className="text-right">OCR confidence</Th>
              <Th className="text-right">Time</Th>
              <Th>Text</Th>
            </tr>
          </thead>
          <tbody>
            {doc.pages.map((p) => (
              <Tr key={p.page_number} className={selected === p.page_number ? "bg-table-row-hover" : undefined}>
                <Td>
                  <SourceButton
                    page={p.page_number}
                    label={p.sheet_name ? `${p.page_number} (${p.sheet_name})` : String(p.page_number)}
                    onGoToPage={onGoToPage}
                  />
                  {p.error_code && <p className="text-xs text-error-foreground">{p.error_code}</p>}
                </Td>
                <Td>{humanize(p.method)}</Td>
                <Td className="text-right tabular-nums">{p.char_count.toLocaleString("en-US")}</Td>
                <Td className="text-right tabular-nums">
                  {p.ocr_confidence === null ? "—" : `${(p.ocr_confidence * 100).toFixed(1)}%`}
                </Td>
                <Td className="text-right tabular-nums">{p.duration_ms === null ? "—" : `${p.duration_ms} ms`}</Td>
                <Td>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-pressed={selected === p.page_number}
                    onClick={() => setSelected(selected === p.page_number ? undefined : p.page_number)}
                  >
                    <Table2 aria-hidden="true" /> {selected === p.page_number ? "Hide" : "Show"}
                  </Button>
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      {selected && (
        <section aria-label={`Extracted text of page ${selected}`} className="space-y-2">
          <h3 className="text-sm font-semibold">Extracted text, page {selected}</h3>
          {page.error && <ErrorState error={page.error} onRetry={page.reload} />}
          {page.loading && !page.data && <Loading />}
          {page.data && (
            <pre className="max-h-[28rem] overflow-auto rounded-md border bg-table-header p-3 font-mono text-xs whitespace-pre-wrap text-secondary-foreground">
              {page.data.text || "(no text)"}
            </pre>
          )}
        </section>
      )}
    </div>
  );
}

function HistoryPanel({ id, active }: { id: string; active: boolean }) {
  const [params, setParams] = useUrlParams();
  const page = pageParam(params, "hpage");
  const history = useApi<Page<HistoryEvent>>(`/api/v1/documents/${encodeURIComponent(id)}/history?page=${page}&page_size=50`, {
    pollMs: active ? 2000 : undefined,
  });
  if (history.error) return <ErrorState error={history.error} onRetry={history.reload} />;
  if (!history.data) return <Loading />;
  if (history.data.total === 0) return <Empty>No history yet.</Empty>;
  return (
    <>
      <HistoryTable rows={history.data.items} />
      <Pagination page={page} pageSize={50} total={history.data.total} onPage={(p) => setParams({ hpage: String(p) })} />
    </>
  );
}
