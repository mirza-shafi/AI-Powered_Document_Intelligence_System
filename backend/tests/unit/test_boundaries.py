import json

import pytest
from synthetic import SynthInvoice

from app.services.extraction.boundaries import detect_boundaries, page_signals, resolve_ambiguous
from app.services.extraction.cache import MemoryCache
from app.services.extraction.llm import LlmError, LlmProvider, LlmUsage

pytestmark = pytest.mark.unit


def _text(lines: list[str]) -> str:
    return "\n".join(lines)


def _pages(*texts: str) -> list[tuple[int, str]]:
    return list(enumerate(texts, start=1))


def _spans(units) -> list[list[int]]:
    return [u.pages for u in units]


A = SynthInvoice(number="INV-1001", supplier="Northwind Paper Co")
B = SynthInvoice(number="INV-2002", supplier="Blue Harbor Logistics")


def test_signals() -> None:
    sig = page_signals(1, _text(A.header_lines("Page 1 of 2")) + "\nTotal: 5.00")
    assert sig.invoice_number == "INV1001"
    assert (sig.page_x, sig.page_y) == (1, 2)
    assert sig.heading and sig.total_line
    assert sig.supplier_header == "northwind paper co"
    assert page_signals(2, "   \n ").blank


def test_invoice_date_is_not_taken_as_number() -> None:
    assert page_signals(1, "Invoice Date: 2026-01-15\nInvoice No: 77-A").invoice_number == "77A"


def test_two_single_page_invoices() -> None:
    units = detect_boundaries(_pages(_text(A.lines()), _text(B.lines())))
    assert _spans(units) == [[1], [2]]
    assert [u.invoice_number for u in units] == ["INV1001", "INV2002"]
    assert not any(u.ambiguous for u in units)


def test_invoice_spanning_pages_with_page_markers() -> None:
    p1 = _text(A.header_lines("Page 1 of 3") + A.item_lines())
    p2 = _text(["Page 2 of 3", "More items", "Stapler   1   12.00   12.00"])
    p3 = _text(["Page 3 of 3"] + A.total_lines())
    p4 = _text(B.header_lines("Page 1 of 1") + B.total_lines())
    units = detect_boundaries(_pages(p1, p2, p3, p4))
    assert _spans(units) == [[1, 2, 3], [4]]
    assert not any(u.ambiguous for u in units)


def test_continuation_without_markers_uses_repeated_invoice_number() -> None:
    p1 = _text(A.header_lines() + A.item_lines())
    p2 = _text([f"Invoice Number: {A.number} (continued)"] + A.total_lines())
    units = detect_boundaries(_pages(p1, p2, _text(B.lines())))
    assert _spans(units) == [[1, 2], [3]]


def test_unmarked_continuation_page_joins_current_invoice() -> None:
    p1 = _text(A.header_lines() + A.item_lines())
    p2 = _text(["Shipping   1   5.00   5.00"] + A.total_lines())
    units = detect_boundaries(_pages(p1, p2))
    assert _spans(units) == [[1, 2]] and not units[0].ambiguous


def test_page_after_total_without_signals_is_ambiguous() -> None:
    p2 = _text(["Terms and conditions apply.", "Payment within 30 days."])
    units = detect_boundaries(_pages(_text(A.lines()), p2))
    assert _spans(units) == [[1, 2]] and units[0].ambiguous


def test_terms_page_after_total_joins_as_ambiguous() -> None:
    p2 = _text(["Terms and conditions", "Goods remain our property until paid."])
    units = detect_boundaries(_pages(_text(A.lines()), p2))
    assert _spans(units) == [[1, 2]] and units[0].ambiguous


def test_supplier_change_after_total_starts_ambiguous_unit() -> None:
    p2 = _text(["Blue Harbor Logistics", "Statement of charges", "Freight   1   40.00   40.00", "Total: 40.00"])
    units = detect_boundaries(_pages(_text(A.lines()), p2))
    assert _spans(units) == [[1], [2]]
    assert units[1].ambiguous and not units[0].ambiguous


def test_blank_pages_attach_to_current_unit() -> None:
    units = detect_boundaries(_pages(_text(A.lines()), "", _text(B.lines())))
    assert _spans(units) == [[1, 2], [3]]


def test_document_without_invoice_number_is_ambiguous() -> None:
    units = detect_boundaries(_pages("Receipt\nThanks for shopping\nTotal 5.00"))
    assert units[0].ambiguous and units[0].invoice_number is None


class ScriptedProvider(LlmProvider):
    model = "fake-model"

    def __init__(self, replies: list[str | Exception]) -> None:
        self.replies = replies
        self.messages: list[list[dict]] = []

    def complete_json(self, *, messages, schema, schema_name, usage):
        self.messages.append(messages)
        usage.requests += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _ambiguous_doc():
    p1 = _text(["Receipt 1", "Coffee 3.00", "Total 3.00"])
    p2 = _text(["Receipt 2", "Tea 2.00", "Total 2.00"])
    p3 = _text(B.lines())
    return _pages(p1, p2, p3)


def test_llm_fallback_resolves_only_ambiguous_group() -> None:
    pages = _ambiguous_doc()
    units = detect_boundaries(pages)
    # Receipts without invoice numbers: split on weak evidence, so both are ambiguous.
    assert _spans(units) == [[1], [2], [3]]
    assert [u.ambiguous for u in units] == [True, True, False]
    provider = ScriptedProvider([json.dumps({"invoice_start_pages": [1]})])  # model: one invoice over pages 1-2
    usage = LlmUsage()
    resolved = resolve_ambiguous(units, dict(pages), provider, MemoryCache(), usage, 60)
    assert _spans(resolved) == [[1, 2], [3]]
    assert [u.resolved_by for u in resolved] == ["llm", "rules"]
    assert usage.requests == 1
    sent = provider.messages[0][1]["content"]
    assert '<page number="1">' in sent and '<page number="3">' not in sent  # page 3 was never sent


@pytest.mark.parametrize(
    "reply",
    [
        json.dumps({"invoice_start_pages": [2]}),
        json.dumps({"invoice_start_pages": [1, 9]}),
        "not json",
        LlmError("X", "boom"),
    ],
)
def test_invalid_llm_answer_keeps_rule_split(reply) -> None:
    pages = _ambiguous_doc()
    units = detect_boundaries(pages)
    resolved = resolve_ambiguous(units, dict(pages), ScriptedProvider([reply]), MemoryCache(), LlmUsage(), 60)
    assert _spans(resolved) == [[1], [2], [3]]


def test_llm_fallback_answer_is_cached() -> None:
    pages = _ambiguous_doc()
    cache, usage = MemoryCache(), LlmUsage()
    reply = json.dumps({"invoice_start_pages": [1]})
    resolve_ambiguous(detect_boundaries(pages), dict(pages), ScriptedProvider([reply]), cache, usage, 60)
    resolve_ambiguous(detect_boundaries(pages), dict(pages), ScriptedProvider([]), cache, usage, 60)
    assert usage.requests == 1 and usage.cache_hits == 1


def test_no_provider_means_rules_only() -> None:
    pages = _ambiguous_doc()
    units = detect_boundaries(pages)
    assert resolve_ambiguous(units, dict(pages), None, MemoryCache(), LlmUsage(), 60) == units
