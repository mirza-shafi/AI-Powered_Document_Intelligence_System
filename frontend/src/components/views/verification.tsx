"use client";

import { ArrowLeftRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Badge, OUTCOME_LABELS, OutcomeBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import {
  Empty,
  ErrorState,
  Loading,
  PageHeader,
  Pagination,
  Section,
  Stat,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { Field, Select } from "@/components/ui/form";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import {
  api,
  ApiError,
  qs,
  type DocumentSummary,
  type Page,
  type VerificationResult,
  type VerificationRun,
} from "@/lib/api/client";
import { formatAmount, formatDateTime, humanize, sourceRef } from "@/lib/format";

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
    <div>
      <PageHeader
        title="Cross-verification"
        description="Match invoices between two processed documents: PDF to PDF, or PDF to spreadsheet."
      />
      <div className="space-y-6">
        <NewRunForm initialLeft={params.get("left") ?? ""} onCreated={(id) => setParams({ run: id, left: null, page: null })} />
        {runId ? <RunDetail key={runId} runId={runId} /> : null}
        <RunsList selected={runId} onSelect={(id) => setParams({ run: id, page: null, outcome: null })} />
      </div>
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
    reload: () => {
      done.reload();
      review.reload();
    },
  };
}

function NewRunForm({ initialLeft, onCreated }: { initialLeft: string; onCreated: (id: string) => void }) {
  const { docs, error, truncated, reload } = useProcessedDocuments();
  const [left, setLeft] = useState(initialLeft);
  const [right, setRight] = useState("");
  const [busy, setBusy] = useState(false);
  const [submitError, setSubmitError] = useState<ApiError>();

  const leftDoc = docs?.find((d) => d.id === left);
  const rightDoc = docs?.find((d) => d.id === right);
  const isSheet = (d?: DocumentSummary) => !!d && ["xlsx", "xls", "csv"].includes(d.file_type);
  let problem = "";
  if (left && right && left === right) problem = "Choose two different documents.";
  else if (isSheet(leftDoc) && isSheet(rightDoc)) problem = "At least one side must be a PDF or image document.";

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!left || !right || problem) return;
    setBusy(true);
    setSubmitError(undefined);
    try {
      const created = await api<VerificationRun>("/api/v1/verifications", {
        method: "POST",
        body: JSON.stringify({ left_document_id: left, right_document_id: right }),
      });
      onCreated(created.id);
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", "Verification failed"));
    } finally {
      setBusy(false);
    }
  }

  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (!docs) return <Loading label="Loading documents" />;
  if (docs.length < 2) {
    return <Empty>Cross-verification needs at least two processed documents. Upload and process documents first.</Empty>;
  }

  const options = docs.map((d) => (
    <option key={d.id} value={d.id}>
      {d.original_filename} ({d.file_type.toUpperCase()}, {humanize(d.status)})
    </option>
  ));

  return (
    <Section title="New verification">
      <form onSubmit={run} className="flex flex-wrap items-end gap-3">
        <Field
          id="verify-left"
          label="Left document"
          className="min-w-64 flex-1"
          hint={truncated ? "Showing the first 100 documents of each status" : undefined}
        >
          {(a) => (
            <Select {...a} value={left} onChange={(e) => setLeft(e.target.value)} required>
              <option value="">Choose a document</option>
              {options}
            </Select>
          )}
        </Field>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label="Swap left and right"
          title="Swap"
          className="mb-0.5"
          onClick={() => {
            setLeft(right);
            setRight(left);
          }}
        >
          <ArrowLeftRight aria-hidden="true" />
        </Button>
        <Field id="verify-right" label="Right document" className="min-w-64 flex-1">
          {(a) => (
            <Select {...a} value={right} onChange={(e) => setRight(e.target.value)} required>
              <option value="">Choose a document</option>
              {options}
            </Select>
          )}
        </Field>
        <Button type="submit" disabled={busy || !left || !right || !!problem}>
          {busy ? "Verifying…" : "Run verification"}
        </Button>
      </form>
      {(problem || submitError) && (
        <p role="alert" className="text-sm text-destructive">
          {problem || submitError?.message}
        </p>
      )}
    </Section>
  );
}

