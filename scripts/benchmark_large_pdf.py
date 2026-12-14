"""Benchmark the document pipeline on the seeded large PDF (datasets/benchmark/large_<n>.pdf).

Part 1, non-LLM pipeline, end to end: the file goes through the same upload validation, storage,
job creation and `run_job` that the Celery task calls: page-by-page text extraction (digital text or
RapidOCR), deterministic invoice boundary detection, validation and semantic indexing (MiniLM +
pgvector). The LLM provider is switched off, so every invoice unit is stored as LLM_NOT_CONFIGURED.
Reported: wall time, time per page, stage times, peak RSS of this process, boundary precision/recall.

Part 2, optional (--llm-units N): the first N detected invoice units are sent to Groq one at a time,
exactly as the worker would send them (one invoice unit per request, no cache), to measure throughput
and rate-limit behaviour on the free tier. Field accuracy on those units is reported too.

Isolation: everything runs on a new, uniquely named database that is dropped afterwards, and a temporary
upload folder. The main application database is not touched.

    docker compose --profile test run --rm -v ./scripts:/app/scripts -v ./datasets:/app/datasets \
        -v ./docs:/app/docs tests python scripts/benchmark_large_pdf.py --pages 1000 --llm-units 15
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
for candidate in (ROOT / "backend", ROOT):
    if (candidate / "app").is_dir():
        sys.path.insert(0, str(candidate))
        APP_ROOT = candidate
        break

from evallib.metrics import FieldScore, boundary_prf, line_matches, prf  # noqa: E402


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


class RssSampler:
    """Samples this process's resident memory (Linux /proc) every `interval` seconds."""

    def __init__(self, interval: float = 0.2) -> None:
        self.interval = interval
        self.peak_kb = 0
        self.samples = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    @staticmethod
    def current_kb() -> int:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
        return 0

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak_kb = max(self.peak_kb, self.current_kb())
            self.samples += 1
            self._stop.wait(self.interval)

    def __enter__(self) -> RssSampler:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join()
        self.peak_kb = max(self.peak_kb, self.current_kb())


class DisposableDatabase:
    def __init__(self, base_url: str) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.engine import make_url

        self.base = make_url(base_url)
        self.name = f"docintel_bench_{uuid.uuid4().hex[:12]}"
        self.admin = create_engine(self.base.set(database="postgres"), isolation_level="AUTOCOMMIT")

    def __enter__(self) -> str:
        from alembic import command
        from alembic.config import Config
        from sqlalchemy import text

        with self.admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{self.name}"'))  # generated name, not user input
        url = self.base.set(database=self.name).render_as_string(hide_password=False)
        cfg = Config(str(APP_ROOT / "alembic.ini"))
        cfg.attributes["database_url"] = url
        command.upgrade(cfg, "head")
        return url

    def __exit__(self, *exc: object) -> None:
        from sqlalchemy import text

        with self.admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{self.name}" WITH (FORCE)'))
        self.admin.dispose()


class StageTimer:
    """Times pipeline stages in-process by wrapping pipeline._stage (history timestamps are transaction
    start times, too coarse for this). The last stage ends when run_job returns."""

    def __init__(self) -> None:
        self.marks: list[tuple[str, float]] = []

    def __enter__(self) -> StageTimer:
        from app.services import pipeline

        self._orig = pipeline._stage

        def timed(session, job, document, stage, progress):
            self.marks.append((stage, time.perf_counter()))
            return self._orig(session, job, document, stage, progress)

        pipeline._stage = timed
        return self

    def __exit__(self, *exc: object) -> None:
        from app.services import pipeline

        pipeline._stage = self._orig
        self.end = time.perf_counter()

    def durations(self) -> dict[str, float]:
        out = {}
        for i, (stage, at) in enumerate(self.marks):
            nxt = self.marks[i + 1][1] if i + 1 < len(self.marks) else self.end
            out[stage] = round(nxt - at, 2)
        return out


