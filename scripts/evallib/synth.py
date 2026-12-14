"""Seeded synthetic invoices: data model, injected defects, expected validation findings, rendering.

Every supplier, customer, number and amount here is invented. Nothing reads real documents.
The same seed gives the same invoices, the same page text and the same ground truth.

Ground truth records what is printed on the page. If a defect is injected (say a wrong subtotal), the
truth holds the wrong printed value, and the expected validation findings say which rule should fire.
"""

from __future__ import annotations

import io
import random
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

CENT = Decimal("0.01")
TOLERANCE = Decimal("0.01")  # same default as VALIDATION_ROUNDING_TOLERANCE

SUPPLIERS = (
    "Northwind Paper Co",
    "Blue Harbor Logistics Ltd",
    "Kestrel Office Supplies",
    "Granite Peak Hardware Inc",
    "Silverline Catering GmbH",
    "Orchard Lane Printing",
    "Redwood Facility Services",
    "Lumen Electrical Supply",
    "Copperfield Cleaning Co",
    "Tidewater IT Services LLC",
)
CUSTOMERS = (
    "Example Retail Group",
    "Maple Street Clinics",
    "Harbourview Hotels Ltd",
    "Summit Engineering Partners",
    "Brightwater Schools Trust",
    "Westgate Property Management",
)
# description, lowest and highest unit price (whole currency units)
ITEMS = (
    ("A4 paper box", 18, 45),
    ("Toner cartridge black", 40, 120),
    ("Laser printer service", 80, 250),
    ("Office chair", 90, 320),
    ("Desk lamp LED", 15, 60),
    ("Network cable 5m", 4, 15),
    ("Catering lunch per person", 9, 25),
    ("Floor cleaning hours", 20, 45),
    ("Cloud backup licence", 12, 60),
    ("Safety gloves pair", 2, 9),
    ("Freight handling", 35, 180),
    ("Pallet storage week", 12, 40),
    ("Electrical inspection", 120, 400),
    ("Whiteboard markers pack", 3, 12),
    ("Monitor 27 inch", 150, 380),
)
CURRENCY_TAX = {"USD": Decimal("0.08"), "EUR": Decimal("0.19"), "GBP": Decimal("0.20")}
LAYOUTS = ("classic", "modern", "compact")
HEADER_FIELDS = (
    "invoice_number",
    "invoice_date",
    "supplier_name",
    "customer_name",
    "subtotal",
    "tax",
    "total",
    "currency",
)
# Mirrors the app's validation split: missing one of these is an error, the others a warning.
REQUIRED_FIELDS = HEADER_FIELDS

PAGE_W, PAGE_H = 595, 842  # A4 in points
ROW_H = 16
IMAGE_SCALE = 1240 / PAGE_W  # ~150 DPI raster


def money(value: Decimal) -> str:
    return f"{value:.2f}"


def money_grouped(value: Decimal) -> str:
    return f"{value:,.2f}"


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal  # as printed; may be injected wrong


@dataclass
class Invoice:
    truth_id: str
    number: str
    issued: date | None
    supplier: str
    customer: str | None
    currency: str | None
    tax_rate: Decimal
    lines: list[Line]
    subtotal: Decimal | None  # None: the subtotal line is not printed
    tax: Decimal | None  # None: no tax line is printed
    total: Decimal
    layout: str = "classic"
    notes: list[str] = field(default_factory=list)
    defects: list[str] = field(default_factory=list)  # human-readable labels of what was injected

    # --- ground truth -------------------------------------------------------------------------
    def truth_fields(self) -> dict[str, str | None]:
        return {
            "invoice_number": self.number,
            "invoice_date": self.issued.isoformat() if self.issued else None,
            "supplier_name": self.supplier,
            "customer_name": self.customer,
            "subtotal": money(self.subtotal) if self.subtotal is not None else None,
            "tax": money(self.tax) if self.tax is not None else None,
            "total": money(self.total),
            "currency": self.currency,
        }

    def truth_lines(self) -> list[dict[str, str]]:
        return [
            {
                "description": ln.description,
                "quantity": f"{ln.quantity.normalize():f}",
                "unit_price": money(ln.unit_price),
                "amount": money(ln.amount),
            }
            for ln in self.lines
        ]


