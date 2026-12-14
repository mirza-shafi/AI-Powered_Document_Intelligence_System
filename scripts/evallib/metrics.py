"""Evaluation metrics. Pure Python, no app imports, so the scoring can be unit-tested on its own.

The formulas match docs/evaluation_report.md, where they were fixed before any result existed:
  - field accuracy: per header field, correct / ground-truth invoices, after normalisation;
  - line items: one-to-one match on normalised description + exact amount -> precision, recall, F1;
  - validation: precision and recall of flagged findings against injected defects;
  - cross-verification: correctly classified ground-truth pairs / ground-truth pairs.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

HEADER_FIELDS = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total",
    "currency",
)
TEXT_FIELDS = ("invoice_number", "supplier_name", "customer_name")
AMOUNT_FIELDS = ("subtotal", "tax", "total")
# Rule families that the dataset injects. Other findings (EXTRACTION_NEEDS_REVIEW, VALUE_NOT_IN_SOURCE, ...)
# are extraction-quality flags with no injected counterpart; they are counted and reported, not scored.
SCORED_RULES = ("MISSING_FIELD", "LINE_AMOUNT_MISMATCH", "SUBTOTAL_MISMATCH", "TOTAL_MISMATCH", "DUPLICATE_INVOICE")


# --- normalisation ----------------------------------------------------------------------------------


def norm_text(value: object) -> str | None:
    """Trimmed, case-folded, NFKC, inner whitespace collapsed. Empty -> None."""
    if value is None:
        return None
    s = " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())
    return s or None


def norm_amount(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def norm_field(name: str, value: object) -> object:
    if name in AMOUNT_FIELDS:
        return norm_amount(value)
    if name == "currency":
        return norm_text(value).upper() if norm_text(value) else None
    if name == "invoice_date":
        return str(value)[:10] if value else None  # ISO yyyy-mm-dd from the API and the truth
    return norm_text(value)


def field_correct(name: str, truth: object, pred: object) -> bool:
    """Exact after normalisation. A null prediction for a non-null truth is wrong, and vice versa."""
    return norm_field(name, truth) == norm_field(name, pred)


def match_key(number: object) -> str | None:
    """Alphanumerics only, upper case: used to pair predictions with truth, never to score fields."""
    if not number:
        return None
    s = re.sub(r"[^0-9A-Za-z]", "", unicodedata.normalize("NFKC", str(number))).upper()
    return s or None


# --- pairing predicted invoices with ground truth ---------------------------------------------------


def _location_equal(truth_loc: dict, pred: dict) -> bool:
    if "page_start" in truth_loc:
        return pred.get("page_start") == truth_loc["page_start"]
    if pred.get("row_start") != truth_loc.get("row"):
        return False
    return truth_loc.get("sheet") is None or pred.get("sheet_name") == truth_loc["sheet"]


def pair_invoices(truth: list[dict], preds: list[dict]) -> tuple[list[tuple[dict, dict | None]], list[dict]]:
    """Greedy one-to-one pairing inside one document.

    Pair score: 4 if the invoice numbers agree (alphanumerics, case-insensitive), +2 if the location
    agrees (first page, or sheet + row), +1 if the totals are equal. A pair needs >= 2, i.e. at least
    the number or the location. Returns (truth, pred or None) for every truth invoice, and the
    predictions left over (invoices the system reported that are not in the truth).
    """
    cands = []
    for i, t in enumerate(truth):
        for j, p in enumerate(preds):
            s = 0
            tk, pk = match_key(t["fields"]["invoice_number"]), match_key(p.get("invoice_number"))
            if tk and tk == pk:
                s += 4
            if _location_equal(t["location"], p):
                s += 2
            if t["fields"]["total"] is not None and norm_amount(t["fields"]["total"]) == norm_amount(p.get("total")):
                s += 1
            if s >= 2:
                cands.append((-s, i, j))
    cands.sort()
    used_t, used_p, pairs = set(), set(), {}
    for _, i, j in cands:
        if i in used_t or j in used_p:
            continue
        used_t.add(i)
        used_p.add(j)
        pairs[i] = preds[j]
    return [(t, pairs.get(i)) for i, t in enumerate(truth)], [p for j, p in enumerate(preds) if j not in used_p]


# --- field accuracy ---------------------------------------------------------------------------------


@dataclass
class FieldScore:
    correct: Counter = field(default_factory=Counter)
    total: Counter = field(default_factory=Counter)
    errors: list[dict] = field(default_factory=list)

    def add(self, truth: dict, pred: dict | None, truth_id: str) -> None:
        for name in HEADER_FIELDS:
            self.total[name] += 1
            got = pred.get(name) if pred else None
            if pred is not None and field_correct(name, truth["fields"][name], got):
                self.correct[name] += 1
            else:
                self.errors.append(
                    {
                        "truth_id": truth_id,
                        "field": name,
                        "expected": truth["fields"][name],
                        "got": got,
                        "paired": pred is not None,
                    }
                )

    def per_field(self) -> dict[str, float | None]:
        return {n: ratio(self.correct[n], self.total[n]) for n in HEADER_FIELDS}

    def overall(self) -> float | None:
        return ratio(sum(self.correct.values()), sum(self.total.values()))


def ratio(num: float, den: float) -> float | None:
    return None if den == 0 else round(num / den, 4)


# --- line items -------------------------------------------------------------------------------------


def line_matches(truth_lines: list[dict], pred_lines: list[dict]) -> int:
    """One-to-one: a predicted line matches a true line when normalised description and amount are equal."""
    remaining = list(pred_lines)
    matched = 0
    for t in truth_lines:
        key = (norm_text(t["description"]), norm_amount(t["amount"]))
        for k, p in enumerate(remaining):
            if (norm_text(p.get("description")), norm_amount(p.get("amount"))) == key:
                matched += 1
                del remaining[k]
                break
    return matched


def prf(tp: int, n_pred: int, n_true: int) -> dict[str, float | None]:
    p, r = ratio(tp, n_pred), ratio(tp, n_true)
    f1 = None if not p or not r else round(2 * p * r / (p + r), 4)
    return {"precision": p, "recall": r, "f1": f1, "tp": tp, "predicted": n_pred, "true": n_true}


# --- validation -------------------------------------------------------------------------------------


def finding_key(f: dict) -> tuple:
    return (f["rule_code"], f.get("field"), f.get("line_number"))


def pred_findings(pred: dict) -> list[tuple]:
    """Scored findings on a predicted invoice, as (rule, field, line_number). Duplicates are handled by group."""
    lines = {li["id"]: li["line_number"] for li in pred.get("line_items", [])}
    out = []
    for e in pred.get("validation_errors", []):
        if e["rule_code"] not in SCORED_RULES or e["rule_code"] == "DUPLICATE_INVOICE":
            continue
        out.append((e["rule_code"], e.get("field"), lines.get(e.get("line_item_id"))))
    return out


def has_duplicate_flag(pred: dict | None) -> bool:
    return bool(pred) and any(e["rule_code"] == "DUPLICATE_INVOICE" for e in pred.get("validation_errors", []))


@dataclass
class ValidationScore:
    tp: Counter = field(default_factory=Counter)
    fp: Counter = field(default_factory=Counter)
    fn: Counter = field(default_factory=Counter)
    unscored: Counter = field(default_factory=Counter)  # flags outside SCORED_RULES, by rule code

    def add_invoice(self, truth: dict | None, pred: dict | None) -> None:
        expected = Counter(finding_key(f) for f in (truth or {}).get("expected_findings", []))
        flagged = Counter(pred_findings(pred) if pred else [])
        for key in expected | flagged:
            hit = min(expected[key], flagged[key])
            self.tp[key[0]] += hit
            self.fn[key[0]] += expected[key] - hit
            self.fp[key[0]] += flagged[key] - hit
        for e in (pred or {}).get("validation_errors", []):
            if e["rule_code"] not in SCORED_RULES:
                self.unscored[e["rule_code"]] += 1

    def add_duplicates(
        self, groups: list[list[str]], pred_by_truth: dict[str, dict | None], extra_preds: list[dict]
    ) -> None:
        """n copies -> n-1 expected DUPLICATE_INVOICE flags somewhere in the group (the later stored copies)."""
        in_group = {tid for g in groups for tid in g}
        for g in groups:
            flags = sum(has_duplicate_flag(pred_by_truth.get(tid)) for tid in g)
            want = len(g) - 1
            self.tp["DUPLICATE_INVOICE"] += min(flags, want)
            self.fn["DUPLICATE_INVOICE"] += max(0, want - flags)
            self.fp["DUPLICATE_INVOICE"] += max(0, flags - want)
        for tid, pred in pred_by_truth.items():
            if tid not in in_group and has_duplicate_flag(pred):
                self.fp["DUPLICATE_INVOICE"] += 1
        self.fp["DUPLICATE_INVOICE"] += sum(has_duplicate_flag(p) for p in extra_preds)

    def summary(self) -> dict:
        tp, fp, fn = sum(self.tp.values()), sum(self.fp.values()), sum(self.fn.values())
        per_rule = {
            r: {
                "tp": self.tp[r],
                "fp": self.fp[r],
                "fn": self.fn[r],
                "precision": ratio(self.tp[r], self.tp[r] + self.fp[r]),
                "recall": ratio(self.tp[r], self.tp[r] + self.fn[r]),
            }
            for r in SCORED_RULES
        }
        return {
            "precision": ratio(tp, tp + fp),
            "recall": ratio(tp, tp + fn),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "per_rule": per_rule,
            "unscored_flags": dict(sorted(self.unscored.items())),
        }


# --- cross-verification -----------------------------------------------------------------------------


def score_verification(expected: list[dict], rows: list[dict], truth_of_pred: dict[str, str]) -> dict:
    """`rows`: verification results from the API. `truth_of_pred`: predicted invoice id -> truth id.

    An expectation is correct when a result row has the expected outcome and its left and right invoices
    map to the expected truth invoices (None on a side means that side must be empty). For expectations
    that list discrepancy fields, the row must also report a mismatch on each of those fields.
    """
    observed = []
    for r in rows:
        lt = truth_of_pred.get(str(r["left_invoice_id"])) if r.get("left_invoice_id") else None
        rt = truth_of_pred.get(str(r["right_invoice_id"])) if r.get("right_invoice_id") else None
        observed.append((lt, rt, r))
    detail = []
    correct = disc_hit = disc_total = 0
    for e in expected:
        row = next((r for lt, rt, r in observed if lt == e["left"] and rt == e["right"]), None)
        if row is None:  # the pair was not formed; report what each side ended up as
            got = sorted(
                {
                    r["outcome"]
                    for lt, rt, r in observed
                    if (e["left"] and lt == e["left"]) or (e["right"] and rt == e["right"])
                }
            )
            ok = False
        else:
            got = [row["outcome"]]
            ok = row["outcome"] == e["outcome"]
        mismatched = {d["field"] for d in (row or {}).get("discrepancies") or [] if d["kind"] == "mismatch"}
        for f in e.get("discrepancy_fields", []):
            disc_total += 1
            disc_hit += f in mismatched
        correct += ok
        detail.append({"left": e["left"], "right": e["right"], "expected": e["outcome"], "got": got, "correct": ok})
    return {
        "accuracy": ratio(correct, len(expected)),
        "correct": correct,
        "expected": len(expected),
        "discrepancy_recall": ratio(disc_hit, disc_total),
        "discrepancy_fields_found": disc_hit,
        "discrepancy_fields_expected": disc_total,
        "rows_returned": len(rows),
        "detail": detail,
    }


# --- boundaries (benchmark) -------------------------------------------------------------------------


def boundary_prf(truth_ranges: list[tuple[int, int]], pred_ranges: list[tuple[int, int]]) -> dict:
    """A detected invoice unit is correct when its first and last page equal a true invoice's."""
    t, p = Counter(truth_ranges), Counter(pred_ranges)
    tp = sum((t & p).values())
    return prf(tp, sum(p.values()), sum(t.values()))


def group_by(items: list[dict], key: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        out[it[key]].append(it)
    return out
