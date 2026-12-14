"""Synthetic test documents. Every name, number and amount here is invented."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont


@dataclass
class SynthInvoice:
    number: str = "INV-1001"
    date: str = "2026-01-15"
    supplier: str = "Northwind Paper Co"
    customer: str = "Example Retail Group"
    currency: str = "USD"
    items: list[tuple[str, int, str]] = field(
        default_factory=lambda: [("A4 paper box", 2, "25.00"), ("Toner cartridge", 1, "50.00")]
    )
    tax_rate: Decimal = Decimal("0.10")

    @property
    def subtotal(self) -> Decimal:
        return sum((q * Decimal(p) for _, q, p in self.items), Decimal("0"))

    @property
    def tax(self) -> Decimal:
        return (self.subtotal * self.tax_rate).quantize(Decimal("0.01"))

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.tax

    def header_lines(self, page_marker: str | None = None) -> list[str]:
        lines = [
            self.supplier,
            "TAX INVOICE",
            f"Invoice Number: {self.number}",
            f"Invoice Date: {self.date}",
            f"Bill To: {self.customer}",
        ]
        if page_marker:
            lines.append(page_marker)
        return lines

    def item_lines(self) -> list[str]:
        sep = " " * 8  # wide gaps so OCR keeps columns apart
        out = [sep.join(["Description", "Qty", "Unit Price", "Amount"])]
        for desc, qty, price in self.items:
            out.append(sep.join([desc, str(qty), price, f"{qty * Decimal(price):.2f}"]))
        return out

    def total_lines(self) -> list[str]:
        return [
            f"Subtotal: {self.subtotal:.2f}",
            f"Tax (10%): {self.tax:.2f}",
            f"Total: {self.total:.2f} {self.currency}",
        ]

    def lines(self) -> list[str]:
        return self.header_lines() + [""] + self.item_lines() + [""] + self.total_lines()


def font(size: int = 28) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def text_image(
    lines: list[str], width: int = 1240, height: int = 1754, size: int = 28, margin: int = 80
) -> Image.Image:
    """A white page with black text, roughly A4 at 150 DPI."""
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    f = font(size)
    y = margin
    for line in lines:
        draw.text((margin, y), line, fill=0, font=f)
        y += int(size * 1.6)
    return img


def degrade(img: Image.Image, angle: float = 0.0, noise: float = 0.0, seed: int = 7) -> Image.Image:
    """Simulate a poor scan: rotation and salt-and-pepper noise."""
    out = img.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255) if angle else img
    if noise:
        rng = np.random.default_rng(seed)
        arr = np.array(out)
        mask = rng.random(arr.shape)
        arr[mask < noise / 2] = 0
        arr[mask > 1 - noise / 2] = 255
        out = Image.fromarray(arr)
    return out


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def add_text_page(doc: pymupdf.Document, lines: list[str]) -> None:
    page = doc.new_page(width=595, height=842)
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=11, fontname="helv")
        y += 16


def add_scanned_page(doc: pymupdf.Document, img: Image.Image) -> None:
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=png_bytes(img))


def write_pdf(path: Path, pages: list[tuple[str, list[str] | Image.Image]], password: str | None = None) -> Path:
    """pages: ("text", lines) for a digital page or ("scan", image) for an image-only page."""
    doc = pymupdf.open()
    for kind, content in pages:
        if kind == "text":
            add_text_page(doc, content)  # type: ignore[arg-type]
        else:
            add_scanned_page(doc, content)  # type: ignore[arg-type]
    if password:
        doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password + "-owner")
    else:
        doc.save(path)
    doc.close()
    return path
