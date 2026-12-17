import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { UploadView } from "@/components/views/upload";
import { ApiError, type UploadResponse } from "@/lib/api/client";

import { stubFetch } from "./helpers";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

afterEach(() => vi.unstubAllGlobals());

const DOC_ID = "11111111-1111-4111-8111-111111111111";

function pdf(name = "invoice-a.pdf") {
  return new File(["%PDF-1.7 synthetic"], name, { type: "application/pdf" });
}

describe("upload flow", () => {
  it("uploads selected files and follows real processing status until it finishes", async () => {
    const statuses = [
      { document_id: DOC_ID, status: "processing", stage: "extract", progress_pct: 40, job: null },
      { document_id: DOC_ID, status: "completed", stage: "done", progress_pct: 100, job: null },
    ];
    let polls = 0;
    const fetchFn = vi.fn(async (input: RequestInfo | URL) => {
      expect(String(input)).toContain(`/api/v1/documents/${DOC_ID}/status`);
      const body = statuses[Math.min(polls++, statuses.length - 1)];
      return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchFn);

    const upload = vi.fn(async (files: File[], onProgress?: (f: number) => void): Promise<UploadResponse> => {
      onProgress?.(1);
      return {
        accepted: files.length,
        rejected: 0,
        items: files.map((f) => ({
          filename: f.name,
          accepted: true,
          document_id: DOC_ID,
          job_id: "job-1",
          status: "queued",
          duplicate_of_document_id: null,
          error: null,
        })),
      } as UploadResponse;
    });

    const user = userEvent.setup();
    render(<UploadView upload={upload} statusPollMs={200} />);

    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf()]);
    expect(screen.getByText("invoice-a.pdf")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Upload 1 file/ }));

    expect(upload).toHaveBeenCalledTimes(1);
    expect(upload.mock.calls[0][0].map((f) => f.name)).toEqual(["invoice-a.pdf"]);

    // The row links to the document and shows status from the polled /status endpoint, not a fake timer.
    expect(await screen.findByRole("link", { name: "invoice-a.pdf" })).toHaveAttribute("href", `/documents/${DOC_ID}`);
    // Stage text only appears while the polled status says the job is running.
    await screen.findByText("Extract");
    await waitFor(() => expect(screen.getByText("Completed")).toBeInTheDocument(), { timeout: 4000 });
    expect(String(fetchFn.mock.calls[0][0])).toContain(`/api/v1/documents/${DOC_ID}/status`);
    expect(screen.getByRole("progressbar", { name: /Processing progress for invoice-a.pdf/ })).toHaveAttribute(
      "aria-valuenow",
      "100",
    );
    await waitFor(() =>
      expect(screen.getByRole("status")).toHaveTextContent("All 1 uploaded documents finished processing"),
    );
  });

  it("shows a status-check failure on the row and stops polling after a 4xx", async () => {
    const fetchFn = vi.fn(
      async () =>
        new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "Document not found" } }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        }),
    );
    vi.stubGlobal("fetch", fetchFn);
    const upload = vi.fn(
      async (files: File[]): Promise<UploadResponse> =>
        ({
          accepted: files.length,
          rejected: 0,
          items: files.map((f) => ({
            filename: f.name,
            accepted: true,
            document_id: DOC_ID,
            job_id: "job-1",
            status: "queued",
            duplicate_of_document_id: null,
            error: null,
          })),
        }) as UploadResponse,
    );
    const user = userEvent.setup();
    render(<UploadView upload={upload} statusPollMs={50} />);
    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf()]);
    await user.click(screen.getByRole("button", { name: /Upload 1 file/ }));

    // Text, not only colour: the message names the failure.
    expect(await screen.findByText("Status check failed: Document not found")).toBeInTheDocument();
    // A 404 will not fix itself, so the row stops asking.
    await new Promise((r) => setTimeout(r, 300));
    expect(fetchFn).toHaveBeenCalledTimes(1);
  });

  it("cancels an upload in flight and keeps the selection", async () => {
    stubFetch([]);
    let seen: AbortSignal | undefined;
    const upload = vi.fn(
      (_files: File[], _onProgress?: (f: number) => void, signal?: AbortSignal) =>
        new Promise<UploadResponse>((_resolve, reject) => {
          seen = signal;
          signal?.addEventListener("abort", () => reject(new DOMException("Upload cancelled", "AbortError")));
        }),
    );
    const user = userEvent.setup();
    render(<UploadView upload={upload} />);
    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf()]);
    await user.click(screen.getByRole("button", { name: "Upload 1 file" }));

    await user.click(screen.getByRole("button", { name: "Cancel upload" }));

    expect(seen?.aborted).toBe(true);
    expect(await screen.findByText(/Upload cancelled/)).toBeInTheDocument();
    expect(screen.getByText("invoice-a.pdf")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload 1 file" })).toBeEnabled();
  });

  it("aborts an upload still sending when the page is left", async () => {
    stubFetch([]);
    let seen: AbortSignal | undefined;
    const upload = vi.fn((_files: File[], _onProgress?: (f: number) => void, signal?: AbortSignal) => {
      seen = signal;
      return new Promise<UploadResponse>(() => {});
    });
    const user = userEvent.setup();
    const { unmount } = render(<UploadView upload={upload} />);
    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf()]);
    await user.click(screen.getByRole("button", { name: "Upload 1 file" }));
    unmount();
    expect(seen?.aborted).toBe(true);
  });

  it("shows a busy Uploading… button and blocks a second submit until the server answers", async () => {
    stubFetch([]);
    let finish: (r: UploadResponse) => void = () => {};
    const upload = vi.fn(() => new Promise<UploadResponse>((resolve) => (finish = resolve)));
    const user = userEvent.setup();
    render(<UploadView upload={upload} />);

    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf()]);
    await user.click(screen.getByRole("button", { name: "Upload 1 file" }));

    const busy = screen.getByRole("button", { name: /Uploading…/ });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");
    await user.click(busy);
    expect(upload).toHaveBeenCalledTimes(1);

    // Once the server answers, the busy state ends.
    finish({ accepted: 0, rejected: 1, items: [] } as unknown as UploadResponse);
    await waitFor(() => expect(screen.queryByRole("button", { name: /Uploading…/ })).not.toBeInTheDocument());
  });

  it("shows per-file reasons when the server rejects the upload", async () => {
    stubFetch([]);
    const upload = vi.fn(async () => {
      throw new ApiError(400, "UPLOAD_REJECTED", "No file was accepted", [
        { filename: "notes.pdf", code: "MAGIC_MISMATCH", message: "File content does not match its extension" },
      ]);
    });
    const user = userEvent.setup();
    render(<UploadView upload={upload} />);

    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf("notes.pdf")]);
    await user.click(screen.getByRole("button", { name: /Upload 1 file/ }));

    expect(await screen.findByText("Rejected")).toBeInTheDocument();
    expect(screen.getByText("File content does not match its extension")).toBeInTheDocument();
    expect(screen.getByText("MAGIC_MISMATCH")).toBeInTheDocument();
  });

  it("removes a selected file before upload", async () => {
    const user = userEvent.setup();
    render(<UploadView upload={vi.fn()} />);
    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf("a.pdf"), pdf("b.pdf")]);
    await user.click(screen.getByRole("button", { name: "Remove a.pdf" }));
    expect(screen.queryByText("a.pdf")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload 1 file/ })).toBeEnabled();
  });

  it("never sends unsupported files and skips a file selected twice", async () => {
    const upload = vi.fn<(files: File[]) => Promise<UploadResponse>>(async () => ({ accepted: 0, rejected: 0, items: [] }));
    stubFetch([]);
    const user = userEvent.setup();
    render(<UploadView upload={upload} />);
    const input = screen.getByLabelText("Choose files to upload");
    const notes = new File(["plain text"], "notes.txt", { type: "text/plain" });
    const a = pdf("a.pdf");
    // userEvent.upload honours the accept attribute, so bypass it for the unsupported file.
    await userEvent.setup({ applyAccept: false }).upload(input, [a, notes]);
    // Picking the same file again (same name, size and modified time) is skipped.
    await user.upload(input, [a]);

    expect(screen.getByText(/already selected and skipped/)).toBeInTheDocument();
    expect(screen.getByText("Unsupported file type, will not be sent")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Upload 1 file" }));
    expect(upload.mock.calls[0][0].map((f: File) => f.name)).toEqual(["a.pdf"]);
  });

  it("keeps the selection and offers a retry when the network fails", async () => {
    stubFetch([]);
    const upload = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(0, "NETWORK_ERROR", "The API could not be reached."))
      .mockResolvedValueOnce({ accepted: 0, rejected: 0, items: [] });
    const user = userEvent.setup();
    render(<UploadView upload={upload} />);
    await user.upload(screen.getByLabelText("Choose files to upload"), [pdf()]);
    await user.click(screen.getByRole("button", { name: "Upload 1 file" }));

    expect(await screen.findByText("The API could not be reached.")).toBeInTheDocument();
    expect(screen.getByText("invoice-a.pdf")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry upload" }));
    expect(upload).toHaveBeenCalledTimes(2);
    expect(upload.mock.calls[1][0][0].name).toBe("invoice-a.pdf");
  });
});
