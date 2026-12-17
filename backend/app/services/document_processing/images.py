"""JPG / PNG / TIFF (including multi-frame TIFF): one page per frame, preprocessed then OCRed."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageSequence, UnidentifiedImageError

from app.services.document_processing.errors import ErrorCode, ProcessingError
from app.services.document_processing.ocr import OcrEngine, OcrError
from app.services.document_processing.preprocess import preprocess
from app.services.document_processing.types import PageResult


def _frame_dpi(frame: Image.Image) -> float | None:
    dpi = frame.info.get("dpi")
    try:
        value = float(dpi[0]) if dpi else None
    except (TypeError, ValueError, IndexError):
        return None
    return value if value and value > 1 else None  # some writers store 1 or 0 for "unknown"


def iter_image_pages(path: Path, engine: OcrEngine, *, max_pixels: int, max_frames: int) -> Iterator[PageResult]:
    Image.MAX_IMAGE_PIXELS = max_pixels  # Pillow's own decompression-bomb guard as a second line
    try:
        img = Image.open(path)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ProcessingError(ErrorCode.CORRUPT_FILE, "Image is corrupt or unreadable") from exc

    with img:
        for index, frame in enumerate(ImageSequence.Iterator(img)):
            if index >= max_frames:
                raise ProcessingError(ErrorCode.TOO_MANY_PAGES, f"Image has more than {max_frames} frames")
            width, height = frame.size
            if width * height > max_pixels:
                raise ProcessingError(ErrorCode.IMAGE_TOO_LARGE, "Image dimensions exceed the allowed size")
            started = time.perf_counter()
            result = PageResult(page_number=index + 1, method="ocr")
            try:
                frame.load()
                # Phone photos store rotation as an EXIF tag, not in the pixels; turn the page upright first.
                arr = np.asarray(ImageOps.exif_transpose(frame).convert("L"))
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                if index == 0:
                    raise ProcessingError(ErrorCode.CORRUPT_FILE, "Image is corrupt or truncated") from exc
                result.error_code, result.error_message = ErrorCode.CORRUPT_FILE.value, "Frame is corrupt"
                result.duration_ms = int((time.perf_counter() - started) * 1000)
                yield result
                return  # later frames of a damaged TIFF cannot be located reliably
            dpi = _frame_dpi(frame)
            try:
                cleaned, info = preprocess(arr, dpi=dpi, max_pixels=max_pixels)
                del arr
                result.details.update(source_dpi=dpi, scale=round(info.scale, 2), skew_deg=info.skew_deg)
                ocr = engine.recognize_array(cleaned)
                result.text = ocr.text
                if ocr.mean_confidence is not None:
                    result.ocr_confidence = round(ocr.mean_confidence, 4)
            except OcrError as exc:
                result.error_code, result.error_message = ErrorCode.OCR_FAILED.value, str(exc)
            except cv2.error:  # a frame OpenCV cannot process (odd depth, degenerate size): this page only
                result.error_code, result.error_message = ErrorCode.PAGE_FAILED.value, "Frame could not be processed"
            result.duration_ms = int((time.perf_counter() - started) * 1000)
            yield result