# --- construction and injected defects --------------------------------------------------------------


def make_invoice(
    rng: random.Random,
    truth_id: str,
    number: str,
    *,
    layout: str,
    currency: str = "USD",
    n_lines: int | None = None,
    issued: date | None = None,
    supplier: str | None = None,
    customer: str | None = None,
) -> Invoice:
    n_lines = n_lines or rng.randint(2, 5)
    picked = rng.sample(ITEMS, n_lines)
    lines = []
    for desc, lo, hi in picked:
        qty = Decimal(rng.randint(1, 12))
        price = Decimal(rng.randint(lo * 100, hi * 100)) / 100
        lines.append(Line(desc, qty, price, (qty * price).quantize(CENT)))
    rate = CURRENCY_TAX[currency]
    subtotal = sum((ln.amount for ln in lines), Decimal("0"))
    tax = (subtotal * rate).quantize(CENT, rounding=ROUND_HALF_UP)
    return Invoice(
        truth_id=truth_id,
        number=number,
        issued=issued or date(2026, rng.randint(1, 10), rng.randint(1, 28)),
        supplier=supplier or rng.choice(SUPPLIERS),
        customer=customer or rng.choice(CUSTOMERS),
        currency=currency,
        tax_rate=rate,
        lines=lines,
        subtotal=subtotal,
        tax=tax,
        total=subtotal + tax,
        layout=layout,
    )


def omit_customer(inv: Invoice) -> Invoice:
    inv.customer = None
    inv.defects.append("customer not printed")
    return inv


def omit_tax(inv: Invoice) -> Invoice:
    """A no-tax invoice: no tax line and total = subtotal, so only the missing tax is expected."""
    inv.tax = None
    inv.total = inv.subtotal if inv.subtotal is not None else inv.total
    inv.defects.append("tax line not printed")
    return inv


def omit_date(inv: Invoice) -> Invoice:
    inv.issued = None
    inv.defects.append("invoice date not printed")
    return inv


def omit_currency(inv: Invoice) -> Invoice:
    inv.currency = None
    inv.defects.append("currency not printed")
    return inv


def wrong_line_amount(inv: Invoice, index: int, delta: Decimal) -> Invoice:
    ln = inv.lines[index]
    ln.amount += delta
    # Keep the printed subtotal consistent with the printed lines, so only the line rule should fire.
    if inv.subtotal is not None:
        inv.subtotal += delta
        if inv.tax is not None:
            inv.tax = (inv.subtotal * inv.tax_rate).quantize(CENT, rounding=ROUND_HALF_UP)
        inv.total = inv.subtotal + (inv.tax or Decimal("0"))
    inv.defects.append(f"line {index + 1} amount != quantity x unit price")
    return inv


def wrong_subtotal(inv: Invoice, delta: Decimal) -> Invoice:
    """Printed subtotal off by delta; total still computed from the printed subtotal + tax."""
    assert inv.subtotal is not None
    inv.subtotal += delta
    inv.total = inv.subtotal + (inv.tax or Decimal("0"))
    inv.defects.append("subtotal != sum of line amounts")
    return inv


def wrong_total(inv: Invoice, delta: Decimal) -> Invoice:
    inv.total += delta
    inv.defects.append("total != subtotal + tax")
    return inv


def expected_findings(inv: Invoice) -> list[dict]:
    """Validation findings the defects should trigger (duplicates are added per dataset)."""
    out: list[dict] = []
    truth = inv.truth_fields()
    for name in REQUIRED_FIELDS:
        if truth[name] is None:
            out.append({"rule_code": "MISSING_FIELD", "field": name, "line_number": None})
    for i, ln in enumerate(inv.lines, start=1):
        if abs(ln.quantity * ln.unit_price - ln.amount) > TOLERANCE:
            out.append({"rule_code": "LINE_AMOUNT_MISMATCH", "field": "line_items.amount", "line_number": i})
    line_sum = sum((ln.amount for ln in inv.lines), Decimal("0"))
    if inv.subtotal is not None and inv.lines and abs(line_sum - inv.subtotal) > TOLERANCE:
        out.append({"rule_code": "SUBTOTAL_MISMATCH", "field": "subtotal", "line_number": None})
    base = inv.subtotal if inv.subtotal is not None else line_sum
    if abs(base + (inv.tax or Decimal("0")) - inv.total) > TOLERANCE:
        out.append({"rule_code": "TOTAL_MISMATCH", "field": "total", "line_number": None})
    return out


