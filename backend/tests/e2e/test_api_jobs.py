"""API + job lifecycle against a migrated disposable PostgreSQL database.

The pipeline runs in-process (the same run_job the Celery task calls); Celery itself is replaced by
a list dispatcher. LLM calls use a scripted provider, so these tests make no network calls.
"""

from __future__ import annotations

import json
import uuid
from datetime import timedelta

import pytest
from api_helpers import Scripted, csv_file, llm_reply, upload_one
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from synthetic import SynthInvoice, write_pdf

from app.models import Document, ProcessingJob
from app.services import jobs
from app.services.extraction.llm import LlmError

pytestmark = pytest.mark.e2e

CSV_HEADER = "Invoice No,Date,Supplier,Customer,Subtotal,Tax,Total,Currency\n"
CSV_OK = CSV_HEADER + (
    "INV-7001,2026-01-15,Northwind Paper Co,Example Retail,100.00,10.00,110.00,USD\n"
    "INV-7002,2026-01-16,Blue Harbor Logistics,Example Retail,200.00,20.00,220.00,USD\n"
)
CSV_BAD_TOTAL = CSV_HEADER + "INV-7101,2026-02-01,Northwind Paper Co,Example Retail,100.00,10.00,111.00,USD\n"


# ---------------------------------------------------------------------------------------------
# Upload


def test_upload_mixed_batch_accepts_valid_rejects_invalid(api) -> None:
    r = api.upload(csv_file("ok.csv", CSV_OK), ("evil.exe", b"MZ\x90\x00" * 10, "application/octet-stream"))
    assert r.status_code == 201
    body = r.json()
    assert (body["accepted"], body["rejected"]) == (1, 1)
    ok, bad = body["items"]
    assert ok["accepted"] and ok["job_id"] and ok["status"] == "queued"
    assert not bad["accepted"] and bad["error"]["code"] and bad["document_id"] is None
    assert api.dispatched == [ok["job_id"]]


def test_upload_all_rejected_returns_details(api) -> None:
    r = api.upload(("a.txt", b"hello", "text/plain"))
    assert r.status_code == 400
    err = r.json()["error"]
    assert err["code"] == "UPLOAD_REJECTED" and err["details"][0]["filename"] == "a.txt"
    assert "/" not in json.dumps(err["details"]).replace("a.txt", "")  # no server paths leak


def test_upload_too_many_files(api) -> None:
    files = [csv_file(f"f{i}.csv", CSV_OK) for i in range(4)]
    r = api.upload(*files)
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOO_MANY_FILES"
    assert api.dispatched == []


