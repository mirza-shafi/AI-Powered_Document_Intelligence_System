"use client";

import { useCallback, useRef, useState } from "react";

import { ConfirmDialog } from "@/components/ui/data";
import { useToast } from "@/components/ui/toast";
import { api, apiUrl, ApiError, type JobOut } from "@/lib/api/client";

export const ACTIVE_STATUSES = new Set(["queued", "processing"]);
/** The API reprocesses failed and review-pending documents directly; completed ones need force=true. */
export function canReprocess(status: string): boolean {
  return !ACTIVE_STATUSES.has(status);
}

export function fileUrl(documentId: string): string {
  return apiUrl(`/api/v1/documents/${documentId}/file`);
}

/**
 * Download the original. The API is on another origin, where the `download` attribute is
 * ignored, so the file is fetched (CORS allows our origin) and saved from a blob URL.
 */
export async function downloadOriginal(documentId: string, filename: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(fileUrl(documentId), { cache: "no-store" });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "The API could not be reached. Check that the backend is running.");
  }
  if (!res.ok) {
    let message = `Download failed (${res.status})`;
    let code = "HTTP_ERROR";
    try {
      const body = (await res.json()) as { error?: { code: string; message: string } };
      if (body.error) ({ code, message } = body.error);
    } catch {
      // not JSON
    }
    throw new ApiError(res.status, code, message);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

type Target = { id: string; original_filename: string };

/**
 * Download and reprocess with toasts and the server-driven confirmation step.
 * Render `dialog` once wherever the hook is used.
 */
export function useDocumentActions(onChanged?: () => void) {
  const toast = useToast();
  const [busy, setBusy] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<{ doc: Target; error: ApiError }>();
  const inFlight = useRef(new Set<string>());

  const download = useCallback(
    async (doc: Target) => {
      const key = `dl:${doc.id}`;
      if (inFlight.current.has(key)) return;
      inFlight.current.add(key);
      setDownloading(doc.id);
      try {
        await downloadOriginal(doc.id, doc.original_filename);
      } catch (e) {
        toast.show("error", "Download failed", e instanceof Error ? e.message : undefined);
      } finally {
        inFlight.current.delete(key);
        setDownloading(null);
      }
    },
    [toast],
  );

  const reprocess = useCallback(
    async (doc: Target, force = false) => {
      // One request per document at a time, even with double clicks.
      if (inFlight.current.has(doc.id)) return;
      inFlight.current.add(doc.id);
      setBusy(doc.id);
      try {
        await api<JobOut>(`/api/v1/documents/${doc.id}/reprocess${force ? "?force=true" : ""}`, { method: "POST" });
        setConfirm(undefined);
        toast.show("success", "Reprocessing queued", doc.original_filename);
        onChanged?.();
      } catch (e) {
        const err = e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Reprocess failed");
        // The server asks for confirmation before replacing a completed result or manual corrections.
        if (!force && (err.code === "NOT_REPROCESSABLE" || err.code === "CORRECTIONS_EXIST")) {
          setConfirm({ doc, error: err });
        } else {
          setConfirm(undefined);
          toast.show("error", "Reprocess failed", err.message);
        }
      } finally {
        inFlight.current.delete(doc.id);
        setBusy(null);
      }
    },
    [toast, onChanged],
  );

  const dialog = (
    <ConfirmDialog
      open={!!confirm}
      title="Reprocess this document?"
      confirmLabel="Reprocess anyway"
      destructive={confirm?.error.code === "CORRECTIONS_EXIST"}
      busy={!!confirm && busy === confirm.doc.id}
      busyLabel="Reprocessing…"
      onCancel={() => setConfirm(undefined)}
      onConfirm={() => confirm && void reprocess(confirm.doc, true)}
    >
      <p className="font-medium text-foreground">{confirm?.doc.original_filename}</p>
      <p className="mt-1">
        {confirm?.error.code === "NOT_REPROCESSABLE"
          ? "This document already finished processing. Reprocessing replaces its extracted invoices with a fresh extraction."
          : confirm?.error.message}
      </p>
    </ConfirmDialog>
  );

  return { download, reprocess, busy, downloading, dialog };
}
