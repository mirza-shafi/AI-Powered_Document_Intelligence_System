# Test results

Raw output of commands run during Phase 1 on 2026-12-14 (macOS arm64 host, Docker Desktop Linux arm64 VM). Output is pasted as captured; ANSI colour codes were stripped, and long outputs are trimmed where marked. Mocked (`unit`) and real-service (`e2e`) results are reported separately.

## Summary

| Check | Result |
|---|---|
| `pytest -m unit` | 18 passed |
| `pytest -m e2e` (real PostgreSQL, Valkey, Celery worker) | 10 passed |
| `pytest -v` (all) | 28 passed, 0 warnings |
| `docker compose config / build / up -d / ps` | valid / built / 5 services healthy, migrate exited 0 |
| Migration on fresh DB | `0001 (head)`, pgvector 0.8.1, 11 tables |
| `curl /health`, `curl /ready` | 200 `ok`, 200 `ready` (all 4 checks ok) |
| Frontend lint / typecheck / API types / build | exit 0 / 0 / 0 / 0 |
| Frontend routes in container | 9 routes return 200 |
| Mermaid diagrams (mermaid-cli 12.2.0) | 6 of 6 render |
| Groq | NOT VERIFIED: GROQ_API_KEY is not configured |

## Backend tests

### Full suite (inside `docintel-backend:dev`, after the final rebuild)

Command: `docker compose --profile test run --rm -T tests pytest -v`

```text
 Container docintel-valkey-1  Running
 Container docintel-db-1  Running
 Container docintel-db-1  Waiting
 Container docintel-db-1  Healthy
 Container docintel-migrate-1  Starting
 Container docintel-migrate-1  Started
============================= test session starts ==============================
platform linux -- Python 3.11.14, pytest-9.1.0, pluggy-1.7.0 -- /usr/local/bin/python
cachedir: .pytest_cache
rootdir: /app
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.16.0
collecting ... collected 28 items

tests/e2e/test_database.py::test_database_connectivity PASSED            [  3%]
tests/e2e/test_database.py::test_pgvector_extension_installed PASSED     [  7%]
tests/e2e/test_database.py::test_database_is_at_migration_head PASSED    [ 10%]
tests/e2e/test_database.py::test_required_tables_exist PASSED            [ 14%]
tests/e2e/test_database.py::test_embedding_column_is_vector_384 PASSED   [ 17%]
tests/e2e/test_database.py::test_search_indexes_exist PASSED             [ 21%]
tests/e2e/test_migration_cycle.py::test_upgrade_matches_models_and_constraints_hold PASSED [ 25%]
tests/e2e/test_migration_cycle.py::test_downgrade_and_reupgrade PASSED   [ 28%]
tests/e2e/test_services.py::test_readiness_with_real_dependencies PASSED [ 32%]
tests/e2e/test_services.py::test_worker_executes_smoke_task PASSED       [ 35%]
tests/unit/test_app.py::test_openapi_lists_health_routes PASSED          [ 39%]
tests/unit/test_app.py::test_health_ok_with_security_headers PASSED      [ 42%]
tests/unit/test_app.py::test_safe_request_id_is_echoed_and_unsafe_replaced PASSED [ 46%]
tests/unit/test_app.py::test_not_found_uses_error_schema PASSED          [ 50%]
tests/unit/test_app.py::test_unhandled_error_is_generic PASSED           [ 53%]
tests/unit/test_app.py::test_cors_allows_only_configured_origin PASSED   [ 57%]
tests/unit/test_app.py::test_ready_reports_503_when_a_dependency_fails PASSED [ 60%]
tests/unit/test_app.py::test_ready_reports_200_when_all_ok PASSED        [ 64%]
tests/unit/test_app.py::test_storage_check_detects_unwritable_dir PASSED [ 67%]
tests/unit/test_config.py::test_defaults_are_valid PASSED                [ 71%]
tests/unit/test_config.py::test_reads_environment PASSED                 [ 75%]
tests/unit/test_config.py::test_empty_groq_key_means_not_configured PASSED [ 78%]
tests/unit/test_config.py::test_groq_key_is_never_rendered PASSED        [ 82%]
tests/unit/test_config.py::test_wildcard_cors_rejected PASSED            [ 85%]
tests/unit/test_config.py::test_verification_weights_must_sum_to_one PASSED [ 89%]
tests/unit/test_config.py::test_review_threshold_not_above_auto_match PASSED [ 92%]
tests/unit/test_ocr_interface.py::test_engine_is_abstract PASSED         [ 96%]
tests/unit/test_ocr_interface.py::test_result_text_and_confidence PASSED [100%]

============================== 28 passed in 3.05s ==============================
```

