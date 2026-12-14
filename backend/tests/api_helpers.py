"""Helpers shared by the API e2e tests: scripted LLM provider and upload shortcuts. Synthetic data only."""

from __future__ import annotations

import json
from decimal import Decimal

from synthetic import SynthInvoice

from app.services.extraction.llm import LlmProvider


def csv_file(name: str, body: str) -> tuple[str, bytes, str]:
    return (name, body.encode(), "text/csv")


class Scripted(LlmProvider):
    model = "fake-model"

    def __init__(self, replies) -> None:
        self.replies = list(replies)
        self.calls = 0

    def complete_json(self, *, messages, schema, schema_name, usage):
        self.calls += 1
        usage.requests += 1
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return r


def llm_reply(inv: SynthInvoice) -> str:
    return json.dumps(
        {
            "invoice_number": inv.number,
            "invoice_date": inv.date,
            "invoice_date_raw": inv.date,
            "supplier_name": inv.supplier,
            "customer_name": inv.customer,
            "subtotal": f"{inv.subtotal:.2f}",
            "tax": f"{inv.tax:.2f}",
            "total": f"{inv.total:.2f}",
            "currency": inv.currency,
            "line_items": [
                {
                    "description": d,
                    "quantity": str(q),
                    "unit_price": p,
                    "amount": f"{q * Decimal(p):.2f}",
                    "page": 1,
                }
                for d, q, p in inv.items
            ],
            "evidence": [{"field": "invoice_number", "page": 1, "snippet": f"Invoice Number: {inv.number}"}],
            "uncertain_fields": [],
        }
    )


def upload_one(api, file) -> dict:
    r = api.upload(file)
    assert r.status_code == 201, r.text
    item = r.json()["items"][0]
    assert item["accepted"] and item["status"] == "queued"
    return item


class HashEmbedder:
    """Deterministic test embedder: hashed bag of lower-cased words, L2-normalized.
    Texts that share words get high cosine similarity; no model download."""

    name = "test-hash-embedder"
    dim = 384

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    def encode(self, texts):
        import hashlib
        import re

        import numpy as np

        self.calls += 1
        if self.fail:
            raise RuntimeError("model unavailable")
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                out[i, int(hashlib.sha1(w.encode()).hexdigest(), 16) % self.dim] += 1.0
            n = np.linalg.norm(out[i])
            if n:
                out[i] /= n
        return out