def test_upload_size_guard(api) -> None:
    # Limit = 1 MB x 3 files + 1 MB multipart allowance.
    big = csv_file("big.csv", CSV_HEADER + "x" * (5 * 1024 * 1024))
    r = api.upload(big)
    assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    chunked = api.client.post(
        "/api/v1/documents",
        content=iter([b"--x\r\n"]),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert chunked.status_code == 411 and chunked.json()["error"]["code"] == "LENGTH_REQUIRED"


def test_single_file_over_limit_rejected_while_streaming(api) -> None:
    # Under the request limit but over the per-file limit of 1 MB.
    r = api.upload(csv_file("big.csv", CSV_HEADER + "1," * (700 * 1024)))
    assert r.status_code == 400
    assert r.json()["error"]["details"][0]["code"] == "FILE_TOO_LARGE"


# ---------------------------------------------------------------------------------------------
# Spreadsheet pipeline end to end (no LLM needed: deterministic column mapping)


def test_csv_upload_process_and_read_everything(api) -> None:
    item = upload_one(api, csv_file("batch.csv", CSV_OK))
    doc_id, job_id = item["document_id"], item["job_id"]

    status = api.client.get(f"/api/v1/documents/{doc_id}/status").json()
    assert status["status"] == "queued" and status["job"]["status"] == "queued"

    outcome = api.run(job_id)
    assert outcome.status == "completed", outcome

    status = api.client.get(f"/api/v1/documents/{doc_id}/status").json()
    assert status["status"] == "completed" and status["progress_pct"] == 100 and status["stage"] == "done"

    detail = api.client.get(f"/api/v1/documents/{doc_id}").json()
    assert detail["invoice_count"] == 2 and detail["invoices_requiring_review"] == 0
    assert detail["pages"][0]["method"] == "spreadsheet" and detail["latest_job"]["attempts"] == 1

    page = api.client.get(f"/api/v1/documents/{doc_id}/pages/1").json()
    assert "INV-7001" in page["text"]
    assert api.client.get(f"/api/v1/documents/{doc_id}/pages/99").status_code == 404

    invoices = api.client.get(f"/api/v1/documents/{doc_id}/invoices").json()["items"]
    assert [i["invoice_number"] for i in invoices] == ["INV-7001", "INV-7002"]
    first_page = api.client.get(f"/api/v1/documents/{doc_id}/invoices?page_size=1").json()
    assert (first_page["total"], len(first_page["items"])) == (2, 1)
    second = api.client.get(f"/api/v1/documents/{doc_id}/invoices?page=2&page_size=1").json()["items"]
    assert [first_page["items"][0]["id"], second[0]["id"]] == [i["id"] for i in invoices]
    assert invoices[0]["total"] == "110.0000"  # NUMERIC(18,4) as stored
    assert invoices[0]["version"] == 1 and invoices[0]["requires_review"] is False

    history = api.client.get(f"/api/v1/documents/{doc_id}/history?page_size=100").json()
    events = [e["event"] for e in history["items"]]
    assert events[0] == "job_queued"
    assert {"job_queued", "job_started", "stage_completed", "job_completed"} <= set(events)

    f = api.client.get(f"/api/v1/documents/{doc_id}/file")
    assert f.status_code == 200 and f.content == CSV_OK.encode()
    assert "default-src 'none'" in f.headers["content-security-policy"]
    assert f.headers["x-content-type-options"] == "nosniff"
    assert "inline" in f.headers["content-disposition"]

    jobs_page = api.client.get(f"/api/v1/jobs?document_id={doc_id}").json()
    assert jobs_page["total"] == 1 and jobs_page["items"][0]["document_filename"] == "batch.csv"

    stats = api.client.get("/api/v1/stats").json()
    assert {"status": "completed", "count": 1} in stats["documents_by_status"]


def test_validation_errors_mark_review_and_correction_revalidates(api) -> None:
    item = upload_one(api, csv_file("bad.csv", CSV_BAD_TOTAL))
    doc_id = item["document_id"]
    assert api.run(item["job_id"]).status == "requires_review"

    errors = api.client.get(f"/api/v1/documents/{doc_id}/validation-errors?severity=error").json()
    assert [e["rule_code"] for e in errors["items"]] == ["TOTAL_MISMATCH"]
    assert errors["items"][0]["expected"] == "110" and errors["items"][0]["actual"] == "111"

    inv = api.client.get(f"/api/v1/documents/{doc_id}/invoices").json()["items"][0]
    assert inv["requires_review"] is True
    url = f"/api/v1/invoices/{inv['id']}"

    stale = api.client.patch(url, json={"version": inv["version"] + 1, "changes": {"total": "110.00"}})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
    empty = api.client.patch(url, json={"version": inv["version"], "changes": {"total": "111.00"}})
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "NO_CHANGES"
    unknown = api.client.patch(url, json={"version": inv["version"], "changes": {"bogus": 1}})
    assert unknown.status_code == 422

    fixed = api.client.patch(
        url,
        json={
            "version": inv["version"],
            "changes": {"total": "110.00"},
            "corrected_by": "reviewer-1",
            "reason": "Typo on the source",
        },
    )
    assert fixed.status_code == 200, fixed.text
    body = fixed.json()
    assert body["version"] == inv["version"] + 1 and body["requires_review"] is False
    assert [e for e in body["validation_errors"] if e["severity"] == "error"] == []

    history = api.client.get(f"{url}/corrections").json()
    assert history["total"] == 1
    c = history["items"][0]
    assert (c["field_name"], c["old_value"], c["new_value"], c["corrected_by"], c["reason"]) == (
        "total",
        "111",
        "110",
        "reviewer-1",
        "Typo on the source",
    )

    doc = api.client.get(f"/api/v1/documents/{doc_id}").json()
    assert doc["status"] == "completed" and doc["invoices_requiring_review"] == 0
    events = [e["event"] for e in api.client.get(f"/api/v1/documents/{doc_id}/history?page_size=100").json()["items"]]
    assert "invoice_corrected" in events


def test_line_item_correction_add_and_delete(api) -> None:
    item = upload_one(api, csv_file("one.csv", CSV_OK))
    api.run(item["job_id"])
    inv = api.client.get(f"/api/v1/documents/{item['document_id']}/invoices").json()["items"][0]
    url = f"/api/v1/invoices/{inv['id']}"
    added = api.client.patch(
        url,
        json={
            "version": inv["version"],
            "line_items": [{"description": "Paper", "quantity": "2", "unit_price": "50", "amount": "100"}],
        },
    )
    assert added.status_code == 200, added.text
    lines = added.json()["line_items"]
    assert len(lines) == 1 and lines[0]["description"] == "Paper"
    missing = api.client.patch(
        url, json={"version": added.json()["version"], "line_items": [{"id": 999999, "delete": True}]}
    )
    assert missing.status_code == 422 and missing.json()["error"]["code"] == "LINE_ITEM_NOT_FOUND"
    deleted = api.client.patch(
        url, json={"version": added.json()["version"], "line_items": [{"id": lines[0]["id"], "delete": True}]}
    )
    assert deleted.status_code == 200 and deleted.json()["line_items"] == []


def test_duplicate_invoice_across_documents(api) -> None:
    first = upload_one(api, csv_file("a.csv", CSV_OK))
    api.run(first["job_id"])
    # Same rows, different bytes (extra trailing newline), so it is a new document, not a byte duplicate.
    second = upload_one(api, csv_file("b.csv", CSV_OK + "\n"))
    assert api.run(second["job_id"]).status == "requires_review"
    errs = api.client.get(f"/api/v1/documents/{second['document_id']}/validation-errors").json()["items"]
    assert sorted({e["rule_code"] for e in errs}) == ["DUPLICATE_INVOICE"]
    assert len(errs) == 2
    # The original is not flagged as a duplicate of its copy.
    assert api.client.get(f"/api/v1/documents/{first['document_id']}/validation-errors").json()["total"] == 0


def test_correcting_the_original_clears_the_copy_duplicate_flag(api) -> None:
    first = upload_one(api, csv_file("orig.csv", CSV_OK))
    api.run(first["job_id"])
    second = upload_one(api, csv_file("copy.csv", CSV_OK + "\n"))
    assert api.run(second["job_id"]).status == "requires_review"

    original = api.client.get(f"/api/v1/documents/{first['document_id']}/invoices").json()["items"][0]
    r = api.client.patch(
        f"/api/v1/invoices/{original['id']}",
        json={"version": original["version"], "changes": {"invoice_number": original["invoice_number"] + "-A"}},
    )
    assert r.status_code == 200, r.text
    # The copy of that invoice in the other document is no longer a duplicate; the other copy still is.
    errs = api.client.get(f"/api/v1/documents/{second['document_id']}/validation-errors").json()["items"]
    assert len(errs) == 1 and errs[0]["rule_code"] == "DUPLICATE_INVOICE"
    events = api.client.get(f"/api/v1/documents/{second['document_id']}/history?page_size=100").json()["items"]
    assert "invoice_revalidated" in [e["event"] for e in events]


def test_unrelated_correction_keeps_extraction_flags_until_confirmed(api) -> None:
    # "1,000" and "1,100" read as thousands but could be 1.000 / 1.100: flagged uncertain at extraction.
    body = CSV_HEADER + 'INV-7301,2026-01-15,Northwind Paper Co,Example Retail,"1,000",100,"1,100",USD\n'
    item = upload_one(api, csv_file("flags.csv", body))
    assert api.run(item["job_id"]).status == "requires_review"
    inv = api.client.get(f"/api/v1/documents/{item['document_id']}/invoices").json()["items"][0]
    url = f"/api/v1/invoices/{inv['id']}"

    other = api.client.patch(url, json={"version": inv["version"], "changes": {"customer_name": "Example Retail Ltd"}})
    assert other.status_code == 200, other.text
    codes = [e["rule_code"] for e in other.json()["validation_errors"]]
    assert "EXTRACTION_NEEDS_REVIEW" in codes and other.json()["requires_review"] is True

    confirmed = api.client.patch(url, json={"version": other.json()["version"], "confirm_extraction": True})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["requires_review"] is False
    fields = [c["field_name"] for c in api.client.get(f"{url}/corrections").json()["items"]]
    assert fields == ["customer_name", "extraction_review"]


def test_list_filters_and_pagination(api) -> None:
    for i in range(3):
        upload_one(api, csv_file(f"list_{i}.csv", CSV_OK + "\n" * i))
    upload_one(api, csv_file("other.csv", CSV_BAD_TOTAL))

    page = api.client.get("/api/v1/documents?page=1&page_size=2").json()
    assert page["total"] == 4 and len(page["items"]) == 2 and page["page_size"] == 2
    page2 = api.client.get("/api/v1/documents?page=2&page_size=2").json()
    assert {d["id"] for d in page["items"]}.isdisjoint({d["id"] for d in page2["items"]})

    by_name = api.client.get("/api/v1/documents?filename=list_").json()
    assert by_name["total"] == 3
    # LIKE wildcards in the filter are literals.
    assert api.client.get("/api/v1/documents?filename=%25").json()["total"] == 0
    assert api.client.get("/api/v1/documents?status=queued").json()["total"] == 4
    assert api.client.get("/api/v1/documents?status=bogus").status_code == 422
    assert api.client.get("/api/v1/documents?page_size=5000").status_code == 422
    capped = api.client.get("/api/v1/documents?page_size=1000").json()
    assert capped["page_size"] == api.settings.api_max_page_size


def test_unknown_ids_return_404(api) -> None:
    missing = uuid.uuid4()
    for path in (
        f"/api/v1/documents/{missing}",
        f"/api/v1/documents/{missing}/status",
        f"/api/v1/documents/{missing}/invoices",
        f"/api/v1/documents/{missing}/file",
        f"/api/v1/invoices/{missing}",
    ):
        r = api.client.get(path)
        assert r.status_code == 404, path
        assert r.json()["error"]["code"] == "NOT_FOUND"
    assert api.client.get("/api/v1/documents/not-a-uuid").status_code == 422


# ---------------------------------------------------------------------------------------------
# Reprocess and job safety


def test_reprocess_rules(api) -> None:
    item = upload_one(api, csv_file("r.csv", CSV_BAD_TOTAL))
    doc_id = item["document_id"]
    busy = api.client.post(f"/api/v1/documents/{doc_id}/reprocess")
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "JOB_ACTIVE"

    assert api.run(item["job_id"]).status == "requires_review"
    again = api.client.post(f"/api/v1/documents/{doc_id}/reprocess")
    assert again.status_code == 202 and again.json()["status"] == "queued"
    assert api.run(again.json()["id"]).status == "requires_review"

    inv = api.client.get(f"/api/v1/documents/{doc_id}/invoices").json()["items"][0]
    api.client.patch(f"/api/v1/invoices/{inv['id']}", json={"version": inv["version"], "changes": {"total": "110"}})
    # Now completed, and it has corrections.
    blocked = api.client.post(f"/api/v1/documents/{doc_id}/reprocess")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "NOT_REPROCESSABLE"
    forced = api.client.post(f"/api/v1/documents/{doc_id}/reprocess?force=true")
    assert forced.status_code == 202
    assert api.run(forced.json()["id"]).status == "requires_review"  # corrections were discarded


def test_reprocess_with_corrections_needs_force(api) -> None:
    item = upload_one(api, csv_file("c.csv", CSV_OK))
    api.run(item["job_id"])
    inv = api.client.get(f"/api/v1/documents/{item['document_id']}/invoices").json()["items"][0]
    # Introduce an error by correction, so the document is back in review but has corrections.
    api.client.patch(f"/api/v1/invoices/{inv['id']}", json={"version": 1, "changes": {"total": "1"}})
    r = api.client.post(f"/api/v1/documents/{item['document_id']}/reprocess")
    assert r.status_code == 409 and r.json()["error"]["code"] == "CORRECTIONS_EXIST"


def _blocked_by_document_lock(api, doc_id: uuid.UUID, call):
    """Run `call` in a thread while another session holds the document row lock. Assert it waits,
    then release the lock and return its response."""
    import threading

    from sqlalchemy import select

    done: list = []
    with api.session_factory() as holder:
        holder.execute(select(Document.id).where(Document.id == doc_id).with_for_update())
        t = threading.Thread(target=lambda: done.append(call()))
        t.start()
        t.join(0.7)
        assert t.is_alive() and not done, "request did not wait for the document lock"
        holder.rollback()  # release
    t.join(10)
    assert done, "request did not finish after the lock was released"
    return done[0]


def test_correction_and_reprocess_serialise_on_the_document_row(api) -> None:
    item = upload_one(api, csv_file("lock.csv", CSV_BAD_TOTAL))
    doc_id = uuid.UUID(item["document_id"])
    assert api.run(item["job_id"]).status == "requires_review"

    queued = _blocked_by_document_lock(api, doc_id, lambda: api.client.post(f"/api/v1/documents/{doc_id}/reprocess"))
    assert queued.status_code == 202, queued.text
    api.run(queued.json()["id"])

    inv = api.client.get(f"/api/v1/documents/{doc_id}/invoices").json()["items"][0]
    body = {"version": inv["version"], "changes": {"currency": "EUR"}}
    saved = _blocked_by_document_lock(api, doc_id, lambda: api.client.patch(f"/api/v1/invoices/{inv['id']}", json=body))
    assert saved.status_code == 200, saved.text


def test_correction_history_survives_forced_reprocess(api) -> None:
    from app.models import CorrectionHistory

    item = upload_one(api, csv_file("h.csv", CSV_OK))
    doc_id = item["document_id"]
    api.run(item["job_id"])
    inv = api.client.get(f"/api/v1/documents/{doc_id}/invoices").json()["items"][0]
    r = api.client.patch(
        f"/api/v1/invoices/{inv['id']}",
        json={"version": 1, "changes": {"total": "1"}, "corrected_by": "reviewer", "reason": "test"},
    )
    assert r.status_code == 200, r.text

    forced = api.client.post(f"/api/v1/documents/{doc_id}/reprocess?force=true")
    assert forced.status_code == 202
    api.run(forced.json()["id"])

    with api.session_factory() as s:
        rows = s.query(CorrectionHistory).filter_by(document_id=uuid.UUID(doc_id)).all()
    assert len(rows) == 1
    kept = rows[0]
    assert kept.invoice_id is None  # the corrected invoice was replaced
    assert (kept.invoice_number, kept.field_name, kept.new_value) == (inv["invoice_number"], "total", "1")
    # Kept history is not a correction on the new invoices, so it does not demand force again.
    from app.repositories import invoices as inv_repo

    with api.session_factory() as s:
        assert inv_repo.has_corrections(s, uuid.UUID(doc_id)) is False


def test_enqueue_is_idempotent_and_claim_is_exclusive(api) -> None:
    item = upload_one(api, csv_file("i.csv", CSV_OK))
    job_id = uuid.UUID(item["job_id"])
    with api.session_factory() as s:
        doc = s.get(Document, uuid.UUID(item["document_id"]))
        again = jobs.enqueue(s, doc, api.settings, lambda _: None)
        assert again.created is False and again.job.id == job_id
        first = jobs.claim(s, job_id)
        assert first is not None and first.status == "processing" and first.attempts == 1
    with api.session_factory() as other:
        assert jobs.claim(other, job_id) is None  # second worker gets nothing
    # A redelivered message for a running job is skipped, not run twice.
    assert api.run(str(job_id)).status == "skipped"


def test_stuck_job_recovery(api) -> None:
    a = upload_one(api, csv_file("s1.csv", CSV_OK))
    b = upload_one(api, csv_file("s2.csv", CSV_OK + "\n"))
    c = upload_one(api, csv_file("s3.csv", CSV_OK + "\n\n"))
    stale = jobs.now() - timedelta(seconds=api.settings.job_stale_after_seconds + 60)
    with api.session_factory() as s:
        jobs.claim(s, uuid.UUID(a["job_id"]))
        jobs.claim(s, uuid.UUID(b["job_id"]))
        s.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id.in_([uuid.UUID(a["job_id"]), uuid.UUID(b["job_id"])]))
            .values(heartbeat_at=stale)
        )
        # b has used all its attempts.
        s.execute(
            update(ProcessingJob).where(ProcessingJob.id == uuid.UUID(b["job_id"])).values(attempts=2, max_attempts=2)
        )
        # c is queued but its message was lost long ago.
        s.execute(update(ProcessingJob).where(ProcessingJob.id == uuid.UUID(c["job_id"])).values(updated_at=stale))
        s.commit()

        sent: list[str] = []
        report = jobs.recover_stuck_jobs(s, api.settings, lambda j: sent.append(j) or f"sweep-{j}")
    assert (report.requeued, report.failed, report.redispatched) == (1, 1, 1)
    assert sorted(sent) == sorted([a["job_id"], c["job_id"]])

    with api.session_factory() as s:
        ja, jb = s.get(ProcessingJob, uuid.UUID(a["job_id"])), s.get(ProcessingJob, uuid.UUID(b["job_id"]))
        assert ja.status == "queued" and ja.error_code == "STUCK_JOB"
        assert jb.status == "failed" and jb.error_code == "STUCK_JOB"
        assert s.get(Document, jb.document_id).status == "failed"
    # The re-queued job runs to completion on its second attempt.
    out = api.run(a["job_id"])
    assert out.status == "completed"
    with api.session_factory() as s:
        assert s.get(ProcessingJob, uuid.UUID(a["job_id"])).attempts == 2

    # A second sweep straight away finds nothing to do.
    with api.session_factory() as s:
        again = jobs.recover_stuck_jobs(s, api.settings, lambda j: f"sweep2-{j}")
    assert (again.requeued, again.failed, again.redispatched) == (0, 0, 0)