### Unit only (trimmed to summary)

Command: `... pytest -v -m unit`

```text
tests/unit/test_ocr_interface.py::test_result_text_and_confidence PASSED [100%]

====================== 18 passed, 10 deselected in 1.90s =======================
```

### E2E only (trimmed to summary)

Command: `... pytest -v -m e2e`

```text
tests/e2e/test_services.py::test_worker_executes_smoke_task PASSED       [100%]

====================== 10 passed, 18 deselected in 3.25s =======================
```

## Docker Compose

### Config (validity, services, key lines)

Command: `docker compose config --quiet; docker compose config --services; docker compose config | grep ...`

```text
compose config: valid
db
migrate
valkey
backend
frontend
worker
1:name: docintel
55:    image: docintel-backend:local
63:        published: "8000"
88:    image: pgvector/pgvector:0.8.1-pg17-bookworm
118:    image: docintel-frontend:local
125:        published: "3000"
171:    image: docintel-backend:local
188:    image: valkey/valkey:8.1.4-alpine3.22
251:    image: docintel-backend:local
268:    name: docintel_app
270:    name: docintel_data
271:    internal: true
274:    name: docintel_model_cache
276:    name: docintel_pgdata
278:    name: docintel_valkey_data
```

### Build (tail)

Command: `docker compose build`

```text

#38 [frontend] resolving provenance for metadata file
#38 DONE 0.1s
 docintel-backend:local  Built
 docintel-backend:local  Built
 docintel-frontend:local  Built
 docintel-backend:local  Built
docker compose build  0.41s user 0.61s system 1% cpu 1:03.75 total
```

### Up

Command: `docker compose up -d`

```text
 Network docintel_app  Creating
 Network docintel_app  Created
 Volume docintel_valkey_data  Creating
 Volume docintel_valkey_data  Created
 Volume docintel_model_cache  Creating
 Volume docintel_model_cache  Created
 Container docintel-db-1  Running
 Container docintel-valkey-1  Creating
 Container docintel-migrate-1  Creating
 Container docintel-valkey-1  Created
 Container docintel-migrate-1  Created
 Container docintel-backend-1  Creating
 Container docintel-worker-1  Creating
 Container docintel-backend-1  Created
 Container docintel-frontend-1  Creating
 Container docintel-worker-1  Created
 Container docintel-frontend-1  Created
 Container docintel-db-1  Waiting
 Container docintel-valkey-1  Starting
 Container docintel-valkey-1  Started
 Container docintel-db-1  Healthy
 Container docintel-migrate-1  Starting
 Container docintel-migrate-1  Started
 Container docintel-migrate-1  Waiting
 Container docintel-valkey-1  Waiting
 Container docintel-valkey-1  Waiting
 Container docintel-migrate-1  Waiting
 Container docintel-migrate-1  Exited
 Container docintel-migrate-1  Exited
 Container docintel-valkey-1  Healthy
 Container docintel-valkey-1  Healthy
 Container docintel-worker-1  Starting
 Container docintel-backend-1  Starting
 Container docintel-backend-1  Started
 Container docintel-backend-1  Waiting
 Container docintel-worker-1  Started
 Container docintel-backend-1  Healthy
 Container docintel-frontend-1  Starting
 Container docintel-frontend-1  Started
```

### Status (final run)

Command: `docker compose ps -a`

