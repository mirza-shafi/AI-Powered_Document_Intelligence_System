"""Evaluate the running system on the labelled synthetic dataset, end to end over HTTP.

Uploads every file in datasets/generated/ to the API, waits for the Celery worker to finish (real OCR,
real Groq extraction, real validation and indexing), runs the cross-verifications listed in the ground
truth, then scores everything against ground_truth.json. Nothing is mocked.

Run it inside the tests container so it can reach the API and the database:
    docker compose --profile test run --rm -v ./scripts:/app/scripts -v ./datasets:/app/datasets \
        -v ./docs:/app/docs tests python scripts/evaluate.py --out docs/evaluation/results.json

Safety:
  - refuses to start when the database already holds documents (duplicate detection looks at every stored
    invoice, so old data would change the result), unless --allow-existing is given;
  - deletes the documents it created afterwards (rows cascade, stored files removed) unless --keep;
  - only synthetic files from the generator are sent to the API and, through it, to Groq.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
for candidate in (ROOT / "backend", ROOT):  # repo checkout or the /app layout inside the container
    if (candidate / "app").is_dir():
        sys.path.insert(0, str(candidate))
        break

from evallib.metrics import (  # noqa: E402
    FieldScore,
    ValidationScore,
    line_matches,
    pair_invoices,
    prf,
    ratio,
    score_verification,
)

ACTIVE = {"queued", "processing"}
MIME = {
    ".tiff": "image/tiff",
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def get_all(client: httpx.Client, url: str, **params) -> list[dict]:
    items, page = [], 1
    while True:
        r = client.get(url, params={**params, "page": page, "page_size": 100})
        r.raise_for_status()
        body = r.json()
        items += body["items"]
        if page * body["page_size"] >= body["total"]:
            return items
        page += 1


def upload_all(client: httpx.Client, base: str, data_dir: Path, docs: list[dict], batch: int) -> dict[str, dict]:
    uploaded: dict[str, dict] = {}
    for i in range(0, len(docs), batch):
        chunk = docs[i : i + batch]
        files = []
        for d in chunk:
            path = data_dir / d["file"]
            mime = MIME.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            files.append(("files", (path.name, path.read_bytes(), mime)))
        r = client.post(f"{base}/documents", files=files)
        if r.status_code not in (201, 400):
            r.raise_for_status()
        body = r.json()
        items = body.get("items") or [
            {
                "filename": x["filename"],
                "accepted": False,
                "error": {"code": x.get("code"), "message": x.get("message")},
            }
            for x in (body.get("error", {}).get("details") or [])
        ]
        for d, item in zip(chunk, items, strict=True):
            uploaded[d["file"]] = item
    return uploaded


def wait_for(client: httpx.Client, base: str, ids: list[str], timeout_s: int) -> None:
    pending, t0, last = set(ids), time.time(), 0.0
    while pending and time.time() - t0 < timeout_s:
        for d in list(pending):
            if client.get(f"{base}/documents/{d}/status").json()["status"] not in ACTIVE:
                pending.discard(d)
        if time.time() - last > 60:
            log(f"{len(ids) - len(pending)}/{len(ids)} documents finished")
            last = time.time()
        time.sleep(3)
    if pending:
        raise SystemExit(f"timed out after {timeout_s}s with {len(pending)} documents still active")


def seconds(a: str | None, b: str | None) -> float | None:
    if not a or not b:
        return None
    return round((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds(), 3)


def cleanup(document_ids: list[str]) -> None:
    """Delete the evaluation's documents. Invoices, pages, jobs, history, chunks and verification runs cascade."""
    from sqlalchemy import create_engine, text

    from app.core.config import get_settings
    from app.services.document_processing.file_validation import resolve_stored_path

    settings = get_settings()
    engine = create_engine(settings.database_url)
    with engine.begin() as conn:
        for d in document_ids:
            stored = conn.execute(text("SELECT stored_path FROM documents WHERE id = :d"), {"d": d}).scalar()
            if stored:
                path = resolve_stored_path(settings.upload_dir, stored)
                path.unlink(missing_ok=True)
            conn.execute(text("DELETE FROM documents WHERE id = :d"), {"d": d})
        left = conn.execute(
            text("SELECT count(*) FROM documents WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": document_ids}
        ).scalar()
    engine.dispose()
    log(f"cleanup: deleted {len(document_ids)} documents, {left} left")


