"use client";

import { ExternalLink, Plus, RotateCcw, Trash2, Undo2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Badge, StatusBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import {
  Empty,
  ErrorState,
  LiveStatus,
  Loading,
  PageHeader,
  Pagination,
  Section,
  Table,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { Field, Input, Label, Select, Textarea } from "@/components/ui/form";
import { FindingsTable } from "@/components/views/document-detail";
import { useApi, useDebounced } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import {
  api,
  apiUrl,
  ApiError,
  qs,
  type CorrectionOut,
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
import { cn } from "@/lib/utils";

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
  return (
    <div>
      <PageHeader
        title="Validation and review"
        description="Correct extracted fields and line items. Saving re-runs validation on the invoice."
      />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[24rem_minmax(0,1fr)]">
        <ReviewQueue selected={selected} onSelect={(id) => setParams({ invoice: id })} />
        <div className="min-w-0">
          {selected ? (
            <InvoiceEditor key={selected} invoiceId={selected} />
          ) : (
            <Empty>Choose an invoice from the list to review it.</Empty>
          )}
        </div>
      </div>
    </div>
  );
}

function ReviewQueue({ selected, onSelect }: { selected: string | null; onSelect: (id: string) => void }) {
  const [params, setParams] = useUrlParams();
  const scope = params.get("scope") ?? "review";
  const page = pageParam(params);
  const [number, setNumber] = useState(params.get("number") ?? "");
  const debounced = useDebounced(number.trim());
  const urlNumber = params.get("number") ?? "";
  useEffect(() => {
    if (debounced !== urlNumber) setParams({ number: debounced, page: null });
  }, [debounced, urlNumber, setParams]);

  const list = useApi<Page<InvoiceSearchItem>>(
    `/api/v1/search/invoices${qs({
      requires_review: scope === "review" ? true : undefined,
      invoice_number: urlNumber,
      page,
      page_size: PAGE_SIZE,
    })}`,
  );

  return (
    <Section title="Invoices">
      <div className="grid grid-cols-2 gap-2">
        <Field id="review-scope" label="Show">
          {(a) => (
            <Select {...a} value={scope} onChange={(e) => setParams({ scope: e.target.value, page: null })}>
              <option value="review">Needs review</option>
              <option value="all">All invoices</option>
            </Select>
          )}
        </Field>
        <Field id="review-number" label="Invoice number">
          {(a) => <Input {...a} type="search" value={number} onChange={(e) => setNumber(e.target.value)} />}
        </Field>
      </div>
      {list.error && <ErrorState error={list.error} onRetry={list.reload} />}
      {!list.data && !list.error && <Loading label="Loading invoices" />}
      {list.data && list.data.total === 0 && (
        <Empty>{scope === "review" ? "No invoices need review." : "No invoices match."}</Empty>
      )}
      {list.data && list.data.total > 0 && (
        <>
          <Table caption="Invoices to review">
            <thead>
              <tr>
                <Th>Invoice</Th>
                <Th>Supplier</Th>
                <Th className="text-right">Total</Th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((inv) => (
                <Tr key={inv.id} className={cn(selected === inv.id && "bg-blue-50/60")}>
                  <Td>
                    <button
                      type="button"
                      onClick={() => onSelect(inv.id)}
                      aria-current={selected === inv.id ? "true" : undefined}
                      className="cursor-pointer text-left text-primary hover:underline"
                    >
                      {inv.invoice_number ?? "(no number)"}
                    </button>
                    <div className="max-w-40 truncate text-xs text-muted-foreground" title={inv.document_name}>
                      {inv.document_name}
                    </div>
                  </Td>
                  <Td className="max-w-36 truncate" title={inv.supplier_name ?? undefined}>
                    {inv.supplier_name ?? "—"}
                  </Td>
                  <Td className="text-right whitespace-nowrap tabular-nums">{formatAmount(inv.total, inv.currency)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={list.data.total}
            onPage={(p) => setParams({ page: String(p) })}
          />
        </>
      )}
    </Section>
  );
}

/** Loads one invoice and its correction history; the form below is re-created for each version. */
export function InvoiceEditor({ invoiceId }: { invoiceId: string }) {
  const fetched = useApi<InvoiceOut>(`/api/v1/invoices/${invoiceId}`);
  const corrections = useApi<Page<CorrectionOut>>(`/api/v1/invoices/${invoiceId}/corrections?page_size=50`);
  const [saved, setSaved] = useState<InvoiceOut>();
  const [notice, setNotice] = useState("");
  const invoice = saved ?? fetched.data;

  if (fetched.error && !invoice) return <ErrorState error={fetched.error} onRetry={fetched.reload} />;
  if (!invoice) return <Loading label="Loading invoice" />;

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
          setNotice(
            `Saved as version ${inv.version}. ` +
              (inv.requires_review
                ? `Validation still reports ${errors} error(s); the invoice stays in review.`
                : "Validation passed; the invoice no longer needs review."),
          );
          corrections.reload();
        }}
        onReloadLatest={() => {
          setSaved(undefined);
          setNotice("");
          fetched.reload();
          corrections.reload();
        }}
      />
      <Section title="Validation findings">
        {(invoice.validation_errors ?? []).length === 0 ? (
          <Empty>No validation findings.</Empty>
        ) : (
          <FindingsTable inv={invoice} />
        )}
      </Section>
      <Section title="Correction history">
        {corrections.error && <ErrorState error={corrections.error} onRetry={corrections.reload} />}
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
                  <Td className="text-muted-foreground">{c.old_value ?? "—"}</Td>
                  <Td>{c.new_value ?? "—"}</Td>
                  <Td>{c.corrected_by ?? "—"}</Td>
                  <Td>{c.reason ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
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
  const [draft, setDraft] = useState<Draft>(() => toDraft(invoice));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<ApiError>();
  const [busy, setBusy] = useState(false);
  const [showOriginal, setShowOriginal] = useState(false);
  const summaryRef = useRef<HTMLDivElement>(null);

  const pending = buildCorrection(invoice, draft);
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
      focusSummary();
    } finally {
      setBusy(false);
    }
  }

  const fileUrl = apiUrl(`/api/v1/documents/${invoice.document_id}/file`);
  const pdfPage = invoice.page_start ? `#page=${invoice.page_start}` : "";

  return (
    <form onSubmit={save} noValidate aria-labelledby="invoice-form-title" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="invoice-form-title" className="text-base font-semibold">
          Invoice {invoice.invoice_number ?? "(no number)"}
          <span className="ml-2 text-sm font-normal text-muted-foreground">
            {sourceRef(invoice)} · version {invoice.version}
          </span>
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {invoice.requires_review ? <StatusBadge status="requires_review" /> : <Badge tone="success">Valid</Badge>}
          <Link href={`/documents/${invoice.document_id}`} className="text-sm text-primary hover:underline">
            Document
          </Link>
          <Button type="button" variant="outline" size="sm" onClick={() => setShowOriginal((s) => !s)}>
            {showOriginal ? "Hide original" : "Show original"}
          </Button>
          <a
            href={`${fileUrl}${pdfPage}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-sm text-primary hover:underline"
          >
            <ExternalLink className="size-3.5" aria-hidden="true" /> New tab
          </a>
        </div>
      </div>

      {showOriginal && (
        <OriginalPreview url={`${fileUrl}${pdfPage}`} sheet={invoice.sheet_name} title={invoice.invoice_number} />
      )}

      {invoice.review_reasons && invoice.review_reasons.length > 0 && (
        <ul className="list-inside list-disc rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {invoice.review_reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}

      {(errorList.length > 0 || formError) && (
        <div
          ref={summaryRef}
          tabIndex={-1}
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {formError && (
            <p className="font-medium">
              {formError.message}
              {formError.code === "VERSION_CONFLICT" && (
                <Button type="button" size="sm" variant="outline" className="ml-2" onClick={onReloadLatest}>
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
        <p className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</p>
      )}

      <fieldset className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <legend className="sr-only">Invoice fields</legend>
        {HEADER_FIELDS.map((f) => (
          <Field
            key={f}
            id={`f-${f}`}
            label={FIELD_LABELS[f]}
            error={errors[f]}
            hint={f === "currency" ? "3-letter code" : undefined}
          >
            {(a) => (
              <Input
                {...a}
                type={f === "invoice_date" ? "date" : "text"}
                inputMode={["subtotal", "tax", "total"].includes(f) ? "decimal" : undefined}
                value={draft.fields[f]}
                maxLength={f === "currency" ? 3 : undefined}
                onChange={(e) => setField(f, f === "currency" ? e.target.value.toUpperCase() : e.target.value)}
                className={["subtotal", "tax", "total"].includes(f) ? "text-right tabular-nums" : undefined}
              />
            )}
          </Field>
        ))}
      </fieldset>

      <fieldset className="min-w-0 space-y-2">
        <legend className="text-sm font-semibold">Line items</legend>
        <Table caption="Editable line items">
          <thead>
            <tr>
              <Th className="w-10">#</Th>
              <Th>{LINE_LABELS.description}</Th>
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
                <td colSpan={6} className="px-2 py-3 text-center text-sm text-muted-foreground">
                  No line items. Add one below.
                </td>
              </tr>
            )}
            {draft.lines.map((l, i) => (
              <Tr key={l.key} className={cn(l.deleted && "bg-red-50/50 text-muted-foreground line-through")}>
                <Td className="tabular-nums">{l.id === null ? "new" : i + 1}</Td>
                {LINE_FIELDS.map((f) => {
                  const key = `${l.key}.${f}`;
                  const err = errors[key];
                  return (
                    <Td key={f} className="align-top">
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
                        className={f === "description" ? undefined : "text-right tabular-nums"}
                      />
                      {err && (
                        <p id={`f-${key}-error`} className="mt-0.5 text-xs text-destructive no-underline">
                          {err}
                        </p>
                      )}
                    </Td>
                  );
                })}
                <Td className="align-top">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => removeLine(l)}
                    aria-label={l.deleted ? `Restore line ${i + 1}` : `Delete line ${i + 1}`}
                    title={l.deleted ? "Restore" : "Delete"}
                  >
                    {l.deleted ? <Undo2 aria-hidden="true" /> : <Trash2 aria-hidden="true" />}
                  </Button>
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
        <Button type="button" variant="outline" size="sm" onClick={addLine}>
          <Plus aria-hidden="true" /> Add line item
        </Button>
      </fieldset>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-[1fr_16rem]">
        <Field id="f-reason" label="Reason (optional)">
          {(a) => (
            <Textarea
              {...a}
              maxLength={500}
              value={draft.reason}
              onChange={(e) => setDraft((d) => ({ ...d, reason: e.target.value }))}
            />
          )}
        </Field>
        <Field id="f-corrected-by" label="Corrected by (optional)">
          {(a) => (
            <Input
              {...a}
              maxLength={128}
              value={draft.correctedBy}
              onChange={(e) => setDraft((d) => ({ ...d, correctedBy: e.target.value }))}
            />
          )}
        </Field>
      </div>

      <div className="flex items-center gap-2">
        <Button type="submit" disabled={busy || !pending}>
          {busy ? "Saving…" : "Save and revalidate"}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={busy || !pending}
          onClick={() => {
            setDraft(toDraft(invoice));
            setErrors({});
            setFormError(undefined);
          }}
        >
          Discard changes
        </Button>
        <span className="text-xs text-muted-foreground">
          {pending ? `${countChanges(pending.body)} change(s) not saved` : "No unsaved changes"}
        </span>
      </div>
    </form>
  );
}

function countChanges(body: { changes?: object; line_items?: unknown[] }): number {
  return Object.keys(body.changes ?? {}).length + (body.line_items?.length ?? 0);
}

function labelFor(key: string, lines: DraftLine[]): string {
  if (key in FIELD_LABELS) return FIELD_LABELS[key as HeaderField];
  const [rowKey, field] = key.split(".");
  const i = lines.findIndex((l) => l.key === rowKey);
  return `${LINE_LABELS[field as LineField] ?? field}, line ${i + 1}`;
}

function OriginalPreview({ url, sheet, title }: { url: string; sheet: string | null; title: string | null }) {
  if (sheet) {
    return (
      <Empty>
        This invoice comes from sheet “{sheet}” of a spreadsheet. Open the original in a new tab to check the row.
      </Empty>
    );
  }
  return <iframe src={url} title={`Original of invoice ${title ?? ""}`} className="h-[60vh] w-full rounded-md border" />;
}
