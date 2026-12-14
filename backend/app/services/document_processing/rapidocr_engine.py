"""RapidOCR (ONNX Runtime) implementation of OcrEngine. Selected in ADR-003 from observed results."""

from __future__ import annotations

import statistics
import threading
import time

import cv2
import numpy as np

from app.services.document_processing.ocr import OcrEngine, OcrError, OcrLine, OcrResult


def _group_rows(boxes: list[tuple[float, float, float, float]], texts: list[str], scores: list[float]) -> list[OcrLine]:
    """Merge word/segment boxes on the same visual line into one line, left to right.

    Invoice rows ("Widget  2  50.00  100.00") often come back as separate boxes; keeping them on one
    line preserves the row structure the extractor needs.
    """
    items = sorted(zip(boxes, texts, scores, strict=True), key=lambda t: (t[0][1] + t[0][3]) / 2)
    if not items:
        return []
    median_h = statistics.median(b[3] - b[1] for b, _, _ in items) or 1.0
    rows: list[list[tuple]] = []
    for item in items:
        yc = (item[0][1] + item[0][3]) / 2
        if rows:
            last = rows[-1]
            last_yc = statistics.fmean((b[1] + b[3]) / 2 for b, _, _ in last)
            if abs(yc - last_yc) <= median_h * 0.5:
                last.append(item)
                continue
        rows.append([item])
    lines = []
    for row in rows:
        row.sort(key=lambda t: t[0][0])
        x0 = min(b[0] for b, _, _ in row)
        y0 = min(b[1] for b, _, _ in row)
        x1 = max(b[2] for b, _, _ in row)
        y1 = max(b[3] for b, _, _ in row)
        lines.append(
            OcrLine(
                text="  ".join(t for _, t, _ in row),
                confidence=float(statistics.fmean(s for _, _, s in row)),
                bbox=(x0, y0, x1, y1),
            )
        )
    return lines


class RapidOcrEngine(OcrEngine):
    name = "rapidocr"

    def __init__(self) -> None:
        self._engine = None
        self._lock = threading.Lock()

    def warmup(self) -> None:
        self._get()

    def _get(self):
        with self._lock:
            if self._engine is None:
                from rapidocr import RapidOCR  # heavy import; deferred until first use

                self._engine = RapidOCR()
            return self._engine

    def recognize(self, image: bytes) -> OcrResult:
        arr = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if arr is None:
            raise OcrError("OCR_FAILED", "Image could not be decoded")
        return self.recognize_array(arr)

    def recognize_array(self, arr: np.ndarray) -> OcrResult:
        started = time.perf_counter()
        if arr.ndim == 2:
            arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
        try:
            out = self._get()(arr)
        except Exception as exc:  # engine internals vary; map everything to one stable code
            raise OcrError("OCR_FAILED", "OCR engine failed on this image") from exc
        texts = [str(t) for t in (out.txts or [])]
        scores = [float(s) for s in (out.scores or [])]
        boxes = []
        for quad in out.boxes if out.boxes is not None else []:
            q = np.asarray(quad, dtype=float).reshape(-1, 2)
            boxes.append((float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()), float(q[:, 1].max())))
        lines = (
            _group_rows(boxes, texts, scores)
            if len(boxes) == len(texts)
            else [OcrLine(text=t, confidence=s) for t, s in zip(texts, scores, strict=False)]
        )
        return OcrResult(lines=lines, engine=self.name, duration_ms=(time.perf_counter() - started) * 1000)


_default_engine: OcrEngine | None = None
_default_lock = threading.Lock()


def get_ocr_engine(name: str = "rapidocr") -> OcrEngine:
    """Process-wide engine instance (model loaded once per worker process)."""
    global _default_engine
    with _default_lock:
        if _default_engine is None:
            if name != "rapidocr":
                raise ValueError(f"Unsupported OCR engine: {name}")
            _default_engine = RapidOcrEngine()
        return _default_engine