def test_broker_outage_leaves_job_queued(api) -> None:
    from app.api.deps import get_dispatcher

    def broken(_job_id: str) -> str:
        raise ConnectionError("broker down")

    api.client.app.dependency_overrides[get_dispatcher] = lambda: broken
    item = upload_one(api, csv_file("o.csv", CSV_OK))
    with api.session_factory() as s:
        job = s.get(ProcessingJob, uuid.UUID(item["job_id"]))
        assert job.status == "queued" and job.celery_task_id is None


def test_corrupt_pdf_fails_with_code(api) -> None:
    item = upload_one(api, ("broken.pdf", b"%PDF-1.7\n" + b"\x00garbage" * 200, "application/pdf"))
    outcome = api.run(item["job_id"])
    assert outcome.status == "failed"
    status = api.client.get(f"/api/v1/documents/{item['document_id']}/status").json()
    assert status["status"] == "failed"
    doc = api.client.get(f"/api/v1/documents/{item['document_id']}").json()
    assert doc["error_code"] == "CORRUPT_FILE"
    # Failed documents can be reprocessed without force.
    assert api.client.post(f"/api/v1/documents/{item['document_id']}/reprocess").status_code == 202


# ---------------------------------------------------------------------------------------------
# PDF with the LLM step (scripted provider)


