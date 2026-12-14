# API documentation

The live, authoritative reference is the OpenAPI schema served by the backend:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- JSON: `http://localhost:8000/openapi.json` (a copy is committed as `frontend/openapi.json`; frontend types are generated from it)

## Conventions

- JSON in and out. All list endpoints will be paginated.
- Every response carries `X-Request-ID`. A client may send its own (8–64 characters of `A-Z a-z 0-9 . _ -`); anything else is replaced.
- Errors always use this shape:

```json
{"error": {"code": "not_found", "message": "Not Found", "request_id": "f64d8e67...", "details": []}}
```

`details` appears only for `validation_error` (422) and lists `{loc, msg}` without echoing the rejected input. 500 responses are always `internal_error` with a generic message; the cause is in the server log under the same `request_id`.

## Endpoints in Phase 1

### `GET /health`: liveness
Does not touch dependencies.

```
200 {"status": "ok"}
```

### `GET /ready`: readiness
Runs real checks: `SELECT 1` on PostgreSQL, presence of the `vector` extension, `PING` to Valkey, and a write-and-delete of a temp file in the upload directory.

```
200 {"status": "ready",     "checks": {"database": "ok", "pgvector": "ok", "queue": "ok",   "storage": "ok"}}
503 {"status": "not_ready", "checks": {"database": "ok", "pgvector": "ok", "queue": "fail", "storage": "ok"}}
```

Failure reasons are logged server-side, not returned.

## Planned endpoints (not implemented)

Upload (multi-file), list documents (filters + pagination), document detail, status/progress, invoices, validation errors, cross-verify, keyword search, semantic search, manual correction (with history and revalidation), reprocess failed, processing history, dashboard stats. Each will be documented here with request and response examples once implemented.
