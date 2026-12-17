"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError } from "@/lib/api/client";

type Options<T> = {
  /** Poll every `pollMs` while `keepPolling(data)` is true (default: never stop when pollMs is set). */
  pollMs?: number;
  keepPolling?: (data: T) => boolean;
};

export type ApiState<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  /** True until the current path has answered, and during a manual reload (not during background polls). */
  loading: boolean;
  /** When the last successful response arrived. */
  updatedAt: Date | undefined;
  reload: () => void;
};

/** Upper bound for the retry delay after errors. */
const MAX_BACKOFF_MS = 60_000;

/** 4xx means the request itself is wrong (not found, invalid): retrying will not help.
 * 408 (timeout) and 429 (rate limited) are temporary and keep retrying with back-off. */
function isPermanent(e: ApiError): boolean {
  return e.status >= 400 && e.status < 500 && e.status !== 408 && e.status !== 429;
}

/**
 * GET a JSON endpoint from the browser. `path` null means "do not fetch yet".
 * Keeps the last good data while polling or reloading the same path, so refreshes do not flash a
 * loading state. Data and errors belong to the path that produced them: after a path change they are
 * not shown until the new path answers.
 * Polling pauses while the tab is hidden and resumes with an immediate load when it is visible again.
 */
export function useApi<T>(path: string | null, { pollMs, keepPolling }: Options<T> = {}): ApiState<T> {
  const [result, setResult] = useState<{ path: string; data: T; at: Date }>();
  const [failure, setFailure] = useState<{ path: string; error: ApiError }>();
  const [reloading, setReloading] = useState(false);
  const [tick, setTick] = useState(0);
  const keep = useRef(keepPolling);
  useEffect(() => {
    keep.current = keepPolling;
  });

  useEffect(() => {
    if (path === null) return;
    const current: string = path;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cancelled = false;
    let failures = 0;
    let dueWhileHidden = false;

    function schedule(ms: number) {
      timer = setTimeout(() => {
        timer = undefined;
        if (document.hidden) dueWhileHidden = true;
        else void load(false);
      }, ms);
    }

    function onVisibility() {
      if (document.hidden || !dueWhileHidden) return;
      dueWhileHidden = false;
      void load(false);
    }

    async function load(first: boolean) {
      if (first) setReloading(true);
      try {
        const data = await api<T>(current, { signal: ctrl.signal });
        if (cancelled) return;
        failures = 0;
        setResult({ path: current, data, at: new Date() });
        setFailure(undefined);
        if (pollMs && (keep.current ? keep.current(data) : true)) schedule(pollMs);
      } catch (e) {
        if (cancelled || (e instanceof DOMException && e.name === "AbortError")) return;
        const error = e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Something went wrong");
        setFailure({ path: current, error });
        // Retry transient errors (API restarting, network) with exponential back-off; stop on 4xx.
        if (pollMs && !isPermanent(error)) {
          schedule(Math.min(pollMs * 2 ** ++failures, MAX_BACKOFF_MS));
        }
      } finally {
        if (!cancelled && first) setReloading(false);
      }
    }

    if (pollMs) document.addEventListener("visibilitychange", onVisibility);
    void load(true);
    return () => {
      cancelled = true;
      ctrl.abort();
      if (timer) clearTimeout(timer);
      if (pollMs) document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [path, pollMs, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const own = result?.path === path ? result : undefined;
  const error = failure?.path === path ? failure.error : undefined;
  const answered = own !== undefined || error !== undefined;
  return {
    data: own?.data,
    error,
    loading: path !== null && (reloading || !answered),
    updatedAt: own?.at,
    reload,
  };
}

/** Debounce a value (search boxes). */
export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}
