"""Cross-verification matching. Pure Python + numpy, no database access.

Score for a (left, right) pair = sum of weighted components, each 0..1:
  invoice_number  1 if both normalized numbers are present and equal
  supplier        fuzzy similarity of normalized supplier names (rapidfuzz token_sort_ratio / 100)
  date            1 if both dates are present and at most `date_window_days` apart
  total           1 if both totals are present, currencies do not conflict, and |diff| <= tolerance
Missing values score 0 for that component; nothing is guessed.

Assignment is greedy one-to-one: all pairs at or above the review threshold, highest score first
(ties: left order, then right order). Pairs >= the auto-match threshold are `matched`, the rest
`needs_review`. Within one side, invoices that share a duplicate key are reported once as
`duplicate_left`/`duplicate_right` and only the first copy takes part in matching.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

import numpy as np
from rapidfuzz import fuzz, process
from scipy.optimize import linear_sum_assignment

FIELDS_COMPARED = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total",
    "currency",
)
AMOUNT_FIELDS = ("subtotal", "tax", "total")
# A difference in one of these makes a matched pair require review.
KEY_FIELDS = ("invoice_number", "invoice_date", "supplier_name", "total", "currency")


@dataclass(slots=True, frozen=True)
class MatchConfig:
    weight_invoice_number: float
    weight_supplier: float
    weight_date: float
    weight_total: float
    date_window_days: int
    auto_match_threshold: float
    review_threshold: float
    tolerance: Decimal

    def as_dict(self) -> dict:
        return {
            "weights": {
                "invoice_number": self.weight_invoice_number,
                "supplier": self.weight_supplier,
                "date": self.weight_date,
                "total": self.weight_total,
            },
            "date_window_days": self.date_window_days,
            "auto_match_threshold": self.auto_match_threshold,
            "review_threshold": self.review_threshold,
            "tolerance": str(self.tolerance),
        }


@dataclass(slots=True)
class Side:
    """One invoice as the matcher sees it. `key` is an opaque id (the invoice id)."""

    key: str
    invoice_number: str | None = None
    invoice_number_normalized: str | None = None
    invoice_date: date | None = None
    supplier_name: str | None = None
    supplier_name_normalized: str | None = None
    customer_name: str | None = None
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    total: Decimal | None = None
    currency: str | None = None
    duplicate_key: str | None = None


@dataclass(slots=True)
class Discrepancy:
    field: str
    kind: str  # mismatch | missing_left | missing_right
    left: str | None
    right: str | None

    def as_dict(self) -> dict:
        return {"field": self.field, "kind": self.kind, "left": self.left, "right": self.right}


@dataclass(slots=True)
class MatchOutcome:
    outcome: str  # matched | needs_review | unmatched_left | unmatched_right | duplicate_left | duplicate_right
    left: str | None = None
    right: str | None = None
    score: float | None = None
    breakdown: dict[str, float] | None = None
    discrepancies: list[Discrepancy] = field(default_factory=list)
    duplicate_of: str | None = None
    requires_review: bool = False


def _fmt(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return f"{value.normalize():f}"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


SCALE = Decimal(10000)


def _scaled(values: Sequence[Decimal | None]) -> tuple[np.ndarray, np.ndarray]:
    ints = [int((v * SCALE).to_integral_value()) if v is not None else 0 for v in values]
    return np.array(ints, dtype=np.int64), np.array([v is not None for v in values], dtype=bool)


def split_duplicates(items: Sequence[Side]) -> tuple[list[Side], list[tuple[Side, Side]]]:
    """First copy per duplicate key stays; later copies are returned as (copy, original)."""
    seen: dict[str, Side] = {}
    unique: list[Side] = []
    dups: list[tuple[Side, Side]] = []
    for item in items:
        if item.duplicate_key and item.duplicate_key in seen:
            dups.append((item, seen[item.duplicate_key]))
            continue
        if item.duplicate_key:
            seen[item.duplicate_key] = item
        unique.append(item)
    return unique, dups


def score_matrix(left: Sequence[Side], right: Sequence[Side], cfg: MatchConfig) -> dict[str, np.ndarray]:
    """Component matrices (len(left) x len(right)), each 0..1, plus the weighted `score`."""
    n, m = len(left), len(right)
    shape = (n, m)
    if n == 0 or m == 0:
        z = np.zeros(shape, dtype=np.float32)
        return {"invoice_number": z, "supplier": z, "date": z, "total": z, "score": z}

    ln = np.array([s.invoice_number_normalized or "" for s in left], dtype=object)
    rn = np.array([s.invoice_number_normalized or "" for s in right], dtype=object)
    number = ((ln[:, None] == rn[None, :]) & (ln[:, None] != "")).astype(np.float32)

    lsup = [s.supplier_name_normalized or "" for s in left]
    rsup = [s.supplier_name_normalized or "" for s in right]
    supplier = process.cdist(lsup, rsup, scorer=fuzz.token_sort_ratio, dtype=np.float32) / 100.0
    supplier[np.array([not s for s in lsup]), :] = 0
    supplier[:, np.array([not s for s in rsup])] = 0

    big = 10**9  # "missing" sentinel, far outside any window
    ld = np.array([s.invoice_date.toordinal() if s.invoice_date else -big for s in left], dtype=np.int64)
    rd = np.array([s.invoice_date.toordinal() if s.invoice_date else big for s in right], dtype=np.int64)
    dates = (np.abs(ld[:, None] - rd[None, :]) <= cfg.date_window_days).astype(np.float32)

    # Totals: money is NUMERIC(18,4), so scaling by 10^4 gives exact integers (no float rounding).
    lt, lmask = _scaled([s.total for s in left])
    rt, rmask = _scaled([s.total for s in right])
    tol = int((cfg.tolerance * SCALE).to_integral_value())
    total = (lmask[:, None] & rmask[None, :] & (np.abs(lt[:, None] - rt[None, :]) <= tol)).astype(np.float32)
    lc = np.array([s.currency or "" for s in left], dtype=object)
    rc = np.array([s.currency or "" for s in right], dtype=object)
    conflict = (lc[:, None] != "") & (rc[None, :] != "") & (lc[:, None] != rc[None, :])
    total[conflict] = 0

    score = (
        cfg.weight_invoice_number * number
        + cfg.weight_supplier * supplier
        + cfg.weight_date * dates
        + cfg.weight_total * total
    )
    return {"invoice_number": number, "supplier": supplier, "date": dates, "total": total, "score": score}


def compare_fields(a: Side, b: Side, tolerance: Decimal) -> list[Discrepancy]:
    out: list[Discrepancy] = []
    for name in FIELDS_COMPARED:
        lv, rv = getattr(a, name), getattr(b, name)
        if lv is None and rv is None:
            continue
        if lv is None or rv is None:
            out.append(Discrepancy(name, "missing_left" if lv is None else "missing_right", _fmt(lv), _fmt(rv)))
            continue
        if name in AMOUNT_FIELDS:
            differs = abs(lv - rv) > tolerance
        elif name == "invoice_number":
            differs = a.invoice_number_normalized != b.invoice_number_normalized
        elif name == "supplier_name":
            differs = a.supplier_name_normalized != b.supplier_name_normalized
        elif name == "customer_name":
            differs = " ".join(str(lv).lower().split()) != " ".join(str(rv).lower().split())
        else:
            differs = lv != rv
        if differs:
            out.append(Discrepancy(name, "mismatch", _fmt(lv), _fmt(rv)))
    return out


def match(left: Sequence[Side], right: Sequence[Side], cfg: MatchConfig) -> list[MatchOutcome]:
    left_u, left_dups = split_duplicates(left)
    right_u, right_dups = split_duplicates(right)
    results: list[MatchOutcome] = [
        MatchOutcome("duplicate_left", left=c.key, duplicate_of=o.key, requires_review=True) for c, o in left_dups
    ] + [MatchOutcome("duplicate_right", right=c.key, duplicate_of=o.key, requires_review=True) for c, o in right_dups]

    comps = score_matrix(left_u, right_u, cfg)
    score = comps["score"]
    eps = 1e-6  # float weights: 0.5 + 0.2 + 0.1 + 0.2 must still reach a 1.0 threshold
    # Optimal one-to-one assignment: the pairing with the highest total score among pairs that reach the
    # review threshold. Greedy best-first can pair A1-B1 (0.9) and leave A2 and B2 unmatched when A1-B2 (0.85)
    # plus A2-B1 (0.85) is the better overall answer.
    pairs: list[tuple[float, int, int]] = []
    if score.size:
        eligible = score >= cfg.review_threshold - eps
        weights = np.where(eligible, score, 0.0)
        rows, cols = linear_sum_assignment(weights, maximize=True)
        pairs = sorted((-float(score[i, j]), int(i), int(j)) for i, j in zip(rows, cols, strict=True) if eligible[i, j])
    used_l: set[int] = set()
    used_r: set[int] = set()
    for neg, i, j in pairs:
        used_l.add(i)
        used_r.add(j)
        s = round(-neg, 4)
        a, b = left_u[i], right_u[j]
        disc = compare_fields(a, b, cfg.tolerance)
        auto = s >= cfg.auto_match_threshold - eps
        key_diff = any(d.kind == "mismatch" and d.field in KEY_FIELDS for d in disc)
        results.append(
            MatchOutcome(
                "matched" if auto else "needs_review",
                left=a.key,
                right=b.key,
                score=min(s, 1.0),
                breakdown={k: round(float(comps[k][i, j]), 4) for k in ("invoice_number", "supplier", "date", "total")},
                discrepancies=disc,
                requires_review=(not auto) or key_diff,
            )
        )
    results += [MatchOutcome("unmatched_left", left=s.key) for i, s in enumerate(left_u) if i not in used_l]
    results += [MatchOutcome("unmatched_right", right=s.key) for j, s in enumerate(right_u) if j not in used_r]
    for r in results:
        if r.outcome.startswith("unmatched"):
            r.requires_review = True
    return results