```text
SERVICE    STATUS                      PORTS
backend    Up 26 seconds (healthy)     127.0.0.1:8000->8000/tcp
db         Up 8 minutes (healthy)      5432/tcp
frontend   Up 3 minutes (healthy)      127.0.0.1:3000->3000/tcp
migrate    Exited (0) 26 seconds ago   
valkey     Up 4 minutes (healthy)      6379/tcp
worker     Up 26 seconds (healthy)     8000/tcp
```

### Migration (fresh database)

Command: `docker compose logs migrate`

```text
migrate-1  | INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
migrate-1  | INFO  [alembic.runtime.migration] Will assume transactional DDL.
migrate-1  | INFO  [alembic.runtime.migration] Running upgrade  -> 0001, Initial schema: pgvector extension, 11 tables, constraints, full-text and vector indexes.
```

### Current revision

Command: `docker compose run --rm --no-deps migrate alembic current`

```text
0001 (head)
```

### pgvector version and table count

Command: `psql: select extname, extversion from pg_extension ...; select count(*) from information_schema.tables ...`

```text
vector|0.8.1
11
```

### Logs (last 30 of the --tail=100 capture)

Command: `docker compose logs --tail=100`

```text
frontend-1  | ✓ Ready in 0ms
frontend-1  | ✓ Running next.config took 2ms
backend-1   | {"ts": "2026-12-14T07:49:29.306953+00:00", "level": "INFO", "logger": "uvicorn.error", "msg": "Application startup complete."}
worker-1    |  
backend-1   | {"ts": "2026-12-14T07:49:29.315377+00:00", "level": "INFO", "logger": "uvicorn.error", "msg": "Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)", "color_message": "Uvicorn running on \u001b[1m%s://%s:%d\u001b[0m (Press CTRL+C to quit)"}
backend-1   | {"ts": "2026-12-14T07:49:32.469183+00:00", "level": "INFO", "logger": "app.request", "msg": "request", "request_id": "d07de320555b4fa5ae97f340b939bb47", "method": "GET", "path": "/health", "status": 200, "duration_ms": 13.5}
backend-1   | {"ts": "2026-12-14T07:49:42.730345+00:00", "level": "INFO", "logger": "app.request", "msg": "request", "request_id": "fab0edbb91544bd99986eca80b04f48f", "method": "GET", "path": "/health", "status": 200, "duration_ms": 4.9}
backend-1   | {"ts": "2026-12-14T07:49:53.069386+00:00", "level": "INFO", "logger": "app.request", "msg": "request", "request_id": "4b07e228cd6d4ca88eec8aa1aab8c7df", "method": "GET", "path": "/health", "status": 200, "duration_ms": 4.3}
worker-1    |  -------------- celery@6a031844351f v5.6.3 (recovery)
worker-1    | --- ***** ----- 
worker-1    | -- ******* ---- Linux-6.12.54-linuxkit-aarch64-with-glibc2.36 2026-12-14 07:49:28
worker-1    | - *** --- * --- 
worker-1    | - ** ---------- [config]
worker-1    | - ** ---------- .> app:         docintel:0xffff97c4a350
worker-1    | - ** ---------- .> transport:   redis://:**@valkey:6379/0
worker-1    | - ** ---------- .> results:     redis://valkey:6379/1
worker-1    | - *** --- * --- .> concurrency: 2 (prefork)
worker-1    | -- ******* ---- .> task events: OFF (enable -E to monitor tasks in this worker)
worker-1    | --- ***** ----- 
worker-1    |  -------------- [queues]
worker-1    |                 .> celery           exchange=celery(direct) key=celery
worker-1    |                 
worker-1    | 
worker-1    | [tasks]
worker-1    |   . system.ping
worker-1    | 
worker-1    | {"ts": "2026-12-14T07:49:29.329944+00:00", "level": "INFO", "logger": "celery.worker.consumer.connection", "msg": "Connected to redis://:**@valkey:6379/0"}
worker-1    | {"ts": "2026-12-14T07:49:29.333423+00:00", "level": "INFO", "logger": "celery.worker.consumer.mingle", "msg": "mingle: searching for neighbors"}
worker-1    | {"ts": "2026-12-14T07:49:30.355665+00:00", "level": "INFO", "logger": "celery.worker.consumer.mingle", "msg": "mingle: all alone"}
worker-1    | {"ts": "2026-12-14T07:49:30.371859+00:00", "level": "INFO", "logger": "celery.apps.worker", "msg": "celery@6a031844351f ready."}
```

