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
  /** True during the first load and during a manual reload (not during background polls). */
  loading: boolean;
  /** When the last successful response arrived. */
  updatedAt: Date | undefined;
  reload: () => void;
};

/**
 * GET a JSON endpoint from the browser. `path` null means "do not fetch yet".
 * Keeps the last good data while refreshing, so polling does not flash a loading state.
 */
export function useApi<T>(path: string | null, { pollMs, keepPolling }: Options<T> = {}): ApiState<T> {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<ApiError>();
  const [loading, setLoading] = useState(path !== null);
  const [updatedAt, setUpdatedAt] = useState<Date>();
  const [tick, setTick] = useState(0);
  const keep = useRef(keepPolling);
  useEffect(() => {
    keep.current = keepPolling;
  });

  useEffect(() => {
    if (path === null) return;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cancelled = false;

    async function load(first: boolean) {
      if (first) setLoading(true);
      try {
        const result = await api<T>(path as string, { signal: ctrl.signal });
        if (cancelled) return;
        setData(result);
        setError(undefined);
        setUpdatedAt(new Date());
        if (pollMs && (keep.current ? keep.current(result) : true)) {
          timer = setTimeout(() => void load(false), pollMs);
        }
      } catch (e) {
        if (cancelled || (e instanceof DOMException && e.name === "AbortError")) return;
        setError(e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Something went wrong"));
        // Keep polling through transient errors (e.g. API restarting), but more slowly.
        if (pollMs) timer = setTimeout(() => void load(false), pollMs * 3);
      } finally {
        if (!cancelled && first) setLoading(false);
      }
    }

    void load(true);
    return () => {
      cancelled = true;
      ctrl.abort();
      if (timer) clearTimeout(timer);
    };
  }, [path, pollMs, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading: path !== null && loading, updatedAt, reload };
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