def existing_documents(client: httpx.Client, base: str, docs: list[dict]) -> dict[str, dict]:
    """--rescore: find the dataset's documents already in the database by file name (no upload)."""
    by_name: dict[str, list[str]] = {}
    for d in get_all(client, f"{base}/documents"):
        by_name.setdefault(d["original_filename"], []).append(d["id"])
    out = {}
    for d in docs:
        ids = by_name.get(d["file"], [])
        if len(ids) > 1:
            raise SystemExit(f"{d['file']} is stored {len(ids)} times; cannot tell which one to score")
        # A file rejected at upload has no document; its expected code is re-checked from the truth only.
        out[d["file"]] = (
            {"accepted": True, "document_id": ids[0]} if ids else {"accepted": False, "error": {"code": None}}
        )
    return out


def evaluate(args: argparse.Namespace) -> dict:
    """Upload (or, with --rescore, reuse), wait, score, write the results, then clean up."""
    truth = json.loads((args.data / "ground_truth.json").read_text())
    docs = truth["documents"]
    base = args.api.rstrip("/")
    with httpx.Client(timeout=120) as client:
        if args.rescore:
            uploaded = existing_documents(client, base, docs)
        else:
            stats = client.get(f"{base}/stats").json()
            if stats["documents_total"] and not args.allow_existing:
                raise SystemExit(
                    f"the database already holds {stats['documents_total']} documents; duplicate detection would "
                    "see them. Use an empty database, pass --allow-existing, or --rescore an earlier upload."
                )
            log(f"uploading {len(docs)} files")
            uploaded = upload_all(client, base, args.data, docs, args.batch)
        created = [u["document_id"] for u in uploaded.values() if u.get("accepted")]
        try:
            wait_for(client, base, created, args.timeout)
            log("all documents finished")
            result = score(client, base, truth, uploaded)
            result["run"]["mode"] = "rescore of an earlier upload" if args.rescore else "upload and process"
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result, indent=1, default=str))
            log(f"full results -> {args.out}")
        finally:
            if args.keep:
                log(f"--keep: leaving {len(created)} documents in the database")
            elif created:
                cleanup(created)
    return result