### Worker connected to broker

Command: `docker compose logs worker | grep ...`

```text
worker-1  |   . system.ping
worker-1  | {"ts": "2026-12-14T07:49:29.329944+00:00", "level": "INFO", "logger": "celery.worker.consumer.connection", "msg": "Connected to redis://:**@valkey:6379/0"}
worker-1  | {"ts": "2026-12-14T07:49:30.371859+00:00", "level": "INFO", "logger": "celery.apps.worker", "msg": "celery@6a031844351f ready."}
```

### Containers run as non-root

Command: `docker compose exec <svc> id`

```text
backend: uid=1000(app) gid=1000(app) groups=1000(app)
worker: uid=1000(app) gid=1000(app) groups=1000(app)
frontend: uid=1000(node) gid=1000(node) groups=1000(node)
```

### Bind-mounted storage writable by container user (macOS)

Command: `touch /app/storage/uploads/.write-test inside backend`

```text
-rw-r--r-- 1 1000 1000 0 Dec 14  2026 /app/storage/uploads/.write-test
```

### Image sizes

Command: `docker image ls`

```text
docintel-backend:dev 2.34GB
docintel-frontend:local 290MB
docintel-backend:local 2.3GB
pgvector/pgvector:0.8.1-pg17-bookworm 646MB
valkey/valkey:8.1.4-alpine3.22 70.1MB
```

## HTTP checks

### Liveness

Command: `curl -i http://127.0.0.1:8000/health`

```text
HTTP/1.1 200 OK
date: Mon, 14 Dec 2026 07:49:56 GMT
content-length: 15
content-type: application/json
vary: Origin
x-request-id: f64d8e67e71f47e9b7472cc0dc4343c4
x-content-type-options: nosniff
x-frame-options: DENY
referrer-policy: no-referrer
content-security-policy: default-src 'none'; frame-ancestors 'none'

{"status":"ok"}```

### Readiness

Command: `curl -i http://127.0.0.1:8000/ready`

```text
HTTP/1.1 200 OK
date: Mon, 14 Dec 2026 07:49:56 GMT
content-length: 89
content-type: application/json
vary: Origin
x-request-id: 1d3ed38221a240a9b8eb56fe9445037f
x-content-type-options: nosniff
x-frame-options: DENY
referrer-policy: no-referrer
content-security-policy: default-src 'none'; frame-ancestors 'none'

{"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}```

### Swagger UI

Command: `curl -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/docs`

```text
200
```

### Frontend routes (status codes)

Command: `curl ... http://127.0.0.1:3000/<route>`

```text
200
/documents 200
/upload 200
/queue 200
/documents/abc 200
/review 200
/verification 200
/search 200
/history 200
```

## Frontend checks (host, Node 25.2.0)

### Lint

Command: `npm run lint`

```text

> frontend@0.1.0 lint
> eslint

exit=0
```

### Type check

Command: `npm run typecheck`

```text

> frontend@0.1.0 typecheck
> next typegen && tsc --noEmit

Generating route types...
✓ Types generated successfully
exit=0
```

### Generated API types are current

Command: `npm run check:api`

```text

> frontend@0.1.0 check:api
> openapi-typescript openapi.json -o .api-check.d.ts && diff -q src/lib/api/schema.d.ts .api-check.d.ts && rm .api-check.d.ts && echo 'API types up to date'

✨ openapi-typescript 7.13.0
🚀 openapi.json → .api-check.d.ts [28.3ms]
API types up to date
exit=0
```

### Production build (tail)

Command: `npm run build`

