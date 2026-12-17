"use client";

import { usePathname, useSearchParams } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
} from "react";

import { SIDEBAR_KEY } from "./nav-items";

// --- desktop sidebar preference ------------------------------------------------------------------
// The source of truth is the data-sidebar attribute on <html>. An inline script in the root layout
// sets it from localStorage before first paint, so a closed sidebar never flashes open on reload.

const listeners = new Set<() => void>();

function readSidebar(): boolean {
  return document.documentElement.dataset.sidebar !== "closed";
}

export function setSidebarOpen(open: boolean) {
  document.documentElement.dataset.sidebar = open ? "open" : "closed";
  try {
    localStorage.setItem(SIDEBAR_KEY, open ? "open" : "closed");
  } catch {
    // Storage can be unavailable (private mode, blocked); the toggle still works for this visit.
  }
  listeners.forEach((l) => l());
}

export function useDesktopSidebar(): [boolean, (open: boolean) => void] {
  const open = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    readSidebar,
    () => true,
  );
  return [open, setSidebarOpen];
}

export const DESKTOP_QUERY = "(min-width: 1024px)";

// --- shell context: mobile drawer, in-app history, dynamic breadcrumb label ------------------------

type Entry = { pathname: string; url: string };

type ShellState = {
  mobileOpen: boolean;
  setMobileOpen: (open: boolean) => void;
  history: Entry[];
  record: (e: Entry) => void;
  detailLabel: string | undefined;
  setDetailLabel: (label: string | undefined) => void;
};

const ShellContext = createContext<ShellState | null>(null);

export function ShellProvider({ children }: { children: React.ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [history, setHistory] = useState<Entry[]>([]);
  const [detailLabel, setDetailLabel] = useState<string>();

  // Filters are written with router.replace, so a change on the same path updates the last entry
  // instead of adding one. That keeps this list in step with the browser's own back stack.
  const record = useCallback((e: Entry) => {
    setHistory((prev) => {
      const last = prev[prev.length - 1];
      if (last && last.pathname === e.pathname) {
        return last.url === e.url ? prev : [...prev.slice(0, -1), e];
      }
      return [...prev.slice(-19), e];
    });
  }, []);

  const value = useMemo(
    () => ({ mobileOpen, setMobileOpen, history, record, detailLabel, setDetailLabel }),
    [mobileOpen, history, record, detailLabel],
  );
  return <ShellContext.Provider value={value}>{children}</ShellContext.Provider>;
}

export function useShell(): ShellState {
  const ctx = useContext(ShellContext);
  if (!ctx) throw new Error("useShell must be used inside ShellProvider");
  return ctx;
}

/** Records each in-app URL. Reads search params, so it renders inside <Suspense>. */
export function HistoryRecorder() {
  const pathname = usePathname();
  const params = useSearchParams();
  const { record } = useShell();
  const q = params.toString();
  useEffect(() => {
    record({ pathname, url: q ? `${pathname}?${q}` : pathname });
  }, [pathname, q, record]);
  return null;
}

/** Last URL visited on a path, with its filters, so breadcrumbs and Back restore them. */
export function useLastUrl(pathname: string): string {
  const { history } = useShell();
  for (let i = history.length - 1; i >= 0; i--) if (history[i].pathname === pathname) return history[i].url;
  return pathname;
}

/** Detail pages name themselves in the breadcrumb (e.g. the file name) while mounted. */
export function useBreadcrumbLabel(label: string | undefined) {
  const ctx = useContext(ShellContext);
  const set = ctx?.setDetailLabel;
  useEffect(() => {
    set?.(label);
  }, [label, set]);
  useEffect(() => () => set?.(undefined), [set]);
}

/**
 * Names the browser tab after runtime data (e.g. a file name) once it has loaded. Static pages
 * get their titles from route metadata; this only covers pages whose name comes from the API.
 */
export function useDocumentTitle(title: string | undefined) {
  useEffect(() => {
    if (!title) return;
    const previous = document.title;
    document.title = `${title} | Cottage Document Intelligence`;
    return () => {
      document.title = previous;
    };
  }, [title]);
}
