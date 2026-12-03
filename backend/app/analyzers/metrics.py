"""Page metrics: size, keyword density, headings, keyword placement, FAQ / size-guide blocks, language."""
from __future__ import annotations

import re

from ..core.extractor import Page
from ..core.tokenizer import Tokens, stopword_share, words
from .base import AnalyzerResult, AuditContext


def _norm(s: str) -> str:
    return " ".join(words(s, min_length=1))


def keyword_occurrences(tokens: list[str], keyword: str) -> int:
    """Times the keyword phrase appears in the word list (last word may be plural)."""
    kw = words(keyword, min_length=1)
    if not kw:
        return 0
    n, count = len(kw), 0
    last = kw[-1]
    plurals = {last, last + "s", last + "es"}
    if last.endswith("y"):
        plurals.add(last[:-1] + "ies")
    for i in range(len(tokens) - n + 1):
        if tokens[i:i + n - 1] == kw[:-1] and tokens[i + n - 1] in plurals:
            count += 1
    return count


def contains_keyword(text: str, keyword: str) -> bool:
    return keyword_occurrences(words(text, min_length=1), keyword) > 0


def detect_block(page: Page, spec: dict) -> bool:
    if any(t in page.schema_types for t in spec.get("schema_types", [])):
        return True
    pats = [re.compile(r"\b" + re.escape(p) + r"\b", re.I) for p in spec.get("heading_patterns", [])]
    return any(p.search(h["text"]) for h in page.headings for p in pats)


def analyze(page: Page, tokens: Tokens, ctx: AuditContext) -> AnalyzerResult:
    rules = ctx.rules
    occ = keyword_occurrences(words(page.text, min_length=1), ctx.keyword)
    density = round(100 * occ / tokens.word_count, 2) if tokens.word_count else 0.0
    h1s = [h["text"] for h in page.headings if h["level"] == 1]
    sub = sum(1 for h in page.headings if h["level"] in (2, 3))
    lr = rules["language"]
    share = stopword_share(tokens)
    maybe_not_english = (tokens.word_count >= lr["min_words_to_check"] and share < lr["min_stopword_share"]) or \
        (bool(page.lang) and not page.lang.startswith("en"))
    blocks = {key: detect_block(page, spec) for key, spec in rules["blocks"].items()}
    return AnalyzerResult(
        name="metrics",
        findings={
            "words": tokens.word_count,
            "unique_words": tokens.unique_count,
            "content_words": len(tokens.content),
            "keyword_occurrences": occ,
            "keyword_density": density,
            "subheadings": sub,
            "headings_total": len(page.headings),
            "h1": h1s[:3],
            "in_title": contains_keyword(page.title, ctx.keyword) if page.title_available else None,
            "in_h1": any(contains_keyword(h, ctx.keyword) for h in h1s),
            "in_meta": contains_keyword(page.meta_description, ctx.keyword) if page.title_available else None,
            "blocks": blocks,
            "images": page.images,
            "links": page.links,
            "stopword_share": round(share, 3),
            "maybe_not_english": maybe_not_english,
        },
    )