def score(client: httpx.Client, base: str, truth: dict, uploaded: dict[str, dict]) -> dict:
    docs = truth["documents"]
    fields = FieldScore()
    validation = ValidationScore()
    line_tp = line_pred = line_true = 0
    doc_rows, invoice_rows = [], []
    pred_by_truth: dict[str, dict | None] = {}
    truth_of_pred: dict[str, str] = {}
    extra_all: list[dict] = []
    groups: list[list[str]] = []
    doc_id_by_file: dict[str, str] = {}
    by_group: dict[str, dict] = {}

    for d in docs:
        up = uploaded[d["file"]]
        row = {
            "file": d["file"],
            "group": d["group"],
            "features": d["features"],
            "expected_status": d["expected_status"],
        }
        if not up.get("accepted"):
            code = (up.get("error") or {}).get("code")
            row.update(status="rejected_at_upload", error_code=code)
            row["outcome_as_expected"] = d["expected_status"] == "failed" and code == d["expected_error_code"]
            doc_rows.append(row)
            continue
        doc_id = up["document_id"]
        doc_id_by_file[d["file"]] = doc_id
        detail = client.get(f"{base}/documents/{doc_id}").json()
        job = detail.get("latest_job") or {}
        row.update(
            status=detail["status"],
            error_code=detail["error_code"],
            pages=detail["page_count"],
            pages_by_method=_count(p["method"] for p in detail["pages"]),
            ocr_confidence_mean=_mean(
                [p["ocr_confidence"] for p in detail["pages"] if p["ocr_confidence"] is not None]
            ),
            processing_s=seconds(job.get("started_at"), job.get("finished_at")),
            queue_wait_s=seconds(job.get("created_at"), job.get("started_at")),
            attempts=job.get("attempts"),
            llm_requests=job.get("llm_requests", 0),
            llm_tokens_in=job.get("llm_tokens_in", 0),
            llm_tokens_out=job.get("llm_tokens_out", 0),
            llm_retries=job.get("llm_retries", 0),
            llm_429=job.get("llm_429_count", 0),
            cache_hits=_cache_hits(client, base, doc_id),
            _created_at=detail["created_at"],
            _finished_at=job.get("finished_at"),
        )
        row["error_message"] = detail["error_message"]
        if d.get("expected_review_reason"):
            row["outcome_as_expected"] = detail["status"] == "requires_review" and d["expected_review_reason"] in (
                detail["error_message"] or ""
            )
        elif d["expected_status"] == "failed":
            row["outcome_as_expected"] = (
                detail["status"] == "failed" and detail["error_code"] == d["expected_error_code"]
            )
        else:
            row["outcome_as_expected"] = detail["status"] in ("completed", "requires_review")
        preds = client.get(f"{base}/documents/{doc_id}/invoices").json() if detail["status"] != "failed" else []
        pairs, extra = pair_invoices(d["invoices"], preds)
        row.update(
            invoices_expected=len(d["invoices"]),
            invoices_found=len(preds),
            invoices_paired=sum(p is not None for _, p in pairs),
        )
        g = by_group.setdefault(d["group"], {"fields": FieldScore(), "tp": 0, "pred": 0, "true": 0})
        for t, p in pairs:
            fields.add(t, p, t["truth_id"])
            g["fields"].add(t, p, t["truth_id"])
            validation.add_invoice(t, p)
            n_match = line_matches(t["line_items"], p.get("line_items", []) if p else [])
            n_pred = len(p.get("line_items", [])) if p else 0
            line_tp, line_pred, line_true = line_tp + n_match, line_pred + n_pred, line_true + len(t["line_items"])
            g["tp"], g["pred"], g["true"] = g["tp"] + n_match, g["pred"] + n_pred, g["true"] + len(t["line_items"])
            pred_by_truth[t["truth_id"]] = p
            if p:
                truth_of_pred[p["id"]] = t["truth_id"]
            if t.get("duplicate_group") and t["duplicate_group"] not in groups:
                groups.append(t["duplicate_group"])
            invoice_rows.append(
                {
                    "truth_id": t["truth_id"],
                    "file": d["file"],
                    "group": d["group"],
                    "paired": p is not None,
                    "fields_correct": sum(1 for f in t["fields"] if p and _ok(f, t, p)),
                    "line_items": {"true": len(t["line_items"]), "predicted": n_pred, "matched": n_match},
                    "requires_review": p.get("requires_review") if p else None,
                    "flags": sorted({e["rule_code"] for e in (p or {}).get("validation_errors", [])}),
                }
            )
        for p in extra:
            validation.add_invoice(None, p)
            line_pred += len(p.get("line_items", []))
            extra_all.append(p)
        row["extra_invoices"] = len(extra)
        doc_rows.append(row)
    validation.add_duplicates(groups, pred_by_truth, extra_all)

    verification = []
    for v in truth["verification"]:
        left, right = doc_id_by_file.get(v["left"]), doc_id_by_file.get(v["right"])
        r = client.post(f"{base}/verifications", json={"left_document_id": left, "right_document_id": right})
        if r.status_code != 201:
            verification.append(
                {"name": v["name"], "error": r.json().get("error", {}).get("code"), "status_code": r.status_code}
            )
            continue
        run = r.json()
        rows = get_all(client, f"{base}/verifications/{run['id']}/results")
        s = score_verification(v["expected"], rows, truth_of_pred)
        verification.append({"name": v["name"], "kind": run["kind"], "summary": run["summary"], **s})

    processed = [r for r in doc_rows if r.get("processing_s") is not None]
    created_at = [r["_created_at"] for r in doc_rows if r.get("_created_at")]
    finished_at = [r["_finished_at"] for r in doc_rows if r.get("_finished_at")]
    wall = seconds(min(created_at), max(finished_at)) if created_at and finished_at else None
    for r in doc_rows:
        r.pop("_created_at", None)
        r.pop("_finished_at", None)
    total_proc = sum(r["processing_s"] for r in processed)
    total_pages = sum(r["pages"] or 0 for r in processed)
    valid = [r for r in doc_rows if r["expected_status"] == "processed"]
    invalid = [r for r in doc_rows if r["expected_status"] == "failed"]
    v_correct = sum(v.get("correct", 0) for v in verification)
    v_expected = sum(v.get("expected", 0) for v in verification)
    return {
        "dataset": {
            "seed": truth["seed"],
            "generator_version": truth["generator_version"],
            "documents": len(docs),
            "invoices": sum(len(d["invoices"]) for d in docs),
        },
        "run": {"scored_at": datetime.now().isoformat(timespec="seconds"), "wall_clock_s": wall},
        "documents": {
            "submitted": len(doc_rows),
            "success_rate_all": ratio(
                sum(r.get("status") in ("completed", "requires_review") for r in doc_rows), len(doc_rows)
            ),
            "failure_rate_all": ratio(
                sum(r.get("status") in ("failed", "rejected_at_upload") for r in doc_rows), len(doc_rows)
            ),
            "success_rate_valid_files": ratio(
                sum(r.get("status") in ("completed", "requires_review") for r in valid), len(valid)
            ),
            "ended_as_expected": sum(r["outcome_as_expected"] for r in doc_rows),
            "invalid_files_failed_as_expected": sum(r["outcome_as_expected"] for r in invalid),
            "invalid_files": len(invalid),
            "by_status": _count(r["status"] for r in doc_rows),
        },
        "timing": {
            "processing_s_total": round(total_proc, 2),
            "pages_total": total_pages,
            "avg_s_per_page": ratio(total_proc, total_pages),
            "avg_s_per_document": ratio(total_proc, len(processed)),
            "by_group_avg_s_per_page": {
                grp: ratio(sum(r["processing_s"] for r in rs), sum(r["pages"] or 0 for r in rs))
                for grp, rs in _group(processed).items()
            },
        },
        "fields": {"overall": fields.overall(), "per_field": fields.per_field(), "errors": fields.errors},
        "fields_by_group": {
            k: {"overall": g["fields"].overall(), "line_items": prf(g["tp"], g["pred"], g["true"])}
            for k, g in by_group.items()
        },
        "line_items": prf(line_tp, line_pred, line_true),
        "invoices": {
            "expected": sum(len(d["invoices"]) for d in docs),
            "paired": sum(r["paired"] for r in invoice_rows),
            "extra_reported": len(extra_all),
        },
        "validation": validation.summary(),
        "verification": {
            "accuracy": ratio(v_correct, v_expected),
            "correct": v_correct,
            "expected": v_expected,
            "runs": verification,
        },
        "llm": {
            "requests": sum(r.get("llm_requests", 0) for r in doc_rows),
            "tokens_in": sum(r.get("llm_tokens_in", 0) for r in doc_rows),
            "tokens_out": sum(r.get("llm_tokens_out", 0) for r in doc_rows),
            "retries": sum(r.get("llm_retries", 0) for r in doc_rows),
            "rate_limited_429": sum(r.get("llm_429", 0) for r in doc_rows),
            "cache_hits": sum(r.get("cache_hits", 0) for r in doc_rows),
            "jobs_with_more_than_one_attempt": sum((r.get("attempts") or 0) > 1 for r in doc_rows),
        },
        "per_document": doc_rows,
        "per_invoice": invoice_rows,
    }


