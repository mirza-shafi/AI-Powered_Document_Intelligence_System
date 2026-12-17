"use client";

import {
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  FileText,
  FileX,
  FilterX,
  ListChecks,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  Undo2,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { downloadOriginal, fileUrl } from "@/components/document-actions";
import { DocumentViewer } from "@/components/document-viewer";
import { Badge, StatusBadge } from "@/components/ui/badges";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Empty,
  EmptyState,
  ErrorState,
  LiveStatus,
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
import { DocumentPreviewSkeleton, FieldsSkeleton } from "@/components/ui/skeletons";
import { Field, Input, Label, SearchInput, Select, Textarea } from "@/components/ui/form";
import { IconButton } from "@/components/ui/overlay";
import { useToast } from "@/components/ui/toast";
import { FindingsTable } from "@/components/views/document-detail";
import { useApi, useDebounced } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import {
  api,
  ApiError,
  qs,
  type CorrectionOut,
  type DocumentDetail,
  type InvoiceOut,
  type InvoiceSearchItem,
  type Page,
} from "@/lib/api/client";
import {
  buildCorrection,
  fieldKeyFromLoc,
  HEADER_FIELDS,
  LINE_FIELDS,
  toDraft,
  validateDraft,
  type Draft,
  type DraftLine,
  type HeaderField,
  type LineField,
} from "@/lib/correction";
import { formatAmount, formatDateTime, sourceRef } from "@/lib/format";
import { cn, isUuid } from "@/lib/utils";

const PAGE_SIZE = 20;

const FIELD_LABELS: Record<HeaderField, string> = {
  invoice_number: "Invoice number",
  invoice_date: "Invoice date",
  supplier_name: "Supplier",
  customer_name: "Customer",
  currency: "Currency",
  subtotal: "Subtotal",
  tax: "Tax",
  total: "Total",
};
const LINE_LABELS: Record<LineField, string> = {
  description: "Description",
  quantity: "Quantity",
  unit_price: "Unit price",
  amount: "Amount",
};

export function ReviewView() {
  const [params, setParams] = useUrlParams();
  const selected = params.get("invoice");
  // Bumped after each save so the queue on the left shows the new review state.
  const [listVersion, setListVersion] = useState(0);
  return (
    <div className="mx-auto max-w-[1800px]">
      <PageHeader
        title="Validation & Review"
        description="Check invoices the validation rules flagged, correct extracted values and save. Saving re-runs every rule on the server."
      />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[26rem_minmax(0,1fr)]">
        <ReviewQueue selected={selected} onSelect={(id) => setParams({ invoice: id })} refreshKey={listVersion} />
        <div className="min-w-0">
          {selected && !isUuid(selected) ? (
            <EmptyState icon={FileX} title="Invoice not found">
              This link does not point to a valid invoice. Choose one from the list.
            </EmptyState>
          ) : selected ? (
            <InvoiceEditor key={selected} invoiceId={selected} onSaved={() => setListVersion((v) => v + 1)} />
          ) : (
            <EmptyState icon={ListChecks} title="Select an invoice to review">
              Choose an invoice from the list to see its validation findings and correct its fields.
            </EmptyState>
          )}
        </div>
      </div>
    </div>
  );
}

function ReviewQueue({
  selected,
  onSelect,
  refreshKey,
}: {
  selected: string | null;
  onSelect: (id: string) => void;
  /** Changes when an invoice was saved elsewhere on the page; the list reloads. */
  refreshKey: number;
}) {
  const [params, setParams] = useUrlParams();
  const scope = params.get("scope") ?? "review";
  const page = pageParam(params);
  const urlNumber = params.get("number") ?? "";
  const urlSupplier = params.get("supplier") ?? "";
  const [number, setNumber] = useState(urlNumber);
  const [supplier, setSupplier] = useState(urlSupplier);
  const typedNumber = number.trim();
  const typedSupplier = supplier.trim();
  const dNumber = useDebounced(typedNumber);
  const dSupplier = useDebounced(typedSupplier);
  // Only write once the debounce has caught up with the inputs, so clearing or resetting a box does
  // not push the stale debounced value back into the URL.
  const settled = dNumber === typedNumber && dSupplier === typedSupplier;
  useEffect(() => {
    if (settled && (dNumber !== urlNumber || dSupplier !== urlSupplier)) {
      setParams({ number: dNumber, supplier: dSupplier, page: null });
    }
  }, [settled, dNumber, dSupplier, urlNumber, urlSupplier, setParams]);
  const filtered = scope !== "review" || Boolean(urlNumber || urlSupplier);

  const list = useApi<Page<InvoiceSearchItem>>(
    `/api/v1/search/invoices${qs({
      requires_review: scope === "review" ? true : scope === "valid" ? false : undefined,
      invoice_number: urlNumber,
      supplier: urlSupplier,
      page,
      page_size: PAGE_SIZE,
    })}`,
  );
  const reloadList = list.reload;
  useEffect(() => {
    if (refreshKey > 0) reloadList();
  }, [refreshKey, reloadList]);

  return (
    <Section
      title="Invoices"
      description={list.data ? `${list.data.total} invoice${list.data.total === 1 ? "" : "s"}` : undefined}
      flush
      className="xl:sticky xl:top-[88px] xl:self-start"
      actions={
        <Button size="sm" loading={list.loading} loadingText="Refreshing…" onClick={list.reload}>
          <RefreshCw aria-hidden="true" /> Refresh
        </Button>
      }
    >
      <div className="grid grid-cols-1 gap-3 border-b p-4 sm:grid-cols-2">
        <Field id="review-scope" label="Review status">
          {(a) => (
            <Select {...a} value={scope} onChange={(e) => setParams({ scope: e.target.value === "review" ? null : e.target.value, page: null })}>
              <option value="review">Needs review</option>
              <option value="valid">Passed validation</option>
              <option value="all">All invoices</option>
            </Select>
          )}
        </Field>
        <Field id="review-number" label="Invoice number">
          {(a) => (
            <SearchInput {...a} value={number} onChange={setNumber} onClear={() => setParams({ number: null, page: null })} maxLength={200} />
          )}
        </Field>
        <Field id="review-supplier" label="Supplier" className="sm:col-span-2">
          {(a) => (
            <SearchInput {...a} value={supplier} onChange={setSupplier} onClear={() => setParams({ supplier: null, page: null })} maxLength={200} />
          )}
        </Field>
        <div className="sm:col-span-2">
          <Button
            size="sm"
            variant="ghost"
            disabled={!filtered}
            onClick={() => {
              setNumber("");
              setSupplier("");
              setParams({ scope: null, number: null, supplier: null, page: null });
            }}
          >
            <FilterX aria-hidden="true" /> Reset filters
          </Button>
        </div>
      </div>
      <div className="p-4">
        {list.error && <ErrorState error={list.error} onRetry={list.reload} />}
        {!list.data && !list.error && <TableSkeleton rows={5} cols={3} label="Loading invoices" />}
        {list.data && list.data.total === 0 && (
          <EmptyState icon={CheckCircle2} title={scope === "review" && !filtered ? "Nothing needs review" : "No invoices match"}>
            {scope === "review" && !filtered ? "Every extracted invoice passed validation." : "Try different filters."}
          </EmptyState>
        )}
        {list.data && list.data.total > 0 && (
          <>
            <ul aria-label="Invoices to review" className="divide-y rounded-lg border">
              {list.data.items.map((inv) => {
                const current = selected === inv.id;
                return (
                  <li key={inv.id} className="relative">
                    {current && <span aria-hidden="true" className="absolute inset-y-0 left-0 w-[3px] bg-brand-accent" />}
                    <button
                      type="button"
                      onClick={() => onSelect(inv.id)}
                      aria-current={current ? "true" : undefined}
                      className={cn(
                        "flex w-full cursor-pointer items-start justify-between gap-3 px-3 py-2.5 text-left transition-colors duration-100 hover:bg-table-row-hover",
                        current && "bg-table-row-hover",
                      )}
                    >
                      <span className="min-w-0">
                        <span className="block text-[13px] font-semibold">{inv.invoice_number ?? "(no number)"}</span>
                        <span className="block truncate text-xs text-secondary-foreground">{inv.supplier_name ?? "Supplier not found"}</span>
                        <span className="block truncate text-xs text-muted-foreground" title={inv.document_name}>
                          {inv.document_name} · {sourceRef(inv)}
                        </span>
                      </span>
                      <span className="flex shrink-0 flex-col items-end gap-1">
                        <span className="text-[13px] font-medium tabular-nums">{formatAmount(inv.total, inv.currency)}</span>
                        {inv.requires_review ? (
                          <StatusBadge status="requires_review" />
                        ) : (
                          <Badge tone="success" icon={CheckCircle2}>
                            Valid
                          </Badge>
                        )}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
            <Pagination page={page} pageSize={PAGE_SIZE} total={list.data.total} onPage={(p) => setParams({ page: String(p) })} />
          </>
        )}
      </div>
    </Section>
  );
}

/** Loads one invoice and its correction history; the form below is re-created for each version. */
export function InvoiceEditor({ invoiceId, onSaved }: { invoiceId: string; onSaved?: (inv: InvoiceOut) => void }) {
  const toast = useToast();
  const base = `/api/v1/invoices/${encodeURIComponent(invoiceId)}`;
  const fetched = useApi<InvoiceOut>(base);
  const corrections = useApi<Page<CorrectionOut>>(`${base}/corrections?page_size=50`);
  const [saved, setSaved] = useState<InvoiceOut>();
  const [notice, setNotice] = useState("");
  const invoice = saved ?? fetched.data;

  if (fetched.error && !invoice) return <ErrorState error={fetched.error} onRetry={fetched.reload} />;
  if (!invoice) {
    return (
      <div role="status" className="rounded-lg border bg-card p-4">
        <span className="sr-only">Loading invoice…</span>
        <FieldsSkeleton />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <LiveStatus message={notice} />
      <InvoiceForm
        key={`${invoice.id}:${invoice.version}`}
        invoice={invoice}
        notice={notice}
        onSaved={(inv) => {
          setSaved(inv);
          const errors = (inv.validation_errors ?? []).filter((e) => e.severity === "error").length;
          const msg =
            `Saved as version ${inv.version}. ` +
            (inv.requires_review
              ? `Validation still reports ${errors} error(s); the invoice stays in review.`
              : "Validation passed; the invoice no longer needs review.");
          setNotice(msg);
          toast.show(inv.requires_review ? "warning" : "success", "Changes saved", msg);
          corrections.reload();
          onSaved?.(inv);
        }}
        onReloadLatest={() => {
          setSaved(undefined);
          setNotice("");
          fetched.reload();
          corrections.reload();
        }}
      />
      <Section title="Validation findings" description="Re-evaluated by the server each time corrections are saved.">
        {(invoice.validation_errors ?? []).length === 0 ? <Empty>No validation findings.</Empty> : <FindingsTable inv={invoice} />}
      </Section>
      <Section title="Correction history" flush>
        <div className="p-4">
          {corrections.error && <ErrorState error={corrections.error} onRetry={corrections.reload} />}
          {!corrections.data && !corrections.error && <Loading />}
          {corrections.data && corrections.data.total === 0 && <Empty>No corrections yet.</Empty>}
          {corrections.data && corrections.data.total > 0 && (
            <Table caption="Correction history">
              <thead>
                <tr>
                  <Th>When</Th>
                  <Th>Version</Th>
                  <Th>Field</Th>
                  <Th>Old value</Th>
                  <Th>New value</Th>
                  <Th>By</Th>
                  <Th>Reason</Th>
                </tr>
              </thead>
              <tbody>
                {corrections.data.items.map((c) => (
                  <Tr key={c.id}>
                    <Td className="whitespace-nowrap">{formatDateTime(c.created_at)}</Td>
                    <Td className="tabular-nums">{c.invoice_version}</Td>
                    <Td className="font-mono text-xs">{c.field_name}</Td>
                    <Td className="text-muted-foreground line-through decoration-muted-foreground/50">{c.old_value ?? "—"}</Td>
                    <Td className="font-medium">{c.new_value ?? "—"}</Td>
                    <Td>{c.corrected_by ?? "—"}</Td>
                    <Td>{c.reason ?? "—"}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </div>
      </Section>
    </div>
  );
}

let newRowCounter = 0;

function InvoiceForm({
  invoice,
  notice,
  onSaved,
  onReloadLatest,
}: {
  invoice: InvoiceOut;
  notice: string;
  onSaved: (inv: InvoiceOut) => void;
  onReloadLatest: () => void;
}) {
  const toast = useToast();
  const [draft, setDraft] = useState<Draft>(() => toDraft(invoice));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<ApiError>();
  const [busy, setBusy] = useState(false);
  const [showOriginal, setShowOriginal] = useState(false);
  const summaryRef = useRef<HTMLDivElement>(null);

  const pending = buildCorrection(invoice, draft);
  const needsExtractionReview = (invoice.validation_errors ?? []).some((e) => e.rule_code === "EXTRACTION_NEEDS_REVIEW");
  const errorList = Object.entries(errors);

  function setField(f: HeaderField, v: string) {
    setDraft((d) => ({ ...d, fields: { ...d.fields, [f]: v } }));
  }
  function setLine(key: string, patch: Partial<DraftLine>) {
    setDraft((d) => ({ ...d, lines: d.lines.map((l) => (l.key === key ? { ...l, ...patch } : l)) }));
  }
  function addLine() {
    newRowCounter += 1;
    const key = `new-${newRowCounter}`;
    setDraft((d) => ({
      ...d,
      lines: [...d.lines, { key, id: null, deleted: false, description: "", quantity: "", unit_price: "", amount: "" }],
    }));
  }
  function removeLine(l: DraftLine) {
    if (l.id === null) setDraft((d) => ({ ...d, lines: d.lines.filter((x) => x.key !== l.key) }));
    else setLine(l.key, { deleted: !l.deleted });
  }

  function focusSummary() {
    // Wait for the summary to render before moving focus to it.
    requestAnimationFrame(() => summaryRef.current?.focus());
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setFormError(undefined);
    const clientErrors = validateDraft(draft);
    setErrors(clientErrors);
    if (Object.keys(clientErrors).length) return focusSummary();
    const built = buildCorrection(invoice, draft);
    if (!built) return;
    setBusy(true);
    try {
      const updated = await api<InvoiceOut>(`/api/v1/invoices/${invoice.id}`, {
        method: "PATCH",
        body: JSON.stringify(built.body),
      });
      onSaved(updated);
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : new ApiError(0, "UNKNOWN", "Saving failed");
      if (apiErr.code === "VALIDATION_ERROR") {
        const mapped: Record<string, string> = {};
        for (const d of apiErr.details) {
          const key = fieldKeyFromLoc(d.loc, built.sentLines);
          if (key) mapped[key] = String(d.msg ?? "Invalid value");
        }
        setErrors(mapped);
      }
      setFormError(apiErr);
      toast.show("error", "Changes not saved", apiErr.message);
      focusSummary();
    } finally {
      setBusy(false);
    }
  }

  const amountField = (f: string) => ["subtotal", "tax", "total"].includes(f);

  return (
    <form onSubmit={save} noValidate aria-labelledby="invoice-form-title" className="space-y-4 rounded-lg border bg-card p-4 shadow-card sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="invoice-form-title" className="text-base font-semibold">
            Invoice {invoice.invoice_number ?? "(no number)"}
          </h2>
          <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {invoice.requires_review ? (
              <StatusBadge status="requires_review" />
            ) : (
              <Badge tone="success" icon={CheckCircle2}>
                Valid
              </Badge>
            )}
            <span>
              {sourceRef(invoice)} · version {invoice.version}
            </span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link href={`/documents/${invoice.document_id}${invoice.page_start ? `?page=${invoice.page_start}` : ""}`} className={buttonVariants({ size: "sm" })}>
            <FileText aria-hidden="true" /> Open document
          </Link>
          <Button type="button" size="sm" aria-expanded={showOriginal} onClick={() => setShowOriginal((s) => !s)}>
            {showOriginal ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
            {showOriginal ? "Hide original" : "Show original"}
          </Button>
          <a
            href={`${fileUrl(invoice.document_id)}${invoice.page_start ? `#page=${invoice.page_start}` : ""}`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ size: "sm", variant: "ghost" })}
          >
            <ExternalLink aria-hidden="true" /> New tab
          </a>
        </div>
      </div>

      {showOriginal && <OriginalPreview invoice={invoice} />}

      {needsExtractionReview && invoice.review_reasons && invoice.review_reasons.length > 0 && (
        <div className="rounded-md border border-warning/30 bg-warning-background px-3 py-2 text-[13px] text-warning-foreground">
          <p className="font-medium">Flagged at extraction</p>
          <ul className="mt-1 list-inside list-disc">
            {invoice.review_reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <p className="mt-1.5">Correcting a flagged field clears its flag. Flags about the whole invoice need your confirmation.</p>
          <label className="mt-2 flex cursor-pointer items-center gap-2 font-medium text-foreground">
            <input
              type="checkbox"
              checked={draft.confirmExtraction}
              onChange={(e) => setDraft((d) => ({ ...d, confirmExtraction: e.target.checked }))}
              className="size-4 accent-button-primary"
            />
            I checked these flags against the document
          </label>
        </div>
      )}

      {(errorList.length > 0 || formError) && (
        <div
          ref={summaryRef}
          tabIndex={-1}
          role="alert"
          className="rounded-md border border-error/25 bg-error-background px-3 py-2 text-[13px] text-error-foreground"
        >
          {formError && (
            <p className="flex flex-wrap items-center gap-2 font-medium">
              {formError.message}
              {formError.code === "VERSION_CONFLICT" && (
                <Button type="button" size="sm" onClick={onReloadLatest}>
                  <RotateCcw aria-hidden="true" /> Reload latest version
                </Button>
              )}
            </p>
          )}
          {errorList.length > 0 && (
            <>
              {!formError && <p className="font-medium">Fix {errorList.length} field(s) before saving:</p>}
              <ul className="mt-1 list-inside list-disc">
                {errorList.map(([k, msg]) => (
                  <li key={k}>
                    <a href={`#f-${k}`} className="underline">
                      {labelFor(k, draft.lines)}
                    </a>
                    : {msg}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      {notice && !formError && errorList.length === 0 && !pending && (
        <p className="rounded-md border border-success/25 bg-success-background px-3 py-2 text-[13px] text-success-foreground">{notice}</p>
      )}

      <fieldset className="grid grid-cols-1 gap-4 sm:grid-cols-2 2xl:grid-cols-4">
        <legend className="mb-3 text-sm font-semibold">Invoice fields</legend>
        {HEADER_FIELDS.map((f) => (
          <Field key={f} id={`f-${f}`} label={FIELD_LABELS[f]} error={errors[f]} hint={f === "currency" ? "3-letter code" : undefined}>
            {(a) => (
              <Input
                {...a}
                type={f === "invoice_date" ? "date" : "text"}
                inputMode={amountField(f) ? "decimal" : undefined}
                value={draft.fields[f]}
                maxLength={f === "currency" ? 3 : undefined}
                onChange={(e) => setField(f, f === "currency" ? e.target.value.toUpperCase() : e.target.value)}
                className={cn(
                  amountField(f) && "text-right tabular-nums",
                  invoice[f] !== null && draft.fields[f].trim() === "" && "border-warning",
                )}
              />
            )}
          </Field>
        ))}
      </fieldset>

      <fieldset className="min-w-0 space-y-2">
        <legend className="mb-2 text-sm font-semibold">Line items</legend>
        <Table caption="Editable line items">
          <thead>
            <tr>
              <Th className="w-10">#</Th>
              <Th className="min-w-48">{LINE_LABELS.description}</Th>
              <Th className="w-28 text-right">{LINE_LABELS.quantity}</Th>
              <Th className="w-32 text-right">{LINE_LABELS.unit_price}</Th>
              <Th className="w-32 text-right">{LINE_LABELS.amount}</Th>
              <Th className="w-12">
                <span className="sr-only">Actions</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {draft.lines.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-4 text-center text-[13px] text-muted-foreground">
                  No line items. Add one below.
                </td>
              </tr>
            )}
            {draft.lines.map((l, i) => (
              <Tr key={l.key} className={cn("[&>td]:align-top", l.deleted && "bg-error-background/60 text-muted-foreground line-through")}>
                <Td className="pt-4 tabular-nums">{l.id === null ? "new" : i + 1}</Td>
                {LINE_FIELDS.map((f) => {
                  const key = `${l.key}.${f}`;
                  const err = errors[key];
                  return (
                    <Td key={f}>
                      <Label htmlFor={`f-${key}`} className="sr-only">
                        {`${LINE_LABELS[f]}, line ${i + 1}`}
                      </Label>
                      <Input
                        id={`f-${key}`}
                        value={l[f]}
                        disabled={l.deleted}
                        inputMode={f === "description" ? undefined : "decimal"}
                        aria-invalid={err ? true : undefined}
                        aria-describedby={err ? `f-${key}-error` : undefined}
                        onChange={(e) => setLine(l.key, { [f]: e.target.value })}
                        className={cn("h-9", f !== "description" && "text-right tabular-nums")}
                      />
                      {err && (
                        <p id={`f-${key}-error`} className="mt-0.5 text-xs text-error-foreground no-underline">
                          {err}
                        </p>
                      )}
                    </Td>
                  );
                })}
                <Td>
                  <IconButton
                    type="button"
                    size="icon-sm"
                    onClick={() => removeLine(l)}
                    label={l.deleted ? `Restore line ${i + 1}` : `Delete line ${i + 1}`}
                  >
                    {l.deleted ? <Undo2 aria-hidden="true" /> : <Trash2 aria-hidden="true" />}
                  </IconButton>
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
        <Button type="button" size="sm" onClick={addLine}>
          <Plus aria-hidden="true" /> Add line item
        </Button>
      </fieldset>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-[1fr_16rem]">
        <Field id="f-reason" label="Reason (optional)">
          {(a) => (
            <Textarea {...a} maxLength={500} value={draft.reason} onChange={(e) => setDraft((d) => ({ ...d, reason: e.target.value }))} />
          )}
        </Field>
        <Field id="f-corrected-by" label="Corrected by (optional)">
          {(a) => (
            <Input {...a} maxLength={128} value={draft.correctedBy} onChange={(e) => setDraft((d) => ({ ...d, correctedBy: e.target.value }))} />
          )}
        </Field>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t pt-4">
        <Button type="submit" variant="primary" disabled={!pending} loading={busy} loadingText="Saving and validating…">
          Save and revalidate
        </Button>
        <Button
          type="button"
          disabled={busy || !pending}
          onClick={() => {
            setDraft(toDraft(invoice));
            setErrors({});
            setFormError(undefined);
          }}
        >
          Cancel changes
        </Button>
        <span className="text-xs text-muted-foreground" aria-live="polite">
          {pending ? `${countChanges(pending.body)} unsaved change(s)` : "No unsaved changes"}
        </span>
      </div>
    </form>
  );
}

function countChanges(body: { changes?: object; line_items?: unknown[]; confirm_extraction?: boolean }): number {
  return Object.keys(body.changes ?? {}).length + (body.line_items?.length ?? 0) + (body.confirm_extraction ? 1 : 0);
}

function labelFor(key: string, lines: DraftLine[]): string {
  if (key in FIELD_LABELS) return FIELD_LABELS[key as HeaderField];
  const [rowKey, field] = key.split(".");
  const i = lines.findIndex((l) => l.key === rowKey);
  return `${LINE_LABELS[field as LineField] ?? field}, line ${i + 1}`;
}

/** The same viewer as Document Details, opened at the invoice's first page. */
function OriginalPreview({ invoice }: { invoice: InvoiceOut }) {
  const toast = useToast();
  const doc = useApi<DocumentDetail>(`/api/v1/documents/${invoice.document_id}`);
  const [page, setPage] = useState(invoice.page_start ?? 1);
  if (doc.error) return <ErrorState error={doc.error} onRetry={doc.reload} />;
  if (!doc.data) return <DocumentPreviewSkeleton />;
  const d = doc.data;
  return (
    <DocumentViewer
      doc={d}
      page={page}
      onPageChange={setPage}
      onDownload={() =>
        void downloadOriginal(d.id, d.original_filename).catch((e: unknown) =>
          toast.show("error", "Download failed", e instanceof Error ? e.message : undefined),
        )
      }
      className="h-[65vh]"
    />
  );
}
