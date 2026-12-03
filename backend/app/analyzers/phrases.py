"""Most-used 2- and 3-word phrases, and distinct long phrases (4+ words) tied to the keyword."""
from __future__ import annotations

from ..core.extractor import Page
from ..core.tokenizer import Tokens, phrase_counts, stopwords, words
from .base import AnalyzerResult, AuditContext


def keyword_words(keyword: str) -> set[str]:
    sw = stopwords()
    return {w for w in words(keyword) if w not in sw}


def _stem(w: str) -> str:
    for suf in ("ies", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def related(phrase: str, kw: set[str]) -> bool:
    stems = {_stem(w) for w in kw}
    return any(_stem(w) in stems for w in phrase.split())


def analyze(page: Page, tokens: Tokens, ctx: AuditContext) -> AnalyzerResult:
    r = ctx.rules["phrases"]
    n = r["top_n"]
    bi, tri = phrase_counts(tokens, 2), phrase_counts(tokens, 3)
    top = sorted([(p, c, 2) for p, c in bi.items()] + [(p, c, 3) for p, c in tri.items()],
                 key=lambda x: (-x[1], -x[2], x[0]))
    top = [{"phrase": p, "count": c, "words": k} for p, c, k in top if c >= 2][:n]
    kw = keyword_words(ctx.keyword)
    long_n = r["long_phrase_words"]
    long_phrases = sorted(p for p in phrase_counts(tokens, long_n) if related(p, kw)) if kw else []
    return AnalyzerResult(
        name="phrases",
        findings={"top": top, "bigrams": bi.most_common(n), "trigrams": tri.most_common(n),
                  "long_phrases": len(long_phrases), "long_phrase_examples": long_phrases[:20]},
    )
