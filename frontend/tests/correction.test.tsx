import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InvoiceEditor } from "@/components/views/review";
import type { InvoiceOut } from "@/lib/api/client";

import { stubFetch } from "./helpers";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

afterEach(() => vi.unstubAllGlobals());

const ID = "22222222-2222-4222-8222-222222222222";

function invoice(over: Partial<InvoiceOut> = {}): InvoiceOut {
  return {
    id: ID,
    document_id: "33333333-3333-4333-8333-333333333333",
    sequence_in_document: 1,
    invoice_number: "INV-1001",
    invoice_date: "2026-03-01",
    supplier_name: "Northwind Freight",
    customer_name: "Contoso Retail",
    subtotal: "100.0000",
    tax: "10.0000",
    total: "115.0000",
    currency: "EUR",
    page_start: 1,
    page_end: 1,
    sheet_name: null,
    row_start: null,
    row_end: null,
    extraction_method: "llm",
    llm_model: "openai/gpt-oss-120b",
    prompt_version: "v1",
    field_evidence: null,
    requires_review: true,
    review_reasons: [],
    version: 3,
    created_at: "2026-03-02T10:00:00Z",
    updated_at: "2026-03-02T10:00:00Z",
    line_items: [
      {
        id: 7,
        line_number: 1,
        description: "Pallet transport",
        quantity: "2.0000",
        unit_price: "50.0000",
        amount: "100.0000",
        source_page: 1,
        source_row: null,
        source_sheet: null,
      },
    ],
    validation_errors: [
      {
        id: 1,
        invoice_id: ID,
        line_item_id: null,
        rule_code: "TOTAL_MISMATCH",
        severity: "error",
        field: "total",
        message: "Subtotal plus tax does not equal total",
        expected: "110.00",
        actual: "115.00",
        created_at: "2026-03-02T10:00:00Z",
      },
    ],
    ...over,
  } as InvoiceOut;
}

const emptyCorrections = { items: [], total: 0, page: 1, page_size: 50 };

