"""Verify the Groq setup: model availability, strict json_schema output, one synthetic extraction.

Run inside the backend image so the pinned SDK is used:
    docker compose run --rm --no-deps -v ./scripts:/app/scripts backend python scripts/verify_groq.py

Prints only results and x-ratelimit-* headers. Never prints the API key.
Sends one small synthetic invoice (no real data).
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal

from groq import APIStatusError, Groq
from pydantic import BaseModel, ConfigDict

from app.core.config import get_settings

SYNTHETIC_TEXT = (
    "ACME Supplies Ltd\nInvoice INV-001\nDate: 2026-01-15\nBill to: Example Corp\n"
    "Widget  1 x 100.00 = 100.00\nSubtotal 100.00\nTax 10.00\nTotal 110.00 USD"
)


class MiniInvoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_number: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    currency: str | None


# Strict mode needs every property listed in "required" and additionalProperties false.
SCHEMA = {
    "type": "object",
    "properties": {
        "invoice_number": {"type": ["string", "null"]},
        "subtotal": {"type": ["string", "null"], "description": "decimal as string"},
        "tax": {"type": ["string", "null"], "description": "decimal as string"},
        "total": {"type": ["string", "null"], "description": "decimal as string"},
        "currency": {"type": ["string", "null"], "description": "ISO 4217 code"},
    },
    "required": ["invoice_number", "subtotal", "tax", "total", "currency"],
    "additionalProperties": False,
}


def ratelimit_headers(headers) -> dict[str, str]:
    return {k: v for k, v in headers.items() if k.lower().startswith("x-ratelimit-")}


def main() -> int:
    settings = get_settings()
    if not settings.groq_configured:
        print("NOT VERIFIED: GROQ_API_KEY is not configured.")
        return 2
    model = settings.groq_model
    client = Groq(
        api_key=settings.groq_api_key.get_secret_value(),
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
    )

    # 1. Model availability
    ids = sorted(m.id for m in client.models.list().data)
    print(f"models listed: {len(ids)}")
    print(f"target model {model!r} available: {model in ids}")
    print("gpt-oss models:", [i for i in ids if "gpt-oss" in i])

    # 2 + 3. Strict json_schema and one synthetic extraction
    messages = [
        {
            "role": "system",
            "content": "Extract invoice fields from the data block. Use null for anything not present.",
        },
        {"role": "user", "content": f"<document>\n{SYNTHETIC_TEXT}\n</document>"},
    ]
    try:
        raw = client.chat.completions.with_raw_response.create(
            model=model,
            messages=messages,
            temperature=0,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "mini_invoice", "strict": True, "schema": SCHEMA},
            },
        )
    except APIStatusError as exc:
        print(f"strict json_schema request failed: HTTP {exc.status_code}")
        print("x-ratelimit headers:", json.dumps(ratelimit_headers(exc.response.headers), indent=2))
        return 1

    completion = raw.parse()
    print(f"HTTP status: {raw.http_response.status_code}")
    print(f"response model: {completion.model}")
    print(f"finish_reason: {completion.choices[0].finish_reason}")
    content = completion.choices[0].message.content or ""
    parsed = MiniInvoice.model_validate_json(content)
    print("validated output:", parsed.model_dump_json())
    expected = MiniInvoice(
        invoice_number="INV-001",
        subtotal=Decimal("100.00"),
        tax=Decimal("10.00"),
        total=Decimal("110.00"),
        currency="USD",
    )
    print(f"matches expected values: {parsed == expected}")
    u = completion.usage
    print(f"usage: prompt_tokens={u.prompt_tokens} completion_tokens={u.completion_tokens} total={u.total_tokens}")
    print("x-ratelimit headers:", json.dumps(ratelimit_headers(raw.headers), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