def run_pipeline(pdf: Path, db_url: str, upload_dir: Path) -> dict:
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import Session

    from app.core.config import get_settings
    from app.models import DocumentPage, Invoice
    from app.models.search import DocumentEmbedding
    from app.repositories import documents as doc_repo
    from app.services import jobs
    from app.services.document_processing.file_validation import store_upload
    from app.services.document_processing.rapidocr_engine import get_ocr_engine
    from app.services.extraction.cache import NullCache
    from app.services.pipeline import PipelineDeps, run_job
    from app.services.search.embedder import get_embedder
    from app.services.search.vector_store import PgVectorStore

    settings = get_settings().model_copy(update={"upload_dir": str(upload_dir)})
    ocr = get_ocr_engine(settings.ocr_engine)
    embedder = get_embedder(settings.embedding_model, settings.embedding_batch_size)
    t = time.perf_counter()
    ocr.warmup()
    embedder.encode(["warm-up"])
    log(f"models loaded in {time.perf_counter() - t:.1f}s (not part of the timed run)")
    deps = PipelineDeps(ocr, NullCache(), lambda: None, embedder=embedder, vector_store=PgVectorStore())

    engine = create_engine(db_url)
    baseline_kb = RssSampler.current_kb()
    with Session(engine, expire_on_commit=False) as session, RssSampler() as rss:
        t0 = time.perf_counter()
        with pdf.open("rb") as fh:
            stored = store_upload(fh, pdf.name, "application/pdf", upload_dir, settings.max_upload_bytes)
        document = doc_repo.create_document(session, stored)
        session.commit()
        job = jobs.enqueue(session, document, settings, lambda job_id: "benchmark").job
        t_upload = time.perf_counter() - t0
        with StageTimer() as timer:
            outcome = run_job(session, job.id, settings, deps)
        wall = time.perf_counter() - t0

        pages = session.execute(
            select(
                DocumentPage.method,
                func.count(),
                func.avg(DocumentPage.ocr_confidence),
                func.sum(DocumentPage.duration_ms),
            )
            .where(DocumentPage.document_id == document.id)
            .group_by(DocumentPage.method)
        ).all()
        failed_pages = session.scalar(
            select(func.count()).where(DocumentPage.document_id == document.id, DocumentPage.error_code.is_not(None))
        )
        invoices = session.scalar(select(func.count()).where(Invoice.document_id == document.id))
        chunks = session.scalar(select(func.count()).where(DocumentEmbedding.document_id == document.id))
        stages = timer.durations()
        page_texts = doc_repo.list_page_texts(session, document.id)
        session.refresh(document)
        status = document.status
    engine.dispose()
    total_pages = sum(n for _, n, _, _ in pages)
    return {
        "status": status,
        "outcome": outcome.status,
        "file_mb": round(pdf.stat().st_size / 1e6, 1),
        "wall_s": round(wall, 2),
        "upload_and_store_s": round(t_upload, 2),
        "pages": total_pages,
        "s_per_page": round(wall / total_pages, 4) if total_pages else None,
        "stages_s": stages,
        "pages_by_method": {
            m: {
                "pages": n,
                "mean_ocr_confidence": round(float(c), 4) if c is not None else None,
                "page_time_s": round((ms or 0) / 1000, 1),
            }
            for m, n, c, ms in pages
        },
        "failed_pages": failed_pages,
        "invoice_rows_stored": invoices,
        "embedded_chunks": chunks,
        "rss_baseline_mb": round(baseline_kb / 1024, 1),
        "rss_peak_mb": round(rss.peak_kb / 1024, 1),
        "rss_peak_minus_baseline_mb": round((rss.peak_kb - baseline_kb) / 1024, 1),
        "rss_samples": rss.samples,
        "_page_texts": page_texts,
    }


def boundaries(page_texts: list[tuple[int, str]], truth: dict) -> tuple[dict, list]:
    from app.services.extraction.boundaries import detect_boundaries

    text = dict(page_texts)
    t = time.perf_counter()
    units = [u for u in detect_boundaries(page_texts) if any(text.get(p, "").strip() for p in u.pages)]
    took = time.perf_counter() - t
    pred = [(u.pages[0], u.pages[-1]) for u in units]
    true = [(i["location"]["page_start"], i["location"]["page_end"]) for i in truth["invoices"]]
    res = boundary_prf(true, pred)
    res["detect_s"] = round(took, 3)
    res["ambiguous_units"] = sum(u.ambiguous for u in units)
    scanned = {(i["location"]["page_start"], i["location"]["page_end"]) for i in truth["invoices"] if i.get("scanned")}
    res["scanned_invoices_found"] = f"{len(scanned & set(pred))}/{len(scanned)}"
    return res, units


