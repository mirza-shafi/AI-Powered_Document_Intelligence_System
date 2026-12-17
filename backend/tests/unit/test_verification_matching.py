"""Cross-verification scoring and assignment (pure functions)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.core.config import Settings
from app.services.verification.matching import MatchConfig, Side, compare_fields, match, score_matrix
from app.services.verification.service import match_config

pytestmark = pytest.mark.unit
D = Decimal

CFG = MatchConfig(
    weight_invoice_number=0.5,
    weight_supplier=0.2,
    weight_date=0.1,
    weight_total=0.2,
    date_window_days=3,
    auto_match_threshold=0.85,
    review_threshold=0.6,
    tolerance=D("0.01"),
)


def inv(key: str, number="INV-1", supplier="northwind paper co", day=15, total="110.00", **kw) -> Side:
    return Side(
        key=key,
        invoice_number=number,
        invoice_number_normalized=number.replace("-", "").upper() if number else None,
        invoice_date=date(2026, 1, day) if day else None,
        supplier_name=supplier.title() if supplier else None,
        supplier_name_normalized=supplier,
        total=D(total) if total else None,
        currency=kw.pop("currency", "USD"),
        **kw,
    )


def by_outcome(results):
    out: dict[str, list] = {}
    for r in results:
        out.setdefault(r.outcome, []).append(r)
    return out


def test_default_settings_give_default_config():
    cfg = match_config(Settings(_env_file=None))
    assert cfg.as_dict()["weights"] == {"invoice_number": 0.5, "supplier": 0.2, "date": 0.1, "total": 0.2}
    assert (cfg.auto_match_threshold, cfg.review_threshold, cfg.date_window_days) == (0.85, 0.6, 3)


def test_identical_invoices_match_with_full_score():
    [r] = match([inv("a")], [inv("b")], CFG)
    assert (r.outcome, r.left, r.right, r.score) == ("matched", "a", "b", 1.0)
    assert r.breakdown == {"invoice_number": 1.0, "supplier": 1.0, "date": 1.0, "total": 1.0}
    assert r.discrepancies == [] and r.requires_review is False


def test_score_components_and_weights():
    comps = score_matrix([inv("a")], [inv("b", day=17, supplier="northwind paper company", total="110.01")], CFG)
    assert comps["invoice_number"][0, 0] == 1 and comps["date"][0, 0] == 1  # 2 days apart, window 3
    assert comps["total"][0, 0] == 1  # within 0.01 tolerance
    assert 0.8 < comps["supplier"][0, 0] < 1
    far = score_matrix([inv("a")], [inv("b", day=25, total="110.02")], CFG)
    assert far["date"][0, 0] == 0 and far["total"][0, 0] == 0


def test_amount_difference_needs_review_with_discrepancy():
    [r] = match([inv("a")], [inv("b", total="120.00")], CFG)
    assert r.outcome == "needs_review" and r.score == pytest.approx(0.8)
    assert r.requires_review
    assert [(d.field, d.kind, d.left, d.right) for d in r.discrepancies] == [("total", "mismatch", "110", "120")]


def test_number_typo_falls_below_review_threshold():
    results = match([inv("a", number="INV-1")], [inv("b", number="INV-7")], CFG)
    assert sorted(r.outcome for r in results) == ["unmatched_left", "unmatched_right"]
    assert all(r.requires_review for r in results)


def test_currency_conflict_zeroes_total_component():
    [r] = match([inv("a")], [inv("b", currency="EUR")], CFG)
    assert r.breakdown["total"] == 0 and r.outcome == "needs_review"
    assert ("currency", "mismatch") in [(d.field, d.kind) for d in r.discrepancies]


def test_missing_values_score_zero_and_are_listed():
    [r] = match([inv("a")], [inv("b", day=None, supplier=None)], CFG)
    assert r.breakdown["date"] == 0 and r.breakdown["supplier"] == 0
    assert r.score == pytest.approx(0.7) and r.outcome == "needs_review"
    kinds = {(d.field, d.kind) for d in r.discrepancies}
    assert {("invoice_date", "missing_right"), ("supplier_name", "missing_right")} <= kinds


def test_one_to_one_assignment_prefers_best_pair():
    left = [inv("a1", number="INV-1"), inv("a2", number="INV-2", total="50.00")]
    right = [inv("b2", number="INV-2", total="50.00"), inv("b1", number="INV-1")]
    pairs = {(r.left, r.right) for r in match(left, right, CFG) if r.outcome == "matched"}
    assert pairs == {("a1", "b1"), ("a2", "b2")}


def test_assignment_maximises_total_score_not_the_single_best_pair():
    # a1-b1 is the best single pair (1.0), but taking it leaves a2 and b2 with nothing (a2-b2 is 0.5).
    # a1-b2 (0.7) plus a2-b1 (0.7) reviews both invoices instead of leaving two unmatched.
    left = [inv("a1"), inv("a2", supplier="blue harbor logistics", day=5)]
    right = [inv("b1"), inv("b2", day=25, total="999.00")]
    results = by_outcome(match(left, right, CFG))
    assert sorted((r.left, r.right) for r in results["needs_review"]) == [("a1", "b2"), ("a2", "b1")]
    assert "unmatched_left" not in results and "unmatched_right" not in results


def test_one_right_invoice_cannot_match_twice():
    left = [inv("a1"), inv("a2", supplier="other supplier", day=1)]
    results = by_outcome(match(left, [inv("b")], CFG))
    assert [(r.left, r.right) for r in results["matched"]] == [("a1", "b")]
    assert [r.left for r in results["unmatched_left"]] == ["a2"]


def test_duplicates_within_a_side_are_reported_and_not_matched():
    left = [inv("a1", duplicate_key="k1"), inv("a2", duplicate_key="k1")]
    right = [
        inv("b1", duplicate_key="k1"),
        inv("b2", duplicate_key="k1"),
        inv("b3", number="INV-9", duplicate_key="k9"),
    ]
    res = by_outcome(match(left, right, CFG))
    assert [(r.left, r.duplicate_of) for r in res["duplicate_left"]] == [("a2", "a1")]
    assert [(r.right, r.duplicate_of) for r in res["duplicate_right"]] == [("b2", "b1")]
    assert [(r.left, r.right) for r in res["matched"]] == [("a1", "b1")]
    assert [r.right for r in res["unmatched_right"]] == ["b3"]


def test_threshold_reached_despite_float_weights():
    cfg = MatchConfig(0.5, 0.2, 0.1, 0.2, 3, 1.0, 1.0, D("0.01"))
    [r] = match([inv("a")], [inv("b")], cfg)
    assert r.outcome == "matched"


def test_empty_sides():
    assert match([], [], CFG) == []
    assert [r.outcome for r in match([inv("a")], [], CFG)] == ["unmatched_left"]
    assert [r.outcome for r in match([], [inv("b")], CFG)] == ["unmatched_right"]


def test_compare_fields_amounts_use_tolerance():
    a = inv("a", tax=D("10.00"))
    b = inv("b", tax=D("10.004"))
    assert compare_fields(a, b, D("0.01")) == []


def test_large_sides_are_fast_enough():
    import time

    left = [inv(f"a{i}", number=f"INV-{i}", total=f"{i}.00") for i in range(1500)]
    right = [inv(f"b{i}", number=f"INV-{i}", total=f"{i}.00") for i in range(1500)]
    t = time.perf_counter()
    results = match(left, right, CFG)
    elapsed = time.perf_counter() - t
    assert sum(r.outcome == "matched" for r in results) == 1500
    assert elapsed < 20, elapsed