def _pdf(tmp_path, inv: SynthInvoice) -> tuple[str, bytes, str]:
    path = write_pdf(tmp_path / "inv.pdf", [("text", inv.lines())])
    return ("invoice.pdf", path.read_bytes(), "application/pdf")


def test_pdf_with_llm_completes_and_records_usage(api, tmp_path) -> None:
    inv = SynthInvoice(number="INV-8801")
    item = upload_one(api, _pdf(tmp_path, inv))
    provider = Scripted([llm_reply(inv)])
    out = api.run(item["job_id"], provider=provider)
    assert out.status == "completed", out
    assert provider.calls == 1
    job = api.client.get(f"/api/v1/documents/{item['document_id']}/status").json()["job"]
    assert job["llm_requests"] == 1
    invoices = api.client.get(f"/api/v1/documents/{item['document_id']}/invoices").json()["items"]
    assert invoices[0]["invoice_number"] == "INV-8801" and len(invoices[0]["line_items"]) == 2


class _Hooked(Scripted):
    """Scripted provider that runs a hook before each reply (to observe or change the job mid-call)."""

    def __init__(self, replies, hook) -> None:
        super().__init__(replies)
        self.hook = hook

    def complete_json(self, **kwargs):
        self.hook(self.calls)
        return super().complete_json(**kwargs)