function RunsList({ selected, onSelect }: { selected: string | null; onSelect: (id: string) => void }) {
  const [params, setParams] = useUrlParams();
  const page = Number(params.get("runs_page") ?? "1") || 1;
  const runs = useApi<Page<VerificationRun>>(`/api/v1/verifications${qs({ page, page_size: RUNS_PAGE_SIZE })}`);
  return (
    <Section title="Previous runs">
      {runs.error && <ErrorState error={runs.error} onRetry={runs.reload} />}
      {!runs.data && !runs.error && <Loading />}
      {runs.data && runs.data.total === 0 && <Empty>No verification runs yet.</Empty>}
      {runs.data && runs.data.total > 0 && (
        <>
          <Table caption="Verification runs">
            <thead>
              <tr>
                <Th>Started</Th>
                <Th>Kind</Th>
                <Th>Left</Th>
                <Th>Right</Th>
                <Th>Status</Th>
                <Th className="text-right">Matched</Th>
                <Th className="text-right">Needs review</Th>
              </tr>
            </thead>
            <tbody>
              {runs.data.items.map((r) => {
                const s = summaryOf(r);
                return (
                  <Tr key={r.id} className={selected === r.id ? "bg-blue-50/60" : undefined}>
                    <Td className="whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onSelect(r.id)}
                        aria-current={selected === r.id ? "true" : undefined}
                        className="cursor-pointer text-primary hover:underline"
                      >
                        {formatDateTime(r.created_at)}
                      </button>
                    </Td>
                    <Td>{KIND_LABELS[r.kind] ?? r.kind}</Td>
                    <Td className="max-w-48 truncate">{r.left_document_name ?? r.left_document_id}</Td>
                    <Td className="max-w-48 truncate">{r.right_document_name ?? r.right_document_id}</Td>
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
          <Pagination
            page={page}
            pageSize={RUNS_PAGE_SIZE}
            total={runs.data.total}
            onPage={(p) => setParams({ runs_page: String(p) })}
          />
        </>
      )}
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
  if (run.status === "completed") return <Badge tone="success">Completed</Badge>;
  if (run.status === "failed") return <Badge tone="danger">Failed</Badge>;
  return <Badge tone="info">{humanize(run.status)}</Badge>;
}

function RunDetail({ runId }: { runId: string }) {
  const [params, setParams] = useUrlParams();
  const outcome = params.get("outcome") ?? "";
  const reviewOnly = params.get("review") === "1";
  const page = pageParam(params);
  const run = useApi<VerificationRun>(`/api/v1/verifications/${runId}`);
  const results = useApi<Page<VerificationResult>>(
    `/api/v1/verifications/${runId}/results${qs({
      outcome,
      requires_review: reviewOnly ? true : undefined,
      page,
      page_size: RESULTS_PAGE_SIZE,
    })}`,
  );

  if (run.error) return <ErrorState error={run.error} onRetry={run.reload} />;
  if (!run.data) return <Loading label="Loading verification run" />;
  const r = run.data;
  const s = summaryOf(r);
  const config = r.config as { auto_match_threshold?: number; review_threshold?: number; date_window_days?: number; tolerance?: string; weights?: Record<string, number> };

  return (
    <Section title="Run results">
      <p className="text-sm text-muted-foreground">
        {KIND_LABELS[r.kind]}: <span className="text-foreground">{r.left_document_name}</span> (left) against{" "}
        <span className="text-foreground">{r.right_document_name}</span> (right), {formatDateTime(r.created_at)}.
        {config.auto_match_threshold !== undefined && (
          <>
            {" "}
            Auto-match at score ≥ {config.auto_match_threshold}, review band from {config.review_threshold}; date window{" "}
            {config.date_window_days} days; amount tolerance {config.tolerance}.
          </>
        )}
      </p>
      {r.status === "failed" && (
        <p role="alert" className="text-sm text-destructive">
          {r.error_message ?? "The run failed."}
        </p>
      )}
      {s && (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
          <Stat label="Left invoices" value={s.left_invoices} />
          <Stat label="Right invoices" value={s.right_invoices} />
          {Object.entries(OUTCOME_LABELS).map(([k, label]) => (
            <Stat key={k} label={label} value={s.outcomes[k] ?? 0} />
          ))}
        </dl>
      )}

      <div className="flex flex-wrap items-end gap-3 pt-2">
        <Field id="result-outcome" label="Outcome" className="w-48">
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
        <label className="flex h-8 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={reviewOnly}
            onChange={(e) => setParams({ review: e.target.checked ? "1" : null, page: null })}
            className="size-4 accent-primary"
          />
          Only results that need review
        </label>
      </div>

      {results.error && <ErrorState error={results.error} onRetry={results.reload} />}
      {!results.data && !results.error && <Loading label="Loading results" />}
      {results.data && results.data.total === 0 && <Empty>No results for this filter.</Empty>}
      {results.data && results.data.total > 0 && (
        <>
          <Table caption="Verification results">
            <thead>
              <tr>
                <Th>Outcome</Th>
                <Th className="text-right">Score</Th>
                <Th>Left invoice</Th>
                <Th>Right invoice</Th>
                <Th>Differences</Th>
              </tr>
            </thead>
            <tbody>
              {results.data.items.map((res) => (
                <Tr key={res.id} className="align-top">
                  <Td>
                    <OutcomeBadge outcome={res.outcome} />
                    {res.requires_review && res.outcome === "matched" && (
                      <div className="mt-1 text-xs text-amber-900">Key field differs</div>
                    )}
                  </Td>
                  <Td className="text-right tabular-nums">
                    {res.score === null ? "—" : res.score.toFixed(2)}
                    {res.score_breakdown && <Breakdown values={res.score_breakdown as Record<string, number>} />}
                  </Td>
                  <Td>
                    <RefCell refValue={res.left_ref as Ref | null} />
                  </Td>
                  <Td>
                    <RefCell refValue={res.right_ref as Ref | null} />
                  </Td>
                  <Td>
                    {res.discrepancies && res.discrepancies.length > 0 ? (
                      <ul className="space-y-0.5 text-xs">
                        {res.discrepancies.map((d) => (
                          <li key={`${d.field}-${d.kind}`}>
                            <span className="font-medium">{humanize(d.field)}</span>:{" "}
                            {d.kind === "mismatch" ? (
                              <>
                                {d.left ?? "—"} ≠ {d.right ?? "—"}
                              </>
                            ) : d.kind === "missing_left" ? (
                              <>missing on left (right: {d.right})</>
                            ) : (
                              <>missing on right (left: {d.left})</>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-xs text-muted-foreground">—</span>
                    )}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination
            page={page}
            pageSize={RESULTS_PAGE_SIZE}
            total={results.data.total}
            onPage={(p) => setParams({ page: String(p) })}
          />
        </>
      )}
    </Section>
  );
}

const BREAKDOWN_LABELS: Record<string, string> = {
  invoice_number: "number",
  supplier: "supplier",
  date: "date",
  total: "total",
};

function Breakdown({ values }: { values: Record<string, number> }) {
  return (
    <ul className="mt-1 text-xs whitespace-nowrap text-muted-foreground">
      {Object.entries(values).map(([k, v]) => (
        <li key={k}>
          {BREAKDOWN_LABELS[k] ?? k} {v.toFixed(2)}
        </li>
      ))}
    </ul>
  );
}

function RefCell({ refValue }: { refValue: Ref | null }) {
  if (!refValue) return <span className="text-xs text-muted-foreground">—</span>;
  return (
    <div className="space-y-0.5 text-sm">
      <div>
        {refValue.invoice_id ? (
          <Link href={`/review?invoice=${refValue.invoice_id}`} className="text-primary hover:underline">
            {refValue.invoice_number ?? "(no number)"}
          </Link>
        ) : (
          (refValue.invoice_number ?? "(no number)")
        )}{" "}
        <span className="tabular-nums">{formatAmount(refValue.total, refValue.currency)}</span>
      </div>
      <div className="text-xs text-muted-foreground">
        {refValue.supplier_name ?? "—"} · {refValue.invoice_date ?? "—"}
      </div>
      <div className="text-xs text-muted-foreground">
        {refValue.document_id ? (
          <Link href={`/documents/${refValue.document_id}`} className="hover:underline">
            {refValue.document_name}
          </Link>
        ) : (
          refValue.document_name
        )}
        , {sourceRef(refValue)}
      </div>
      {refValue.duplicate_of_invoice_id && <div className="text-xs text-amber-900">Repeats another invoice in the same document</div>}
    </div>
  );
}
