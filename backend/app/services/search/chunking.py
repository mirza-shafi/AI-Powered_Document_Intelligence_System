"""Split page text into overlapping chunks for embedding.

Chunks never cross pages, so every hit maps to one page. A chunk ends at the last whitespace in the
final fifth of the size window when there is one, so words are not cut. The next chunk starts about
`overlap` characters before the previous end, on a word boundary when one is close.
"""

from __future__ import annotations

import re

_WS = re.compile(r"[ \t]+")


def _clean(text: str) -> str:
    lines = (_WS.sub(" ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def _last_space(text: str, lo: int, hi: int) -> int:
    return max(text.rfind(" ", lo, hi), text.rfind("\n", lo, hi))


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("need 0 <= overlap < size")
    text = _clean(text)
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while True:
        end = min(start + size, len(text))
        if end < len(text):
            cut = _last_space(text, start + size * 4 // 5, end)
            if cut > start:
                end = cut
        chunks.append(text[start:end].strip())
        if end >= len(text):
            return [c for c in chunks if c]
        nxt = end - overlap
        boundary = _last_space(text, nxt - overlap // 4, nxt)
        if boundary > start:
            nxt = boundary + 1
        # Always move forward, whatever the window and overlap.
        start = nxt if nxt > start else end
