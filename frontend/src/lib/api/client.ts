// Types come only from the generated OpenAPI schema (src/lib/api/schema.d.ts).
// Regenerate with `npm run gen:api`; `npm run check:api` fails if it is stale.
import type { components } from "./schema";

type S = components["schemas"];

export type HealthResponse = S["HealthResponse"];
export type ReadinessResponse = S["ReadinessResponse"];
export type ErrorResponse = S["ErrorResponse"];
export type DocumentSummary = S["DocumentSummary"];
export type DocumentDetail = S["DocumentDetail"];
export type DocumentStatusOut = S["DocumentStatusOut"];
export type PageText = S["PageText"];
export type JobOut = S["JobOut"];
export type JobListItem = S["JobListItem"];
export type HistoryEvent = S["HistoryEvent"];
export type HistoryListItem = S["HistoryListItem"];
export type DashboardStats = S["DashboardStats"];
export type UploadResponse = S["UploadResponse"];
export type UploadItem = S["UploadItem"];
export type InvoiceOut = S["InvoiceOut"];
export type LineItemOut = S["LineItemOut"];
export type ValidationErrorOut = S["ValidationErrorOut"];
// The generator marks fields with a server default as required; confirm_extraction defaults to false.
export type InvoiceCorrection = Omit<S["InvoiceCorrection"], "confirm_extraction"> & { confirm_extraction?: boolean };
export type InvoiceFieldChanges = S["InvoiceFieldChanges"];
export type LineItemChange = S["LineItemChange"];
export type CorrectionOut = S["CorrectionOut"];
export type InvoiceSearchItem = S["InvoiceSearchItem"];
export type TextHit = S["TextHitOut"];
export type SemanticSearchOut = S["SemanticSearchOut"];
export type VerificationRun = S["VerificationRunOut"];
export type VerificationResult = S["VerificationResultOut"];
export type Discrepancy = S["Discrepancy"];

/** Every list endpoint returns this shape. */
export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

/**
 * Base URL the *browser* uses to reach the API. Baked in at build time from the
 * NEXT_PUBLIC_API_URL build arg, so it must be a host URL (e.g. http://localhost:8000),
 * not the Compose service name.
 */
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

/** An API error with the server's stable code. `message` is safe to show (the API never sends internals). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: Record<string, unknown>[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.json()) as Partial<ErrorResponse>;
    if (body.error) return new ApiError(res.status, body.error.code, body.error.message, body.error.details ?? []);
  } catch {
    // Not JSON (proxy error page, network middlebox): fall through to a generic message.
  }
  return new ApiError(res.status, "HTTP_ERROR", `Request failed (${res.status})`);
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      cache: "no-store",
      ...init,
      headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}), ...init?.headers },
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "NETWORK_ERROR", "The API could not be reached. Check that the backend is running.");
  }
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

/** Build a query string, skipping empty values. Arrays repeat the key. */
export function qs(params: Record<string, string | number | boolean | string[] | null | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, x));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export async function getReadiness(signal?: AbortSignal): Promise<ReadinessResponse> {
  // /ready answers 503 with the same body shape when a dependency is down.
  const res = await fetch(`${API_BASE_URL}/ready`, { signal, cache: "no-store" });
  return (await res.json()) as ReadinessResponse;
}

/** Generous ceiling for one multipart upload (20 files of up to 100 MB on a slow link). */
export const UPLOAD_TIMEOUT_MS = 15 * 60 * 1000;

/**
 * Multipart upload with progress. fetch() cannot report upload progress, so this uses XHR.
 * Resolves with the server's per-file results; rejects with ApiError (e.g. 413, UPLOAD_REJECTED,
 * UPLOAD_TIMEOUT), or with a DOMException named "AbortError" when `signal` aborts the request.
 */
export function uploadDocuments(
  files: File[],
  onProgress?: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException("Upload cancelled", "AbortError"));
    const form = new FormData();
    files.forEach((f) => form.append("files", f, f.name));
    const xhr = new XMLHttpRequest();
    const onAbortSignal = () => xhr.abort();
    const done = () => signal?.removeEventListener("abort", onAbortSignal);
    signal?.addEventListener("abort", onAbortSignal, { once: true });
    xhr.open("POST", apiUrl("/api/v1/documents"));
    xhr.responseType = "json";
    xhr.timeout = UPLOAD_TIMEOUT_MS;
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      done();
      const body = xhr.response as UploadResponse | ErrorResponse | null;
      if (xhr.status === 201 && body && "items" in body) return resolve(body);
      if (body && "error" in body) {
        return reject(new ApiError(xhr.status, body.error.code, body.error.message, body.error.details ?? []));
      }
      reject(new ApiError(xhr.status, "HTTP_ERROR", `Upload failed (${xhr.status})`));
    };
    xhr.onerror = () => {
      done();
      reject(new ApiError(0, "NETWORK_ERROR", "The API could not be reached. Check that the backend is running."));
    };
    xhr.ontimeout = () => {
      done();
      reject(new ApiError(0, "UPLOAD_TIMEOUT", "The upload took too long and was stopped. Try fewer or smaller files."));
    };
    xhr.onabort = () => {
      done();
      reject(new DOMException("Upload cancelled", "AbortError"));
    };
    xhr.send(form);
  });
}
