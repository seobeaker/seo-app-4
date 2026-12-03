"""Over-used words on a page.

Two methods, chosen in rules.toml [overused] method:

- "other_page" (default): a content word's share of this page compared with its share of the other page in the
  audit (the page that ranks, for your page). expected = other page's share x this page's word count, with a
  floor of `min_expected_share` so a word the other page never uses doesn't get an endless multiple.
- "zipf_curve": the spec's original rule. expected = the page's own fitted Zipf curve at the word's rank.
  Because ranks come from the same counts the curve is fitted to, this rarely flags the most-repeated words
  (they set the top of the curve), so it is kept only as an option.
"""
from __future__ import annotations

from collections import Counter

from ..core.extractor import Page
from ..core.tokenizer import Tokens, stopwords
from .base import AnalyzerResult, AuditContext
from .zipf import expected_count, rank_table


def by_zipf_curve(tokens: Tokens, fit: dict, r: dict) -> list[dict]:
    sw = stopwords()
    rows = []
    if fit.get("slope") is None:
        return rows
    for word, count, rank in rank_table(tokens.all):
        if word in sw or count < r["min_count"]:
            continue
        exp = expected_count(fit, rank)
        if exp and count / exp >= r["min_multiple"]:
            rows.append({"word": word, "count": count, "expected": round(exp, 1), "multiple": round(count / exp, 1)})
    return rows


def by_other_page(tokens: Tokens, other: Tokens, r: dict) -> list[dict]:
    if not other.all or not tokens.all:
        return []
    mine, theirs = Counter(tokens.content), Counter(other.content)
    n, n_other = len(tokens.all), len(other.all)
    rows = []
    for word, count in mine.items():
        if count < r["min_count"]:
            continue
        share = max(theirs.get(word, 0) / n_other, r["min_expected_share"])
        exp = share * n
        if count / exp >= r["min_multiple"]:
            rows.append({"word": word, "count": count, "expected": round(exp, 1), "multiple": round(count / exp, 1),
                         "other_count": theirs.get(word, 0)})
    return rows


def analyze(page: Page, tokens: Tokens, ctx: AuditContext) -> AnalyzerResult:
    r = ctx.rules["overused"]
    method = r.get("method", "other_page")
    if method == "other_page" and ctx.other_tokens is not None:
        rows = by_other_page(tokens, ctx.other_tokens, r)
    else:
        method = "zipf_curve"
        rows = by_zipf_curve(tokens, ctx.results["zipf"].findings, r)
    rows.sort(key=lambda x: (-x["multiple"], -x["count"]))
    return AnalyzerResult(name="overused", findings={"words": rows[: r["top_n"]], "total": len(rows), "method": method})