def test_llm_stage_commits_a_heartbeat_after_each_invoice(api, tmp_path) -> None:
    a, b = SynthInvoice(number="INV-8811"), SynthInvoice(number="INV-8812", supplier="Blue Harbor Logistics")
    path = write_pdf(tmp_path / "two.pdf", [("text", a.lines()), ("text", b.lines())])
    item = upload_one(api, ("two.pdf", path.read_bytes(), "application/pdf"))
    seen: list[tuple] = []

    def observe(_call: int) -> None:
        with api.session_factory() as other:  # what the stuck-job sweep would see
            job = other.get(ProcessingJob, uuid.UUID(item["job_id"]))
            seen.append((job.heartbeat_at, job.progress_pct))

    out = api.run(item["job_id"], provider=_Hooked([llm_reply(a), llm_reply(b)], observe))
    assert out.status == "completed", out
    assert len(seen) == 2
    assert seen[1][0] > seen[0][0]  # committed between the two LLM calls
    assert 60 <= seen[0][1] < seen[1][1] < 90


def test_worker_superseded_by_the_sweep_writes_nothing(api, tmp_path) -> None:
    inv = SynthInvoice(number="INV-8813")
    item = upload_one(api, _pdf(tmp_path, inv))
    job_id = uuid.UUID(item["job_id"])
    stale = jobs.now() - timedelta(seconds=api.settings.job_stale_after_seconds + 60)

    def sweep_now(_call: int) -> None:
        # The worker looks dead (stale heartbeat), so the sweep re-queues the job while the LLM call is running.
        with api.session_factory() as other:
            other.execute(update(ProcessingJob).where(ProcessingJob.id == job_id).values(heartbeat_at=stale))
            other.commit()
            assert jobs.recover_stuck_jobs(other, api.settings, lambda j: f"sweep-{j}").requeued == 1

    out = api.run(item["job_id"], provider=_Hooked([llm_reply(inv)], sweep_now))
    assert out.status == "superseded"
    with api.session_factory() as s:
        job = s.get(ProcessingJob, job_id)
        assert job.status == "queued" and job.error_code == "STUCK_JOB" and job.attempts == 1
        assert s.get(Document, job.document_id).status == "queued"
    assert api.client.get(f"/api/v1/documents/{item['document_id']}/invoices").json()["items"] == []

    # The re-queued attempt runs normally.
    assert api.run(item["job_id"], provider=Scripted([llm_reply(inv)])).status == "completed"


