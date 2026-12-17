"use client";

import { Popover } from "@base-ui/react/popover";
import { AlertTriangle, Bell, CheckCircle2, Circle, XCircle, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useCallback, useMemo, useSyncExternalStore } from "react";

import { buttonVariants } from "@/components/ui/button";
import { popupClass } from "@/components/ui/overlay";
import { useApi } from "@/hooks/use-api";
import type { HistoryListItem, Page } from "@/lib/api/client";
import { formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

/*
 * The API has no notification service. These entries are real processing-history events
 * (GET /api/v1/history), filtered to the outcomes a person acts on. Read/unread state is
 * kept in this browser's localStorage; nothing is invented and nothing is sent anywhere.
 */
export const NOTIFY_EVENTS: Record<string, { icon: LucideIcon; tone: string; title: string }> = {
  job_completed: { icon: CheckCircle2, tone: "text-success", title: "Processing completed" },
  job_requires_review: { icon: AlertTriangle, tone: "text-warning", title: "Review required" },
  job_failed: { icon: XCircle, tone: "text-error", title: "Processing failed" },
};
const PER_EVENT = 10;
// Low-priority feed: poll once a minute; useApi pauses it while the tab is hidden.
const POLL_MS = 60_000;
const STORE_KEY = "cdi.notifications.read";

type ReadState = { upTo: number; ids: number[] };
const EMPTY: ReadState = { upTo: 0, ids: [] };
const listeners = new Set<() => void>();
let cached: { raw: string | null; value: ReadState } = { raw: null, value: EMPTY };

function readState(): ReadState {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(STORE_KEY);
  } catch {
    return EMPTY;
  }
  if (raw === cached.raw) return cached.value;
  let value = EMPTY;
  try {
    const parsed = raw ? (JSON.parse(raw) as Partial<ReadState>) : null;
    if (parsed && typeof parsed.upTo === "number" && Array.isArray(parsed.ids)) {
      value = { upTo: parsed.upTo, ids: parsed.ids.filter((n): n is number => typeof n === "number") };
    }
  } catch {
    // Corrupt value: treat everything as unread.
  }
  cached = { raw, value };
  return value;
}

function writeState(s: ReadState) {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify({ upTo: s.upTo, ids: s.ids.slice(-200) }));
  } catch {
    // Storage unavailable: read state lasts until reload.
  }
  listeners.forEach((l) => l());
}

export function useReadState() {
  const state = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      const onStorage = (e: StorageEvent) => e.key === STORE_KEY && cb();
      window.addEventListener("storage", onStorage);
      return () => {
        listeners.delete(cb);
        window.removeEventListener("storage", onStorage);
      };
    },
    readState,
    () => EMPTY,
  );
  const isRead = useCallback((id: number) => id <= state.upTo || state.ids.includes(id), [state]);
  const markRead = useCallback((id: number) => {
    const s = readState();
    if (!s.ids.includes(id)) writeState({ ...s, ids: [...s.ids, id] });
  }, []);
  const markAllRead = useCallback((maxId: number) => {
    writeState({ upTo: Math.max(readState().upTo, maxId), ids: [] });
  }, []);
  return { isRead, markRead, markAllRead };
}

/** Merge the three event feeds into one newest-first list. */
export function mergeEvents(pages: (Page<HistoryListItem> | undefined)[]): HistoryListItem[] {
  const all = pages.flatMap((p) => p?.items ?? []);
  return all.sort((a, b) => b.id - a.id).slice(0, 20);
}

