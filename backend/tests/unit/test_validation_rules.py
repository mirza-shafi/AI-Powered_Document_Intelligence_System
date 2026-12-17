"""Validation rules: pure Decimal checks, no database or LLM."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.services.validation.rules import (
    DuplicateMatch,
    InvoiceInput,
    LineInput,
    requires_review,
    validate_invoice,
)

pytestmark = pytest.mark.unit

TOL = Decimal("0.01")
TODAY = date(2026, 6, 1)
D = Decimal


def good_invoice(**overrides) -> InvoiceInput:
    base = dict(
        invoice_number="INV-1001",
        invoice_date=date(2026, 3, 14),
        supplier_name="Northwind Supplies Ltd",
        customer_name="Contoso Retail",
        subtotal=D("100.00"),
        tax=D("10.00"),
        total=D("110.00"),
        currency="USD",
        line_items=[
            LineInput(1, "Paper A4", D("2"), D("25.00"), D("50.00")),
            LineInput(2, "Toner", D("1"), D("50.00"), D("50.00")),
        ],
    )
    base.update(overrides)
    return InvoiceInput(**base)


def run(inv: InvoiceInput, **kw):
    return validate_invoice(inv, tolerance=kw.pop("tolerance", TOL), today=TODAY, **kw)


def codes(results) -> list[str]:
    return [r.rule_code for r in results]


def test_clean_invoice_has_no_results():
    results = run(good_invoice())
    assert results == []
    assert requires_review(results) is False


@pytest.mark.parametrize("field", ["invoice_number", "invoice_date", "supplier_name", "total"])
def test_missing_required_field_is_error(field):
    kw = {field: None}
    if field == "total":
        kw["subtotal"] = None  # avoid a mismatch result as well
        kw["line_items"] = []
    results = [r for r in run(good_invoice(**kw)) if r.field == field]
    assert [(r.rule_code, r.severity) for r in results] == [("MISSING_FIELD", "error")]
    assert requires_review(run(good_invoice(**kw)))


@pytest.mark.parametrize("field", ["customer_name", "tax", "currency"])
def test_missing_optional_field_is_warning(field):
    kw = {field: None}
    if field == "tax":
        kw["total"] = D("100.00")
    results = run(good_invoice(**kw))
    assert [(r.rule_code, r.severity, r.field) for r in results] == [("MISSING_FIELD", "warning", field)]
    assert requires_review(results) is False


def test_missing_subtotal_falls_back_to_line_sum_for_total():
    results = run(good_invoice(subtotal=None))
    assert codes(results) == ["MISSING_FIELD"]
    bad = run(good_invoice(subtotal=None, total=D("120.00")))
    mismatch = [r for r in bad if r.rule_code == "TOTAL_MISMATCH"]
    assert mismatch and mismatch[0].expected == "110" and mismatch[0].actual == "120"


def test_unparseable_amount_is_invalid_numeric():
    results = run(good_invoice(tax=None, total=D("100.00"), raw_values={"tax": "ten dollars"}))
    assert [(r.rule_code, r.severity, r.actual) for r in results] == [("INVALID_NUMERIC", "error", "ten dollars")]


def test_unparseable_date_is_invalid_date():
    results = run(good_invoice(invoice_date=None, raw_values={"invoice_date": "31/31/2026"}))
    assert [(r.rule_code, r.severity) for r in results] == [("INVALID_DATE", "error")]


def test_ambiguous_date_is_error():
    results = run(good_invoice(invoice_date=None, raw_values={"invoice_date": "03/04/2026"}, date_ambiguous=True))
    assert [(r.rule_code, r.severity, r.actual) for r in results] == [("AMBIGUOUS_DATE", "error", "03/04/2026")]


def test_ungrounded_value_reported_as_not_in_source():
    results = run(good_invoice(customer_name=None, ungrounded_fields={"customer_name"}))
    assert [(r.rule_code, r.severity) for r in results] == [("VALUE_NOT_IN_SOURCE", "error")]


def test_unknown_currency_code():
    results = run(good_invoice(currency="XYZ"))
    assert [(r.rule_code, r.severity) for r in results] == [("INVALID_CURRENCY", "error")]
    raw_only = run(good_invoice(currency=None, raw_values={"currency": "dollarz"}))
    assert codes(raw_only) == ["INVALID_CURRENCY"]


def test_future_and_implausible_dates_are_warnings():
    future = run(good_invoice(invoice_date=date(2026, 6, 10)))
    assert [(r.rule_code, r.severity) for r in future] == [("FUTURE_DATE", "warning")]
    old = run(good_invoice(invoice_date=date(1999, 12, 31)))
    assert [(r.rule_code, r.severity) for r in old] == [("IMPLAUSIBLE_DATE", "warning")]
    tomorrow = run(good_invoice(invoice_date=date(2026, 6, 2)))  # time-zone slack of one day
    assert tomorrow == []


def test_negative_amounts_warn():
    inv = good_invoice(
        subtotal=D("-100.00"),
        tax=D("-10.00"),
        total=D("-110.00"),
        line_items=[LineInput(1, "Refund", D("1"), D("-100.00"), D("-100.00"))],
    )
    results = run(inv)
    assert sorted(r.field for r in results if r.rule_code == "NEGATIVE_AMOUNT") == ["subtotal", "tax", "total"]
    assert requires_review(results) is False


def test_tax_exceeding_subtotal_warns():
    inv = good_invoice(tax=D("150.00"), total=D("250.00"))
    assert [(r.rule_code, r.severity) for r in run(inv)] == [("TAX_EXCEEDS_SUBTOTAL", "warning")]


def test_line_amount_mismatch_and_tolerance():
    inv = good_invoice(line_items=[LineInput(1, "Paper", D("3"), D("33.33"), D("100.00"))])
    # 3 x 33.33 = 99.99: within 0.01 tolerance
    assert run(inv) == []
    strict = run(inv, tolerance=D("0.001"))
    hit = [r for r in strict if r.rule_code == "LINE_AMOUNT_MISMATCH"]
    assert hit and hit[0].expected == "99.99" and hit[0].actual == "100" and hit[0].line_number == 1
    assert hit[0].severity == "error"


def test_line_amount_missing_warns():
    inv = good_invoice(line_items=[LineInput(1, "Paper", D("2"), D("50.00"), None, line_item_id=7)])
    results = run(inv)
    assert [(r.rule_code, r.line_item_id) for r in results] == [("LINE_AMOUNT_MISSING", 7)]


def test_subtotal_mismatch():
    inv = good_invoice(subtotal=D("90.00"), total=D("100.00"))
    results = run(inv)
    assert codes(results) == ["SUBTOTAL_MISMATCH"]
    assert results[0].expected == "100" and results[0].actual == "90"


def test_total_mismatch_uses_decimal_not_float():
    # 0.2 + 0.1 must equal 0.3 exactly; with floats this would be off by 4e-17 (still inside
    # tolerance, but a zero tolerance makes the point).
    inv = good_invoice(subtotal=D("0.2"), tax=D("0.1"), total=D("0.3"), line_items=[])
    assert run(inv, tolerance=D("0")) == []
    bad = run(good_invoice(total=D("111.00")))
    assert [(r.rule_code, r.expected, r.actual) for r in bad] == [("TOTAL_MISMATCH", "110", "111")]


def test_total_mismatch_when_tax_missing_counts_zero():
    results = run(good_invoice(tax=None))
    assert sorted(codes(results)) == ["MISSING_FIELD", "TOTAL_MISMATCH"]
    msg = next(r.message for r in results if r.rule_code == "TOTAL_MISMATCH")
    assert "tax missing" in msg


def test_currency_inconsistent_in_document():
    results = run(good_invoice(), document_currencies={"USD", "EUR"})
    assert [(r.rule_code, r.severity, r.expected) for r in results] == [("CURRENCY_INCONSISTENT", "warning", "EUR")]
    assert run(good_invoice(), document_currencies={"USD"}) == []


def test_duplicate_is_error_and_names_key_fields():
    dup = DuplicateMatch(invoice_id="abc", document_id="doc1", document_name="batch.pdf")
    results = run(good_invoice(), duplicates=[dup], duplicate_fields=["supplier", "invoice_number"])
    assert [(r.rule_code, r.severity) for r in results] == [("DUPLICATE_INVOICE", "error")]
    assert "supplier, invoice number" in results[0].message and "batch.pdf" in results[0].message


def test_extraction_review_reasons_force_review():
    results = run(good_invoice(extraction_review_reasons=["input truncated"]))
    assert [(r.rule_code, r.severity) for r in results] == [("EXTRACTION_NEEDS_REVIEW", "error")]
    assert requires_review(results)


def test_multiple_injected_errors_all_reported():
    inv = good_invoice(
        invoice_number=None,
        subtotal=D("95.00"),
        total=D("200.00"),
        line_items=[
            LineInput(1, "Paper", D("2"), D("25.00"), D("45.00")),
            LineInput(2, "Toner", D("1"), D("50"), D("50")),
        ],
    )
    got = set(codes(run(inv)))
    assert {"MISSING_FIELD", "LINE_AMOUNT_MISMATCH", "TOTAL_MISMATCH"} <= got
    assert "SUBTOTAL_MISMATCH" not in got  # 45 + 50 = 95 matches the stated subtotal


@pytest.mark.parametrize(
    "corrected,expected",
    [
        (set(), ["uncertain fields: subtotal, total", "invoice boundaries were ambiguous"]),
        ({"total"}, ["uncertain fields: subtotal", "invoice boundaries were ambiguous"]),
        ({"subtotal", "total", "customer_name"}, ["invoice boundaries were ambiguous"]),
        ({"extraction_review"}, []),
    ],
)
def test_corrections_clear_only_the_reasons_they_address(corrected, expected) -> None:
    from app.services.validation.service import open_review_reasons

    reasons = ["uncertain fields: subtotal, total", "invoice boundaries were ambiguous"]
    assert open_review_reasons(reasons, corrected) == expected


def test_line_item_correction_clears_line_item_uncertainty() -> None:
    from app.services.validation.service import open_review_reasons

    assert open_review_reasons(["uncertain fields: line_items"], {"line_items[2]"}) == []
