"use client";

import { ArrowLeftRight, Check, ChevronDown, ChevronRight, FileX, GitCompare, Play, RefreshCw, RotateCcw, X } from "lucide-react";
import Link from "next/link";
import { Fragment, useEffect, useRef, useState } from "react";

import { Badge, OUTCOME_LABELS, OutcomeBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import {
  EmptyState,
  ErrorState,
  FilterBar,
  Loading,
  PageHeader,
  Pagination,
  Section,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { Field, Select } from "@/components/ui/form";
import { useToast } from "@/components/ui/toast";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import {
  api,
  ApiError,
  qs,
  type Discrepancy,
  type DocumentSummary,
  type Page,
  type VerificationResult,
  type VerificationRun,
} from "@/lib/api/client";
import { formatAmount, formatDateTime, humanize, sourceRef } from "@/lib/format";
import { cn, isUuid } from "@/lib/utils";

const RESULTS_PAGE_SIZE = 50;
const RUNS_PAGE_SIZE = 20;
const KIND_LABELS: Record<string, string> = { pdf_pdf: "PDF to PDF", pdf_spreadsheet: "PDF to spreadsheet" };

type Ref = {
  document_id?: string;
  document_name?: string;
  invoice_id?: string;
  invoice_number?: string | null;
  supplier_name?: string | null;
  invoice_date?: string | null;
  total?: string | null;
  currency?: string | null;
  page_start?: number | null;
  page_end?: number | null;
  sheet_name?: string | null;
  row_start?: number | null;
  row_end?: number | null;
  duplicate_of_invoice_id?: string;
};

export function VerificationView() {
  const [params, setParams] = useUrlParams();
  const runId = params.get("run");
  return (
    <div className="mx-auto max-w-[1600px] space-y-6">
      <PageHeader
        title="Cross-Verification"
        description="Match the invoices of two processed documents, PDF to PDF or PDF to spreadsheet, and review every difference."
      />
      <NewRunForm
        initialLeft={params.get("left") ?? ""}
        onCreated={(id) => setParams({ run: id, left: null, page: null, outcome: null, review: null })}
        onReset={() => setParams({ run: null, left: null, page: null, outcome: null, review: null })}
      />
      {runId &&
        (isUuid(runId) ? (
          <RunDetail key={runId} runId={runId} />
        ) : (
          <EmptyState icon={FileX} title="Verification run not found">
            This link does not point to a valid verification run. Choose one from the list below.
          </EmptyState>
        ))}
      <RunsList selected={runId} onSelect={(id) => setParams({ run: id, page: null, outcome: null, review: null })} />
    </div>
  );
}

function useProcessedDocuments() {
  // Only finished documents can be verified. The list endpoint filters one status at a time.
  const done = useApi<Page<DocumentSummary>>(`/api/v1/documents${qs({ status: "completed", page_size: 100 })}`);
  const review = useApi<Page<DocumentSummary>>(`/api/v1/documents${qs({ status: "requires_review", page_size: 100 })}`);
  const error = done.error ?? review.error;
  const docs =
    done.data && review.data
      ? [...done.data.items, ...review.data.items].sort((a, b) => a.original_filename.localeCompare(b.original_filename))
      : undefined;
  const truncated = (done.data?.total ?? 0) > 100 || (review.data?.total ?? 0) > 100;
  return {
    docs,
    error,
    truncated,
    loading: done.loading || review.loading,
    reload: () => {
      done.reload();
      review.reload();
    },
  };
}

const isSheet = (d?: DocumentSummary) => !!d && ["xlsx", "xls", "csv"].includes(d.file_type);

function NewRunForm({
  initialLeft,
  onCreated,
  onReset,
}: {
  initialLeft: string;
  onCreated: (id: string) => void;
  onReset: () => void;
}) {
  const toast = useToast();
  const { docs, error, truncated, loading, reload } = useProcessedDocuments();
  const [left, setLeft] = useState(initialLeft);
  const [right, setRight] = useState("");
  const [busy, setBusy] = useState(false);
  const [submitError, setSubmitError] = useState<ApiError>();

  const leftDoc = docs?.find((d) => d.id === left);
  const rightDoc = docs?.find((d) => d.id === right);
  let problem = "";
  if (left && right && left === right) problem = "Choose two different documents.";
  else if (isSheet(leftDoc) && isSheet(rightDoc)) problem = "At least one side must be a PDF or image document.";
  const kind = leftDoc && rightDoc && !problem ? (isSheet(leftDoc) || isSheet(rightDoc) ? "PDF to spreadsheet" : "PDF to PDF") : null;

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!left || !right || problem || busy) return;
    setBusy(true);
    setSubmitError(undefined);
    try {
      const created = await api<VerificationRun>("/api/v1/verifications", {
        method: "POST",
        body: JSON.stringify({ left_document_id: left, right_document_id: right }),
      });
      if (created.status === "failed") toast.show("error", "Verification failed", created.error_message ?? undefined);
      else toast.show("success", "Verification completed", `${leftDoc?.original_filename} against ${rightDoc?.original_filename}`);
      onCreated(created.id);
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", "Verification failed");
      setSubmitError(apiErr);
      toast.show("error", "Verification failed", apiErr.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Section
      title="New verification"
      description="Only documents that finished processing can be compared."
      actions={
        <Button size="sm" variant="ghost" loading={loading} loadingText="Refreshing…" onClick={reload}>
          <RefreshCw aria-hidden="true" /> Refresh documents
        </Button>
      }
    >
      {error && <ErrorState error={error} onRetry={reload} />}
      {!docs && !error && <Loading label="Loading documents" />}
      {docs && docs.length < 2 && (
        <EmptyState icon={GitCompare} title="Not enough processed documents">
          Cross-verification needs at least two documents that finished processing.{" "}
          <Link href="/upload" className="font-medium text-button-primary hover:underline">
            Upload documents
          </Link>{" "}
          first.
        </EmptyState>
      )}
      {docs && docs.length >= 2 && (
        <form onSubmit={run} className="space-y-3">
          <div className="grid grid-cols-1 items-end gap-3 md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
            <Field id="verify-left" label="Primary document (left)" hint={truncated ? "Showing the first 100 documents of each status" : undefined}>
              {(a) => (
                <Select {...a} value={left} onChange={(e) => setLeft(e.target.value)} required>
                  <option value="">Choose a document</option>
                  <DocOptions docs={docs} />
                </Select>
              )}
            </Field>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Swap primary and secondary documents"
              title="Swap"
              disabled={!left && !right}
              className={cn("justify-self-center", truncated && "md:mb-6")}
              onClick={() => {
                setLeft(right);
                setRight(left);
              }}
            >
              <ArrowLeftRight aria-hidden="true" />
            </Button>
            <Field id="verify-right" label="Secondary document (right)" hint={truncated ? " " : undefined}>
              {(a) => (
                <Select {...a} value={right} onChange={(e) => setRight(e.target.value)} required>
                  <option value="">Choose a document</option>
                  <DocOptions docs={docs} />
                </Select>
              )}
            </Field>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" variant="primary" disabled={!left || !right || !!problem} loading={busy} loadingText="Verifying…">
              <Play aria-hidden="true" /> Run Verification
            </Button>
            <Button
              type="button"
              disabled={busy || (!left && !right)}
              onClick={() => {
                setLeft("");
                setRight("");
                setSubmitError(undefined);
                onReset();
              }}
            >
              <RotateCcw aria-hidden="true" /> Reset
            </Button>
            {kind && <span className="text-xs text-muted-foreground">Comparison type: {kind}</span>}
          </div>
          {(problem || submitError) && (
            <p role="alert" className="text-[13px] text-error-foreground">
              {problem || submitError?.message}
            </p>
          )}
        </form>
      )}
    </Section>
  );
}

function DocOptions({ docs }: { docs: DocumentSummary[] }) {
  return (
    <>
      {docs.map((d) => (
        <option key={d.id} value={d.id}>
          {d.original_filename} ({d.file_type.toUpperCase()}, {humanize(d.status)})
        </option>
      ))}
    </>
  );
}

function RunsList({ selected, onSelect }: { selected: string | null; onSelect: (id: string) => void }) {
  const [params, setParams] = useUrlParams();
  const page = pageParam(params, "runs_page");
  const runs = useApi<Page<VerificationRun>>(`/api/v1/verifications${qs({ page, page_size: RUNS_PAGE_SIZE })}`);
  return (
    <Section
      title="Previous verification runs"
      flush
      actions={
        <Button size="sm" loading={runs.loading} loadingText="Refreshing…" onClick={runs.reload}>
          <RefreshCw aria-hidden="true" /> Refresh
        </Button>
      }
    >
      <div className="p-4">
        {runs.error && <ErrorState error={runs.error} onRetry={runs.reload} />}
        {!runs.data && !runs.error && <TableSkeleton rows={3} cols={5} label="Loading runs" />}
        {runs.data && runs.data.total === 0 && (
          <EmptyState icon={GitCompare} title="No verification runs yet">
            Runs appear here after you compare two documents.
          </EmptyState>
        )}
        {runs.data && runs.data.total > 0 && (
          <>
            <Table caption="Verification runs">
              <thead>
                <tr>
                  <Th>Started</Th>
                  <Th>Type</Th>
                  <Th>Primary (left)</Th>
                  <Th>Secondary (right)</Th>
                  <Th>Status</Th>
                  <Th className="text-right">Matched</Th>
                  <Th className="text-right">Needs review</Th>
                </tr>
              </thead>
              <tbody>
                {runs.data.items.map((r) => {
                  const s = summaryOf(r);
                  const current = selected === r.id;
                  return (
                    <Tr key={r.id} className={cn(current && "bg-table-row-hover")}>
                      <Td className="whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => onSelect(r.id)}
                          aria-current={current ? "true" : undefined}
                          className="cursor-pointer font-medium text-button-primary hover:underline"
                        >
                          {formatDateTime(r.created_at)}
                        </button>
                      </Td>
                      <Td className="whitespace-nowrap">{KIND_LABELS[r.kind] ?? r.kind}</Td>
                      <Td className="max-w-48 truncate" title={r.left_document_name ?? undefined}>
                        {r.left_document_name ?? r.left_document_id}
                      </Td>
                      <Td className="max-w-48 truncate" title={r.right_document_name ?? undefined}>
                        {r.right_document_name ?? r.right_document_id}
                      </Td>
                      <Td>
                        <RunStatus run={r} />
                      </Td>
                      <Td className="text-right tabular-nums">{s ? (s.outcomes.matched ?? 0) : "—"}</Td>
                      <Td className="text-right tabular-nums">{s ? s.requires_review : "—"}</Td>
                    </Tr>
                  );
                })}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={RUNS_PAGE_SIZE} total={runs.data.total} onPage={(p) => setParams({ runs_page: String(p) })} />
          </>
        )}
      </div>
    </Section>
  );
}

type Summary = {
  left_invoices: number;
  right_invoices: number;
  outcomes: Record<string, number>;
  requires_review: number;
  discrepancies: number;
};

function summaryOf(run: VerificationRun): Summary | null {
  const s = run.summary as Partial<Summary> | null;
  if (!s || typeof s !== "object") return null;
  return {
    left_invoices: s.left_invoices ?? 0,
    right_invoices: s.right_invoices ?? 0,
    outcomes: s.outcomes ?? {},
    requires_review: s.requires_review ?? 0,
    discrepancies: s.discrepancies ?? 0,
  };
}

function RunStatus({ run }: { run: VerificationRun }) {
  if (run.status === "completed") return <Badge tone="success" icon={Check}>Completed</Badge>;
  if (run.status === "failed") return <Badge tone="danger" icon={X}>Failed</Badge>;
  return <Badge tone="info">{humanize(run.status)}</Badge>;
}

function RunDetail({ runId }: { runId: string }) {
  const [params, setParams] = useUrlParams();
  const outcome = params.get("outcome") ?? "";
  const reviewOnly = params.get("review") === "1";
  const page = pageParam(params);
  const [open, setOpen] = useState<Set<number>>(new Set());
  const base = `/api/v1/verifications/${encodeURIComponent(runId)}`;
  // Poll while the run is still being computed; the results list is reloaded when it finishes.
  const run = useApi<VerificationRun>(base, {
    pollMs: 3000,
    keepPolling: (r) => r.status === "queued" || r.status === "processing",
  });
  const results = useApi<Page<VerificationResult>>(
    `${base}/results${qs({
      outcome,
      requires_review: reviewOnly ? true : undefined,
      page,
      page_size: RESULTS_PAGE_SIZE,
    })}`,
  );
  const runStatus = run.data?.status;
  const prevStatus = useRef(runStatus);
  const reloadResults = results.reload;
  useEffect(() => {
    if (prevStatus.current && runStatus && prevStatus.current !== runStatus) reloadResults();
    prevStatus.current = runStatus;
  }, [runStatus, reloadResults]);

  if (run.error && !run.data) return <ErrorState error={run.error} onRetry={run.reload} />;
  if (!run.data) return <Loading label="Loading verification run" />;
  const r = run.data;
  const s = summaryOf(r);
  const config = r.config as {
    auto_match_threshold?: number;
    review_threshold?: number;
    date_window_days?: number;
    tolerance?: string;
  };
  const toggle = (id: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <Section
      title="Verification summary"
      description={
        <>
          {KIND_LABELS[r.kind]}: <span className="font-medium text-foreground">{r.left_document_name}</span> against{" "}
          <span className="font-medium text-foreground">{r.right_document_name}</span> · {formatDateTime(r.created_at)}
        </>
      }
      actions={
        <Button
          size="sm"
          loading={run.loading || results.loading}
          loadingText="Refreshing…"
          onClick={() => {
            run.reload();
            results.reload();
          }}
        >
          <RefreshCw aria-hidden="true" /> Refresh
        </Button>
      }
    >
      <div className="space-y-4">
        {config.auto_match_threshold !== undefined && (
          <p className="text-xs text-muted-foreground">
            Auto-match at score ≥ {config.auto_match_threshold}; review band from {config.review_threshold}; date window{" "}
            {config.date_window_days} days; amount tolerance {config.tolerance}.
          </p>
        )}
        {r.status === "failed" && (
          <p role="alert" className="rounded-md border border-error/25 bg-error-background px-3 py-2 text-[13px] text-error-foreground">
            {r.error_message ?? "The run failed."}
          </p>
        )}
        {s && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-8">
            <Tile label="Left invoices" value={s.left_invoices} />
            <Tile label="Right invoices" value={s.right_invoices} />
            {Object.entries(OUTCOME_LABELS).map(([k, label]) => (
              <Tile
                key={k}
                label={label}
                value={s.outcomes[k] ?? 0}
                pressed={outcome === k}
                onClick={() => setParams({ outcome: outcome === k ? null : k, page: null })}
              />
            ))}
          </div>
        )}

        <FilterBar className="mb-0">
          <Field id="result-outcome" label="Outcome" className="w-52">
            {(a) => (
              <Select {...a} value={outcome} onChange={(e) => setParams({ outcome: e.target.value, page: null })}>
                <option value="">All outcomes</option>
                {Object.entries(OUTCOME_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <label className="flex h-10 cursor-pointer items-center gap-2 text-[13px]">
            <input
              type="checkbox"
              checked={reviewOnly}
              onChange={(e) => setParams({ review: e.target.checked ? "1" : null, page: null })}
              className="size-4 accent-button-primary"
            />
            Only results that need review
          </label>
          <Button variant="ghost" disabled={!outcome && !reviewOnly} onClick={() => setParams({ outcome: null, review: null, page: null })}>
            Reset filters
          </Button>
        </FilterBar>

        {results.error && <ErrorState error={results.error} onRetry={results.reload} />}
        {!results.data && !results.error && <TableSkeleton rows={4} cols={5} label="Loading results" />}
        {results.data && results.data.total === 0 && (
          <EmptyState icon={GitCompare} title="No results for this filter">
            Choose another outcome or reset the filters.
          </EmptyState>
        )}
        {results.data && results.data.total > 0 && (
          <>
            <Table caption="Verification results">
              <thead>
                <tr>
                  <Th className="w-10">
                    <span className="sr-only">Details</span>
                  </Th>
                  <Th>Outcome</Th>
                  <Th className="text-right">Score</Th>
                  <Th>Primary invoice (left)</Th>
                  <Th>Secondary invoice (right)</Th>
                  <Th>Differences</Th>
                </tr>
              </thead>
              <tbody>
                {results.data.items.map((res) => {
                  const expanded = open.has(res.id);
                  return (
                    <Fragment key={res.id}>
                      <Tr className={cn("[&>td]:align-top", expanded && "bg-table-row-hover")}>
                        <Td>
                          <button
                            type="button"
                            onClick={() => toggle(res.id)}
                            aria-expanded={expanded}
                            aria-label={`${expanded ? "Hide" : "Show"} field comparison`}
                            className="flex size-7 cursor-pointer items-center justify-center rounded-md text-muted-foreground hover:bg-button-secondary-hover hover:text-foreground"
                          >
                            {expanded ? <ChevronDown className="size-4" aria-hidden="true" /> : <ChevronRight className="size-4" aria-hidden="true" />}
                          </button>
                        </Td>
                        <Td>
                          <OutcomeBadge outcome={res.outcome} />
                          {res.requires_review && res.outcome === "matched" && (
                            <p className="mt-1 text-xs text-warning-foreground">Key field differs</p>
                          )}
                        </Td>
                        <Td className="text-right tabular-nums">{res.score === null ? "—" : res.score.toFixed(2)}</Td>
                        <Td>
                          <RefCell refValue={res.left_ref as Ref | null} />
                        </Td>
                        <Td>
                          <RefCell refValue={res.right_ref as Ref | null} />
                        </Td>
                        <Td>
                          {res.discrepancies && res.discrepancies.length > 0 ? (
                            <Badge tone="warning">{res.discrepancies.length} field{res.discrepancies.length === 1 ? "" : "s"} differ</Badge>
                          ) : res.left_ref && res.right_ref ? (
                            <Badge tone="success" icon={Check}>
                              No differences
                            </Badge>
                          ) : (
                            <span className="text-xs text-muted-foreground">—</span>
                          )}
                        </Td>
                      </Tr>
                      {expanded && (
                        <tr className="bg-table-row-hover">
                          <td colSpan={6} className="border-b px-4 pt-1 pb-4 sm:px-14">
                            <Comparison
                              left={res.left_ref as Ref | null}
                              right={res.right_ref as Ref | null}
                              discrepancies={res.discrepancies ?? []}
                              breakdown={res.score_breakdown as Record<string, number> | null}
                            />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </Table>
            <Pagination page={page} pageSize={RESULTS_PAGE_SIZE} total={results.data.total} onPage={(p) => setParams({ page: String(p) })} />
          </>
        )}
      </div>
    </Section>
  );
}

function Tile({ label, value, onClick, pressed }: { label: string; value: number; onClick?: () => void; pressed?: boolean }) {
  const body = (
    <>
      <span className="block text-xs text-muted-foreground">{label}</span>
      <span className="block text-xl font-semibold tabular-nums">{value}</span>
    </>
  );
  if (!onClick) return <div className="rounded-lg border px-3 py-2">{body}</div>;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={pressed}
      title={`Show only "${label}"`}
      className={cn(
        "cursor-pointer rounded-lg border px-3 py-2 text-left transition-colors duration-150 hover:bg-table-row-hover",
        pressed && "border-brand-accent bg-warning-background",
      )}
    >
      {body}
    </button>
  );
}

const COMPARED: { key: keyof Ref; disc: string; label: string }[] = [
  { key: "invoice_number", disc: "invoice_number", label: "Invoice number" },
  { key: "supplier_name", disc: "supplier_name", label: "Supplier" },
  { key: "invoice_date", disc: "invoice_date", label: "Invoice date" },
  { key: "total", disc: "total", label: "Total" },
  { key: "currency", disc: "currency", label: "Currency" },
];
const BREAKDOWN_LABELS: Record<string, string> = {
  invoice_number: "Invoice number",
  supplier: "Supplier",
  date: "Date",
  total: "Total",
};

/** Field-by-field view; a field is marked different only when the API reported a discrepancy for it. */
function Comparison({
  left,
  right,
  discrepancies,
  breakdown,
}: {
  left: Ref | null;
  right: Ref | null;
  discrepancies: Discrepancy[];
  breakdown: Record<string, number> | null;
}) {
  const diff = new Map(discrepancies.map((d) => [d.field, d]));
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <Table caption="Field comparison">
        <thead>
          <tr>
            <Th>Field</Th>
            <Th>Primary (left)</Th>
            <Th>Secondary (right)</Th>
            <Th>Result</Th>
          </tr>
        </thead>
        <tbody>
          {COMPARED.map((f) => {
            const d = diff.get(f.disc);
            const show = (r: Ref | null) => {
              if (!r) return "—";
              const v = r[f.key] as string | null | undefined;
              return f.key === "total" ? formatAmount(v ?? null, r.currency) : (v ?? "—");
            };
            const both = left && right;
            return (
              <Tr key={f.key} className={cn(d && "bg-warning-background")}>
                <Td className="font-medium">{f.label}</Td>
                <Td className="tabular-nums">{show(left)}</Td>
                <Td className="tabular-nums">{show(right)}</Td>
                <Td>
                  {!both ? (
                    <span className="text-xs text-muted-foreground">One side only</span>
                  ) : d ? (
                    <Badge tone="warning" icon={X}>
                      {d.kind === "mismatch" ? "Different" : d.kind === "missing_left" ? "Missing on left" : "Missing on right"}
                    </Badge>
                  ) : (
                    <Badge tone="success" icon={Check}>
                      Same
                    </Badge>
                  )}
                </Td>
              </Tr>
            );
          })}
          {/* Fields compared by the API but not carried in the references (customer, subtotal, tax). */}
          {discrepancies
            .filter((d) => !COMPARED.some((f) => f.disc === d.field))
            .map((d) => (
              <Tr key={d.field} className="bg-warning-background">
                <Td className="font-medium">{humanize(d.field)}</Td>
                <Td className="tabular-nums">{d.left ?? "—"}</Td>
                <Td className="tabular-nums">{d.right ?? "—"}</Td>
                <Td>
                  <Badge tone="warning" icon={X}>
                    {d.kind === "mismatch" ? "Different" : d.kind === "missing_left" ? "Missing on left" : "Missing on right"}
                  </Badge>
                </Td>
              </Tr>
            ))}
        </tbody>
      </Table>
      {breakdown && Object.keys(breakdown).length > 0 && (
        <div className="rounded-lg border bg-card p-3">
          <p className="mb-2 text-xs font-semibold">Match score breakdown</p>
          <dl className="space-y-1 text-[13px]">
            {Object.entries(breakdown).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-2">
                <dt className="text-secondary-foreground">{BREAKDOWN_LABELS[k] ?? humanize(k)}</dt>
                <dd className="font-medium tabular-nums">{v.toFixed(2)}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}

function RefCell({ refValue }: { refValue: Ref | null }) {
  if (!refValue) return <span className="text-xs text-muted-foreground">Not present</span>;
  return (
    <div className="space-y-0.5 text-[13px]">
      <div className="flex flex-wrap items-baseline gap-x-2">
        {refValue.invoice_id ? (
          <Link href={`/review?invoice=${refValue.invoice_id}`} className="font-medium text-button-primary hover:underline">
            {refValue.invoice_number ?? "(no number)"}
          </Link>
        ) : (
          <span className="font-medium">{refValue.invoice_number ?? "(no number)"}</span>
        )}
        <span className="tabular-nums">{formatAmount(refValue.total, refValue.currency)}</span>
      </div>
      <div className="text-xs text-muted-foreground">
        {refValue.supplier_name ?? "—"} · {refValue.invoice_date ?? "—"}
      </div>
      <div className="text-xs text-muted-foreground">
        {refValue.document_id ? (
          <Link
            href={`/documents/${refValue.document_id}${refValue.page_start ? `?page=${refValue.page_start}` : ""}`}
            className="hover:text-foreground hover:underline"
          >
            {refValue.document_name}
          </Link>
        ) : (
          refValue.document_name
        )}
        , {sourceRef(refValue)}
      </div>
      {refValue.duplicate_of_invoice_id && <div className="text-xs text-warning-foreground">Repeats another invoice in the same document</div>}
    </div>
  );
}
