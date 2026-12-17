"""Real RapidOCR runs on synthetic images (no network: models ship inside the wheel)."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from synthetic import SynthInvoice, degrade, text_image

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.images import iter_image_pages
from app.services.document_processing.preprocess import estimate_skew, preprocess
from app.services.document_processing.rapidocr_engine import RapidOcrEngine

pytestmark = pytest.mark.unit
MAX_PIXELS = 60_000_000


@pytest.fixture(scope="module")
def engine() -> RapidOcrEngine:
    e = RapidOcrEngine()
    e.warmup()
    return e


def _flat(text: str) -> str:
    return "".join(text.upper().split())


def test_rapidocr_reads_clean_invoice_text(engine: RapidOcrEngine, tmp_path: Path) -> None:
    inv = SynthInvoice()
    path = tmp_path / "clean.png"
    text_image(inv.lines()).save(path, dpi=(150, 150))
    [page] = list(iter_image_pages(path, engine, max_pixels=MAX_PIXELS, max_frames=10))
    flat = _flat(page.text)
    for expected in ("INV-1001", "Subtotal:100.00", "Total:110.00USD", "NorthwindPaperCo"):
        assert _flat(expected) in flat, page.text
    assert page.method == "ocr" and page.error_code is None
    assert page.ocr_confidence is not None and page.ocr_confidence > 0.85
    # Row grouping keeps a line item on one line.
    assert any("Toner" in ln and "50.00" in ln for ln in page.text.splitlines())


def test_rapidocr_on_skewed_noisy_jpeg(engine: RapidOcrEngine, tmp_path: Path) -> None:
    inv = SynthInvoice(number="INV-2002")
    path = tmp_path / "poor.jpg"
    degrade(text_image(inv.lines()), angle=4.0, noise=0.02).convert("RGB").save(path, quality=70)
    [page] = list(iter_image_pages(path, engine, max_pixels=MAX_PIXELS, max_frames=10))
    assert abs(page.details["skew_deg"]) >= 3.0  # deskew detected the rotation
    assert "INV-2002" in _flat(page.text)
    assert _flat("Total: 110.00") in _flat(page.text)


def test_low_resolution_input_is_upscaled(engine: RapidOcrEngine, tmp_path: Path) -> None:
    path = tmp_path / "small.png"
    text_image(["Invoice Number: INV-3003", "Total: 12.00"], width=420, height=140, size=14, margin=10).save(
        path, dpi=(72, 72)
    )
    [page] = list(iter_image_pages(path, engine, max_pixels=MAX_PIXELS, max_frames=10))
    assert page.details["scale"] > 2.0
    assert "INV-3003" in _flat(page.text)


def test_multi_frame_tiff_gives_one_page_per_frame(engine: RapidOcrEngine, tmp_path: Path) -> None:
    frames = [text_image([f"Invoice Number: INV-40{i}", "Total: 10.00"], height=400) for i in range(3)]
    path = tmp_path / "multi.tiff"
    frames[0].save(path, save_all=True, append_images=frames[1:], compression="tiff_lzw")
    pages = list(iter_image_pages(path, engine, max_pixels=MAX_PIXELS, max_frames=10))
    assert [p.page_number for p in pages] == [1, 2, 3]
    for i, page in enumerate(pages):
        assert f"INV-40{i}" in _flat(page.text)


def test_truncated_image_is_corrupt(engine: RapidOcrEngine, tmp_path: Path) -> None:
    good = tmp_path / "g.jpg"
    text_image(["x"]).convert("RGB").save(good)
    bad = tmp_path / "b.jpg"
    bad.write_bytes(good.read_bytes()[:400])
    with pytest.raises(ProcessingError) as exc:
        list(iter_image_pages(bad, engine, max_pixels=MAX_PIXELS, max_frames=10))
    assert exc.value.code == ErrorCode.CORRUPT_FILE


def test_oversized_image_rejected(engine: RapidOcrEngine, tmp_path: Path) -> None:
    path = tmp_path / "huge.png"
    Image.new("L", (3000, 3000), 255).save(path)
    with pytest.raises(ProcessingError) as exc:
        list(iter_image_pages(path, engine, max_pixels=1_000_000, max_frames=10))
    assert exc.value.code in (ErrorCode.IMAGE_TOO_LARGE, ErrorCode.CORRUPT_FILE)


@pytest.mark.parametrize("angle", [-6.0, -2.5, 0.0, 3.0, 7.5])
def test_estimate_skew_recovers_rotation(angle: float) -> None:
    img = degrade(text_image(SynthInvoice().lines()), angle=angle)
    # PIL rotates counter-clockwise for positive angles; correcting needs the opposite sign.
    assert estimate_skew(np.array(img)) == pytest.approx(-angle, abs=0.6)


def test_preprocess_outputs_grayscale_and_scale() -> None:
    rgb = np.full((300, 400, 3), 255, dtype=np.uint8)
    out, info = preprocess(rgb, dpi=100)
    assert out.ndim == 2 and info.scale == pytest.approx(2.0)


def test_upscale_never_exceeds_the_pixel_budget() -> None:
    gray = np.full((1000, 1000), 255, dtype=np.uint8)  # 1 MP at 70 DPI would be upscaled ~2.9x
    out, info = preprocess(gray, dpi=70, max_pixels=4_000_000)
    assert out.shape[0] * out.shape[1] <= 4_000_000 * 1.01 and info.scale == pytest.approx(2.0, abs=0.01)


def test_exif_orientation_is_applied_before_ocr(tmp_path: Path) -> None:
    from app.services.document_processing.ocr import OcrEngine, OcrResult

    class Shapes(OcrEngine):
        name = "shapes"

        def __init__(self) -> None:
            self.seen: list[tuple[int, int]] = []

        def recognize(self, image: bytes) -> OcrResult:  # pragma: no cover - not used here
            raise AssertionError

        def recognize_array(self, arr) -> OcrResult:
            self.seen.append(arr.shape[:2])
            return OcrResult(lines=[], engine=self.name)

    # A portrait page photographed sideways: pixels stored landscape (rotated 90 degrees counter-clockwise),
    # EXIF orientation 6 tells viewers to turn it clockwise.
    upright = Image.new("RGB", (600, 900), "white")
    exif = Image.Exif()
    exif[0x0112] = 6
    path = tmp_path / "sideways.jpg"
    upright.rotate(90, expand=True).save(path, quality=90, exif=exif)
    engine = Shapes()
    list(iter_image_pages(path, engine, max_pixels=MAX_PIXELS, max_frames=10))
    height, width = engine.seen[0]
    assert height > width  # OCR received the upright (portrait) page
