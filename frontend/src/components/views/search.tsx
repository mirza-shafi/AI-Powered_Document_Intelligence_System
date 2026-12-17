"use client";

import { ArrowRight, FileSearch, FilterX, Search as SearchIcon, SearchX, Sparkles } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { StatusBadge } from "@/components/ui/badges";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  EmptyState,
  ErrorState,
  Skeleton,
  PageHeader,
  Pagination,
  Table,
  TableSkeleton,
  Tabs,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { Field, Input, SearchInput, Select } from "@/components/ui/form";
import { FILE_TYPES, STATUSES } from "@/components/views/documents-list";
import { useApi } from "@/hooks/use-api";
import { pageParam, useOptimisticParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type InvoiceSearchItem, type Page, type SemanticSearchOut, type TextHit } from "@/lib/api/client";
import { formatAmount, sourceRef } from "@/lib/format";

const TEXT_PAGE_SIZE = 20;
const INVOICE_PAGE_SIZE = 25;

export function SearchView() {
  const [params, setParams] = useUrlParams();
  const [tab, setTab] = useOptimisticParam(params.get("tab") ?? "text");
  return (
    <div className="mx-auto max-w-[1400px]">
      <PageHeader
        title="Search"
        description="Find text across every processed page, filter extracted invoices, or search passages by meaning."
      />
      <div className="rounded-lg border bg-card p-4 shadow-card sm:p-5">
        <Tabs
          label="Search mode"
          value={tab}
          // Each mode keeps its own query parameters; switching resets the page.
          onChange={(t) => {
            setTab(t);
            setParams({ tab: t === "text" ? null : t, page: null });
          }}
          tabs={[
            { id: "text", label: "Keyword", content: <TextSearch /> },
            { id: "invoices", label: "Invoice fields", content: <InvoiceSearch /> },
            { id: "semantic", label: "Semantic", content: <SemanticSearch /> },
          ]}
        />
      </div>
    </div>
  );
}

