"""Unit tests for the evaluation scoring and the seeded dataset generator."""

from __future__ import annotations

import json
from decimal import Decimal

import pymupdf
import pytest
from evallib import metrics as m
from evallib import synth

pytestmark = pytest.mark.unit


def truth_inv(tid="T1", number="INV-1", page=1, total="110.00", lines=None, findings=None, **fields):
    f = {
        "invoice_number": number,
        "invoice_date": "2026-03-01",
        "supplier_name": "Northwind Paper Co",
        "customer_name": "Example Retail Group",
        "subtotal": "100.00",
        "tax": "10.00",
        "total": total,
        "currency": "USD",
    }
    f.update(fields)
    return {
        "truth_id": tid,
        "location": {"page_start": page, "page_end": page},
        "fields": f,
        "line_items": lines or [],
        "expected_findings": findings or [],
    }


def pred_inv(pid="p1", number="INV-1", page=1, total="110.00", errors=(), lines=(), **fields):
    p = {
        "id": pid,
        "invoice_number": number,
        "invoice_date": "2026-03-01",
        "supplier_name": "Northwind Paper Co",
        "customer_name": "Example Retail Group",
        "subtotal": "100.00",
        "tax": "10.00",
        "total": total,
        "currency": "USD",
        "page_start": page,
        "line_items": list(lines),
        "validation_errors": list(errors),
    }
    p.update(fields)
    return p


# --- normalisation and field accuracy ---------------------------------------------------------------


def test_field_normalisation_rules():
    assert m.field_correct("supplier_name", "Northwind  Paper Co", " northwind paper co ")
    assert not m.field_correct("supplier_name", "Northwind Paper Co", "Northwind Paper")
    assert m.field_correct("total", "110.00", "110")  # Decimal compare, exact value
    assert not m.field_correct("total", "110.00", "110.01")
    assert m.field_correct("currency", "USD", "usd")
    assert m.field_correct("customer_name", None, None)
    assert not m.field_correct("customer_name", None, "Example Retail Group")  # invented value is wrong
    assert not m.field_correct("customer_name", "Example Retail Group", None)  # missed value is wrong


def test_unpaired_truth_counts_every_field_wrong():
    score = m.FieldScore()
    score.add(truth_inv(), None, "T1")
    assert score.overall() == 0.0
    assert len(score.errors) == len(m.HEADER_FIELDS)


def test_field_accuracy_per_field():
    score = m.FieldScore()
    score.add(truth_inv(), pred_inv(total="999.00"), "T1")
    per = score.per_field()
    assert per["total"] == 0.0 and per["supplier_name"] == 1.0
    assert score.overall() == 7 / 8


# --- pairing ----------------------------------------------------------------------------------------


def test_pairing_uses_number_then_location_and_reports_extras():
    truth = [truth_inv("T1", "INV-1", 1), truth_inv("T2", "INV-2", 2)]
    preds = [pred_inv("b", "inv 2", 2), pred_inv("a", "INV-1", 1), pred_inv("x", "ZZZ-9", 3, total="1.00")]
    pairs, extra = m.pair_invoices(truth, preds)
    assert [(t["truth_id"], p["id"]) for t, p in pairs] == [("T1", "a"), ("T2", "b")]
    assert [p["id"] for p in extra] == ["x"]


def test_pairing_by_location_when_number_is_misread():
    pairs, extra = m.pair_invoices([truth_inv("T1", "INV-1", 1)], [pred_inv("a", "1NV-1", 1)])
    assert pairs[0][1]["id"] == "a" and not extra


def test_pairing_needs_number_or_location():
    pairs, extra = m.pair_invoices([truth_inv("T1", "INV-1", 1)], [pred_inv("a", "OTHER", 5)])
    assert pairs[0][1] is None and len(extra) == 1