# --- duplicate key (same normalisation idea as the app: name without legal suffixes) ---------------

_SUFFIXES = re.compile(r"\b(ltd|limited|llc|inc|incorporated|corp|corporation|co|gmbh|plc|pvt|private|sa|bv|ag)\b\.?")


def norm_name(value: str | None) -> str | None:
    if not value:
        return None
    s = unicodedata.normalize("NFKC", value).lower().replace("&", " and ")
    s = re.sub(r"[^\w\s]", " ", s)
    s = _SUFFIXES.sub(" ", s)
    s = " ".join(s.split())
    return s or None


def norm_number(value: str | None) -> str | None:
    if not value:
        return None
    s = re.sub(r"[^0-9A-Za-z]", "", unicodedata.normalize("NFKC", value)).upper()
    return s or None


def duplicate_key(supplier: str | None, number: str | None, total: str | None) -> tuple | None:
    parts = (norm_name(supplier), norm_number(number), Decimal(total) if total else None)
    return None if any(p is None for p in parts) else parts


# --- page layout ------------------------------------------------------------------------------------

Row = list[tuple[int, str]]  # (x in points, text) cells on one baseline


def _one(text: str, x: int = 50) -> Row:
    return [(x, text)]


def _date_text(d: date, layout: str) -> str:
    if layout == "classic":
        return d.isoformat()
    if layout == "modern":
        return f"{d.day} {d.strftime('%B')} {d.year}"
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def _header(inv: Invoice, continued: bool = False) -> list[Row]:
    suffix = " (continued)" if continued else ""
    rows: list[Row] = []
    if inv.layout == "classic":
        rows += [_one(inv.supplier), _one("TAX INVOICE"), _one(f"Invoice Number: {inv.number}{suffix}")]
        if inv.issued and not continued:
            rows.append(_one(f"Invoice Date: {_date_text(inv.issued, 'classic')}"))
        if inv.customer and not continued:
            rows.append(_one(f"Bill To: {inv.customer}"))
    elif inv.layout == "modern":
        rows += [_one("INVOICE"), _one(f"Invoice # {inv.number}{suffix}")]
        if not continued:
            if inv.issued:
                rows.append(_one(f"Date: {_date_text(inv.issued, 'modern')}"))
            rows.append(_one(f"From: {inv.supplier}"))
            if inv.customer:
                rows.append(_one(f"Customer: {inv.customer}"))
            if inv.currency:
                rows.append(_one(f"Currency: {inv.currency}"))
    else:  # compact
        rows.append(_one(f"{inv.supplier}  |  Accounts receivable"))
        head = f"Inv No. {inv.number}{suffix}"
        if inv.issued and not continued:
            head += f"      Date: {_date_text(inv.issued, 'compact')}"
        rows.append(_one(head))
        if inv.customer and not continued:
            rows.append(_one(f"Sold to: {inv.customer}"))
    return rows


def _table_header(layout: str) -> Row:
    if layout == "classic":
        return [(50, "Description"), (300, "Qty"), (360, "Unit Price"), (460, "Amount")]
    if layout == "modern":
        return [(50, "Item"), (300, "Quantity"), (370, "Price"), (460, "Line Total")]
    return [(50, "Qty"), (100, "Item"), (360, "Rate"), (460, "Total")]


def _table_row(ln: Line, layout: str) -> Row:
    qty = f"{ln.quantity.normalize():f}"
    if layout == "classic":
        return [(50, ln.description), (300, qty), (360, money(ln.unit_price)), (460, money(ln.amount))]
    if layout == "modern":
        return [
            (50, ln.description),
            (300, qty),
            (370, money_grouped(ln.unit_price)),
            (460, money_grouped(ln.amount)),
        ]
    return [(50, qty), (100, ln.description), (360, money(ln.unit_price)), (460, money(ln.amount))]


