import { vi } from "vitest";

type Route = { method?: string; match: RegExp; status?: number; body: unknown };

/**
 * Stub global fetch with a list of routes. Each call is recorded so tests can assert exactly what was sent.
 * Unmatched requests fail the test loudly instead of hanging.
 */
export function stubFetch(routes: Route[]) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const route = routes.find((r) => (r.method ?? "GET") === method && r.match.test(url));
    if (!route) throw new Error(`Unexpected request: ${method} ${url}`);
    return new Response(JSON.stringify(route.body), {
      status: route.status ?? 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return { fn, calls };
}