def llm_units(units: list, page_texts: list[tuple[int, str]], truth: dict, n: int) -> dict:
    from app.core.config import get_settings
    from app.services.extraction.cache import NullCache
    from app.services.extraction.extractor import InvoiceExtractor
    from app.services.extraction.llm import GroqProvider, LlmError, LlmUsage

    settings = get_settings()
    if not settings.groq_configured:
        return {"status": "NOT RUN: GROQ_API_KEY is not configured"}
    text = dict(page_texts)
    by_range = {(i["location"]["page_start"], i["location"]["page_end"]): i for i in truth["invoices"]}
    chosen = units[:n]
    extractor = InvoiceExtractor(GroqProvider(settings), NullCache(), settings)
    usage = LlmUsage()
    fields, line_tp, line_pred, line_true, failures, per_unit = FieldScore(), 0, 0, 0, [], []
    t0 = time.perf_counter()
    for u in chosen:
        t = time.perf_counter()
        before = (usage.requests, usage.rate_limited, usage.retries)
        try:
            res = extractor.extract(u, text, usage)
            inv = res.invoice
        except LlmError as exc:
            inv = None
            failures.append(exc.code)
        took = time.perf_counter() - t
        per_unit.append(
            {
                "pages": [u.pages[0], u.pages[-1]],
                "s": round(took, 2),
                "requests": usage.requests - before[0],
                "rate_limited": usage.rate_limited - before[1],
                "retries": usage.retries - before[2],
            }
        )
        tr = by_range.get((u.pages[0], u.pages[-1]))
        if tr is None:
            continue
        pred = None
        if inv is not None:
            pred = {
                "invoice_number": inv.invoice_number,
                "invoice_date": inv.invoice_date.isoformat() if inv.invoice_date else None,
                "supplier_name": inv.supplier_name,
                "customer_name": inv.customer_name,
                "subtotal": inv.subtotal,
                "tax": inv.tax,
                "total": inv.total,
                "currency": inv.currency,
            }
            lines = [{"description": li.description, "amount": li.amount} for li in inv.line_items]
            line_tp += line_matches(tr["line_items"], lines)
            line_pred += len(lines)
        line_true += len(tr["line_items"])
        fields.add(tr, pred, tr["truth_id"])
        log(f"unit pages {u.pages[0]}-{u.pages[-1]}: {took:.1f}s")
    elapsed = time.perf_counter() - t0
    return {
        "units": len(chosen),
        "elapsed_s": round(elapsed, 1),
        "units_per_minute": round(len(chosen) / (elapsed / 60), 2) if elapsed else None,
        "requests": usage.requests,
        "tokens_in": usage.tokens_in,
        "tokens_out": usage.tokens_out,
        "retries": usage.retries,
        "rate_limited_429": usage.rate_limited,
        "json_repairs": usage.repairs,
        "failed_units": failures,
        "field_accuracy_overall": fields.overall(),
        "field_accuracy_per_field": fields.per_field(),
        "line_items": prf(line_tp, line_pred, line_true),
        "per_unit": per_unit,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", type=int, default=1000, help="which datasets/benchmark/large_<pages>.pdf to use")
    ap.add_argument("--data", type=Path, default=ROOT / "datasets" / "benchmark")
    ap.add_argument("--llm-units", type=int, default=0, help="invoice units to send to Groq after the pipeline run")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    from app.core.config import get_settings

    pdf = args.data / f"large_{args.pages}.pdf"
    truth = json.loads((args.data / f"large_{args.pages}.truth.json").read_text())
    upload_dir = Path(tempfile.mkdtemp(prefix="bench_uploads_"))
    try:
        with DisposableDatabase(get_settings().database_url) as db_url:
            log(f"benchmark database ready; processing {pdf.name}")
            pipe = run_pipeline(pdf, db_url, upload_dir)
        log(f"pipeline: {pipe['pages']} pages in {pipe['wall_s']}s, peak RSS {pipe['rss_peak_mb']} MB")
        page_texts = pipe.pop("_page_texts")
        bounds, units = boundaries(page_texts, truth)
        log(f"boundaries: precision {bounds['precision']} recall {bounds['recall']}")
        llm = (
            llm_units(units, page_texts, truth, args.llm_units)
            if args.llm_units
            else {"status": "NOT RUN: --llm-units 0"}
        )
    finally:
        shutil.rmtree(upload_dir, ignore_errors=True)

    result = {
        "file": pdf.name,
        "seed": truth["seed"],
        "truth_invoices": len(truth["invoices"]),
        "truth_scanned_pages": truth["scanned_pages"],
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "settings": {
            k: getattr(get_settings(), k)
            for k in (
                "pdf_batch_size",
                "ocr_render_dpi",
                "embedding_batch_size",
                "chunk_size_chars",
                "llm_max_input_chars",
            )
        },
        "pipeline": pipe,
        "boundaries": bounds,
        "llm": llm,
    }
    print(
        json.dumps(
            {k: v for k, v in result.items() if k != "llm"}
            | {"llm": {k: v for k, v in llm.items() if k != "per_unit"}},
            indent=1,
            default=str,
        )
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=1, default=str))
        log(f"results -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
