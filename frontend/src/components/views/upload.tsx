"use client";

import { FileUp, Upload as UploadIcon, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { Badge, StatusBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import { ErrorState, LiveStatus, PageHeader, Progress, Section, Table, Td, Th, Tr } from "@/components/ui/data";
import { useApi } from "@/hooks/use-api";
import { ApiError, uploadDocuments, type DocumentStatusOut, type UploadItem } from "@/lib/api/client";
import { formatBytes, humanize } from "@/lib/format";

// Mirrors the server's allowlist for early feedback only; the server validates every file again.
export const ACCEPTED = [".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"];
const ACTIVE = new Set(["queued", "processing"]);

function extOf(name: string): string {
  const i = name.lastIndexOf(".");
  return i >= 0 ? name.slice(i).toLowerCase() : "";
}

export function UploadView({ upload = uploadDocuments }: { upload?: typeof uploadDocuments }) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [sending, setSending] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<ApiError>();
  const [results, setResults] = useState<UploadItem[]>([]);
  const [states, setStates] = useState<Record<string, string>>({});
  const onStatus = useCallback((id: string, st: string) => {
    setStates((prev) => (prev[id] === st ? prev : { ...prev, [id]: st }));
  }, []);
  const tracked = Object.values(states);
  const running = tracked.filter((st) => ACTIVE.has(st)).length;
  const summary = tracked.length
    ? running
      ? `${running} of ${tracked.length} uploaded documents still processing`
      : `All ${tracked.length} uploaded documents finished processing`
    : "";

  function add(list: FileList | null) {
    if (!list) return;
    const incoming = Array.from(list);
    setFiles((prev) => {
      const seen = new Set(prev.map((f) => `${f.name}:${f.size}:${f.lastModified}`));
      return [...prev, ...incoming.filter((f) => !seen.has(`${f.name}:${f.size}:${f.lastModified}`))];
    });
  }

  async function submit() {
    if (files.length === 0 || sending) return;
    setSending(true);
    setError(undefined);
    setProgress(0);
    try {
      const res = await upload(files, setProgress);
      setResults((prev) => [...res.items, ...prev]);
      setFiles([]);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e);
        // UPLOAD_REJECTED carries one entry per file with its reason.
        if (e.code === "UPLOAD_REJECTED") {
          const rejected = e.details.map(
            (d) =>
              ({
                filename: String(d.filename ?? ""),
                accepted: false,
                error: { code: String(d.code ?? ""), message: String(d.message ?? "") },
              }) as UploadItem,
          );
          setResults((prev) => [...rejected, ...prev]);
          setFiles([]);
        }
      } else setError(new ApiError(0, "UNKNOWN", "Upload failed"));
    } finally {
      setSending(false);
    }
  }

  const unsupported = files.filter((f) => !ACCEPTED.includes(extOf(f.name)));
  const totalBytes = files.reduce((n, f) => n + f.size, 0);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Upload"
        description="PDF, JPG, PNG, TIFF, XLSX, XLS or CSV. Files are checked, stored and processed in the background."
      />

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          add(e.dataTransfer.files);
        }}
        className={
          "flex flex-col items-center justify-center gap-2 rounded-md border border-dashed px-4 py-8 text-center text-sm " +
          (dragging ? "border-primary bg-blue-50" : "bg-muted/30")
        }
      >
        <FileUp className="size-6 text-muted-foreground" aria-hidden="true" />
        <p>
          Drag files here, or{" "}
          <label htmlFor={inputId} className="cursor-pointer text-primary underline-offset-2 hover:underline">
            choose files
          </label>
        </p>
        <p className="text-xs text-muted-foreground">Several files can be uploaded at once.</p>
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          multiple
          accept={ACCEPTED.join(",")}
          className="sr-only"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {files.length > 0 && (
        <Section title={`Selected (${files.length}, ${formatBytes(totalBytes)})`}>
          <ul className="divide-y rounded-md border text-sm">
            {files.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-2 px-3 py-1.5">
                <span className="truncate">
                  {f.name} <span className="text-xs text-muted-foreground">({formatBytes(f.size)})</span>
                  {!ACCEPTED.includes(extOf(f.name)) && (
                    <span className="ml-2 text-xs text-destructive">Unsupported type, will be rejected</span>
                  )}
                </span>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  aria-label={`Remove ${f.name}`}
                  disabled={sending}
                  onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                >
                  <X aria-hidden="true" />
                </Button>
              </li>
            ))}
          </ul>
          <div className="flex items-center gap-3">
            <Button onClick={() => void submit()} disabled={sending || files.length === unsupported.length}>
              <UploadIcon aria-hidden="true" /> {sending ? "Uploading…" : `Upload ${files.length} file(s)`}
            </Button>
            {sending && (
              <div className="w-48">
                <Progress value={progress * 100} label="Upload progress" />
              </div>
            )}
          </div>
        </Section>
      )}

      {error && <ErrorState error={error} />}

      {results.length > 0 && (
        <Section title="Uploaded">
          <LiveStatus message={summary} />
          <Table caption="Upload results">
            <thead>
              <tr>
                <Th>File</Th>
                <Th>Result</Th>
                <Th>Processing</Th>
                <Th className="w-48">Progress</Th>
              </tr>
            </thead>
            <tbody>
              {results.map((r, i) => (
                <ResultRow key={r.document_id ?? `rejected-${i}-${r.filename}`} item={r} onStatus={onStatus} />
              ))}
            </tbody>
          </Table>
        </Section>
      )}
    </div>
  );
}

function ResultRow({ item, onStatus }: { item: UploadItem; onStatus: (id: string, status: string) => void }) {
  const status = useApi<DocumentStatusOut>(item.accepted ? `/api/v1/documents/${item.document_id}/status` : null, {
    pollMs: 1500,
    keepPolling: (s) => ACTIVE.has(s.status),
  });
  const current = status.data?.status;
  useEffect(() => {
    if (item.document_id && current) onStatus(item.document_id, current);
  }, [item.document_id, current, onStatus]);
  if (!item.accepted) {
    return (
      <Tr>
        <Td className="max-w-72 truncate">{item.filename}</Td>
        <Td colSpan={3}>
          <Badge tone="danger" icon={X}>
            Rejected
          </Badge>{" "}
          <span className="text-sm">{item.error?.message}</span>{" "}
          <span className="font-mono text-xs text-muted-foreground">{item.error?.code}</span>
        </Td>
      </Tr>
    );
  }
  const s = status.data;
  return (
    <Tr>
      <Td className="max-w-72 truncate">
        <Link href={`/documents/${item.document_id}`} className="text-primary hover:underline">
          {item.filename}
        </Link>
        {item.duplicate_of_document_id && (
          <span className="ml-1 text-xs text-muted-foreground">(same file uploaded before)</span>
        )}
      </Td>
      <Td>
        <Badge tone="success">Accepted</Badge>
      </Td>
      <Td>
        <StatusBadge status={s?.status ?? item.status ?? "queued"} />{" "}
        <span className="text-xs text-muted-foreground">{s && ACTIVE.has(s.status) ? humanize(s.stage) : ""}</span>
        {s?.job?.error_message && <p className="text-xs text-muted-foreground">{s.job.error_message}</p>}
      </Td>
      <Td>
        <Progress value={s?.progress_pct ?? 0} label={`Processing progress for ${item.filename}`} />
      </Td>
    </Tr>
  );
}
