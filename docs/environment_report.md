# Environment report

Recorded 2026-12-14 during Phase 1. Every result below comes from a command run in this session; the raw output is in `test_results.md`. Nothing here is estimated.

## 1. Host

| Item | Value |
|---|---|
| OS | macOS 27.2.1 (build 26B131) |
| CPU / arch | Apple M1, arm64, 8 cores |
| Memory | 8 GB (8,589,934,592 bytes) |
| Python | 3.14.7 (Homebrew default), 3.11.14 and 3.12 also installed. **3.11.14 used** |
| pip | 26.2.1 (for 3.14). uv 0.13.6 used for venvs and locking |
| Node / npm | v25.2.0 / 11.18.0 (the frontend image uses Node 22.21.1) |
| Docker | 29.0.1, Docker Desktop VM: linux/aarch64, 8 CPUs, 3.83 GiB memory |
| Docker Compose | v2.40.3-desktop.1 |
| Git | 2.51.2 |
| Tesseract | not installed |

Platforms: **macOS arm64** (native venv) and **Linux arm64** (Docker image) were tested. **Linux amd64** was checked only in the final wrap-up, by building the backend dev image with `docker buildx build --platform linux/amd64 --target dev` and running its unit tests under emulation on the same Mac: build exit 0, `240 passed, 53 deselected in 137.52s`. The full stack (e2e tests, worker, frontend) has not run on an amd64 host.

Global Python was not touched. The dependency checks ran in a temporary uv venv outside the repo (deleted with the session scratch space).

## 2. Dependency matrix

"Runtime test" means the package did real work, not just an import.

| Package | Version | Install macOS arm64 | Install Linux arm64 (image) | Runtime test | Decision |
|---|---|---|---|---|---|
| fastapi | 0.168.0 | OK | OK | App serves `/health`, `/ready`, `/docs` | Pinned |
| pydantic / pydantic-settings | 2.14.4 / 2.16.4 | OK | OK | Settings tests pass | Pinned |
| sqlalchemy | 2.1.10 | OK | OK | Models + migration parity test | Pinned |
| alembic | 1.20.1 | OK | OK | upgrade / downgrade / re-upgrade | Pinned |
| psycopg[binary] | 3.3.10 | OK | OK | Real connection to Postgres 17 | Pinned |
| pgvector (python) | 0.5.1 | OK | OK | `vector(384)` column, cosine query | Pinned |
| celery | 5.6.3 | OK | OK | Worker round trip (`system.ping`) | Pinned |
| redis (client, for Valkey) | 8.2.0 | OK | OK | Readiness ping | Pinned |
| groq | 1.7.0 | OK | OK | Import only (no API key) | Pinned, **API not verified** |
| pymupdf | 2.2 | OK | OK | Synthetic 3-page PDF, text extracted | Pinned |
| pandas | 3.1.2 | OK | OK | Import only | Pinned |
| openpyxl | 3.1.5 | OK | OK | Import only | Pinned |
| xlrd | 2.0.2 | OK | OK | Import only | Pinned |
| charset-normalizer | 3.5.3 | OK | OK | Import only | Pinned |
| rapidfuzz | 3.14.7 | OK | OK | Import only | Pinned |
| pillow | 13.0.0 | OK | OK | Rendered the OCR test image | Pinned |
| opencv-python-headless | 5.1.0.95 | OK | OK | Import (cv2 5.1.0 in image) | Pinned |
| rapidocr | 3.10.1 | OK | OK | OCR 4/4 lines, see §3 | **Selected OCR engine** |
| onnxruntime | 1.32.0 | OK | OK | Used by RapidOCR | Pinned |
| sentence-transformers | 6.3.0 | OK | OK | 384-dim embedding, see §4 | Pinned |
| torch | 2.15.0 (`+cpu` in image) | OK | OK (CPU index) | Used by sentence-transformers | Pinned, CPU-only |
| numpy | 2.3.5 (venv) / 2.4.6 (image) | OK | OK | Indirect | Lock resolves 2.4.6 without Paddle |
| paddlepaddle | 3.3.1 (macOS) / 3.2.2 (Linux) | OK | 3.3.1: **no aarch64 wheel**; 3.2.2: OK | Linux: **segfault** | Rejected |
| paddleocr | 3.8.0 | OK | OK | macOS 4/4 lines; Linux crashed | Rejected |

