"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";

/**
 * Filter, page and selection state lives in the URL so views can be linked and the back button works.
 * Components using this must sit inside <Suspense> (Cache Components prerenders without search params).
 */
export function useUrlParams(): [URLSearchParams, (updates: Record<string, string | null | undefined>) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const set = useCallback(
    (updates: Record<string, string | null | undefined>) => {
      const next = new URLSearchParams(params.toString());
      for (const [k, v] of Object.entries(updates)) {
        if (v === null || v === undefined || v === "") next.delete(k);
        else next.set(k, v);
      }
      const q = next.toString();
      router.replace(q ? `${pathname}?${q}` : pathname, { scroll: false });
    },
    [params, router, pathname],
  );
  return [params, set];
}

export function pageParam(params: URLSearchParams, key = "page"): number {
  const n = Number(params.get(key) ?? "1");
  return Number.isInteger(n) && n > 0 ? n : 1;
}

/**
 * A URL-backed value that updates on screen immediately, before the router has replaced the URL.
 * When the URL changes for another reason (back/forward), the local value follows it.
 */
export function useOptimisticParam<T>(urlValue: T): [T, (v: T) => void] {
  const [local, setLocal] = useState(urlValue);
  const [seen, setSeen] = useState(urlValue);
  if (seen !== urlValue) {
    setSeen(urlValue);
    setLocal(urlValue);
  }
  return [local, setLocal];
}
