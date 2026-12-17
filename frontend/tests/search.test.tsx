import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SearchView } from "@/components/views/search";

import { stubFetch } from "./helpers";

const nav = vi.hoisted(() => ({ params: new URLSearchParams(), replace: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => nav.params,
  usePathname: () => "/search",
  useRouter: () => ({ replace: nav.replace }),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

beforeEach(() => {
  nav.params = new URLSearchParams();
  nav.replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

const DOC = "44444444-4444-4444-8444-444444444444";

describe("search flow", () => {
  it("submits a keyword query into the URL", async () => {
    stubFetch([]);
    const user = userEvent.setup();
    render(<SearchView />);
    await user.type(screen.getByLabelText("Words or phrase"), "  freight  ");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(nav.replace).toHaveBeenCalledWith("/search?q=freight", { scroll: false });
  });

  it("renders keyword highlights as marks and never as HTML", async () => {
    nav.params = new URLSearchParams("q=freight");
    const { calls } = stubFetch([
      {
        match: /\/api\/v1\/search\/text/,
        body: {
          total: 1,
          page: 1,
          page_size: 20,
          items: [
            {
              document_id: DOC,
              document_name: "northwind.pdf",
              file_type: "pdf",
              page_number: 2,
              sheet_name: null,
              rank: 0.5,
              snippet: [
                { text: "Road ", highlight: false },
                { text: "freight", highlight: true },
                { text: ' <img src=x onerror="alert(1)"> charges', highlight: false },
              ],
            },
          ],
        },
      },
    ]);
    const { container } = render(<SearchView />);

    const mark = await screen.findByText("freight", { selector: "mark" });
    expect(mark.tagName).toBe("MARK");
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(/<img src=x onerror="alert\(1\)"> charges/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "northwind.pdf" })).toHaveAttribute("href", `/documents/${DOC}?page=2`);
    expect(calls[0].url).toContain("/api/v1/search/text?q=freight&page=1&page_size=20");
  });

  it("shows semantic results with scores and page references", async () => {
    nav.params = new URLSearchParams("tab=semantic&sq=trucks+delivering+goods");
    const { calls } = stubFetch([
      {
        match: /\/api\/v1\/search\/semantic/,
        body: {
          query: "trucks delivering goods",
          model: "sentence-transformers/all-MiniLM-L6-v2",
          results: [
            {
              document_id: DOC,
              document_name: "northwind.pdf",
              page_number: 3,
              chunk_index: 0,
              score: 0.6123,
              content: "Road freight from Rotterdam to Lyon",
            },
          ],
        },
      },
    ]);
    render(<SearchView />);
    expect(await screen.findByText("0.612")).toBeInTheDocument();
    expect(screen.getByText("page 3 · passage 1")).toBeInTheDocument();
    expect(screen.getByText("Road freight from Rotterdam to Lyon")).toBeInTheDocument();
    expect(calls[0].url).toContain("q=trucks+delivering+goods&k=10");
  });

  it("shows the server's message when semantic search is turned off", async () => {
    nav.params = new URLSearchParams("tab=semantic&sq=freight");
    stubFetch([
      {
        match: /semantic/,
        status: 503,
        body: { error: { code: "SEMANTIC_SEARCH_DISABLED", message: "Semantic search is turned off" } },
      },
    ]);
    render(<SearchView />);
    expect(await screen.findByText("Semantic search is turned off")).toBeInTheDocument();
  });

  it("sends invoice filters and blocks an inverted date range", async () => {
    const { calls } = stubFetch([
      { match: /\/api\/v1\/search\/invoices/, body: { items: [], total: 0, page: 1, page_size: 25 } },
    ]);
    nav.params = new URLSearchParams("tab=invoices");
    const user = userEvent.setup();
    render(<SearchView />);
    await screen.findByText("No invoices match these filters.");
    expect(calls[0].url).toContain("/api/v1/search/invoices?page=1&page_size=25");

    await user.type(screen.getByLabelText("Supplier"), "Northwind");
    await user.type(screen.getByLabelText("Date from"), "2026-05-01");
    await user.type(screen.getByLabelText("Date to"), "2026-04-01");
    expect(screen.getByLabelText("Date to")).toHaveAccessibleDescription("The start date is after the end date");
    expect(screen.getByRole("button", { name: "Apply filters" })).toBeDisabled();

    await user.clear(screen.getByLabelText("Date to"));
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(nav.replace).toHaveBeenLastCalledWith(
      "/search?tab=invoices&supplier=Northwind&date_from=2026-05-01",
      { scroll: false },
    );
  });

  it("does not show the previous query's results while a new query is loading", async () => {
    nav.params = new URLSearchParams("q=freight");
    const hit = {
      document_id: DOC,
      document_name: "northwind.pdf",
      file_type: "pdf",
      page_number: 1,
      sheet_name: null,
      rank: 0.5,
      snippet: [{ text: "freight", highlight: true }],
    };
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        if (String(input).includes("q=freight")) {
          const body = { items: [hit], total: 1, page: 1, page_size: 20 };
          return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
        }
        return new Promise<Response>(() => {}); // the new query never answers during this test
      }),
    );
    const { rerender } = render(<SearchView />);
    expect(await screen.findByRole("link", { name: "northwind.pdf" })).toBeInTheDocument();

    nav.params = new URLSearchParams("q=invoice+rail");
    rerender(<SearchView />);

    expect(screen.queryByRole("link", { name: "northwind.pdf" })).not.toBeInTheDocument();
    expect(screen.queryByText("No matches")).not.toBeInTheDocument();
    expect(screen.getByText("Searching pages…")).toBeInTheDocument();
  });

  it("clears the keyword query from the URL with the clear button", async () => {
    nav.params = new URLSearchParams("q=freight");
    stubFetch([{ match: /\/api\/v1\/search\/text/, body: { items: [], total: 0, page: 1, page_size: 20 } }]);
    const user = userEvent.setup();
    render(<SearchView />);
    await screen.findByText("No matches");
    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(nav.replace).toHaveBeenLastCalledWith("/search", { scroll: false });
    expect(screen.getByLabelText("Words or phrase")).toHaveValue("");
  });
});
