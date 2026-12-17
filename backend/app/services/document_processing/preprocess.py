"""Image preprocessing before OCR: grayscale, upscale low-resolution input, denoise, contrast, deskew.

Every step is deterministic. Deskew uses a projection-profile search (robust to OpenCV's
minAreaRect angle conventions changing between versions).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

# Text below ~20 px cap height is read poorly; 200 DPI scans of 10-pt text sit above it.
TARGET_MIN_DPI = 200
MIN_SHORT_SIDE_PX = 1000
MAX_UPSCALE = 3.0
MAX_SKEW_DEG = 10.0


@dataclass(frozen=True, slots=True)
class PreprocessInfo:
    scale: float
    skew_deg: float
    width: int
    height: int


def _to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _upscale_factor(gray: np.ndarray, dpi: float | None, max_pixels: int | None = None) -> float:
    if dpi and dpi > 0:
        factor = TARGET_MIN_DPI / dpi
    else:
        factor = MIN_SHORT_SIDE_PX / min(gray.shape[:2])
    factor = min(max(factor, 1.0), MAX_UPSCALE)
    if max_pixels:
        # Never grow past the pixel budget the input was checked against (3x per side is 9x the pixels).
        h, w = gray.shape[:2]
        factor = min(factor, max(1.0, (max_pixels / (h * w)) ** 0.5))
    return float(factor)


def estimate_skew(gray: np.ndarray) -> float:
    """Angle in degrees (counter-clockwise positive) that makes text lines horizontal.

    Scores candidate rotations by the variance of the horizontal ink projection: aligned text lines
    give sharp peaks. Coarse 1-degree search, then 0.1-degree refinement.
    """
    h, w = gray.shape[:2]
    scale = 800 / max(h, w) if max(h, w) > 800 else 1.0
    small = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else gray
    _, ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if cv2.countNonZero(ink) < 50:
        return 0.0
    center = (ink.shape[1] / 2, ink.shape[0] / 2)

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rotated = cv2.warpAffine(ink, m, (ink.shape[1], ink.shape[0]), flags=cv2.INTER_NEAREST)
        return float(np.var(rotated.sum(axis=1, dtype=np.float64)))

    coarse = max(np.arange(-MAX_SKEW_DEG, MAX_SKEW_DEG + 0.5, 1.0), key=score)
    fine = max(np.arange(coarse - 1.0, coarse + 1.05, 0.1), key=score)
    return round(float(fine), 1)


def _rotate(gray: np.ndarray, angle: float) -> np.ndarray:
    h, w = gray.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    new_w, new_h = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += new_w / 2 - w / 2
    m[1, 2] += new_h / 2 - h / 2
    return cv2.warpAffine(gray, m, (new_w, new_h), flags=cv2.INTER_CUBIC, borderValue=255)


def preprocess(
    img: np.ndarray, dpi: float | None = None, max_pixels: int | None = None
) -> tuple[np.ndarray, PreprocessInfo]:
    """Return a cleaned grayscale image ready for OCR. `max_pixels` caps the upscaled size."""
    gray = _to_gray(img)
    factor = _upscale_factor(gray, dpi, max_pixels)
    if factor > 1.0:
        gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    gray = cv2.medianBlur(gray, 3)  # salt-and-pepper scan noise; cheap enough for 1,000-page runs
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    skew = estimate_skew(gray)
    if abs(skew) >= 0.3:
        gray = _rotate(gray, skew)
    return gray, PreprocessInfo(scale=factor, skew_deg=skew, width=gray.shape[1], height=gray.shape[0])