def test_transient_llm_error_retries_then_gives_review(api, tmp_path) -> None:
    inv = SynthInvoice(number="INV-8802")
    item = upload_one(api, _pdf(tmp_path, inv))
    limited = Scripted([LlmError("LLM_RATE_LIMITED", "rate limited")])

    first = api.run(item["job_id"], provider=limited)
    assert first.status == "retry" and first.retry_in == api.settings.job_retry_delay_seconds
    status = api.client.get(f"/api/v1/documents/{item['document_id']}/status").json()
    assert status["status"] == "queued" and status["job"]["error_code"] == "LLM_RATE_LIMITED"

    # Last attempt (max_attempts = 2): no more retries; the document goes to review with a reason.
    second = api.run(item["job_id"], provider=limited)
    assert second.status == "requires_review"
    doc = api.client.get(f"/api/v1/documents/{item['document_id']}").json()
    assert "could not be extracted" in (doc["error_message"] or "")


def test_transient_infra_error_requeues_then_fails(api) -> None:
    item = upload_one(api, csv_file("db.csv", CSV_OK))

    def outage():
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    first = api.run(item["job_id"], provider_factory=outage)
    assert first.status == "retry"
    with api.session_factory() as s:
        job = s.get(ProcessingJob, uuid.UUID(item["job_id"]))
        assert job.status == "queued" and job.error_code == "INFRA_UNAVAILABLE"
    second = api.run(item["job_id"], provider_factory=outage)
    assert second.status == "failed"
    doc = api.client.get(f"/api/v1/documents/{item['document_id']}").json()
    assert doc["status"] == "failed" and doc["error_code"] == "INFRA_UNAVAILABLE"
    # Messages to the client stay generic: no driver text, hosts or SQL.
    assert "connection refused" not in json.dumps(doc) and "SELECT" not in json.dumps(doc)


