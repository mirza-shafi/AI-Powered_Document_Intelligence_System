"""OCR engine interface. The RapidOCR implementation is in rapidocr_engine.py.

The default engine was chosen from observed results (see docs/decisions.md, ADR-003).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class OcrLine:
    text: str
    confidence: float  # 0..1
    # Axis-aligned box in source-image pixels: (x0, y0, x1, y1).
    bbox: tuple[float, float, float, float] | None = None


@dataclass(frozen=True, slots=True)
class OcrResult:
    lines: list[OcrLine] = field(default_factory=list)
    engine: str = ""
    duration_ms: float = 0.0

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @property
    def mean_confidence(self) -> float | None:
        if not self.lines:
            return None
        return sum(line.confidence for line in self.lines) / len(self.lines)


class OcrError(Exception):
    """Raised for unreadable input or engine failure. Carries a stable error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class OcrEngine(ABC):
    """Recognizes text in a single, already preprocessed page image."""

    name: str

    @abstractmethod
    def recognize(self, image: bytes) -> OcrResult:
        """Run OCR on an encoded image (PNG/JPEG/TIFF frame). Must not keep the image after returning."""

    def recognize_array(self, arr: np.ndarray) -> OcrResult:
        """Run OCR on a decoded grayscale or BGR array. Default: PNG-encode and call recognize()."""
        ok, buf = cv2.imencode(".png", arr)
        if not ok:
            raise OcrError("OCR_FAILED", "Image could not be encoded")
        return self.recognize(buf.tobytes())

    def warmup(self) -> None:  # noqa: B027 - optional hook
        """Load model weights ahead of the first request. Optional."""
