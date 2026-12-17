"use client";

import { Download, ExternalLink, Eye, FileText, FilterX, GitCompare, RefreshCw, RotateCw, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { canReprocess, fileUrl, useDocumentActions } from "@/components/document-actions";
import { StatusBadge } from "@/components/ui/badges";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  EmptyState,
  ErrorState,
  FilterBar,
  PageHeader,
  Pagination,
  Table,
  TableSkeleton,
  Td,
  Th,
  Tr,
} from "@/components/ui/data";
import { Field, SearchInput, Select } from "@/components/ui/form";
import { Menu, RowActions } from "@/components/ui/overlay";
import { useApi, useDebounced } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type DocumentSummary, type Page } from "@/lib/api/client";
import { formatBytes, formatShortDate } from "@/lib/format";
import { isPlainRowClick } from "@/lib/utils";

const PAGE_SIZE = 25;
export const STATUSES = [
  ["queued", "Queued"],
  ["processing", "Processing"],
  ["completed", "Completed"],
  ["requires_review", "Needs review"],
  ["failed", "Failed"],
] as const;
export const FILE_TYPES = ["pdf", "jpg", "png", "tiff", "xlsx", "xls", "csv"] as const;

export function DocumentsListView() {
  const router = useRouter();
  const [params, setParams] = useUrlParams();
  const status = params.get("status") ?? "";
  const fileType = params.get("file_type") ?? "";
  const page = pageParam(params);
  const urlName = params.get("filename") ?? "";
  const [name, setName] = useState(urlName);
  const typed = name.trim();
  const filename = useDebounced(typed);
  useEffect(() => {
    // Only write once the debounce has caught up with the input, so clearing or resetting the box
    // does not push the stale debounced value back into the URL.
    if (filename === typed && filename !== urlName) setParams({ filename, page: null });
  }, [filename, typed, urlName, setParams]);

  const path = `/api/v1/documents${qs({ status, file_type: fileType, filename: urlName, page, page_size: PAGE_SIZE })}`;
  const docs = useApi<Page<DocumentSummary>>(path, {
    pollMs: 5000,
    keepPolling: (p) => p.items.some((d) => d.status === "queued" || d.status === "processing"),
  });
  const actions = useDocumentActions(docs.reload);
  const filtered = Boolean(status || fileType || urlName);

  return (
    <div className="mx-auto max-w-[1600px]">
      <PageHeader
        title="Documents"
        description="Every uploaded file with its processing status. Open a document to review its extracted data."
        actions={
          <>
            <Button loading={docs.loading} loadingText="Refreshing…" onClick={docs.reload}>
              <RefreshCw aria-hidden="true" /> Refresh
            </Button>
            <Link href="/upload" className={buttonVariants({ variant: "primary" })}>
              <Upload aria-hidden="true" /> Upload Documents
            </Link>
          </>
        }
      />

      <form role="search" aria-label="Filter documents" onSubmit={(e) => e.preventDefault()}>
        <FilterBar>
          <Field id="f-name" label="Search by file name" className="w-full sm:w-72">
            {(a) => (
              <SearchInput
                {...a}
                value={name}
                onChange={setName}
                onClear={() => setParams({ filename: null, page: null })}
                placeholder="e.g. invoice_march"
                maxLength={255}
              />
            )}
          </Field>
          <Field id="f-status" label="Status" className="w-[calc(50%-6px)] sm:w-44">
            {(a) => (
              <Select {...a} value={status} onChange={(e) => setParams({ status: e.target.value, page: null })}>
                <option value="">All statuses</option>
                {STATUSES.map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field id="f-type" label="File type" className="w-[calc(50%-6px)] sm:w-36">
            {(a) => (
              <Select {...a} value={fileType} onChange={(e) => setParams({ file_type: e.target.value, page: null })}>
                <option value="">All types</option>
                {FILE_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t.toUpperCase()}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Button
            type="button"
            variant="ghost"
            disabled={!filtered}
            onClick={() => {
              setName("");
              setParams({ status: null, file_type: null, filename: null, page: null });
            }}
          >
            <FilterX aria-hidden="true" /> Reset filters
          </Button>
        </FilterBar>
      </form>

      {docs.error && <ErrorState error={docs.error} onRetry={docs.reload} />}
      {!docs.data && !docs.error && <TableSkeleton cols={6} label="Loading documents" />}
      {docs.data && docs.data.total === 0 && (
        filtered ? (
          <EmptyState icon={FilterX} title="No documents match these filters">
            Try a different name or clear the filters.
          </EmptyState>
        ) : (
          <EmptyState
            icon={FileText}
            title="No documents yet"
            action={
              <Link href="/upload" className={buttonVariants({ variant: "primary" })}>
                <Upload aria-hidden="true" /> Upload Documents
              </Link>
            }
          >
            Upload PDFs, images or spreadsheets to start extracting invoices.
          </EmptyState>
        )
      )}
      {docs.data && docs.data.total > 0 && (
        <>
          <Table caption="Documents">
            <thead>
              <tr>
                <Th>Document</Th>
                <Th>Type</Th>
                <Th>Status</Th>
                <Th className="text-right">Pages</Th>
                <Th className="hidden text-right md:table-cell">Size</Th>
                <Th className="hidden lg:table-cell">Uploaded</Th>
                <Th className="hidden xl:table-cell">Last updated</Th>
                <Th className="w-12">
                  <span className="sr-only">Actions</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {docs.data.items.map((d) => (
                <Tr
                  key={d.id}
                  className="cursor-pointer"
                  onClick={(e) => {
                    // Mouse convenience; the name link and the action menu are the keyboard paths.
                    if (isPlainRowClick(e)) router.push(`/documents/${d.id}`);
                  }}
                >
                  <Td className="max-w-80">
                    <Link
                      href={`/documents/${d.id}`}
                      className="block truncate font-medium text-foreground hover:text-button-primary hover:underline"
                      title={d.original_filename}
                    >
                      {d.original_filename}
                    </Link>
                    {d.error_message ? (
                      <p className="truncate text-xs text-error-foreground" title={d.error_message}>
                        {d.error_message}
                      </p>
                    ) : d.duplicate_of_document_id ? (
                      <p className="text-xs text-muted-foreground">Same file was uploaded before</p>
                    ) : null}
                  </Td>
                  <Td className="text-xs font-medium text-secondary-foreground uppercase">{d.file_type}</Td>
                  <Td>
                    <StatusBadge status={d.status} />
                  </Td>
                  <Td className="text-right tabular-nums">{d.page_count ?? "—"}</Td>
                  <Td className="hidden text-right whitespace-nowrap tabular-nums md:table-cell">{formatBytes(d.size_bytes)}</Td>
                  <Td className="hidden whitespace-nowrap text-muted-foreground lg:table-cell">{formatShortDate(d.created_at)}</Td>
                  <Td className="hidden whitespace-nowrap text-muted-foreground xl:table-cell">{formatShortDate(d.updated_at)}</Td>
                  <Td>
                    <RowActions label={`Actions for ${d.original_filename}`}>
                      <Menu.LinkItem icon={Eye} href={`/documents/${d.id}`}>
                        View details
                      </Menu.LinkItem>
                      <Menu.LinkItem icon={ExternalLink} href={fileUrl(d.id)} external>
                        Preview in new tab
                      </Menu.LinkItem>
                      <Menu.Item icon={Download} onClick={() => void actions.download(d)}>
                        Download original
                      </Menu.Item>
                      <Menu.LinkItem icon={GitCompare} href={`/verification?left=${d.id}`}>
                        Cross-verify
                      </Menu.LinkItem>
                      <Menu.Separator />
                      <Menu.Item
                        icon={RotateCw}
                        disabled={!canReprocess(d.status) || actions.busy === d.id}
                        onClick={() => void actions.reprocess(d)}
                      >
                        Retry processing
                      </Menu.Item>
                    </RowActions>
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination page={page} pageSize={PAGE_SIZE} total={docs.data.total} onPage={(p) => setParams({ page: String(p) })} />
        </>
      )}
      {actions.dialog}
    </div>
  );
}
