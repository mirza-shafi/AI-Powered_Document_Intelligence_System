"""Search indexing, keyword and semantic search, and cross-verification against a migrated disposable
PostgreSQL database. The LLM is scripted; one test uses the real local embedding model."""

from __future__ import annotations

import uuid

import pytest
from api_helpers import HashEmbedder, Scripted, csv_file, llm_reply, upload_one
from synthetic import SynthInvoice, write_pdf

pytestmark = pytest.mark.e2e

A = SynthInvoice(number="INV-9101")
B = SynthInvoice(number="INV-9102", supplier="Blue Harbor Logistics")
CSV = (
    "Invoice No,Date,Supplier,Customer,Subtotal,Tax,Total,Currency\n"
    "INV-9101,2026-01-15,Northwind Paper Co,Example Retail Group,100.00,10.00,110.00,USD\n"
    "INV-9102,2026-01-15,Blue Harbor Logistics,Example Retail Group,100.00,15.00,115.00,USD\n"
    "INV-9199,2026-01-20,Northwind Paper Co,Example Retail Group,40.00,4.00,44.00,USD\n"
    "INV-9101,2026-01-15,Northwind Paper Co,Example Retail Group,100.00,10.00,110.00,USD\n"
)


@pytest.fixture
def processed(api, tmp_path):
    """A two-invoice PDF and a ledger CSV, both processed and indexed with the hash embedder."""
    pdf = write_pdf(tmp_path / "pair.pdf", [("text", A.lines()), ("text", B.lines())]).read_bytes()
    p = upload_one(api, ("pair.pdf", pdf, "application/pdf"))
    c = upload_one(api, csv_file("ledger.csv", CSV))
    embedder = HashEmbedder()
    assert api.run(p["job_id"], provider=Scripted([llm_reply(A), llm_reply(B)]), embedder=embedder).status in {
        "completed",
        "requires_review",
    }
    assert api.run(c["job_id"], embedder=embedder).status == "requires_review"  # duplicate row in the CSV
    return {"pdf": p["document_id"], "csv": c["document_id"], "embedder": embedder}


def test_pipeline_indexes_pages(api, processed):
    history = api.client.get(f"/api/v1/documents/{processed['pdf']}/history?page_size=100").json()["items"]
    idx = [e for e in history if e["stage"] == "index" and e["event"] == "stage_completed"]
    assert idx and idx[0]["details"]["chunks"] == 2 and idx[0]["details"]["model"] == "test-hash-embedder"
    status = api.client.get(f"/api/v1/documents/{processed['pdf']}/status").json()
    assert status["progress_pct"] == 100
    stats = api.client.get("/api/v1/stats").json()
    assert stats["embedded_chunks"] >= 3  # 2 PDF pages + 1 CSV sheet


def test_reprocess_replaces_chunks(api, processed):
    r = api.client.post(f"/api/v1/documents/{processed['pdf']}/reprocess?force=true")
    assert r.status_code == 202
    api.run(r.json()["id"], provider=Scripted([llm_reply(A), llm_reply(B)]), embedder=HashEmbedder())
    from sqlalchemy import func, select

    from app.models import DocumentEmbedding

    with api.session_factory() as s:
        n = s.scalar(
            select(func.count())
            .select_from(DocumentEmbedding)
            .where(DocumentEmbedding.document_id == uuid.UUID(processed["pdf"]))
        )
    assert n == 2  # replaced, not duplicated


def test_index_failure_does_not_fail_document(api):
    item = upload_one(api, csv_file("fail.csv", CSV.splitlines()[0] + "\n" + CSV.splitlines()[1] + "\n"))
    out = api.run(item["job_id"], embedder=HashEmbedder(fail=True))
    assert out.status == "completed"
    history = api.client.get(f"/api/v1/documents/{item['document_id']}/history?page_size=100").json()["items"]
    failed = [e for e in history if e["event"] == "stage_failed"]
    assert failed and failed[0]["stage"] == "index" and failed[0]["details"] == {"error_code": "INDEX_FAILED"}
    assert "model unavailable" not in str(history)  # internal error text stays in the server log


# --- keyword search ----------------------------------------------------------------------------


def test_full_text_search_with_highlights(api, processed):
    r = api.client.get('/api/v1/search/text?q="Blue Harbor"').json()
    assert r["total"] >= 2  # PDF page 2 and the CSV sheet
    pdf_hits = [h for h in r["items"] if h["document_id"] == processed["pdf"]]
    assert [h["page_number"] for h in pdf_hits] == [2]
    highlighted = {p["text"] for p in pdf_hits[0]["snippet"] if p["highlight"]}
    assert {"Blue", "Harbor"} <= highlighted
    assert all("\x02" not in p["text"] and "\x03" not in p["text"] for p in pdf_hits[0]["snippet"])

    only_pdf = api.client.get(f"/api/v1/search/text?q=toner&document_id={processed['pdf']}").json()
    assert only_pdf["total"] == 2 and {h["page_number"] for h in only_pdf["items"]} == {1, 2}
    assert api.client.get("/api/v1/search/text?q=toner -harbor&file_type=pdf").json()["total"] == 1
    assert api.client.get("/api/v1/search/text?q=zzzznotthere").json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 25,
    }


