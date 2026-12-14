"use client";

import { Search as SearchIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { StatusBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import { Empty, ErrorState, Loading, PageHeader, Pagination, Table, Tabs, Td, Th, Tr } from "@/components/ui/data";
import { Field, Input, Select } from "@/components/ui/form";
import { FILE_TYPES, STATUSES } from "@/components/views/documents-list";
import { useApi } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type InvoiceSearchItem, type Page, type SemanticSearchOut, type TextHit } from "@/lib/api/client";
import { formatAmount, sourceRef } from "@/lib/format";

const TEXT_PAGE_SIZE = 20;
const INVOICE_PAGE_SIZE = 25;

export function SearchView() {
  const [params, setParams] = useUrlParams();
  const tab = params.get("tab") ?? "text";
  return (
    <div>
      <PageHeader
        title="Search"
        description="Keyword search over extracted text, invoice field filters, and semantic search by meaning."
      />
      <Tabs
        label="Search type"
        value={tab}
        // Each tab keeps its own query parameters; switching resets the page.
        onChange={(t) => setParams({ tab: t === "text" ? null : t, page: null })}
        tabs={[
          { id: "text", label: "Keyword", content: <TextSearch /> },
          { id: "invoices", label: "Invoice fields", content: <InvoiceSearch /> },
          { id: "semantic", label: "Semantic", content: <SemanticSearch /> },
        ]}
      />
    </div>
  );
}

/** Highlights arrive as structured segments and render as <mark>; document text is never parsed as HTML. */
export function Snippet({ parts }: { parts: TextHit["snippet"] }) {
  return (
    <p className="text-sm break-words">
      {parts.map((p, i) =>
        p.highlight ? (
          <mark key={i} className="rounded-sm bg-amber-100 px-0.5 text-foreground">
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </p>
  );
}

function SearchBox({
  id,
  label,
  initial,
  minLength,
  maxLength,
  onSubmit,
  hint,
  children,
}: {
  id: string;
  label: string;
  initial: string;
  minLength: number;
  maxLength: number;
  onSubmit: (q: string) => void;
  hint?: string;
  children?: React.ReactNode;
}) {
  const [q, setQ] = useState(initial);
  return (
    <form
      role="search"
      aria-label={`Search by ${label.toLowerCase()}`}
      className="mb-4 flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        const t = q.trim();
        if (t.length >= minLength) onSubmit(t);
      }}
    >
      <Field id={id} label={label} hint={hint} className="min-w-64 flex-1">
        {(a) => (
          <Input {...a} type="search" value={q} maxLength={maxLength} onChange={(e) => setQ(e.target.value)} />
        )}
      </Field>
      {children}
      <Button type="submit" disabled={q.trim().length < minLength}>
        <SearchIcon aria-hidden="true" /> Search
      </Button>
    </form>
  );
}

function TextSearch() {
  const [params, setParams] = useUrlParams();
  const q = params.get("q") ?? "";
  const fileType = params.get("file_type") ?? "";
  const page = pageParam(params);
  const hits = useApi<Page<TextHit>>(
    q ? `/api/v1/search/text${qs({ q, file_type: fileType, page, page_size: TEXT_PAGE_SIZE })}` : null,
  );
  return (
    <div>
      <SearchBox
        id="text-q"
        label="Words or phrase"
        hint='Supports "quoted phrases", OR, and -excluded words'
        initial={q}
        minLength={1}
        maxLength={500}
        onSubmit={(v) => setParams({ q: v, page: null })}
      >
        <Field id="text-type" label="File type" className="w-32">
          {(a) => (
            <Select {...a} value={fileType} onChange={(e) => setParams({ file_type: e.target.value, page: null })}>
              <option value="">Any</option>
              {FILE_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.toUpperCase()}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </SearchBox>
      {!q && <Empty>Enter words to search the extracted text of all pages.</Empty>}
      {hits.error && <ErrorState error={hits.error} onRetry={hits.reload} />}
      {q && hits.loading && !hits.data && <Loading label="Searching" />}
      {hits.data && hits.data.total === 0 && <Empty>No pages contain “{q}”.</Empty>}
      {hits.data && hits.data.total > 0 && (
        <>
          <p className="mb-2 text-xs text-muted-foreground" role="status">
            {hits.data.total} matching page{hits.data.total === 1 ? "" : "s"}
          </p>
          <ol className="divide-y rounded-md border" aria-label="Keyword results">
            {hits.data.items.map((h) => (
              <li key={`${h.document_id}-${h.page_number}`} className="space-y-1 px-3 py-2">
                <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                  <Link href={`/documents/${h.document_id}?tab=pages`} className="font-medium text-primary hover:underline">
                    {h.document_name}
                  </Link>
                  <span className="text-xs text-muted-foreground">
                    {h.sheet_name ? `sheet ${h.sheet_name}` : `page ${h.page_number}`} · {h.file_type.toUpperCase()} · rank{" "}
                    {h.rank.toFixed(3)}
                  </span>
                </div>
                <Snippet parts={h.snippet} />
              </li>
            ))}
          </ol>
          <Pagination
            page={page}
            pageSize={TEXT_PAGE_SIZE}
            total={hits.data.total}
            onPage={(p) => setParams({ page: String(p) })}
          />
        </>
      )}
    </div>
  );
}

const INVOICE_FILTERS = [
  ["invoice_number", "Invoice number"],
  ["supplier", "Supplier"],
  ["customer", "Customer"],
  ["document_name", "Document name"],
] as const;

function InvoiceSearch() {
  const [params, setParams] = useUrlParams();
  const page = pageParam(params);
  const read = (k: string) => params.get(k) ?? "";
  const [form, setForm] = useState(() => ({
    invoice_number: read("invoice_number"),
    supplier: read("supplier"),
    customer: read("customer"),
    document_name: read("document_name"),
    date_from: read("date_from"),
    date_to: read("date_to"),
    currency: read("currency"),
    status: read("status"),
    requires_review: read("requires_review"),
  }));
  const applied = {
    invoice_number: read("invoice_number"),
    supplier: read("supplier"),
    customer: read("customer"),
    document_name: read("document_name"),
    date_from: read("date_from"),
    date_to: read("date_to"),
    currency: read("currency"),
    status: read("status"),
    requires_review: read("requires_review"),
  };
  const rangeError =
    form.date_from && form.date_to && form.date_from > form.date_to ? "The start date is after the end date" : "";
  const results = useApi<Page<InvoiceSearchItem>>(
    `/api/v1/search/invoices${qs({ ...applied, page, page_size: INVOICE_PAGE_SIZE })}`,
  );

  return (
    <div>
      <form
        role="search"
        aria-label="Invoice filters"
        className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (!rangeError) setParams({ ...form, page: null });
        }}
      >
        {INVOICE_FILTERS.map(([k, label]) => (
          <Field key={k} id={`inv-${k}`} label={label}>
            {(a) => <Input {...a} value={form[k]} maxLength={200} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />}
          </Field>
        ))}
        <Field id="inv-date-from" label="Date from">
          {(a) => (
            <Input {...a} type="date" value={form.date_from} onChange={(e) => setForm({ ...form, date_from: e.target.value })} />
          )}
        </Field>
        <Field id="inv-date-to" label="Date to" error={rangeError || undefined}>
          {(a) => (
            <Input {...a} type="date" value={form.date_to} onChange={(e) => setForm({ ...form, date_to: e.target.value })} />
          )}
        </Field>
        <Field id="inv-currency" label="Currency">
          {(a) => (
            <Input
              {...a}
              value={form.currency}
              maxLength={3}
              placeholder="EUR"
              onChange={(e) => setForm({ ...form, currency: e.target.value.toUpperCase() })}
            />
          )}
        </Field>
        <Field id="inv-status" label="Document status">
          {(a) => (
            <Select {...a} value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              <option value="">Any</option>
              {STATUSES.map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field id="inv-review" label="Review flag">
          {(a) => (
            <Select
              {...a}
              value={form.requires_review}
              onChange={(e) => setForm({ ...form, requires_review: e.target.value })}
            >
              <option value="">Any</option>
              <option value="true">Needs review</option>
              <option value="false">No review needed</option>
            </Select>
          )}
        </Field>
        <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-3">
          <Button type="submit" disabled={!!rangeError}>
            <SearchIcon aria-hidden="true" /> Apply filters
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              const cleared = Object.fromEntries(Object.keys(form).map((k) => [k, ""])) as typeof form;
              setForm(cleared);
              setParams({ ...cleared, page: null });
            }}
          >
            Clear
          </Button>
        </div>
      </form>

      {results.error && <ErrorState error={results.error} onRetry={results.reload} />}
      {!results.data && !results.error && <Loading label="Searching" />}
      {results.data && results.data.total === 0 && <Empty>No invoices match these filters.</Empty>}
      {results.data && results.data.total > 0 && (
        <>
          <Table caption="Invoice search results">
            <thead>
              <tr>
                <Th>Invoice</Th>
                <Th>Date</Th>
                <Th>Supplier</Th>
                <Th>Customer</Th>
                <Th className="text-right">Total</Th>
                <Th>Document</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {results.data.items.map((inv) => (
                <Tr key={inv.id}>
                  <Td>
                    <Link href={`/review?invoice=${inv.id}`} className="text-primary hover:underline">
                      {inv.invoice_number ?? "(no number)"}
                    </Link>
                  </Td>
                  <Td className="whitespace-nowrap tabular-nums">{inv.invoice_date ?? "—"}</Td>
                  <Td className="max-w-48 truncate">{inv.supplier_name ?? "—"}</Td>
                  <Td className="max-w-48 truncate">{inv.customer_name ?? "—"}</Td>
                  <Td className="text-right whitespace-nowrap tabular-nums">{formatAmount(inv.total, inv.currency)}</Td>
                  <Td className="max-w-56">
                    <Link href={`/documents/${inv.document_id}`} className="block truncate hover:underline">
                      {inv.document_name}
                    </Link>
                    <span className="text-xs text-muted-foreground">{sourceRef(inv)}</span>
                  </Td>
                  <Td>
                    <StatusBadge status={inv.requires_review ? "requires_review" : inv.document_status} />
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination
            page={page}
            pageSize={INVOICE_PAGE_SIZE}
            total={results.data.total}
            onPage={(p) => setParams({ page: String(p) })}
          />
        </>
      )}
    </div>
  );
}

function SemanticSearch() {
  const [params, setParams] = useUrlParams();
  const q = params.get("sq") ?? "";
  const k = params.get("k") ?? "10";
  const minScore = params.get("min_score") ?? "";
  const res = useApi<SemanticSearchOut>(q ? `/api/v1/search/semantic${qs({ q, k, min_score: minScore })}` : null);
  return (
    <div>
      <SearchBox
        id="semantic-q"
        label="Describe what you are looking for"
        hint="Finds passages by meaning, not exact words"
        initial={q}
        minLength={2}
        maxLength={1000}
        onSubmit={(v) => setParams({ sq: v })}
      >
        <Field id="semantic-k" label="Results" className="w-24">
          {(a) => (
            <Select {...a} value={k} onChange={(e) => setParams({ k: e.target.value })}>
              {["5", "10", "20", "50"].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field id="semantic-min" label="Minimum score" className="w-32">
          {(a) => (
            <Select {...a} value={minScore} onChange={(e) => setParams({ min_score: e.target.value })}>
              <option value="">None</option>
              {["0.2", "0.3", "0.4", "0.5"].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </SearchBox>
      {!q && <Empty>Enter a description to search document passages by meaning.</Empty>}
      {res.error && <ErrorState error={res.error} onRetry={res.reload} />}
      {q && res.loading && !res.data && <Loading label="Searching" />}
      {res.data && res.data.results.length === 0 && <Empty>No passages scored above the minimum.</Empty>}
      {res.data && res.data.results.length > 0 && (
        <>
          <p className="mb-2 text-xs text-muted-foreground" role="status">
            {res.data.results.length} passage{res.data.results.length === 1 ? "" : "s"}, ranked by cosine similarity (
            {res.data.model})
          </p>
          <ol className="divide-y rounded-md border" aria-label="Semantic results">
            {res.data.results.map((h) => (
              <li key={`${h.document_id}-${h.page_number}-${h.chunk_index}`} className="space-y-1 px-3 py-2">
                <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                  <span className="w-12 font-mono text-xs tabular-nums">{h.score.toFixed(3)}</span>
                  <Link href={`/documents/${h.document_id}?tab=pages`} className="font-medium text-primary hover:underline">
                    {h.document_name}
                  </Link>
                  <span className="text-xs text-muted-foreground">
                    page {h.page_number} · passage {h.chunk_index + 1}
                  </span>
                </div>
                <p className="line-clamp-3 text-sm text-foreground/90">{h.content}</p>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