def test_spreadsheet_location_uses_sheet_and_row():
    t = truth_inv("R1")
    t["location"] = {"sheet": "March", "row": 3}
    p = pred_inv("a", "OTHER", page=None, sheet_name="March", row_start=3)
    assert m.pair_invoices([t], [p])[0][0][1]["id"] == "a"
    p["sheet_name"] = "Adjustments"
    assert m.pair_invoices([t], [p])[0][0][1] is None


# --- line items -------------------------------------------------------------------------------------


def test_line_items_match_on_description_and_amount_one_to_one():
    truth = [{"description": "Toner", "amount": "50.00"}, {"description": "Toner", "amount": "50.00"}]
    preds = [{"description": "toner", "amount": "50"}, {"description": "Paper", "amount": "50.00"}]
    assert m.line_matches(truth, preds) == 1
    assert m.prf(1, 2, 2) == {"precision": 0.5, "recall": 0.5, "f1": 0.5, "tp": 1, "predicted": 2, "true": 2}
    assert m.prf(0, 0, 3)["precision"] is None


# --- validation -------------------------------------------------------------------------------------


def err(rule, field=None, line_item_id=None):
    return {"rule_code": rule, "field": field, "line_item_id": line_item_id, "severity": "error"}


def test_validation_tp_fp_fn_per_rule():
    t = truth_inv(
        findings=[
            {"rule_code": "TOTAL_MISMATCH", "field": "total", "line_number": None},
            {"rule_code": "LINE_AMOUNT_MISMATCH", "field": "line_items.amount", "line_number": 2},
        ]
    )
    p = pred_inv(
        errors=[
            err("TOTAL_MISMATCH", "total"),
            err("LINE_AMOUNT_MISMATCH", "line_items.amount", 11),  # line 1 flagged, line 2 expected
            err("EXTRACTION_NEEDS_REVIEW"),  # not a scored rule
        ],
        lines=[{"id": 11, "line_number": 1}, {"id": 12, "line_number": 2}],
    )
    v = m.ValidationScore()
    v.add_invoice(t, p)
    s = v.summary()
    assert (s["tp"], s["fp"], s["fn"]) == (1, 1, 1)
    assert s["per_rule"]["TOTAL_MISMATCH"]["precision"] == 1.0
    assert s["per_rule"]["LINE_AMOUNT_MISMATCH"]["recall"] == 0.0
    assert s["unscored_flags"] == {"EXTRACTION_NEEDS_REVIEW": 1}


def test_duplicates_score_by_group_not_by_copy():
    v = m.ValidationScore()
    flagged = pred_inv("b", errors=[err("DUPLICATE_INVOICE", "invoice_number")])
    v.add_duplicates([["T1", "T2"]], {"T1": pred_inv("a"), "T2": flagged}, [])
    assert (v.tp["DUPLICATE_INVOICE"], v.fp["DUPLICATE_INVOICE"], v.fn["DUPLICATE_INVOICE"]) == (1, 0, 0)

    v = m.ValidationScore()
    v.add_duplicates([["T1", "T2"]], {"T1": pred_inv("a"), "T2": pred_inv("b"), "T3": flagged}, [])
    assert (v.tp["DUPLICATE_INVOICE"], v.fp["DUPLICATE_INVOICE"], v.fn["DUPLICATE_INVOICE"]) == (0, 1, 1)


# --- cross-verification -----------------------------------------------------------------------------


def test_verification_scoring_maps_rows_through_truth_ids():
    expected = [
        {"left": "T1", "right": "R1", "outcome": "matched", "discrepancy_fields": []},
        {"left": "T2", "right": "R2", "outcome": "needs_review", "discrepancy_fields": ["total"]},
        {"left": "T3", "right": None, "outcome": "unmatched_left", "discrepancy_fields": []},
    ]
    rows = [
        {"outcome": "matched", "left_invoice_id": "a", "right_invoice_id": "r1", "discrepancies": []},
        {
            "outcome": "matched",  # wrong: should need review
            "left_invoice_id": "b",
            "right_invoice_id": "r2",
            "discrepancies": [{"field": "total", "kind": "mismatch"}],
        },
        {"outcome": "unmatched_left", "left_invoice_id": "c", "right_invoice_id": None, "discrepancies": None},
    ]
    ids = {"a": "T1", "b": "T2", "c": "T3", "r1": "R1", "r2": "R2"}
    s = m.score_verification(expected, rows, ids)
    assert (s["correct"], s["expected"], s["accuracy"]) == (2, 3, round(2 / 3, 4))
    assert s["discrepancy_recall"] == 1.0
    assert s["detail"][1]["got"] == ["matched"]