def _ok(name: str, t: dict, p: dict) -> bool:
    from evallib.metrics import field_correct

    return field_correct(name, t["fields"][name], p.get(name))


def _cache_hits(client: httpx.Client, base: str, doc_id: str) -> int:
    hits = 0
    for e in get_all(client, f"{base}/documents/{doc_id}/history"):
        if e["event"] == "stage_completed" and e["stage"] == "extract_invoices":
            hits += (e.get("details") or {}).get("llm_cache_hits", 0)
    return hits


def _count(values) -> dict:
    out: dict = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return out


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def _group(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["group"], []).append(r)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://backend:8000/api/v1")
    ap.add_argument("--data", type=Path, default=ROOT / "datasets" / "generated")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "evaluation" / "results.json")
    ap.add_argument("--batch", type=int, default=10, help="files per upload request")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to wait for processing")
    ap.add_argument("--keep", action="store_true", help="do not delete the uploaded documents afterwards")
    ap.add_argument("--allow-existing", action="store_true")
    ap.add_argument("--rescore", action="store_true", help="score documents an earlier run left in the database")
    args = ap.parse_args()

    result = evaluate(args)
    s = {k: result[k] for k in ("run", "documents", "timing", "line_items", "invoices", "llm")}
    s["fields"] = {"overall": result["fields"]["overall"], "per_field": result["fields"]["per_field"]}
    s["validation"] = {k: result["validation"][k] for k in ("precision", "recall", "tp", "fp", "fn")}
    s["verification"] = {k: result["verification"][k] for k in ("accuracy", "correct", "expected")}
    print(json.dumps(s, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