def _totals(inv: Invoice) -> list[Row]:
    rate = f"{(inv.tax_rate * 100).normalize():f}%"
    cur = inv.currency
    rows: list[Row] = []
    if inv.layout == "classic":
        if inv.subtotal is not None:
            rows.append(_one(f"Subtotal: {money(inv.subtotal)}"))
        if inv.tax is not None:
            rows.append(_one(f"Tax ({rate}): {money(inv.tax)}"))
        rows.append(_one(f"Total: {money(inv.total)}" + (f" {cur}" if cur else "")))
    elif inv.layout == "modern":
        if inv.subtotal is not None:
            rows.append(_one(f"Sub-total   {money_grouped(inv.subtotal)}"))
        if inv.tax is not None:
            rows.append(_one(f"VAT {rate}   {money_grouped(inv.tax)}"))
        rows.append(_one("Amount Due   " + (f"{cur} " if cur else "") + money_grouped(inv.total)))
    else:
        if inv.subtotal is not None:
            rows.append(_one(f"Net: {money(inv.subtotal)}"))
        if inv.tax is not None:
            rows.append(_one(f"Sales tax {rate}: {money(inv.tax)}"))
        rows.append(_one("Grand Total" + (f" ({cur})" if cur else "") + f": {money(inv.total)}"))
    return rows


def page_rows(inv: Invoice, pages: int = 1) -> list[list[Row]]:
    """Rows for each page of the invoice. Multi-page invoices carry 'Page x of y' and totals on the last page."""
    chunks: list[list[Line]] = [[] for _ in range(pages)]
    for i, ln in enumerate(inv.lines):
        chunks[min(i * pages // max(len(inv.lines), 1), pages - 1)].append(ln)
    out = []
    for p in range(pages):
        rows = _header(inv, continued=p > 0)
        rows.append([])
        rows.append(_table_header(inv.layout))
        rows += [_table_row(ln, inv.layout) for ln in chunks[p]]
        rows.append([])
        if p == pages - 1:
            rows += [_one(n) for n in inv.notes]
            rows += _totals(inv)
        if pages > 1:
            rows.append(_one(f"Page {p + 1} of {pages}"))
        out.append(rows)
    return out


def rows_text(rows: list[Row]) -> str:
    """Plain text of a page, for tests and debugging."""
    return "\n".join("    ".join(t for _, t in row) for row in rows)


# --- rendering --------------------------------------------------------------------------------------


def add_digital_page(doc: pymupdf.Document, rows: list[Row]) -> None:
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    y = 60
    for row in rows:
        for x, text in row:
            page.insert_text((x, y), text, fontsize=10, fontname="helv")
        y += ROW_H


def render_image(rows: list[Row]) -> Image.Image:
    """A white page with black text, A4 at about 150 DPI."""
    w, h = int(PAGE_W * IMAGE_SCALE), int(PAGE_H * IMAGE_SCALE)
    img = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=21)
    y = 60
    for row in rows:
        for x, text in row:
            draw.text((x * IMAGE_SCALE, y * IMAGE_SCALE - 18), text, fill=0, font=font)
        y += ROW_H
    return img


@dataclass(frozen=True)
class ScanStyle:
    angle: float = 0.0  # degrees of skew
    noise: float = 0.0  # share of pixels flipped to black or white
    scale: float = 1.0  # < 1 simulates a low-resolution scan
    seed: int = 0


def degrade(img: Image.Image, style: ScanStyle) -> Image.Image:
    out = img
    if style.scale != 1.0:
        out = out.resize((int(out.width * style.scale), int(out.height * style.scale)), Image.Resampling.BILINEAR)
    if style.angle:
        out = out.rotate(style.angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    if style.noise:
        rng = np.random.default_rng(style.seed)
        arr = np.array(out)
        mask = rng.random(arr.shape)
        arr[mask < style.noise / 2] = 0
        arr[mask > 1 - style.noise / 2] = 255
        out = Image.fromarray(arr)
    return out


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def add_scanned_page(doc: pymupdf.Document, img: Image.Image) -> None:
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_image(page.rect, stream=png_bytes(img))