describe("correction flow", () => {
  it("sends only changed fields with the loaded version and shows the revalidated result", async () => {
    const fixed = invoice({ total: "110.0000", version: 4, requires_review: false, validation_errors: [] });
    const { calls } = stubFetch([
      { match: /\/api\/v1\/invoices\/[^/]+\/corrections/, body: emptyCorrections },
      { match: /\/api\/v1\/invoices\/[^/?]+$/, body: invoice() },
      { method: "PATCH", match: /\/api\/v1\/invoices\/[^/?]+$/, body: fixed },
    ]);
    const user = userEvent.setup();
    const onSaved = vi.fn();
    render(<InvoiceEditor invoiceId={ID} onSaved={onSaved} />);

    const total = await screen.findByLabelText("Total");
    expect(total).toHaveValue("115.00");
    // Subtotal re-typed with a different number of decimals is the same value and must not be sent.
    const subtotal = screen.getByLabelText("Subtotal");
    await user.clear(subtotal);
    await user.type(subtotal, "100");
    await user.clear(total);
    await user.type(total, "110.00");
    await user.type(screen.getByLabelText("Reason (optional)"), "Total typo on scan");

    await user.click(screen.getByRole("button", { name: "Save and revalidate" }));

    const patch = calls.filter((c) => c.method === "PATCH");
    expect(patch).toHaveLength(1);
    expect(patch[0].body).toEqual({ version: 3, changes: { total: "110.00" }, reason: "Total typo on scan" });

    expect(await screen.findAllByText(/Saved as version 4/)).not.toHaveLength(0);
    expect(screen.getByText("Valid")).toBeInTheDocument();
    expect(screen.getByText("No validation findings.")).toBeInTheDocument();
    // The review queue reloads through this callback, so the fixed invoice leaves "Needs review".
    expect(onSaved).toHaveBeenCalledTimes(1);
    expect(onSaved.mock.calls[0][0]).toMatchObject({ version: 4, requires_review: false });
  });

  it("confirms extraction flags without changing a value", async () => {
    const flagged = invoice({
      total: "110.0000",
      review_reasons: ["invoice boundaries were ambiguous"],
      validation_errors: [
        {
          id: 2,
          invoice_id: ID,
          line_item_id: null,
          rule_code: "EXTRACTION_NEEDS_REVIEW",
          severity: "error",
          field: null,
          message: "Extraction flagged this invoice: invoice boundaries were ambiguous",
          expected: null,
          actual: null,
          created_at: "2026-03-02T10:00:00Z",
        },
      ],
    });
    const { calls } = stubFetch([
      { match: /corrections/, body: emptyCorrections },
      { match: /\/api\/v1\/invoices\/[^/?]+$/, body: flagged },
      {
        method: "PATCH",
        match: /\/api\/v1\/invoices\/[^/?]+$/,
        body: invoice({ total: "110.0000", version: 4, requires_review: false, validation_errors: [] }),
      },
    ]);
    const user = userEvent.setup();
    render(<InvoiceEditor invoiceId={ID} />);

    const save = await screen.findByRole("button", { name: "Save and revalidate" });
    expect(save).toBeDisabled();
    await user.click(screen.getByLabelText("I checked these flags against the document"));
    expect(save).toBeEnabled();
    await user.click(save);

    const patch = calls.filter((c) => c.method === "PATCH");
    expect(patch).toHaveLength(1);
    expect(patch[0].body).toEqual({ version: 3, confirm_extraction: true });
    expect(await screen.findByText("Valid")).toBeInTheDocument();
  });

  it("edits, deletes and adds line items", async () => {
    const { calls } = stubFetch([
      { match: /corrections/, body: emptyCorrections },
      { match: /\/api\/v1\/invoices\/[^/?]+$/, body: invoice() },
      { method: "PATCH", match: /\/api\/v1\/invoices\/[^/?]+$/, body: invoice({ version: 4 }) },
    ]);
    const user = userEvent.setup();
    render(<InvoiceEditor invoiceId={ID} />);

    await user.click(await screen.findByRole("button", { name: "Delete line 1" }));
    await user.click(screen.getByRole("button", { name: "Add line item" }));
    await user.type(screen.getByLabelText("Description, line 2"), "Fuel surcharge");
    await user.type(screen.getByLabelText("Amount, line 2"), "15.00");
    await user.click(screen.getByRole("button", { name: "Save and revalidate" }));

    const patch = calls.find((c) => c.method === "PATCH");
    expect(patch?.body).toEqual({
      version: 3,
      line_items: [
        { id: 7, delete: true },
        { delete: false, description: "Fuel surcharge", quantity: null, unit_price: null, amount: "15.00" },
      ],
    });
  });

  it("blocks invalid amounts inline without calling the API", async () => {
    const { calls } = stubFetch([
      { match: /corrections/, body: emptyCorrections },
      { match: /\/api\/v1\/invoices\/[^/?]+$/, body: invoice() },
    ]);
    const user = userEvent.setup();
    render(<InvoiceEditor invoiceId={ID} />);

    const tax = await screen.findByLabelText("Tax");
    await user.clear(tax);
    await user.type(tax, "10,5");
    await user.click(screen.getByRole("button", { name: "Save and revalidate" }));

    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    expect(tax).toHaveAttribute("aria-invalid", "true");
    expect(tax).toHaveAccessibleDescription(/Enter a number with up to 4 decimals/);
    const summary = screen.getByRole("alert");
    expect(within(summary).getByRole("link", { name: "Tax" })).toHaveAttribute("href", "#f-tax");
  });

  it("explains a version conflict and offers to reload the latest version", async () => {
    const { calls } = stubFetch([
      { match: /corrections/, body: emptyCorrections },
      { match: /\/api\/v1\/invoices\/[^/?]+$/, body: invoice() },
      {
        method: "PATCH",
        match: /\/api\/v1\/invoices\/[^/?]+$/,
        status: 409,
        body: {
          error: {
            code: "VERSION_CONFLICT",
            message: "The invoice changed since you loaded it (current version 4); reload and retry",
          },
        },
      },
    ]);
    const user = userEvent.setup();
    render(<InvoiceEditor invoiceId={ID} />);

    const supplier = await screen.findByLabelText("Supplier");
    await user.clear(supplier);
    await user.type(supplier, "Northwind Freight Ltd");
    await user.click(screen.getByRole("button", { name: "Save and revalidate" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("The invoice changed since you loaded it");
    // The edit is kept so the person can compare after reloading.
    expect(supplier).toHaveValue("Northwind Freight Ltd");
    const before = calls.filter((c) => c.method === "GET" && /invoices\/[^/]+$/.test(c.url)).length;
    await user.click(screen.getByRole("button", { name: /Reload latest version/ }));
    await vi.waitFor(() =>
      expect(calls.filter((c) => c.method === "GET" && /invoices\/[^/]+$/.test(c.url)).length).toBe(before + 1),
    );
  });
});