/** Highlights arrive as structured segments and render as <mark>; document text is never parsed as HTML. */
export function Snippet({ parts }: { parts: TextHit["snippet"] }) {
  return (
    <p className="text-[13px] break-words text-secondary-foreground">
      {parts.map((p, i) =>
        p.highlight ? (
          <mark key={i} className="rounded-sm bg-warning-background px-0.5 font-semibold text-foreground ring-1 ring-warning/30">
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </p>
  );
}

/** Opens the document with the viewer at the matching page. */
function docHref(documentId: string, page?: number | null) {
  return `/documents/${documentId}${page && page > 1 ? `?page=${page}` : ""}`;
}

function SearchBox({
  id,
  label,
  initial,
  minLength,
  maxLength,
  onSubmit,
  onClear,
  hint,
  placeholder,
  children,
  busy,
}: {
  id: string;
  /** A search for the submitted query is in flight. */
  busy?: boolean;
  label: string;
  initial: string;
  minLength: number;
  maxLength: number;
  onSubmit: (q: string) => void;
  onClear: () => void;
  hint?: string;
  placeholder?: string;
  children?: React.ReactNode;
}) {
  const [q, setQ] = useState(initial);
  return (
    <form
      role="search"
      aria-label={`Search by ${label.toLowerCase()}`}
      className="mb-5"
      onSubmit={(e) => {
        e.preventDefault();
        const t = q.trim();
        if (t.length >= minLength) onSubmit(t);
      }}
    >
      <div className="flex flex-wrap items-end gap-3">
        <Field id={id} label={label} className="min-w-64 flex-1">
          {(a) => (
            <SearchInput
              {...a}
              aria-describedby={hint ? `${id}-hint` : undefined}
              value={q}
              maxLength={maxLength}
              placeholder={placeholder}
              onChange={setQ}
              onClear={onClear}
            />
          )}
        </Field>
        {children}
        <Button type="submit" variant="primary" disabled={q.trim().length < minLength} loading={busy} loadingText="Searching…">
          <SearchIcon aria-hidden="true" /> Search
        </Button>
      </div>
      {hint && (
        <p id={`${id}-hint`} className="mt-1.5 text-xs text-muted-foreground">
          {hint}
        </p>
      )}
    </form>
  );
}

function ViewDocument({ href }: { href: string }) {
  return (
    <Link href={href} className={buttonVariants({ size: "sm", variant: "ghost" })}>
      View document <ArrowRight aria-hidden="true" />
    </Link>
  );
}

function TextSearch() {
  const [params, setParams] = useUrlParams();
  const q = params.get("q") ?? "";
  const fileType = params.get("file_type") ?? "";
  const page = pageParam(params);
  const hits = useApi<Page<TextHit>>(q ? `/api/v1/search/text${qs({ q, file_type: fileType, page, page_size: TEXT_PAGE_SIZE })}` : null);
  return (
    <div>
      <SearchBox
        id="text-q"
        label="Words or phrase"
        hint='Supports "quoted phrases", OR, and -excluded words'
        placeholder="e.g. freight charges"
        initial={q}
        busy={!!q && hits.loading}
        minLength={1}
        maxLength={500}
        onSubmit={(v) => setParams({ q: v, page: null })}
        onClear={() => setParams({ q: null, page: null })}
      >
        <Field id="text-type" label="File type" className="w-36">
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
      {!q && (
        <EmptyState icon={FileSearch} title="Search extracted text">
          Enter words to search the text of every processed page, including OCR results.
        </EmptyState>
      )}
      {hits.error && <ErrorState error={hits.error} onRetry={hits.reload} />}
      {q && hits.loading && !hits.data && <ResultSkeleton label="Searching pages" />}
      {hits.data && hits.data.total === 0 && (
        <EmptyState icon={SearchX} title="No matches">
          No pages contain “{q}”{fileType ? ` in ${fileType.toUpperCase()} files` : ""}.
        </EmptyState>
      )}
      {hits.data && hits.data.total > 0 && (
        <>
          <p className="mb-2 text-xs text-muted-foreground" role="status">
            {hits.data.total} matching page{hits.data.total === 1 ? "" : "s"}
          </p>
          <ol className="divide-y rounded-lg border" aria-label="Keyword results">
            {hits.data.items.map((h) => (
              <li key={`${h.document_id}-${h.page_number}`} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <Link href={docHref(h.document_id, h.page_number)} className="font-semibold text-foreground hover:text-button-primary hover:underline">
                      {h.document_name}
                    </Link>
                    <span className="text-xs text-muted-foreground">
                      {h.sheet_name ? `sheet ${h.sheet_name}` : `page ${h.page_number}`} · {h.file_type.toUpperCase()} · rank {h.rank.toFixed(3)}
                    </span>
                  </div>
                  <Snippet parts={h.snippet} />
                </div>
                <ViewDocument href={docHref(h.document_id, h.page_number)} />
              </li>
            ))}
          </ol>
          <Pagination page={page} pageSize={TEXT_PAGE_SIZE} total={hits.data.total} onPage={(p) => setParams({ page: String(p) })} />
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
const INVOICE_KEYS = [
  "invoice_number",
  "supplier",
  "customer",
  "document_name",
  "date_from",
  "date_to",
  "currency",
  "status",
  "requires_review",
] as const;
type InvoiceForm = Record<(typeof INVOICE_KEYS)[number], string>;

function InvoiceSearch() {
  const [params, setParams] = useUrlParams();
  const page = pageParam(params);
  const read = (): InvoiceForm => Object.fromEntries(INVOICE_KEYS.map((k) => [k, params.get(k) ?? ""])) as InvoiceForm;
  const [form, setForm] = useState<InvoiceForm>(read);
  const applied = read();
  const anyApplied = INVOICE_KEYS.some((k) => applied[k]);
  const rangeError = form.date_from && form.date_to && form.date_from > form.date_to ? "The start date is after the end date" : "";
  const results = useApi<Page<InvoiceSearchItem>>(`/api/v1/search/invoices${qs({ ...applied, page, page_size: INVOICE_PAGE_SIZE })}`);

  return (
    <div>
      <form
        role="search"
        aria-label="Invoice filters"
        className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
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
          {(a) => <Input {...a} type="date" value={form.date_from} onChange={(e) => setForm({ ...form, date_from: e.target.value })} />}
        </Field>
        <Field id="inv-date-to" label="Date to" error={rangeError || undefined}>
          {(a) => <Input {...a} type="date" value={form.date_to} onChange={(e) => setForm({ ...form, date_to: e.target.value })} />}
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
            <Select {...a} value={form.requires_review} onChange={(e) => setForm({ ...form, requires_review: e.target.value })}>
              <option value="">Any</option>
              <option value="true">Needs review</option>
              <option value="false">No review needed</option>
            </Select>
          )}
        </Field>
        <div className="flex flex-wrap items-end gap-2 sm:col-span-2 lg:col-span-3">
          <Button type="submit" variant="primary" disabled={!!rangeError} loading={results.loading} loadingText="Searching…">
            <SearchIcon aria-hidden="true" /> Apply filters
          </Button>
          <Button
            type="button"
            disabled={!anyApplied && !INVOICE_KEYS.some((k) => form[k])}
            onClick={() => {
              const cleared = Object.fromEntries(INVOICE_KEYS.map((k) => [k, ""])) as InvoiceForm;
              setForm(cleared);
              setParams({ ...cleared, page: null });
            }}
          >
            <FilterX aria-hidden="true" /> Reset filters
          </Button>
        </div>
      </form>

      {results.error && <ErrorState error={results.error} onRetry={results.reload} />}
      {!results.data && !results.error && <TableSkeleton cols={6} label="Searching" />}
      {results.data && results.data.total === 0 && (
        <EmptyState icon={SearchX} title="No invoices match these filters.">
          Loosen a filter or reset them all.
        </EmptyState>
      )}
      {results.data && results.data.total > 0 && (
        <>
          <p className="mb-2 text-xs text-muted-foreground" role="status">
            {results.data.total} invoice{results.data.total === 1 ? "" : "s"}
          </p>
          <Table caption="Invoice search results">
            <thead>
              <tr>
                <Th>Invoice</Th>
                <Th>Date</Th>
                <Th>Supplier</Th>
                <Th className="hidden lg:table-cell">Customer</Th>
                <Th className="text-right">Total</Th>
                <Th>Document</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {results.data.items.map((inv) => (
                <Tr key={inv.id}>
                  <Td>
                    <Link href={`/review?invoice=${inv.id}`} className="font-semibold text-button-primary hover:underline">
                      {inv.invoice_number ?? "(no number)"}
                    </Link>
                  </Td>
                  <Td className="whitespace-nowrap tabular-nums">{inv.invoice_date ?? "—"}</Td>
                  <Td className="max-w-48 truncate">{inv.supplier_name ?? "—"}</Td>
                  <Td className="hidden max-w-48 truncate lg:table-cell">{inv.customer_name ?? "—"}</Td>
                  <Td className="text-right whitespace-nowrap tabular-nums">{formatAmount(inv.total, inv.currency)}</Td>
                  <Td className="max-w-56">
                    <Link href={docHref(inv.document_id, inv.page_start)} className="block truncate hover:text-button-primary hover:underline">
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
          <Pagination page={page} pageSize={INVOICE_PAGE_SIZE} total={results.data.total} onPage={(p) => setParams({ page: String(p) })} />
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
        placeholder="e.g. transport of goods by truck"
        initial={q}
        busy={!!q && res.loading}
        minLength={2}
        maxLength={1000}
        onSubmit={(v) => setParams({ sq: v })}
        onClear={() => setParams({ sq: null })}
      >
        <Field id="semantic-k" label="Results" className="w-24">
          {(a) => (
            <Select {...a} value={k} onChange={(e) => setParams({ k: e.target.value === "10" ? null : e.target.value })}>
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
      {!q && (
        <EmptyState icon={Sparkles} title="Search by meaning">
          Describe what you need in your own words. Passages are ranked by similarity to your description.
        </EmptyState>
      )}
      {res.error && <ErrorState error={res.error} onRetry={res.reload} />}
      {q && res.loading && !res.data && <ResultSkeleton label="Searching passages" />}
      {res.data && res.data.results.length === 0 && (
        <EmptyState icon={SearchX} title="No passages found">
          No passage scored above the minimum. Lower the minimum score or rephrase.
        </EmptyState>
      )}
      {res.data && res.data.results.length > 0 && (
        <>
          <p className="mb-2 text-xs text-muted-foreground" role="status">
            {res.data.results.length} passage{res.data.results.length === 1 ? "" : "s"}, ranked by cosine similarity ({res.data.model})
          </p>
          <ol className="divide-y rounded-lg border" aria-label="Semantic results">
            {res.data.results.map((h) => (
              <li key={`${h.document_id}-${h.page_number}-${h.chunk_index}`} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className="rounded-sm bg-table-header px-1.5 font-mono text-xs tabular-nums" title="Similarity score">
                      {h.score.toFixed(3)}
                    </span>
                    <Link href={docHref(h.document_id, h.page_number)} className="font-semibold text-foreground hover:text-button-primary hover:underline">
                      {h.document_name}
                    </Link>
                    <span className="text-xs text-muted-foreground">
                      page {h.page_number} · passage {h.chunk_index + 1}
                    </span>
                  </div>
                  <p className="line-clamp-3 text-[13px] text-secondary-foreground">{h.content}</p>
                </div>
                <ViewDocument href={docHref(h.document_id, h.page_number)} />
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

/** Placeholder cards shaped like search hits while the first response is pending. */
function ResultSkeleton({ label }: { label: string }) {
  return (
    <div role="status" className="space-y-3">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: 3 }, (_, i) => (
        <div key={i} className="rounded-lg border bg-card p-4">
          <Skeleton className="h-3.5 w-1/3" />
          <Skeleton className="mt-3 h-3 w-full" />
          <Skeleton className="mt-2 h-3 w-4/5" />
        </div>
      ))}
    </div>
  );
}
