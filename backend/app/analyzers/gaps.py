"""Keyword gaps (Phase 2), worked out in app code from the two ranked-keyword lists.

- Group by phrase length: Short (1 to 2 words), Medium (3), Long (4+).
- A gap is a keyword the competitor's page ranks for where your page doesn't rank, or ranks below `weak_rank`.
- "In your copy?" is Yes when the phrase appears in your text (last word may be plural), Partly when at least
  `partly_share` of its main words appear, otherwise No.
- Coverage (the 25 score points): of the top keywords either page ranks for (by searches), the search-weighted
  share found in each page's copy (Yes = 1, Partly = 0.5).
"""
from __future__ import annotations

from collections import Counter

from ..core.tokenizer import stopwords, words
from .metrics import keyword_occurrences

GROUPS = ("short", "medium", "long")
GROUP_LABEL = {"short": "Short", "medium": "Medium", "long": "Long"}
INTENTS = ("informational", "commercial", "transactional", "navigational")


def group_of(keyword: str, rules: dict) -> str:
    n = len(keyword.split())
    k = rules["keywords"]
    return "short" if n <= k["short_max_words"] else "medium" if n <= k["medium_words"] else "long"


def _stem(w: str) -> str:
    for suf in ("ies", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


class Copy:
    """A page's text, prepared for "is this keyword in the copy?" checks."""

    def __init__(self, text: str):
        self.tokens = words(text, min_length=1)
        self.stems = {_stem(w) for w in self.tokens}

    def in_copy(self, keyword: str, partly_share: float) -> str:
        if keyword_occurrences(self.tokens, keyword) > 0:
            return "yes"
        sw = stopwords()
        main = [w for w in words(keyword, min_length=1) if w not in sw] or words(keyword, min_length=1)
        if not main:
            return "no"
        found = sum(1 for w in main if _stem(w) in self.stems)
        return "partly" if found / len(main) >= partly_share else "no"


def length_mix(rows: list[dict], rules: dict) -> dict:
    """Keywords and searches per group for one page."""
    out = {g: {"keywords": 0, "volume": 0} for g in GROUPS}
    for r in rows:
        g = out[group_of(r["keyword"], rules)]
        g["keywords"] += 1
        g["volume"] += r.get("search_volume") or 0
    total = sum(v["keywords"] for v in out.values())
    for v in out.values():
        v["share"] = round(100 * v["keywords"] / total) if total else 0
    return {"total": total, "groups": out}


def coverage(user_rows: list[dict], comp_rows: list[dict], copies: dict[str, Copy], rules: dict) -> dict:
    """Search-weighted share of the top keywords either page ranks for that each page's copy covers."""
    k = rules["keywords"]
    pool: dict[str, int] = {}
    for r in user_rows + comp_rows:
        pool[r["keyword"]] = max(pool.get(r["keyword"], 0), r.get("search_volume") or 0)
    top = sorted(pool.items(), key=lambda kv: (-kv[1], kv[0]))[: k["coverage_top"]]
    total = sum(max(v, 1) for _, v in top)
    out = {"keywords": len(top)}
    for role, cp in copies.items():
        got = 0.0
        for kw, vol in top:
            hit = cp.in_copy(kw, k["partly_share"])
            got += max(vol, 1) * (1.0 if hit == "yes" else 0.5 if hit == "partly" else 0.0)
        out[role] = round(got / total, 4) if top else None
    return out


def find_gaps(user_rows: list[dict], comp_rows: list[dict], user_copy: Copy, rules: dict) -> list[dict]:
    k = rules["keywords"]
    mine = {r["keyword"]: r for r in user_rows}
    gaps = []
    for r in comp_rows:
        u = mine.get(r["keyword"])
        urank = u["rank"] if u else None
        if urank is not None and urank <= k["weak_rank"]:
            continue
        gaps.append({
            "keyword": r["keyword"],
            "words": len(r["keyword"].split()),
            "group": group_of(r["keyword"], rules),
            "search_volume": r.get("search_volume"),
            "difficulty": r.get("difficulty"),
            "intent": r.get("intent"),
            "competitor_rank": r.get("rank"),
            "user_rank": urank,
            "in_copy": user_copy.in_copy(r["keyword"], k["partly_share"]),
        })
    gaps.sort(key=lambda g: (-(g["search_volume"] or 0), g["competitor_rank"] or 999, g["keyword"]))
    return gaps


def tab_summary(gaps: list[dict], rules: dict) -> dict:
    """Count, searches, intent mix and one-line advice for the All / Short / Medium / Long tabs."""
    advice = rules["keywords"]["advice"]
    out = {}
    for tab in ("all",) + GROUPS:
        rows = gaps if tab == "all" else [g for g in gaps if g["group"] == tab]
        intents = Counter(g["intent"] for g in rows if g["intent"])
        n = sum(intents.values())
        mix = [{"intent": i, "share": round(100 * intents[i] / n)} for i in INTENTS if intents.get(i)] if n else []
        out[tab] = {"count": len(rows), "volume": sum(g["search_volume"] or 0 for g in rows),
                    "intent_mix": mix, "advice": advice[tab]}
    return out
