import pytest

from app.services.document_processing.ocr import OcrEngine, OcrLine, OcrResult

pytestmark = pytest.mark.unit


def test_engine_is_abstract() -> None:
    with pytest.raises(TypeError):
        OcrEngine()  # type: ignore[abstract]


def test_result_text_and_confidence() -> None:
    r = OcrResult(lines=[OcrLine("INVOICE INV-001", 0.9), OcrLine("Total 110.00", 0.7)], engine="t")
    assert r.text == "INVOICE INV-001\nTotal 110.00"
    assert r.mean_confidence == pytest.approx(0.8)
    assert OcrResult().mean_confidence is None