def test_full_text_query_syntax_is_safe(api, processed):
    for q in ["'); DROP TABLE documents; --", "a & | ! (", '"unclosed', "-", ":*"]:
        r = api.client.get("/api/v1/search/text", params={"q": q})
        assert r.status_code == 200, (q, r.text)
    assert api.client.get("/api/v1/search/text?q=").status_code == 422


def test_invoice_filters(api, processed):
    def search(**params):
        r = api.client.get("/api/v1/search/invoices", params=params)
        assert r.status_code == 200, r.text
        return r.json()

    assert search(supplier="blue harbor")["total"] == 2
    assert search(invoice_number="inv 9101")["total"] == 3  # normalized: 1 in the PDF, 2 rows in the CSV
    # Only the repeated ledger row: matching the PDF's INV-9101 is not a duplicate (different source kind).
    flagged = search(document_name="ledger", requires_review="true")["items"]
    assert [(f["invoice_number"], f["row_start"]) for f in flagged] == [("INV-9101", 5)]
    errs = api.client.get(f"/api/v1/invoices/{flagged[0]['id']}").json()["validation_errors"]
    dup = [e for e in errs if e["rule_code"] == "DUPLICATE_INVOICE"]
    assert len(dup) == 1 and "ledger.csv" in dup[0]["message"]
    assert search(date_from="2026-01-16", date_to="2026-01-31")["total"] == 1
    assert search(currency="usd", document_id=processed["pdf"])["total"] == 2
    item = search(invoice_number="INV-9199")["items"][0]
    assert item["document_name"] == "ledger.csv" and item["sheet_name"] and item["row_start"] == 4
    assert api.client.get("/api/v1/search/invoices?date_from=2026-02-01&date_to=2026-01-01").status_code == 422
    assert api.client.get("/api/v1/search/invoices?currency=US").status_code == 422


# --- semantic search ---------------------------------------------------------------------------


def test_semantic_search_with_injected_embedder(api, processed):
    from app.api.deps import get_search_embedder

    api.client.app.dependency_overrides[get_search_embedder] = lambda: processed["embedder"]
    r = api.client.get("/api/v1/search/semantic", params={"q": "blue harbor logistics", "k": 3})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["model"] == "test-hash-embedder" and 1 <= len(body["results"]) <= 3
    top = body["results"][0]
    assert "Blue Harbor" in top["content"] and -1 <= top["score"] <= 1
    scores = [h["score"] for h in body["results"]]
    assert scores == sorted(scores, reverse=True)

    only = api.client.get(
        "/api/v1/search/semantic", params={"q": "blue harbor", "document_id": processed["pdf"], "k": 10}
    ).json()
    assert {h["document_id"] for h in only["results"]} == {processed["pdf"]}
    assert api.client.get("/api/v1/search/semantic", params={"q": "x"}).status_code == 422
    assert api.client.get("/api/v1/search/semantic", params={"q": "toner", "min_score": 0.99}).json()["results"] == []


