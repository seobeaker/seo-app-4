"""Split a read page into sections for meaning matching (Phase 3).

A section is the page title, the meta description, a heading on its own, or a piece of body text of about
`section_words` words under the heading it sits beneath. The embedding model reads about 200 words at most (it was
trained on shorter texts), so long sections are cut into pieces at line and sentence ends.

Works on saved page snapshots too: the stored text keeps its line breaks, and headings appear in it as lines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_SENT = re.compile(r"(?<=[.!?])\s+")
_WS = re.compile(r"\s+")


@dataclass
class Section:
    kind: str          # title | meta | heading | body
    heading: str       # heading the text sits under ("" before the first heading)
    text: str          # the words shown as evidence
    embed_text: str    # what gets embedded (heading + text for body pieces)


def _norm(s: str) -> str:
    return _WS.sub(" ", s or "").strip()


def _pieces(lines: list[str], size: int) -> list[str]:
    """Group lines (split further at sentence ends when long) into pieces of about `size` words."""
    units: list[str] = []
    for ln in lines:
        if len(ln.split()) > size:
            units += [s for s in _SENT.split(ln) if s.strip()]
        else:
            units.append(ln)
    out, cur, n = [], [], 0
    for u in units:
        w = len(u.split())
        if cur and n + w > size:
            out.append(" ".join(cur))
            cur, n = [], 0
        if w > size * 1.6:  # one very long sentence: hard cut by words
            ws = u.split()
            for i in range(0, len(ws), size):
                out.append(" ".join(ws[i:i + size]))
            continue
        cur.append(u)
        n += w
    if cur:
        out.append(" ".join(cur))
    return out


def split_page(page, size: int = 120, limit: int = 250) -> list[Section]:
    """page: an extractor Page (title, meta_description, headings, text)."""
    out: list[Section] = []
    title, meta = _norm(page.title), _norm(page.meta_description)
    if title:
        out.append(Section("title", "", title, title))
    if meta:
        out.append(Section("meta", "", meta, meta))
    heads = {_norm(h["text"]).lower(): _norm(h["text"]) for h in (page.headings or []) if _norm(h.get("text", ""))}
    seen_heads: set[str] = set()
    current, body = "", []

    def flush():
        for piece in _pieces(body, size):
            et = f"{current}. {piece}" if current else piece
            out.append(Section("body", current, piece, et))

    for raw in (page.text or "").splitlines():
        ln = _norm(raw)
        if not ln:
            continue
        if ln.lower() in heads:
            flush()
            body = []
            current = heads[ln.lower()]
            if ln.lower() not in seen_heads and current.lower() != title.lower():
                out.append(Section("heading", current, current, current))
                seen_heads.add(ln.lower())
            continue
        body.append(ln)
    flush()
    # Headings that never appear as a line in the text (Instant Pages headings) still count as sections.
    for low, h in heads.items():
        if low not in seen_heads and low != title.lower():
            out.append(Section("heading", h, h, h))
            seen_heads.add(low)
    # Drop exact repeats (menus, repeated blocks), keep order.
    uniq, keys = [], set()
    for s in out:
        k = s.embed_text.lower()
        if k in keys:
            continue
        keys.add(k)
        uniq.append(s)
    return uniq[:limit]