def test_time_limit_fails_the_job_without_retry(api) -> None:
    class Timeout(Exception):  # stands in for Celery's SoftTimeLimitExceeded
        pass

    def slow():
        raise Timeout()

    item = upload_one(api, csv_file("t.csv", CSV_OK))
    out = api.run(item["job_id"], provider_factory=slow, timeout_errors=(Timeout,))
    assert out.status == "failed" and out.details == {"error_code": "PROCESSING_TIMEOUT"}
    with api.session_factory() as s:
        job = s.get(ProcessingJob, uuid.UUID(item["job_id"]))
        assert job.status == "failed" and job.attempts == 1  # attempts were left, but no retry


def test_repaired_pdf_is_sent_to_review_with_reason(api, tmp_path):
    """A truncated PDF that MuPDF can still open is processed, but a person is told the file was damaged."""
    whole = write_pdf(tmp_path / "w.pdf", [("text", SynthInvoice(number="INV-7701").lines())]).read_bytes()
    item = upload_one(api, ("truncated.pdf", whole[: len(whole) * 2 // 3], "application/pdf"))
    assert api.run(item["job_id"]).status == "requires_review"
    doc = api.client.get(f"/api/v1/documents/{item['document_id']}").json()
    assert "damaged and had to be repaired" in doc["error_message"]
    history = api.client.get(f"/api/v1/documents/{item['document_id']}/history?page_size=100").json()["items"]
    text_stage = next(e for e in history if e["stage"] == "extract_text" and e["event"] == "stage_completed")
    assert text_stage["details"]["repaired_file"] is True