def test_semantic_search_disabled(api):
    api.settings.embeddings_enabled = False
    r = api.client.get("/api/v1/search/semantic", params={"q": "toner"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "SEMANTIC_SEARCH_DISABLED"


def test_real_embedding_model_finds_meaning_not_words(api, tmp_path):
    """Real all-MiniLM-L6-v2 from the model_cache volume. The query shares no content words with page 1."""
    from app.services.search.embedder import get_embedder

    pages = [
        ("text", ["Freight forwarding: container haulage by lorry from the port to the warehouse."]),
        ("text", ["Stationery order: printer toner, A4 copy paper and ballpoint pens for the office."]),
    ]
    pdf = write_pdf(tmp_path / "topics.pdf", pages).read_bytes()
    item = upload_one(api, ("topics.pdf", pdf, "application/pdf"))
    embedder = get_embedder(api.settings.embedding_model)
    api.run(item["job_id"], provider=None, embedder=embedder)

    r = api.client.get("/api/v1/search/semantic", params={"q": "trucks delivering shipments", "k": 2})
    assert r.status_code == 200, r.text
    hits = r.json()["results"]
    assert r.json()["model"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert hits[0]["page_number"] == 1 and hits[0]["score"] > hits[1]["score"]
    r2 = api.client.get("/api/v1/search/semantic", params={"q": "office supplies", "k": 1}).json()
    assert r2["results"][0]["page_number"] == 2


# --- cross-verification ------------------------------------------------------------------------


def test_pdf_to_spreadsheet_verification(api, processed):
    r = api.client.post(
        "/api/v1/verifications", json={"left_document_id": processed["pdf"], "right_document_id": processed["csv"]}
    )
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["kind"] == "pdf_spreadsheet" and run["status"] == "completed"
    assert (run["left_document_name"], run["right_document_name"]) == ("pair.pdf", "ledger.csv")
    assert run["summary"]["outcomes"] == {
        "duplicate_right": 1,
        "matched": 1,
        "needs_review": 1,
        "unmatched_right": 1,
    }
    assert run["config"]["weights"]["invoice_number"] == 0.5

    results = api.client.get(f"/api/v1/verifications/{run['id']}/results?page_size=100").json()["items"]
    by = {x["outcome"]: x for x in results}
    m = by["matched"]
    assert m["score"] == 1.0 and m["requires_review"] is False and m["discrepancies"] is None
    assert m["left_ref"]["invoice_number"] == "INV-9101" and m["left_ref"]["page_start"] == 1
    assert m["right_ref"]["sheet_name"] and m["right_ref"]["row_start"] == 2

    nr = by["needs_review"]
    assert nr["score"] == pytest.approx(0.8) and nr["requires_review"]
    diffs = {(d["field"], d["left"], d["right"]) for d in nr["discrepancies"]}
    assert {("tax", "10", "15"), ("total", "110", "115")} <= diffs
    assert nr["left_ref"]["page_start"] == 2

    assert by["unmatched_right"]["right_ref"]["invoice_number"] == "INV-9199"
    dup = by["duplicate_right"]
    assert dup["right_ref"]["row_start"] == 5 and dup["right_ref"]["duplicate_of_invoice_id"] == m["right_invoice_id"]

    review = api.client.get(f"/api/v1/verifications/{run['id']}/results?requires_review=true").json()
    assert review["total"] == 3
    listed = api.client.get(f"/api/v1/verifications?document_id={processed['csv']}").json()
    assert listed["total"] == 1 and listed["items"][0]["id"] == run["id"]
    assert api.client.get("/api/v1/stats").json()["verification_runs"] == 1


def test_pdf_to_pdf_verification(api, processed, tmp_path):
    # Second PDF: only invoice A, with a different customer.
    a2 = SynthInvoice(number="INV-9101", customer="Other Customer Ltd")
    pdf = write_pdf(tmp_path / "copy.pdf", [("text", a2.lines())]).read_bytes()
    item = upload_one(api, ("copy.pdf", pdf, "application/pdf"))
    api.run(item["job_id"], provider=Scripted([llm_reply(a2)]))
    run = api.client.post(
        "/api/v1/verifications", json={"left_document_id": processed["pdf"], "right_document_id": item["document_id"]}
    ).json()
    assert run["kind"] == "pdf_pdf"
    assert run["summary"]["outcomes"] == {"matched": 1, "unmatched_left": 1}
    matched = api.client.get(f"/api/v1/verifications/{run['id']}/results?outcome=matched").json()["items"][0]
    # Customer differs: reported, but not a key field, so the auto-match stands without review.
    assert [(d["field"], d["kind"]) for d in matched["discrepancies"]] == [("customer_name", "mismatch")]
    assert matched["requires_review"] is False


def test_verification_errors(api, processed):
    post = lambda body: api.client.post("/api/v1/verifications", json=body)  # noqa: E731
    same = post({"left_document_id": processed["pdf"], "right_document_id": processed["pdf"]})
    assert same.status_code == 422
    missing = post({"left_document_id": processed["pdf"], "right_document_id": str(uuid.uuid4())})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"
    pending = upload_one(api, csv_file("pending.csv", CSV + "\n"))
    busy = post({"left_document_id": processed["pdf"], "right_document_id": pending["document_id"]})
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "DOCUMENT_NOT_READY"
    api.run(pending["job_id"])
    both = post({"left_document_id": processed["csv"], "right_document_id": pending["document_id"]})
    assert both.status_code == 422 and both.json()["error"]["code"] == "UNSUPPORTED_COMBINATION"
    extra = api.client.post(
        "/api/v1/verifications",
        json={"left_document_id": processed["pdf"], "right_document_id": processed["csv"], "x": 1},
    )
    assert extra.status_code == 422
    assert api.client.get(f"/api/v1/verifications/{uuid.uuid4()}").status_code == 404
    assert api.client.get(f"/api/v1/verifications/{uuid.uuid4()}/results").status_code == 404


def test_verification_limit(api, processed):
    api.settings.verify_max_invoices_per_side = 1
    r = api.client.post(
        "/api/v1/verifications", json={"left_document_id": processed["pdf"], "right_document_id": processed["csv"]}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOO_MANY_INVOICES"


# --- history ----------------------------------------------------------------------------------


def test_global_history(api, processed):
    r = api.client.get("/api/v1/history?page_size=200").json()
    assert r["total"] >= 10
    times = [e["created_at"] for e in r["items"]]
    assert times == sorted(times, reverse=True)
    names = {e["document_filename"] for e in r["items"]}
    assert {"pair.pdf", "ledger.csv"} <= names
    done = api.client.get("/api/v1/history?event=job_requires_review").json()
    assert done["total"] >= 1 and all(e["event"] == "job_requires_review" for e in done["items"])
    assert api.client.get("/api/v1/history?event=DROP;").status_code == 422


def test_reprocess_after_verification_keeps_results(api, processed):
    """Reprocessing replaces invoices; one-sided results (unmatched, duplicate) of an earlier run must survive
    with their frozen source references instead of breaking the reprocess."""
    r = api.client.post(
        "/api/v1/verifications", json={"left_document_id": processed["pdf"], "right_document_id": processed["csv"]}
    )
    run_id = r.json()["id"]
    r = api.client.post(f"/api/v1/documents/{processed['csv']}/reprocess?force=true")
    assert r.status_code == 202, r.text
    assert api.run(r.json()["id"], embedder=HashEmbedder()).status == "requires_review"

    results = api.client.get(f"/api/v1/verifications/{run_id}/results?page_size=100").json()["items"]
    assert len(results) == 4
    unmatched = next(x for x in results if x["outcome"] == "unmatched_right")
    assert unmatched["right_invoice_id"] is None  # the invoice row was replaced
    assert unmatched["right_ref"]["invoice_number"] == "INV-9199"  # the frozen reference is kept


def test_semantic_query_uses_the_hnsw_index(migrated_session):
    """EXPLAIN the statement PgVectorStore.search really sends, on 10,000 embeddings."""
    import numpy as np
    from sqlalchemy import event, text

    from app.services.search.vector_store import PgVectorStore

    s = migrated_session
    doc = uuid.uuid4()
    s.execute(
        text(
            "INSERT INTO documents"
            " (id, original_filename, stored_path, file_type, mime_type, size_bytes, sha256, status) VALUES"
            " (:id, 'synthetic.pdf', 'x/synthetic.pdf', 'pdf', 'application/pdf', 1, :sha, 'completed')"
        ),
        {"id": doc, "sha": "0" * 64},
    )
    s.execute(
        text(
            "INSERT INTO document_embeddings (document_id, page_number, chunk_index, content, embedding, model_name)"
            " SELECT :doc, n, 0, 'chunk',"
            " (SELECT array_agg(random())::vector FROM generate_series(1, 384) x WHERE n > 0),"  # one vector per row
            " 'test-model' FROM generate_series(1, 10000) AS g(n)"
        ),
        {"doc": doc},
    )
    s.commit()
    s.execute(text("ANALYZE document_embeddings"))

    sent: list[tuple[str, object]] = []

    def capture(conn, cursor, statement, parameters, context, executemany):
        if "document_embeddings" in statement and "ORDER BY" in statement:
            sent.append((statement, parameters))

    engine = s.get_bind()
    event.listen(engine, "before_cursor_execute", capture)
    try:
        hits = PgVectorStore().search(s, np.random.default_rng(1).random(384), "test-model", 10)
        assert len(hits) == 10
        statement, params = sent[-1]
        cursor = s.connection().connection.cursor()
        cursor.execute("EXPLAIN " + statement, params)
        plan = "\n".join(r[0] for r in cursor.fetchall())
    finally:
        event.remove(engine, "before_cursor_execute", capture)
        s.rollback()
    assert "ix_document_embeddings_embedding_hnsw" in plan, plan


def test_contains_filters_can_use_trigram_indexes(migrated_session):
    from sqlalchemy import text

    s = migrated_session
    s.execute(text("SET LOCAL enable_seqscan = off"))  # tiny table: ask whether an index *can* serve it
    plans = {}
    for column, table in (("invoice_number_normalized", "invoices"), ("original_filename", "documents")):
        rows = s.execute(text(f"EXPLAIN SELECT 1 FROM {table} WHERE {column} ILIKE '%abc%'")).scalars()
        plans[column] = "\n".join(rows)
    s.rollback()
    assert "ix_invoices_invoice_number_normalized_trgm" in plans["invoice_number_normalized"], plans
    assert "ix_documents_original_filename_trgm" in plans["original_filename"], plans
