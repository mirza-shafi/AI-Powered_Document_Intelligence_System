from datetime import date
from decimal import Decimal

import pytest

from app.services.extraction.normalize import (
    normalize_currency,
    normalize_invoice_number,
    normalize_name,
    numbers_in_text,
    parse_amount,
    parse_date,
    parse_decimal,
    parse_plain_decimal,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("110.00", Decimal("110.00")),
        ("1,234.50", Decimal("1234.50")),
        ("1.234,50", Decimal("1234.50")),
        ("$ 99", Decimal("99")),
        ("€12,5", Decimal("12.5")),
        ("(12.00)", Decimal("-12.00")),
        ("-3.10", Decimal("-3.10")),
        ("USD 1,000,000.01", Decimal("1000000.01")),
        (7, Decimal("7")),
        (0.1, Decimal("0.1")),
        ("", None),
        (None, None),
        ("abc", None),
        ("1.2.3", None),
        ("12,34,56", None),
    ],
)
def test_parse_decimal(raw, expected) -> None:
    assert parse_decimal(raw) == expected


def test_numbers_in_text_covers_both_separators() -> None:
    nums = numbers_in_text("Subtotal 1,234.50  Tax 12,5  Total (1.246,00) Qty 3")
    assert {Decimal("1234.50"), Decimal("12.5"), Decimal("1246.00"), Decimal("3")} <= nums


def test_numbers_in_text_keeps_columns_apart() -> None:
    nums = numbers_in_text("A4 paper box        2        25.00        50.00\nTotal 1 234.50")
    assert {Decimal("2"), Decimal("25.00"), Decimal("50.00"), Decimal("1234.50")} <= nums


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-01-15", (date(2026, 1, 15), False)),
        ("15 January 2026", (date(2026, 1, 15), False)),
        ("Jan 15, 2026", (date(2026, 1, 15), False)),
        ("January 15th, 2026", (date(2026, 1, 15), False)),
        ("15/01/2026", (date(2026, 1, 15), False)),  # 15 cannot be a month
        ("01/15/2026", (date(2026, 1, 15), False)),
        ("03/04/2026", (None, True)),  # 3 April or March 4: ambiguous
        ("05/05/2026", (date(2026, 5, 5), False)),  # same either way
        ("31/02/2026", (None, False)),
        ("not a date", (None, False)),
        ("2026-01-15T10:00:00", (date(2026, 1, 15), False)),
    ],
)
def test_parse_date(raw, expected) -> None:
    assert parse_date(raw) == expected


def test_normalizers() -> None:
    assert normalize_invoice_number("inv-001") == normalize_invoice_number("INV 001") == "INV001"
    assert normalize_invoice_number("  ") is None
    assert normalize_name("ACME Supplies Ltd.") == normalize_name("Acme  Supplies, Limited") == "acme supplies"
    assert normalize_name("Smith & Sons LLC") == "smith and sons"
    assert normalize_currency("usd") == "USD"
    assert normalize_currency("€") == "EUR"
    assert normalize_currency("$") is None
    assert normalize_currency("dollars") is None


@pytest.mark.parametrize("raw", ["0.125", "0,125"])
def test_leading_zero_is_never_a_thousands_group(raw) -> None:
    assert parse_decimal(raw) == Decimal("0.125")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1.250", (Decimal("1250"), True)),  # 1250 or 1.25
        ("1,250", (Decimal("1250"), True)),
        ("12.345", (Decimal("12345"), True)),
        ("1,234.50", (Decimal("1234.50"), False)),
        ("1.234.567", (Decimal("1234567"), False)),
        ("0.125", (Decimal("0.125"), False)),
        ("25.00", (Decimal("25.00"), False)),
        (None, (None, False)),
    ],
)
def test_parse_amount_flags_one_group_of_three(raw, expected) -> None:
    assert parse_amount(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("0.125", (Decimal("0.125"), False)),
        ("2.500", (Decimal("2.500"), False)),
        ("12.345", (Decimal("12.345"), False)),  # three-decimal currencies (KWD, BHD, OMR)
        ("-3.10", (Decimal("-3.10"), False)),
        ("1234", (Decimal("1234"), False)),
        ("1,234.50", (Decimal("1234.50"), False)),  # grouping kept by the model, but unambiguous
        ("1.234,50", (Decimal("1234.50"), False)),
        ("1,250", (Decimal("1250"), True)),  # 1250 or 1.25
        ("about ten", (None, True)),
        ("", (None, False)),
        (None, (None, False)),
    ],
)
def test_parse_plain_decimal_reads_llm_format_exactly(raw, expected) -> None:
    assert parse_plain_decimal(raw) == expected


@pytest.mark.parametrize("raw", ["03/04/26", "15/01/26", "26.01.15", "1-2-26"])
def test_two_digit_year_numeric_dates_are_ambiguous(raw) -> None:
    assert parse_date(raw) == (None, True)


def test_numbers_in_text_keeps_both_readings_of_one_group_of_three() -> None:
    assert {Decimal("1.250"), Decimal("1250")} <= numbers_in_text("Unit price 1.250")
