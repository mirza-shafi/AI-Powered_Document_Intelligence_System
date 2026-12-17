export { cn } from "cn"

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** True for a canonical UUID. Ids taken from the URL are checked before they go into an API path. */
export function isUuid(value: string | null | undefined): value is string {
  return typeof value === "string" && UUID_RE.test(value);
}

/**
 * Whether a click on a clickable table row should navigate. Ignores modified clicks (Ctrl/Cmd/Shift/Alt,
 * which the browser uses for new tabs/windows), non-primary buttons, clicks that end a text selection,
 * and clicks on interactive children matching `skip`.
 */
export function isPlainRowClick(e: React.MouseEvent<HTMLElement>, skip = "a,button,[role=menu]"): boolean {
  if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return false;
  if ((e.target as HTMLElement).closest(skip)) return false;
  const selection = typeof window !== "undefined" ? window.getSelection() : null;
  return !selection || selection.isCollapsed;
}
