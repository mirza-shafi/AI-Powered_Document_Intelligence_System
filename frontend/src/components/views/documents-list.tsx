"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusBadge } from "@/components/ui/badges";
import { Empty, ErrorState, Loading, PageHeader, Pagination, Table, Td, Th, Tr } from "@/components/ui/data";
import { Field, Input, Select } from "@/components/ui/form";
import { useApi, useDebounced } from "@/hooks/use-api";
import { pageParam, useUrlParams } from "@/hooks/use-url-params";
import { qs, type DocumentSummary, type Page } from "@/lib/api/client";
import { formatBytes, formatDateTime } from "@/lib/format";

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
  const [params, setParams] = useUrlParams();
  const status = params.get("status") ?? "";
  const fileType = params.get("file_type") ?? "";
  const page = pageParam(params);
  const [name, setName] = useState(params.get("filename") ?? "");
  const filename = useDebounced(name.trim());
  const urlName = params.get("filename") ?? "";
  useEffect(() => {
    if (filename !== urlName) setParams({ filename, page: null });
  }, [filename, urlName, setParams]);

  const path = `/api/v1/documents${qs({ status, file_type: fileType, filename: urlName, page, page_size: PAGE_SIZE })}`;
  const docs = useApi<Page<DocumentSummary>>(path, {
    pollMs: 5000,
    keepPolling: (p) => p.items.some((d) => d.status === "queued" || d.status === "processing"),
  });

  return (
    <div>
      <PageHeader
        title="Documents"
        description="All uploaded files with their processing status."
        actions={
          <Link
            href="/upload"
            className="inline-flex h-8 items-center rounded-lg bg-primary px-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/80"
          >
            Upload
          </Link>
        }
      />
      <form role="search" className="mb-3 flex flex-wrap items-end gap-3" onSubmit={(e) => e.preventDefault()}>
        <Field id="f-name" label="File name" className="w-64">
          {(a) => <Input {...a} type="search" value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field id="f-status" label="Status" className="w-44">
          {(a) => (
            <Select {...a} value={status} onChange={(e) => setParams({ status: e.target.value, page: null })}>
              <option value="">All</option>
              {STATUSES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field id="f-type" label="File type" className="w-32">
          {(a) => (
            <Select {...a} value={fileType} onChange={(e) => setParams({ file_type: e.target.value, page: null })}>
              <option value="">All</option>
              {FILE_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.toUpperCase()}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </form>

      {docs.error && <ErrorState error={docs.error} onRetry={docs.reload} />}
      {docs.loading && !docs.data && <Loading />}
      {docs.data && docs.data.total === 0 && (
        <Empty>
          {status || fileType || urlName ? "No documents match these filters." : "No documents uploaded yet."}
        </Empty>
      )}
      {docs.data && docs.data.total > 0 && (
        <>
          <Table caption="Documents">
            <thead>
              <tr>
                <Th>File</Th>
                <Th>Type</Th>
                <Th>Status</Th>
                <Th className="text-right">Pages</Th>
                <Th className="text-right">Size</Th>
                <Th>Uploaded</Th>
                <Th>Problem</Th>
              </tr>
            </thead>
            <tbody>
              {docs.data.items.map((d) => (
                <Tr key={d.id}>
                  <Td className="max-w-72 truncate">
                    <Link href={`/documents/${d.id}`} className="text-primary hover:underline" title={d.original_filename}>
                      {d.original_filename}
                    </Link>
                    {d.duplicate_of_document_id && (
                      <span className="ml-1 text-xs text-muted-foreground">(same file uploaded before)</span>
                    )}
                  </Td>
                  <Td className="uppercase text-muted-foreground">{d.file_type}</Td>
                  <Td>
                    <StatusBadge status={d.status} />
                  </Td>
                  <Td className="text-right tabular-nums">{d.page_count ?? "—"}</Td>
                  <Td className="text-right whitespace-nowrap tabular-nums">{formatBytes(d.size_bytes)}</Td>
                  <Td className="whitespace-nowrap text-muted-foreground">{formatDateTime(d.created_at)}</Td>
                  <Td className="max-w-80 truncate text-xs text-muted-foreground" title={d.error_message ?? undefined}>
                    {d.error_message ?? ""}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={docs.data.total}
            onPage={(p) => setParams({ page: String(p) })}
          />
        </>
      )}
    </div>
  );
}
