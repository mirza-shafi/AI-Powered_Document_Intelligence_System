import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/ui/data";

export const metadata: Metadata = { title: "User Guide" };

const STEPS: { title: string; href: string; link: string; body: string[] }[] = [
  {
    title: "1. Upload documents",
    href: "/upload",
    link: "Upload Documents",
    body: [
      "Drag files onto the upload area or use Browse Files. PDF, JPG, PNG, TIFF, XLSX, XLS and CSV are accepted.",
      "Each file is checked by extension, file type and content before it is stored. Rejected files show the reason.",
      "Accepted files start processing straight away. Their status updates on the same page.",
    ],
  },
  {
    title: "2. Follow processing",
    href: "/queue",
    link: "Processing Queue",
    body: [
      "The queue lists every job with its stage and the progress the worker reports. It refreshes on its own while jobs run.",
      "Failed or review-pending jobs can be retried from the row menu. If a retry would replace a finished result or manual corrections, you are asked to confirm first.",
    ],
  },
  {
    title: "3. Review extracted data",
    href: "/documents",
    link: "Documents",
    body: [
      "Open a document to see the original on the left and the extracted invoices on the right.",
      "Page references (for example “p. 2”) move the viewer to that page. Field evidence shows the text each value was read from.",
      "The viewer’s page and zoom controls use your browser’s built-in PDF viewer (Chrome, Edge and Firefox support them).",
    ],
  },
  {
    title: "4. Correct and revalidate",
    href: "/review",
    link: "Validation & Review",
    body: [
      "Invoices that fail an error-level rule are listed under Needs review. Select one to see each finding with its expected and extracted values.",
      "Edit fields or line items and choose Save and revalidate. The server re-runs every rule; the invoice leaves the review list only when no error remains.",
      "Every saved change is kept in the correction history with its old and new value.",
    ],
  },
  {
    title: "5. Cross-verify documents",
    href: "/verification",
    link: "Cross-Verification",
    body: [
      "Choose a primary and a secondary document (PDF to PDF, or PDF to spreadsheet) and run the verification.",
      "Results are grouped as matched, needs review, only on one side, or duplicate. Expand a result to compare it field by field.",
    ],
  },
  {
    title: "6. Search",
    href: "/search",
    link: "Search",
    body: [
      "Keyword search looks through the text of every processed page, including OCR results.",
      "Invoice fields filters extracted invoices by number, supplier, customer, dates, currency and status.",
      "Semantic search finds passages by meaning and shows a similarity score for each.",
    ],
  },
];

export default function Page() {
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="User Guide" description="How documents move through Cottage Document Intelligence, from upload to verified data." />
      <div className="space-y-4">
        {STEPS.map((s) => (
          <section key={s.title} aria-labelledby={s.href} className="rounded-lg border bg-card p-5 shadow-card">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id={s.href} className="text-base font-semibold">
                {s.title}
              </h2>
              <Link href={s.href} className="text-[13px] font-medium text-button-primary hover:underline">
                Open {s.link}
              </Link>
            </div>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-secondary-foreground">
              {s.body.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </section>
        ))}
        <p className="text-xs text-muted-foreground">
          For access problems or technical issues, contact your IT team. The API reference is available from the workspace menu.
        </p>
      </div>
    </div>
  );
}
