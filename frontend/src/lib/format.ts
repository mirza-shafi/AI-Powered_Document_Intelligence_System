// Display helpers. Amounts arrive as decimal strings ("110.0000") and are never converted to floats
// for arithmetic; Intl is used for display only.

export function formatAmount(value: string | null | undefined, currency?: string | null): string {
  if (value === null || value === undefined || value === "") return "—";
  // String-only formatting: NUMERIC(18,4) values can exceed float precision, so no Number() here.
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!m) return value;
  const [, sign, int, frac = ""] = m;
  const decimals = frac.replace(/0+$/, "").padEnd(2, "0");
  const grouped = int.replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const s = `${sign}${grouped}.${decimals}`;
  return currency ? `${s} ${currency}` : s;
}

/** Trim trailing zeros for editing: "110.0000" -> "110.00", "2.5000" -> "2.50", "3.1250" -> "3.125". */
export function editableAmount(value: string | null | undefined): string {
  if (value === null || value === undefined) return "";
  const [i, f = ""] = value.split(".");
  const t = f.replace(/0+$/, "");
  return `${i}.${t.padEnd(2, "0")}`;
}

export function formatDate(value: string | null | undefined): string {
  return value ?? "—"; // ISO dates (YYYY-MM-DD) are unambiguous; keep them as is.
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-GB", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  const units = ["KB", "MB", "GB"];
  let v = n / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toFixed(v < 10 ? 1 : 0)} ${units[i]}`;
}

export function formatNumber(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : new Intl.NumberFormat("en-US").format(n);
}

/** Labels for codes shown to people. Unknown codes are shown as they are. */
export function humanize(code: string | null | undefined): string {
  if (!code) return "—";
  return code
    .toLowerCase()
    .split("_")
    .map((w, i) => (i === 0 ? w.charAt(0).toUpperCase() + w.slice(1) : w))
    .join(" ");
}

export function sourceRef(x: {
  page_start?: number | null;
  page_end?: number | null;
  sheet_name?: string | null;
  row_start?: number | null;
  row_end?: number | null;
}): string {
  if (x.sheet_name) {
    const rows = x.row_start === x.row_end || !x.row_end ? `row ${x.row_start}` : `rows ${x.row_start}–${x.row_end}`;
    return `${x.sheet_name}, ${rows}`;
  }
  if (x.page_start) return x.page_end && x.page_end !== x.page_start ? `pp. ${x.page_start}–${x.page_end}` : `p. ${x.page_start}`;
  return "—";
}
