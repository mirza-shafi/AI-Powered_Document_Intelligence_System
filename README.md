# Document Intelligence

Extracts invoice data from PDFs, scans, images, Excel and CSV files, checks the arithmetic, flags records for review, cross-checks PDFs against other PDFs and spreadsheets, and makes everything searchable through a REST API and a web UI.

Built for a 5-day AI Engineer assessment. **Current status: Phase 1 (foundation).** The stack, database schema, health checks and frontend shell work and are tested. Document processing, extraction, validation, search and the real UI pages come in later phases; see [Current status](#current-status).

## Stack

| Layer | Choice |
|---|---|
| API | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Worker | Celery 5 on Valkey 8 |
| Database | PostgreSQL 17 + pgvector 0.8 (full-text GIN + HNSW vector index) |
| Processing | PyMuPDF, RapidOCR (ONNX Runtime), pandas, openpyxl, xlrd, OpenCV |
| AI | Groq free tier (`openai/gpt-oss-120b`) for extraction; local `all-MiniLM-L6-v2` embeddings |
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind 4, shadcn/ui, Lucide |
| Runtime | Docker Compose; CPU only |

Why each was chosen: [docs/decisions.md](docs/decisions.md).

## Architecture

```text
Browser ──> Next.js (3000)
Browser ──> FastAPI (8000) ──> PostgreSQL + pgvector
                         └──> Valkey ──> Celery worker ──> OCR / parsing ──> Groq ──> validation ──> PostgreSQL
           ./storage (uploads) shared by API and worker · model_cache volume for model weights
```

Diagrams and data flow: [docs/architecture.md](docs/architecture.md). Tables: [docs/database_schema.md](docs/database_schema.md).

## Prerequisites

- Docker Desktop (or Docker Engine) with Compose v2, at least 4 GB of memory for the VM
- About 4 GB of disk for images
- Optional, for frontend work outside Docker: Node 22+

Tested on macOS (Apple Silicon) with Docker's Linux arm64 VM. Linux amd64 has not been tested.

## Setup

```bash
cp .env.example .env
```

Edit `.env`:

- `POSTGRES_PASSWORD`: any URL-safe value (letters, digits, `-_.`). It is placed inside the database URL.
- **Linux only:** set `APP_UID` and `APP_GID` to the output of `id -u` and `id -g`. The containers run as a non-root user with that UID, which must be able to write to `./storage`. On macOS the defaults (1000) work, because Docker Desktop maps bind-mount ownership to your user.
- `GROQ_API_KEY`: see below. Can stay empty for Phase 1.

### Groq API key

1. Create a free key at console.groq.com. Do not enable billing.
2. Put it in `.env` as `GROQ_API_KEY=...`. `.env` is gitignored; never commit the key or paste it into docs or logs.
3. Only the backend and worker containers receive it.

## Run the stack

```bash
docker compose up -d --build
docker compose ps
```

`up` starts PostgreSQL and Valkey, runs the one-shot `migrate` service (`alembic upgrade head`), then starts the API, worker and frontend once their dependencies are healthy. Expected: `migrate` exited (0); `db`, `valkey`, `backend`, `worker`, `frontend` healthy.

| URL | What |
|---|---|
| http://localhost:3000 | Web UI |
| http://localhost:8000/docs | Swagger UI |
| http://localhost:8000/health | Liveness |
| http://localhost:8000/ready | Readiness: database, pgvector, queue, storage |

Ports bind to `127.0.0.1` by default; change `BIND_HOST`, `BACKEND_PORT` and `FRONTEND_PORT` in `.env`. PostgreSQL and Valkey have no published ports.

Stop with `docker compose down`. Add `-v` only if you want to delete the database and model cache volumes (`docintel_pgdata`, `docintel_valkey_data`, `docintel_model_cache`).

## Migrations

Migrations run once at startup through the `migrate` service. To run them by hand:

```bash
docker compose run --rm migrate                                    # upgrade to head
docker compose run --rm --no-deps migrate alembic current          # show revision
```

Schema changes go through Alembic only (no `create_all()`).

## Health check

```bash
curl -s http://localhost:8000/health    # {"status":"ok"}
curl -s http://localhost:8000/ready     # {"status":"ready","checks":{"database":"ok","pgvector":"ok","queue":"ok","storage":"ok"}}
```

`/ready` returns 503 with the failing check marked `fail` if a dependency is down or `./storage` is not writable.

## Tests

Backend tests run inside the dev image, on the Compose network, against the real PostgreSQL, Valkey and worker:

```bash
docker compose up -d
docker compose --profile test run --rm tests pytest -v            # all
docker compose --profile test run --rm tests pytest -v -m unit    # mocked, no services
docker compose --profile test run --rm tests pytest -v -m e2e     # real services
```

The migration tests create a throwaway database (`docintel_test_<random>`), run upgrade, downgrade and re-upgrade there, and drop it. The application database is never migrated down.

Frontend checks:

```bash
cd frontend
npm ci
npm run lint
npm run typecheck
npm run check:api     # generated API types match frontend/openapi.json
npm run build
```

Latest results: [docs/test_results.md](docs/test_results.md).

## API types

Frontend types are generated from the backend's OpenAPI schema, never written by hand. After changing an API schema:

```bash
docker compose build migrate
docker compose run --rm --no-deps -T -e PYTHONPATH=/app \
  -v ./scripts:/scripts:ro -v ./frontend:/out migrate \
  python /scripts/export_openapi.py /out/openapi.json
cd frontend && npm run gen:api
```

## Frontend API URL

`NEXT_PUBLIC_API_URL` is inlined into the browser bundle at **build** time (a Docker build arg), so changing it needs `docker compose build frontend`. It is the URL the **browser** uses, so it must be reachable from your machine (`http://localhost:8000`), not the container name `http://backend:8000`, which only resolves inside the Compose network.

## Dataset and evaluation

Not available yet. A seeded synthetic dataset generator and the evaluation run arrive in a later phase; formulas are fixed in [docs/evaluation_report.md](docs/evaluation_report.md).

## Current status

| Area | State |
|---|---|
| Compose stack, health and readiness, JSON logs, error schema | Working, tested |
| Database schema (11 tables), migration, full-text and vector indexes | Working, tested (including downgrade) |
| Frontend | Shell with 9 placeholder pages; generated API types |
| Upload, OCR, spreadsheet parsing, extraction, validation, cross-verification, search | Not started |
| Groq | Not verified: no API key was configured during Phase 1 |

Requirement-by-requirement status: [docs/traceability.md](docs/traceability.md). Environment and dependency checks: [docs/environment_report.md](docs/environment_report.md).

## Known limitations

- No authentication, roles or multi-tenancy (out of scope by design).
- OCR engine is RapidOCR. PaddleOCR crashed on Linux arm64 and has no current aarch64 wheel; see ADR-003.
- Single host: local file storage and one PostgreSQL instance.
- The Groq free tier limits extraction throughput.
- Linux amd64 has not been tested.
- The backend image is about 2.3 GB, mostly PyTorch and ONNX Runtime (CPU builds).

## AI assistance

Parts of this project were written with an AI coding assistant. See [docs/ai_disclosure.md](docs/ai_disclosure.md) and [docs/ai_prompts.md](docs/ai_prompts.md).