```text
  Generating static pages using 7 workers (3/12) 
  Generating static pages using 7 workers (6/12) 
  Generating static pages using 7 workers (9/12) 
✓ Generating static pages using 7 workers (12/12) in 345ms
  Finalizing page optimization ...

Route (app)
┌ ○ /
├ ○ /_not-found
├ ○ /documents
├   /documents/[id]
│ └ ◐ /documents/[id]
├ ○ /history
├ ○ /queue
├ ○ /review
├ ○ /search
├ ○ /upload
└ ○ /verification


○  (Static)             prerendered as static content
◐  (Partial Prerender)  prerendered as static HTML with dynamic server-streamed content

exit=0
```

## Dependency checks inside the Linux arm64 image

### Imports, PyMuPDF, RapidOCR (x2), embeddings (x2: download, then cache); RapidOCR INFO log lines omitted

Command: `docker compose run --rm --no-deps worker python spike.py <check>`

```text
{"imports": {"fastapi": "0.168.0", "pydantic": "2.14.4", "pydantic_settings": "2.16.4", "sqlalchemy": "2.1.10", "alembic": "1.20.1", "celery": "5.6.3", "redis": "8.2.0", "groq": "1.7.0", "pgvector": "ok", "psycopg": "3.3.10", "pandas": "3.1.2", "openpyxl": "3.1.5", "xlrd": "2.0.2", "PIL": "13.0.0", "cv2": "5.1.0", "charset_normalizer": "3.5.3", "rapidfuzz": "3.14.7", "torch": "2.15.0+cpu", "numpy": "2.4.6"}}
imports wall_s=9.9 maxrss_mb=362
{"pymupdf": {"version": "2.2", "pages": 3, "text_ok": true, "sample": "Invoice INV-001 Total 110.00 USD"}}
pymupdf wall_s=1.0 maxrss_mb=143
{"ocr_rapid": {"texts": ["INVOICE INV-001", "Subtotal 100.00", "Tax 10.00", "Total 110.00 USD"], "mean_conf": 0.9970475, "lines_matched": [4, 4], "init_s": 1.04, "infer_s": 2.33}}
ocr_rapid wall_s=3.6 maxrss_mb=354
{"ocr_rapid": {"texts": ["INVOICE INV-001", "Subtotal 100.00", "Tax 10.00", "Total 110.00 USD"], "mean_conf": 0.9970475, "lines_matched": [4, 4], "init_s": 1.07, "infer_s": 1.6}}
ocr_rapid wall_s=2.8 maxrss_mb=355
{"embeddings": {"dim": 384, "load_s": 42.23, "encode_s": 0.615, "hf_home": "/models/huggingface"}}
embeddings wall_s=43.0 maxrss_mb=595
{"embeddings": {"dim": 384, "load_s": 13.53, "encode_s": 0.207, "hf_home": "/models/huggingface"}}
embeddings wall_s=13.8 maxrss_mb=574
72K	/models/huggingface
88M	/models/sentence-transformers
```

### PaddleOCR on Linux arm64 (paddle 3.2.2; 3.3.1 has no aarch64 wheel)

Command: `docker run --memory=3g python:3.11.14-slim-bookworm ... spike.py ocr_paddle`

```text
pip exit=0 install s=79

paddle 3.2.2
Error Message Summary:
FatalError: `Segmentation fault` is detected by the operating system.
Error Message Summary:
FatalError: `Segmentation fault` is detected by the operating system.
exit=0
Mon Dec 14 13:39:14 +06 2026
```

## Documentation

### Mermaid diagrams

Command: `npx @mermaid-js/mermaid-cli@12.2.0 -i <diagram>.mmd -o <diagram>.svg`

```text
architecture_1.mmd OK   216172 bytes
architecture_2.mmd OK   221972 bytes
architecture_3.mmd OK   215460 bytes
architecture_4.mmd OK   217448 bytes
architecture_5.mmd OK   210072 bytes
database_schema_1.mmd OK   605148 bytes
```

## Not run

- Groq checks: NOT VERIFIED: GROQ_API_KEY is not configured.
- Linux amd64 build: not run.
- Frontend tests: none yet (Phase 1 has no upload, correction or search flows).