export function Notifications() {
  const completed = useApi<Page<HistoryListItem>>(`/api/v1/history?event=job_completed&page_size=${PER_EVENT}`, {
    pollMs: POLL_MS,
  });
  const review = useApi<Page<HistoryListItem>>(`/api/v1/history?event=job_requires_review&page_size=${PER_EVENT}`, {
    pollMs: POLL_MS,
  });
  const failed = useApi<Page<HistoryListItem>>(`/api/v1/history?event=job_failed&page_size=${PER_EVENT}`, {
    pollMs: POLL_MS,
  });
  const events = useMemo(
    () => mergeEvents([completed.data, review.data, failed.data]),
    [completed.data, review.data, failed.data],
  );
  const { isRead, markRead, markAllRead } = useReadState();
  const unread = events.filter((e) => !isRead(e.id)).length;
  const error = completed.error ?? review.error ?? failed.error;
  const loading = !completed.data && !review.data && !failed.data && !error;
  const reloadAll = () => {
    completed.reload();
    review.reload();
    failed.reload();
  };

  return (
    <Popover.Root onOpenChange={(open) => open && reloadAll()}>
      <Popover.Trigger
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        className={cn(buttonVariants({ variant: "ghost", size: "icon" }), "relative")}
      >
        <Bell className="size-5" aria-hidden="true" />
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-button-primary px-1 text-[10px] leading-none font-semibold text-button-primary-text"
          >
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner sideOffset={8} align="end" className="z-50">
          <Popover.Popup className={cn(popupClass, "flex max-h-[min(32rem,var(--available-height))] w-[min(24rem,calc(100vw-1rem))] flex-col")}>
            <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
              <Popover.Title className="text-sm font-semibold">Notifications</Popover.Title>
              <button
                type="button"
                disabled={unread === 0}
                onClick={() => markAllRead(events[0]?.id ?? 0)}
                className="cursor-pointer text-xs font-medium text-button-primary hover:underline disabled:cursor-default disabled:text-disabled-foreground disabled:no-underline"
              >
                Mark all as read
              </button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {error && !events.length && (
                <p role="alert" className="px-4 py-6 text-sm text-error-foreground">
                  {error.message}
                </p>
              )}
              {loading && <p className="px-4 py-6 text-sm text-muted-foreground">Loading…</p>}
              {!loading && !error && events.length === 0 && (
                <Popover.Description className="px-4 py-8 text-center text-sm text-muted-foreground">
                  No processing events yet. Completed, failed and review-required jobs appear here.
                </Popover.Description>
              )}
              {events.length > 0 && (
                <ul aria-label="Recent processing events">
                  {events.map((e) => (
                    <NotificationRow key={e.id} event={e} read={isRead(e.id)} onRead={() => markRead(e.id)} />
                  ))}
                </ul>
              )}
            </div>
            <div className="flex items-center justify-between gap-2 border-t px-4 py-2.5">
              <span className="text-[11px] text-muted-foreground">Read status is saved in this browser.</span>
              <Popover.Close
                render={<Link href="/history" />}
                className="text-xs font-medium text-button-primary hover:underline"
              >
                View all activity
              </Popover.Close>
            </div>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}

function NotificationRow({ event, read, onRead }: { event: HistoryListItem; read: boolean; onRead: () => void }) {
  const meta = NOTIFY_EVENTS[event.event];
  if (!meta) return null;
  const Icon = meta.icon;
  return (
    <li className={cn("flex gap-3 border-b px-4 py-3 last:border-b-0", !read && "bg-table-row-hover")}>
      <Icon className={cn("mt-0.5 size-[18px] shrink-0", meta.tone)} aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-1.5 text-[13px] font-semibold">
          {!read && <Circle className="size-2 shrink-0 fill-button-primary text-button-primary" aria-label="Unread" />}
          {meta.title}
        </p>
        <p className="truncate text-xs text-secondary-foreground" title={event.document_filename}>
          {event.document_filename}
        </p>
        {event.message && <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{event.message}</p>}
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          <time dateTime={event.created_at} className="text-muted-foreground">
            {formatRelative(event.created_at)}
          </time>
          <Popover.Close
            render={<Link href={`/documents/${event.document_id}`} />}
            onClick={onRead}
            className="font-medium text-button-primary hover:underline"
          >
            View document
          </Popover.Close>
          {!read && (
            <button type="button" onClick={onRead} className="cursor-pointer font-medium text-secondary-foreground hover:underline">
              Mark as read
            </button>
          )}
        </div>
      </div>
    </li>
  );
}
