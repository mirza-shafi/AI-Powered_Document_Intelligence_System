// Turns an edited invoice form into a PATCH body that carries only what changed.
// Amounts stay strings end to end: the API parses them as Decimal, never as floats.
import type { InvoiceCorrection, InvoiceOut, LineItemChange } from "@/lib/api/client";
import { editableAmount } from "@/lib/format";

export const HEADER_FIELDS = [
  "invoice_number",
  "invoice_date",
  "supplier_name",
  "customer_name",
  "currency",
  "subtotal",
  "tax",
  "total",
] as const;
export type HeaderField = (typeof HEADER_FIELDS)[number];
export const AMOUNT_FIELDS = new Set<string>(["subtotal", "tax", "total", "quantity", "unit_price", "amount"]);
export const LINE_FIELDS = ["description", "quantity", "unit_price", "amount"] as const;
export type LineField = (typeof LINE_FIELDS)[number];

export type DraftLine = { key: string; id: number | null; deleted: boolean } & Record<LineField, string>;
export type Draft = {
  fields: Record<HeaderField, string>;
  lines: DraftLine[];
  reason: string;
  correctedBy: string;
  /** The reviewer confirms the extraction flags (sent as confirm_extraction; recorded in history). */
  confirmExtraction: boolean;
};

export function toDraft(inv: InvoiceOut): Draft {
  const fields = Object.fromEntries(
    HEADER_FIELDS.map((f) => {
      const v = inv[f];
      return [f, AMOUNT_FIELDS.has(f) ? editableAmount(v) : (v ?? "")];
    }),
  ) as Record<HeaderField, string>;
  const lines = (inv.line_items ?? []).map((li) => ({
    key: `id-${li.id}`,
    id: li.id,
    deleted: false,
    description: li.description ?? "",
    quantity: editableAmount(li.quantity),
    unit_price: editableAmount(li.unit_price),
    amount: editableAmount(li.amount),
  }));
  return { fields, lines, reason: "", correctedBy: "", confirmExtraction: false };
}

const AMOUNT_RE = /^-?\d{1,14}(\.\d{1,4})?$/;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const CURRENCY_RE = /^[A-Z]{3}$/;

/** Canonical form of a decimal string so "110", "110.00" and "110.0000" compare equal. */
function canonicalAmount(v: string): string {
  const m = /^(-?)0*(\d*?)(?:\.(\d*?)0*)?$/.exec(v.trim());
  if (!m) return v.trim();
  const [, sign, int, frac = ""] = m;
  const s = `${int || "0"}${frac ? `.${frac}` : ""}`;
  return s === "0" ? "0" : `${sign}${s}`;
}

function same(field: string, original: string | null | undefined, edited: string): boolean {
  const a = (original ?? "").trim();
  const b = edited.trim();
  if (AMOUNT_FIELDS.has(field) && a && b) return canonicalAmount(a) === canonicalAmount(b);
  return a === b;
}

function value(edited: string): string | null {
  const t = edited.trim();
  return t === "" ? null : t;
}

/** Field-level checks the server would also make; run first so people get inline errors without a round trip. */
export function validateDraft(draft: Draft): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const f of HEADER_FIELDS) {
    const v = draft.fields[f].trim();
    if (!v) continue;
    if (AMOUNT_FIELDS.has(f) && !AMOUNT_RE.test(v)) errors[f] = "Enter a number with up to 4 decimals, e.g. 1250.00";
    if (f === "invoice_date" && !DATE_RE.test(v)) errors[f] = "Enter a date as YYYY-MM-DD";
    if (f === "currency" && !CURRENCY_RE.test(v)) errors[f] = "Enter a 3-letter currency code, e.g. EUR";
  }
  draft.lines.forEach((l) => {
    if (l.deleted) return;
    for (const f of ["quantity", "unit_price", "amount"] as const) {
      const v = l[f].trim();
      if (v && !AMOUNT_RE.test(v)) errors[`${l.key}.${f}`] = "Enter a number with up to 4 decimals";
    }
  });
  return errors;
}

/** Only changed header fields and only touched line items; `version` guards against concurrent edits. */
export function buildCorrection(
  original: InvoiceOut,
  draft: Draft,
): { body: InvoiceCorrection; sentLines: DraftLine[] } | null {
  const changes: Record<string, string | null> = {};
  for (const f of HEADER_FIELDS) {
    if (!same(f, original[f], draft.fields[f])) changes[f] = value(draft.fields[f]);
  }

  const byId = new Map((original.line_items ?? []).map((li) => [li.id, li]));
  const lineItems: LineItemChange[] = [];
  const sentLines: DraftLine[] = [];
  for (const l of draft.lines) {
    if (l.id === null) {
      if (l.deleted || LINE_FIELDS.every((f) => !l[f].trim())) continue; // a blank new row is ignored
      lineItems.push({ delete: false, ...Object.fromEntries(LINE_FIELDS.map((f) => [f, value(l[f])])) });
      sentLines.push(l);
      continue;
    }
    if (l.deleted) {
      lineItems.push({ id: l.id, delete: true });
      sentLines.push(l);
      continue;
    }
    const orig = byId.get(l.id);
    if (!orig) continue;
    const changed: LineItemChange = { id: l.id, delete: false };
    let any = false;
    for (const f of LINE_FIELDS) {
      if (!same(f, orig[f], l[f])) {
        changed[f] = value(l[f]);
        any = true;
      }
    }
    if (any) {
      lineItems.push(changed);
      sentLines.push(l);
    }
  }

  if (Object.keys(changes).length === 0 && lineItems.length === 0 && !draft.confirmExtraction) return null;
  const body: InvoiceCorrection = { version: original.version };
  if (draft.confirmExtraction) body.confirm_extraction = true;
  if (Object.keys(changes).length) body.changes = changes;
  if (lineItems.length) body.line_items = lineItems;
  if (draft.reason.trim()) body.reason = draft.reason.trim();
  if (draft.correctedBy.trim()) body.corrected_by = draft.correctedBy.trim();
  return { body, sentLines };
}

/**
 * Map a server VALIDATION_ERROR detail location to a form field key.
 * ["body","changes","total"] -> "total"; ["body","line_items","2","amount"] -> "<key of row 2>.amount".
 */
export function fieldKeyFromLoc(loc: unknown, sentLines: DraftLine[]): string | null {
  if (!Array.isArray(loc)) return null;
  const parts = loc.map(String);
  if (parts[1] === "changes" && parts[2]) return parts[2];
  if (parts[1] === "line_items" && parts[2] !== undefined) {
    const row = sentLines[Number(parts[2])];
    if (row && parts[3]) return `${row.key}.${parts[3]}`;
  }
  return null;
}