Frontend test tools (devDependencies, pinned exactly; ADR-045):

| Package | Version | Host (Node 25.2.0) | Image `deps` stage (Node 22.21.1) | Runtime test |
|---|---|---|---|---|
| vitest (brings vite 8.4.3) | 4.1.12 | OK, no engine warnings | OK | 12 tests pass |
| jsdom | 29.1.1 | OK | OK | Test environment |
| @testing-library/react / dom / user-event / jest-dom | 16.3.3 / 10.4.2 / 14.6.15 / 6.10.0 | OK | OK | Used by the tests |
| @types/node | 22.20.8 | OK | OK | Matches the image's Node major |

vitest 5.1.2, jsdom 31.3.0 and jest-dom 8.0.0 were tried first; npm printed `EBADENGINE` warnings on both Node versions, so they were not used.

Pins: `backend/requirements.in` (direct dependencies) and `backend/requirements.txt` (full universal lock, 116 pins, compiled with `uv pip compile --universal --python-version 3.11 --torch-backend cpu`). Dev tools are in `requirements-dev.txt` (pytest 9.1.0, httpx 0.29.0, ruff 0.15.0); httpx had to be raised from 0.28.1 to match the runtime lock.

## 3. OCR verification

Test image: 900x360 PNG drawn with Pillow, 4 known lines ("INVOICE INV-001", "Subtotal 100.00", "Tax 10.00", "Total 110.00 USD"), CPU only.

| Engine | Platform | Lines matched | Mean confidence | First run | Warm init / infer | Peak RSS | Model files |
|---|---|---|---|---|---|---|---|
| PaddleOCR 3.8.0 + paddle 3.3.1 | macOS arm64 | 4/4 | 0.9998 | 56 s (53 s init incl. download) | 6.7 s / 2.2 s | 1,042 MB | 133 MB downloaded to PaddleX cache |
| RapidOCR 3.10.1 | macOS arm64 | 4/4 | 0.9907 | 6.0 s | 0.7 s / 0.6 s | 463 MB | 31 MB inside the wheel |
| PaddleOCR 3.8.0 + paddle 3.3.1 | Linux arm64 (`python:3.11.14-slim-bookworm`) | — | — | `No matching distribution found for paddlepaddle==3.3.1`; newest aarch64 wheel on PyPI is 3.2.2 | — | — | — |
| PaddleOCR 3.8.0 + paddle 3.2.2 | Linux arm64, container memory 3 GB | — | — | Installed in 79 s; `FatalError: Segmentation fault` on 2 of 2 runs | — | — | — |
| RapidOCR 3.10.1 | Linux arm64 (clean slim container) | 4/4 | 0.9970 | — | 0.6 s / 1.5 s | — | — |
| RapidOCR 3.10.1 | Linux arm64 (`docintel-backend:local`) | 4/4 | 0.9970 | — | 1.0 s / 1.6–2.3 s | 355 MB | PP-OCRv6 small det/rec + cls, bundled |

**Decision.** RapidOCR is the default and the only engine in `requirements.txt` (ADR-003). Tesseract is the documented fallback and is not installed. The `OcrEngine` interface is defined in `backend/app/services/document_processing/ocr.py` with no implementation yet.

**Workaround / blocker log.** PaddleOCR on Linux arm64 took about 10 minutes of its 20-minute timebox before the segfault. Not investigated further: it may be memory or the aarch64 build, but the platform version skew alone was reason enough to switch.

## 4. Embeddings

| Check | macOS arm64 (venv) | Linux arm64 (image, `model_cache` volume) |
|---|---|---|
| Model | sentence-transformers/all-MiniLM-L6-v2 | same |
| Dimension | 384 | 384 |
| First load (includes download) | 58.4 s | 42.2 s |
| Second load (cached) | 6.4 s | 13.5 s |
| Encode one sentence | 0.13–0.16 s | 0.21–0.62 s |
| Download size on disk | 87 MB (`HF_HOME`) | 88 MB in `/models/sentence-transformers` |
| Peak RSS | — | 574–595 MB |

