"use client";

import { AlertTriangle, Ban, CheckCircle2, FileUp, FolderOpen, RotateCw, Trash2, Upload as UploadIcon, X, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { Badge, StatusBadge } from "@/components/ui/badges";
import { Button } from "@/components/ui/button";
import { ErrorState, LiveStatus, PageHeader, Progress, Section, Table, Td, Th, Tr } from "@/components/ui/data";
import { IconButton } from "@/components/ui/overlay";
import { useToast } from "@/components/ui/toast";
import { useApi } from "@/hooks/use-api";
import { ApiError, uploadDocuments, type DocumentStatusOut, type UploadItem } from "@/lib/api/client";
import { formatBytes, formatStage } from "@/lib/format";
import { cn } from "@/lib/utils";

// Mirrors the server's allowlist for early feedback only; the server validates every file again
// (extension, MIME type and magic bytes).
export const ACCEPTED = [".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"];
// The API's defaults (MAX_UPLOAD_MB=100, MAX_FILES_PER_UPLOAD=20). A deployment can change them,
// so they only produce warnings here; the server's answer is what counts.
const DEFAULT_MAX_MB = 100;
const DEFAULT_MAX_FILES = 20;
const ACTIVE = new Set(["queued", "processing"]);
/** Per-file status poll; useApi pauses it while the tab is hidden. */
const STATUS_POLL_MS = 3000;

function extOf(name: string): string {
  const i = name.lastIndexOf(".");
  return i >= 0 ? name.slice(i).toLowerCase() : "";
}
const keyOf = (f: File) => `${f.name}:${f.size}:${f.lastModified}`;

type Check = { state: "ready" | "warning" | "invalid"; message: string };
function check(f: File): Check {
  if (!ACCEPTED.includes(extOf(f.name))) return { state: "invalid", message: "Unsupported file type" };
  if (f.size === 0) return { state: "invalid", message: "File is empty" };
  if (f.size > DEFAULT_MAX_MB * 1024 * 1024)
    return { state: "warning", message: `Larger than the ${DEFAULT_MAX_MB} MB default limit; the server may reject it` };
  return { state: "ready", message: "Ready" };
}

export function UploadView({
  upload = uploadDocuments,
  statusPollMs = STATUS_POLL_MS,
}: {
  upload?: typeof uploadDocuments;
  statusPollMs?: number;
}) {
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [sending, setSending] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<ApiError>();
  const [notice, setNotice] = useState("");
  const [results, setResults] = useState<UploadItem[]>([]);
  const [states, setStates] = useState<Record<string, string>>({});
  const [cancelled, setCancelled] = useState(false);
  const sendingRef = useRef(false);
  const abortRef = useRef<AbortController | null>(null);
  // Leaving the page while a request is still sending stops it instead of uploading in the background.
  useEffect(() => () => abortRef.current?.abort(), []);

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
    if (!list || sendingRef.current) return;
    const incoming = Array.from(list);
    const seen = new Set(files.map(keyOf));
    const fresh = incoming.filter((f) => !seen.has(keyOf(f)));
    const skipped = incoming.length - fresh.length;
    setNotice(skipped ? `${skipped} file${skipped === 1 ? " was" : "s were"} already selected and skipped.` : "");
    setError(undefined);
    setCancelled(false);
    setFiles((prev) => [...prev, ...fresh]);
  }

  const sendable = files.filter((f) => check(f).state !== "invalid");
  const invalidCount = files.length - sendable.length;
  const totalBytes = sendable.reduce((n, f) => n + f.size, 0);

  async function submit() {
    // The ref blocks a second submit even before React re-renders the disabled button.
    if (sendable.length === 0 || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setError(undefined);
    setCancelled(false);
    setProgress(0);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    try {
      const res = await upload(sendable, setProgress, ctrl.signal);
      setResults((prev) => [...res.items, ...prev]);
      setFiles((prev) => prev.filter((f) => check(f).state === "invalid"));
      if (res.accepted) toast.show("success", `${res.accepted} document${res.accepted === 1 ? "" : "s"} uploaded`, "Processing has started.");
      if (res.rejected) toast.show("warning", `${res.rejected} file${res.rejected === 1 ? "" : "s"} rejected`, "See the reasons below.");
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") {
        // Cancelled by the user (or by leaving the page): keep the selection so it can be sent again.
        setCancelled(true);
        return;
      }
      const err = e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Upload failed");
      // UPLOAD_REJECTED carries one entry per file with its reason; nothing else was stored.
      if (err.code === "UPLOAD_REJECTED") {
        const rejected = err.details.map(
          (d) =>
            ({
              filename: String(d.filename ?? ""),
              accepted: false,
              error: { code: String(d.code ?? ""), message: String(d.message ?? "") },
            }) as UploadItem,
        );
        setResults((prev) => [...rejected, ...prev]);
        setFiles((prev) => prev.filter((f) => check(f).state === "invalid"));
        toast.show("error", "Upload rejected", err.message);
      } else {
        // Network or server failure: keep the selection so "Retry upload" resends the same files.
        setError(err);
        toast.show("error", "Upload failed", err.message);
      }
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
      sendingRef.current = false;
      setSending(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title="Upload Documents"
        description="Add invoices as PDFs, images or spreadsheets. Each file is checked, stored and processed in the background."
      />

      <div className="space-y-6">
        <div
          onDragEnter={(e) => {
            e.preventDefault();
            if (!sending) setDragging(true);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = sending ? "none" : "copy";
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            add(e.dataTransfer.files);
          }}
          className={cn(
            "flex flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed bg-card px-6 py-10 text-center transition-colors duration-150",
            dragging ? "border-button-primary bg-warning-background" : "border-input",
          )}
        >
          <span className="flex size-12 items-center justify-center rounded-full bg-table-header text-brand-primary">
            <FileUp className="size-6" aria-hidden="true" />
          </span>
          <div>
            <p className="text-base font-semibold">{dragging ? "Drop files to add them" : "Drag and drop files here"}</p>
            <p className="mt-1 text-sm text-muted-foreground">or choose them from your computer</p>
          </div>
          <Button variant="primary" onClick={() => inputRef.current?.click()} disabled={sending}>
            <FolderOpen aria-hidden="true" /> Browse Files
          </Button>
          <input
            ref={inputRef}
            aria-label="Choose files to upload"
            type="file"
            multiple
            accept={ACCEPTED.join(",")}
            className="sr-only"
            tabIndex={-1}
            onChange={(e) => {
              add(e.target.files);
              e.target.value = "";
            }}
          />
          <dl className="mt-1 grid gap-x-6 gap-y-1 text-xs text-muted-foreground sm:grid-cols-3">
            <div>
              <dt className="inline font-medium text-secondary-foreground">Formats: </dt>
              <dd className="inline">PDF, JPG, PNG, TIFF, XLSX, XLS, CSV</dd>
            </div>
            <div>
              <dt className="inline font-medium text-secondary-foreground">Size: </dt>
              <dd className="inline">up to {DEFAULT_MAX_MB} MB per file (default)</dd>
            </div>
            <div>
              <dt className="inline font-medium text-secondary-foreground">Batch: </dt>
              <dd className="inline">up to {DEFAULT_MAX_FILES} files (default)</dd>
            </div>
          </dl>
        </div>

        {notice && (
          <p role="status" className="flex items-center gap-2 text-sm text-info-foreground">
            <AlertTriangle className="size-4" aria-hidden="true" /> {notice}
          </p>
        )}

        {files.length > 0 && (
          <Section
            title="Selected files"
            description={`${files.length} file${files.length === 1 ? "" : "s"} · ${formatBytes(totalBytes)} to upload`}
            flush
            actions={
              <Button size="sm" variant="ghost" disabled={sending} onClick={() => setFiles([])}>
                <Trash2 aria-hidden="true" /> Clear all
              </Button>
            }
          >
            <Table caption="Selected files" bordered={false}>
              <thead>
                <tr>
                  <Th>File</Th>
                  <Th>Type</Th>
                  <Th className="text-right">Size</Th>
                  <Th>Check</Th>
                  <Th className="w-12">
                    <span className="sr-only">Remove</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {files.map((f) => {
                  const c = check(f);
                  return (
                    <Tr key={keyOf(f)}>
                      <Td className="max-w-80 truncate font-medium" title={f.name}>
                        {f.name}
                      </Td>
                      <Td className="text-xs text-secondary-foreground uppercase">{extOf(f.name).slice(1) || "—"}</Td>
                      <Td className="text-right whitespace-nowrap tabular-nums">{formatBytes(f.size)}</Td>
                      <Td>
                        {c.state === "ready" && (
                          <Badge tone="success" icon={CheckCircle2}>
                            Ready
                          </Badge>
                        )}
                        {c.state === "warning" && (
                          <Badge tone="warning" icon={AlertTriangle}>
                            {c.message}
                          </Badge>
                        )}
                        {c.state === "invalid" && (
                          <Badge tone="danger" icon={XCircle}>
                            {c.message}, will not be sent
                          </Badge>
                        )}
                      </Td>
                      <Td>
                        <IconButton
                          size="icon-sm"
                          label={`Remove ${f.name}`}
                          disabled={sending}
                          onClick={() => setFiles((prev) => prev.filter((x) => keyOf(x) !== keyOf(f)))}
                        >
                          <X aria-hidden="true" />
                        </IconButton>
                      </Td>
                    </Tr>
                  );
                })}
              </tbody>
            </Table>
            <div className="flex flex-wrap items-center gap-3 border-t px-4 py-3 sm:px-5">
              <Button variant="primary" onClick={() => void submit()} loading={sending}
                loadingText="Uploading…"
                disabled={sendable.length === 0}
              >
                {error ? <RotateCw aria-hidden="true" /> : <UploadIcon aria-hidden="true" />}
                {error ? "Retry upload" : `Upload ${sendable.length} file${sendable.length === 1 ? "" : "s"}`}
              </Button>
              {sending && (
                <>
                  <div className="flex w-56 items-center gap-2">
                    <Progress value={progress * 100} label="Upload progress" />
                    <span className="w-9 text-right text-xs tabular-nums">{Math.round(progress * 100)}%</span>
                  </div>
                  {/* Once every byte is sent the server is already storing the files; cancelling then could
                      leave documents the page never hears about, so the button goes away. */}
                  {progress < 1 && (
                    <Button size="sm" variant="ghost" onClick={() => abortRef.current?.abort()}>
                      <X aria-hidden="true" /> Cancel upload
                    </Button>
                  )}
                </>
              )}
              {cancelled && !sending && (
                <p role="status" className="flex items-center gap-1.5 text-xs text-secondary-foreground">
                  <Ban className="size-3.5" aria-hidden="true" /> Upload cancelled. The files are still selected; upload them
                  again when ready.
                </p>
              )}
              {invalidCount > 0 && !sending && (
                <span className="text-xs text-muted-foreground">
                  {invalidCount} unsupported file{invalidCount === 1 ? "" : "s"} will be skipped.
                </span>
              )}
            </div>
          </Section>
        )}

        {error && <ErrorState error={error} />}

        {results.length > 0 && (
          <Section title="Uploaded" description="Status updates live while each document is processed." flush>
            <LiveStatus message={summary} />
            <Table caption="Upload results" bordered={false}>
              <thead>
                <tr>
                  <Th>File</Th>
                  <Th>Upload</Th>
                  <Th>Processing</Th>
                  <Th className="w-48">Progress</Th>
                </tr>
              </thead>
              <tbody>
                {results.map((r, i) => (
                  <ResultRow
                    key={r.document_id ?? `rejected-${i}-${r.filename}`}
                    item={r}
                    onStatus={onStatus}
                    pollMs={statusPollMs}
                  />
                ))}
              </tbody>
            </Table>
          </Section>
        )}
      </div>
    </div>
  );
}

function ResultRow({
  item,
  onStatus,
  pollMs,
}: {
  item: UploadItem;
  onStatus: (id: string, status: string) => void;
  pollMs: number;
}) {
  const status = useApi<DocumentStatusOut>(
    item.accepted && item.document_id ? `/api/v1/documents/${encodeURIComponent(item.document_id)}/status` : null,
    {
      pollMs,
      keepPolling: (s) => ACTIVE.has(s.status),
    },
  );
  const current = status.data?.status;
  useEffect(() => {
    if (item.document_id && current) onStatus(item.document_id, current);
  }, [item.document_id, current, onStatus]);
  if (!item.accepted) {
    return (
      <Tr>
        <Td className="max-w-72 truncate font-medium">{item.filename}</Td>
        <Td colSpan={3}>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="danger" icon={XCircle}>
              Rejected
            </Badge>
            <span className="text-[13px]">{item.error?.message}</span>
            <span className="font-mono text-xs text-muted-foreground">{item.error?.code}</span>
          </div>
        </Td>
      </Tr>
    );
  }
  const s = status.data;
  const st = s?.status ?? item.status ?? "queued";
  return (
    <Tr>
      <Td className="max-w-72">
        <Link
          href={`/documents/${item.document_id}`}
          className="block truncate font-medium text-foreground hover:text-button-primary hover:underline"
        >
          {item.filename}
        </Link>
        {item.duplicate_of_document_id && <p className="text-xs text-muted-foreground">Same file was uploaded before</p>}
      </Td>
      <Td>
        <Badge tone="success" icon={CheckCircle2}>
          Accepted
        </Badge>
      </Td>
      <Td>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge status={st} />
          {s && ACTIVE.has(s.status) && s.stage && <span className="text-xs text-muted-foreground">{formatStage(s.stage)}</span>}
        </div>
        {s?.job?.error_message && <p className="mt-0.5 text-xs text-error-foreground">{s.job.error_message}</p>}
        {status.error && (
          <p role="alert" className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-error-foreground">
            <AlertTriangle className="size-3.5 shrink-0" aria-hidden="true" />
            <span>Status check failed: {status.error.message}</span>
            <button
              type="button"
              onClick={status.reload}
              className="cursor-pointer font-medium underline underline-offset-2 hover:text-foreground"
            >
              Check again
            </button>
          </p>
        )}
      </Td>
      <Td>
        {st === "queued" ? (
          <span className="text-xs text-muted-foreground">Waiting in queue</span>
        ) : (
          <Progress value={s?.progress_pct ?? 0} label={`Processing progress for ${item.filename}`} />
        )}
      </Td>
    </Tr>
  );
}
