// Types come only from the generated OpenAPI schema (src/lib/api/schema.d.ts).
// Regenerate with `npm run gen:api`; `npm run check:api` fails if it is stale.
import type { components } from "./schema";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type ReadinessResponse = components["schemas"]["ReadinessResponse"];
export type ErrorResponse = components["schemas"]["ErrorResponse"];

/**
 * Base URL the *browser* uses to reach the API. Baked in at build time from the
 * NEXT_PUBLIC_API_URL build arg, so it must be a host URL (e.g. http://localhost:8000),
 * not the Compose service name.
 */
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export async function getReadiness(signal?: AbortSignal): Promise<ReadinessResponse> {
  // /ready answers 503 with the same body shape when a dependency is down.
  const res = await fetch(`${API_BASE_URL}/ready`, { signal, cache: "no-store" });
  return (await res.json()) as ReadinessResponse;
}
