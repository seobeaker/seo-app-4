"""Zipf fit: how word counts fall from the most-used word down.

Counts every word (stop words kept), ranks them, fits a straight line to log10(count) against
log10(rank). alpha = |slope| (word variety), R squared = how well the line fits (natural writing score).
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from ..core.extractor import Page
from ..core.tokenizer import Tokens
from .base import AnalyzerResult, AuditContext


def rank_table(tokens: list[str]) -> list[tuple[str, int, float]]:
    """[(word, count, rank)] sorted by count desc. Tied words share their average rank."""
    counts = sorted(Counter(tokens).items(), key=lambda kv: (-kv[1], kv[0]))
    out: list[tuple[str, int, float]] = []
    i = 0
    while i < len(counts):
        j = i
        while j < len(counts) and counts[j][1] == counts[i][1]:
            j += 1
        avg_rank = (i + 1 + j) / 2  # mean of ranks i+1 .. j
        out += [(w, c, avg_rank) for w, c in counts[i:j]]
        i = j
    return out


def fit(tokens: list[str], trim_single_use_tail: bool = True, min_points_after_trim: int = 10) -> dict:
    """Returns {alpha, r2, intercept, slope, n_points, trimmed} (None values when there is too little text)."""
    counts = sorted(Counter(tokens).values(), reverse=True)
    ranks = np.arange(1, len(counts) + 1, dtype=float)
    freqs = np.array(counts, dtype=float)
    trimmed = False
    if trim_single_use_tail:
        keep = freqs >= 2
        if keep.sum() >= min_points_after_trim:
            trimmed = bool(keep.sum() < len(freqs))
            ranks, freqs = ranks[keep], freqs[keep]
    if len(freqs) < 3 or freqs.max() == freqs.min():
        return {"alpha": None, "r2": None, "intercept": None, "slope": None, "n_points": int(len(freqs)),
                "trimmed": trimmed}
    x, y = np.log10(ranks), np.log10(freqs)
    slope, intercept = np.polyfit(x, y, 1)
    pred = intercept + slope * x
    ss_res = float(np.sum((y - pred) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
    return {"alpha": round(abs(float(slope)), 4), "r2": round(r2, 4), "intercept": float(intercept),
            "slope": float(slope), "n_points": int(len(freqs)), "trimmed": trimmed}


def expected_count(fit_result: dict, rank: float) -> float | None:
    if fit_result.get("slope") is None:
        return None
    return 10 ** (fit_result["intercept"] + fit_result["slope"] * math.log10(rank))


def chart_points(tokens: list[str], max_points: int) -> list[list[int]]:
    """[[rank, count]] for the log-log chart, thinned to about max_points log-spaced ranks."""
    counts = sorted(Counter(tokens).values(), reverse=True)
    n = len(counts)
    if n <= max_points:
        return [[i + 1, c] for i, c in enumerate(counts)]
    picks = sorted({int(round(r)) for r in np.logspace(0, math.log10(n), max_points)})
    if picks[-1] != n:
        picks.append(n)
    return [[r, counts[r - 1]] for r in picks]


def word_bank(tokens: Tokens, rules: dict) -> dict:
    """Share of the page taken by its top words (all words, common ones kept) and the most-repeated
    content words, for the plain "Word bank" section."""
    wb = rules["word_bank"]
    counts = sorted(Counter(tokens.all).values(), reverse=True)
    total = sum(counts) or 1
    top, nxt = wb["top_words"], wb["next_words"]
    t = round(100 * sum(counts[:top]) / total)
    m = round(100 * sum(counts[top:top + nxt]) / total)
    top_content = sorted(Counter(tokens.content).items(), key=lambda kv: (-kv[1], kv[0]))[: wb["chips"]]
    return {"top_share": t if counts else 0, "next_share": m if counts else 0,
            "rest_share": max(0, 100 - t - m) if counts else 0,
            "top_words": [{"word": w, "count": c} for w, c in top_content]}


def analyze(page: Page, tokens: Tokens, ctx: AuditContext) -> AnalyzerResult:
    zr = ctx.rules["zipf"]
    res = fit(tokens.all, zr["trim_single_use_tail"], zr["min_points_after_trim"])
    low = tokens.word_count < zr["low_sample_words"]
    return AnalyzerResult(
        name="zipf",
        scores={"alpha": res["alpha"], "r2": res["r2"]},
        findings={**res, "low_sample": low, "words": tokens.word_count, "bank": word_bank(tokens, ctx.rules)},
        chart_data={"points": chart_points(tokens.all, zr["chart_points"]),
                    "fit_line": _fit_line(res, len(set(tokens.all)))},
    )


def _fit_line(res: dict, max_rank: int) -> list[list[float]]:
    if res["slope"] is None or max_rank < 1:
        return []
    return [[1, round(expected_count(res, 1), 3)], [max_rank, round(expected_count(res, max_rank), 3)]]