In the running API (Phase 4): the first semantic query after a restart took about 26 s while the model loaded; later queries took 0.08–0.38 s over HTTP. With the background warm-up (ADR-042), the load logged 27.6 s while the API stayed healthy, and the first query afterwards took 1.5 s.

Caching: the image sets `HF_HOME=/models/huggingface` and `SENTENCE_TRANSFORMERS_HOME=/models/sentence-transformers`, both on the `model_cache` named volume shared by backend and worker. The second run did not download again. The weights are not baked into the image.

## 5. PostgreSQL

- Image `pgvector/pgvector:0.8.1-pg17-bookworm`; extension `vector` 0.8.1 created by migration 0001.
- psycopg 3.3.10 connects from the backend, worker and test containers over the internal `data` network.

## 6. Docker images

| Image | Size (as reported by `docker image ls`) |
|---|---|
| docintel-backend:local (API, worker, migrate) | 2.3 GB |
| docintel-backend:dev (adds pytest, httpx, ruff, tests) | 2.34 GB |
| docintel-frontend:local (Next.js standalone) | 290 MB |
| pgvector/pgvector:0.8.1-pg17-bookworm | 646 MB |
| valkey/valkey:8.1.4-alpine3.22 | 70.1 MB |

The backend image is large mostly because of PyTorch, transformers and ONNX Runtime. A cold build took about 3 minutes on this machine; a rebuild after app-code changes reuses the dependency layer.

## 7. Groq

Verified on 2026-12-14 (Phase 2) with `scripts/verify_groq.py`, run inside the `docintel-backend:local` image. The key was read from the gitignored `.env` and never printed. In Phase 1 the key was not configured and these checks were marked NOT VERIFIED.

| Check | Result |
|---|---|
| Key present in environment | Yes (format checked only; value never printed) |
| Model list | 11 models listed; `openai/gpt-oss-120b` available (also `openai/gpt-oss-20b`, `openai/gpt-oss-safeguard-20b`) |
| Strict `json_schema` structured output | Supported: HTTP 200, `finish_reason=stop`, output validated by Pydantic |
| Synthetic extraction (INV-001, 100.00 + 10.00 = 110.00 USD) | All five fields matched the expected values |
| Token usage (that call) | prompt 317, completion 194, total 511 |
| `x-ratelimit-*` headers | `limit-requests: 1000`, `limit-tokens: 8000`, `remaining-requests: 999`, `remaining-tokens: 7331`, `reset-requests: 1m26.4s`, `reset-tokens: 5.017s` |
| Full extraction schema (nested arrays, enums, nullable integers) under strict mode | Accepted; see the e2e results in `test_results.md` |
| Free-tier quota | Not confirmed. A successful call does not prove the account is on the free tier. The header limits (1,000 requests and 8,000 tokens) are consistent with a free-tier limit for this model, but billing status can only be confirmed in the Groq console. Billing was not enabled by this project. |
| SDK | `groq==1.7.0` |

Groq documents `x-ratelimit-limit-requests` as a per-day limit and `x-ratelimit-limit-tokens` as a per-minute limit (stated from the Groq docs, not re-checked against the console in this session).

**Measured cost per call (Phase 2 e2e runs).** A one-page synthetic invoice used about 1,200 prompt tokens and 800 to 1,000 completion tokens. `gpt-oss-120b` is a reasoning model, so completion tokens include its reasoning. At 8,000 tokens per minute that is roughly 3 to 4 invoice calls per minute. The provider waits for the token window instead of hitting 429s (ADR-014). Throughput on a large document has not been measured yet.

## 8. Known environment risks

- Docker Desktop has 3.83 GiB. Embeddings (about 0.6 GB per process) plus OCR (about 0.35 GB) per worker process means `WORKER_CONCURRENCY` above 2 may run out of memory. Not yet measured under a full worker load; planned with the 1,000-page benchmark.
- Linux amd64 is untested. The lock includes amd64 wheels and `+cpu` torch for non-macOS platforms, but no build was run.