def test_boundary_prf_exact_ranges():
    s = m.boundary_prf([(1, 1), (2, 3), (4, 4)], [(1, 1), (2, 2), (3, 3), (4, 4)])
    assert (s["tp"], s["predicted"], s["true"]) == (2, 4, 3)


# --- generator --------------------------------------------------------------------------------------


def test_injected_defects_produce_expected_findings():
    import random

    rng = random.Random(1)
    inv = synth.make_invoice(rng, "T1", "INV-1", layout="classic", n_lines=3)
    assert synth.expected_findings(inv) == []
    synth.wrong_line_amount(inv, 1, Decimal("10.00"))
    assert [f["rule_code"] for f in synth.expected_findings(inv)] == ["LINE_AMOUNT_MISMATCH"]
    assert synth.expected_findings(inv)[0]["line_number"] == 2

    inv = synth.make_invoice(rng, "T2", "INV-2", layout="modern")
    synth.wrong_subtotal(inv, Decimal("25.00"))
    assert [f["rule_code"] for f in synth.expected_findings(inv)] == ["SUBTOTAL_MISMATCH"]

    inv = synth.omit_tax(synth.omit_customer(synth.make_invoice(rng, "T3", "INV-3", layout="compact")))
    got = {(f["rule_code"], f["field"]) for f in synth.expected_findings(inv)}
    assert got == {("MISSING_FIELD", "customer_name"), ("MISSING_FIELD", "tax")}


def test_rendered_page_contains_truth_values():
    import random

    inv = synth.make_invoice(random.Random(3), "T1", "NW/26/42", layout="modern", currency="GBP")
    doc = pymupdf.open()
    synth.add_digital_page(doc, synth.page_rows(inv)[0])
    text = doc[0].get_text("text", sort=True)
    assert "NW/26/42" in text and inv.supplier in text and synth.money_grouped(inv.total) in text


def test_generator_is_deterministic_and_complete(tmp_path):
    import generate_dataset as gen

    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    ta = gen.build_labelled(123, a)
    tb = gen.build_labelled(123, b)
    assert json.dumps(ta, sort_keys=True) == json.dumps(tb, sort_keys=True)
    for name in ("multi_invoice.pdf", "march_batch.pdf"):
        pa, pb = pymupdf.open(a / name), pymupdf.open(b / name)
        assert [p.get_text() for p in pa] == [p.get_text() for p in pb]

    docs = {d["file"]: d for d in ta["documents"]}
    for d in docs.values():
        assert (a / d["file"]).exists()
    assert docs["password_protected.pdf"]["expected_error_code"] == "PASSWORD_PROTECTED"
    assert docs["corrupt_truncated.pdf"]["expected_review_reason"]
    groups = {tuple(t["duplicate_group"]) for d in docs.values() for t in d["invoices"] if t["duplicate_group"]}
    assert len(groups) == 4  # re-issued copy, two shared vendor invoices, one repeated ledger row
    verification_ids = {e[side] for v in ta["verification"] for e in v["expected"] for side in ("left", "right")} - {
        None
    }
    all_ids = {t["truth_id"] for d in docs.values() for t in d["invoices"]}
    assert verification_ids <= all_ids
    assert gen.build_labelled(124, tmp_path)["documents"] != ta["documents"]  # the seed matters
