"""Chunking and keyword-snippet parsing (pure functions)."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.repositories.search import START, STOP, split_headline
from app.services.search.chunking import chunk_text
from app.services.search.service import build_chunks

pytestmark = pytest.mark.unit

WORDS = " ".join(f"word{i:04d}" for i in range(600))  # 5,399 characters, no long tokens


def test_short_text_is_one_chunk_and_whitespace_collapsed():
    assert chunk_text("  Invoice   INV-1 \n\n  Total  110.00 ", 800, 150) == ["Invoice INV-1\nTotal 110.00"]
    assert chunk_text(" \n\t ", 800, 150) == []


def test_long_text_chunks_overlap_and_cover_everything():
    chunks = chunk_text(WORDS, 800, 150)
    assert len(chunks) >= 7
    assert all(len(c) <= 800 for c in chunks)
    # No word is cut: every token in every chunk is a whole word.
    assert all(t.startswith("word") and len(t) == 8 for c in chunks for t in c.split())
    # Consecutive chunks share words (overlap) and together contain every word.
    for a, b in zip(chunks, chunks[1:], strict=False):
        assert set(a.split()) & set(b.split())
    assert set(WORDS.split()) == {t for c in chunks for t in c.split()}


def test_text_without_spaces_still_terminates():
    chunks = chunk_text("x" * 5000, 800, 799)
    assert "".join(chunks).count("x") >= 5000 and all(chunks)


@pytest.mark.parametrize(("size", "overlap"), [(800, 800), (800, 900), (0, 0), (100, -1)])
def test_invalid_parameters(size, overlap):
    with pytest.raises(ValueError):
        chunk_text("abc", size, overlap)


def test_chunks_keep_page_numbers():
    settings = Settings(_env_file=None, chunk_size_chars=200, chunk_overlap_chars=20)
    chunks = build_chunks([(1, "Page one text"), (2, ""), (3, WORDS[:900])], settings)
    assert chunks[0].page_number == 1 and chunks[0].chunk_index == 0
    assert {c.page_number for c in chunks} == {1, 3}
    page3 = [c.chunk_index for c in chunks if c.page_number == 3]
    assert page3 == list(range(len(page3)))


def test_chunk_settings_validated():
    with pytest.raises(ValueError):
        Settings(_env_file=None, chunk_size_chars=300, chunk_overlap_chars=300)


def test_split_headline_marks_highlights():
    h = f"Supplier {START}Northwind{STOP} invoice {START}INV-1{STOP}"
    assert split_headline(h) == [("Supplier ", False), ("Northwind", True), (" invoice ", False), ("INV-1", True)]
    assert split_headline("") == []
    assert split_headline(f"{START}open") == [("open", True)]


def test_embedder_warmup_runs_in_background_and_can_be_disabled(monkeypatch):
    import app.main as main
    from app.core.config import Settings

    loaded: list[str] = []

    class FakeEmbedder:
        def encode(self, texts):
            loaded.extend(texts)
            return []

    monkeypatch.setattr(main, "get_embedder", lambda model, batch: FakeEmbedder())
    thread = main.start_embedder_warmup(Settings(embedding_warmup=True, embeddings_enabled=True))
    assert thread is not None and thread.daemon
    thread.join(timeout=5)
    assert loaded == ["warm-up"]

    assert main.start_embedder_warmup(Settings(embedding_warmup=False)) is None
    assert main.start_embedder_warmup(Settings(embeddings_enabled=False)) is None


def test_embedder_warmup_failure_is_logged_not_raised(monkeypatch, caplog):
    import app.main as main
    from app.core.config import Settings

    def boom(model, batch):
        raise OSError("model files missing")

    monkeypatch.setattr(main, "get_embedder", boom)
    main._warm_embedder(Settings())
    assert any(r.message == "embedder_warmup_failed" for r in caplog.records)
