"""Meaning matching (Phase 3): "In your copy?" labels, near-duplicate folding and topic clusters.

Runs after both pages and both ranked-keyword lists are in. Every keyword and every page section is turned into a
vector by the configured embedding model (see core/embed.py); similarity = cosine (dot product of unit vectors).

3a  For each keyword, the closest section of each page. Label, from your best match and the competitor's:
      Covered  the exact phrase is on your page, or your best match is within `covered_margin` of theirs, or at
               least `covered_at`
      Missing  your best match is below `missing_below`
      Thin     anything else (they match clearly better)
    The same labels, Covered = 1, Thin = 0.5, Missing = 0, replace word matching in the 25 coverage points.
3b  Near-duplicate gaps (same words in another order or form, or similarity >= `duplicate_similarity`) fold under
    the bigger one. The rest are grouped by average-link clustering: groups merge while their average similarity is
    at least `cluster_similarity`, and a keyword that matches nothing stays on its own. Each topic gets your
    coverage, the competitor's coverage (0 to 100), its relevance to the target keyword and a gap score.

No text is generated: topic names are their biggest keyword, suggested headings are the competitor's own heading.
"""
from __future__ import annotations

import math

import numpy as np

from ..core.sections import Section, split_page
from ..core.tokenizer import words
from . import gaps as gp

LABELS = ("covered", "thin", "missing")
WEIGHT = {"covered": 1.0, "thin": 0.5, "missing": 0.0}
_FILLER = {"the", "a", "an", "for", "of", "in", "on", "and"}


def label(you: float, them: float, exact: bool, sem: dict) -> str:
    if exact:
        return "covered"
    if you < sem["missing_below"]:
        return "missing"
    if you >= sem["covered_at"] or you >= them - sem["covered_margin"]:
        return "covered"
    return "thin"


def _snippet(s: Section, n: int = 160) -> str:
    t = s.text
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def _evidence(s: Section, sim: float) -> dict:
    return {"kind": s.kind, "heading": s.heading or ("Page title" if s.kind == "title" else
                                                     "Meta description" if s.kind == "meta" else ""),
            "text": _snippet(s), "similarity": round(float(sim), 3)}


def dup_key(keyword: str) -> tuple[str, ...]:
    """Same words in any order and form: 'tax benefits of self-employment' == 'tax benefits of self employment'."""
    return tuple(sorted(gp._stem(w) for w in words(keyword, min_length=1) if w not in _FILLER))


def agglomerate(vecs: np.ndarray, threshold: float) -> list[list[int]]:
    """Average-link clustering on unit vectors. Groups merge while their average similarity >= threshold."""
    n = len(vecs)
    if n == 0:
        return []
    sim = (vecs @ vecs.T).astype(np.float64)
    np.fill_diagonal(sim, -np.inf)
    members = {i: [i] for i in range(n)}
    while len(members) > 1:
        flat = int(np.argmax(sim))
        i, j = divmod(flat, n)
        if sim[i, j] < threshold:
            break
        ni, nj = len(members[i]), len(members[j])
        row = (ni * sim[i] + nj * sim[j]) / (ni + nj)
        sim[i, :], sim[:, i] = row, row
        sim[i, i] = -np.inf
        sim[j, :], sim[:, j] = -np.inf, -np.inf
        members[i] += members.pop(j)
    return sorted((sorted(m) for m in members.values()), key=lambda m: m[0])


def _weighted(rows: list[dict], key) -> float:
    tot = sum(max(r.get("search_volume") or 0, 1) for r in rows)
    return sum(max(r.get("search_volume") or 0, 1) * key(r) for r in rows) / tot if tot else 0.0


def gap_score(user_cov: float, comp_cov: float, volume: int, max_volume: int, relevance: float, sem: dict) -> int:
    lead = max(0.0, comp_cov - user_cov) / 100
    demand = math.log1p(volume) / math.log1p(max_volume) if max_volume > 0 else 0.0
    lo, hi = sem["relevance_low"], sem["relevance_high"]
    rel = min(1.0, max(0.0, (relevance - lo) / (hi - lo)))
    df, rf = sem["demand_floor"], sem["relevance_floor"]
    return round(100 * lead * (df + (1 - df) * demand) * (rf + (1 - rf) * rel))


def analyze(pages: dict, user_rows: list[dict], comp_rows: list[dict], keyword: str, embedder, rules: dict) -> dict:
    """pages: {"user": Page, "competitor": Page}. Returns the `semantic` block for the report (see module doc).
    Raises core.embed.EmbeddingError when the model can't run; the caller falls back to word matching."""
    sem, k = rules["semantic"], rules["keywords"]
    copies = {r: gp.Copy(pages[r].text) for r in ("user", "competitor")}
    gaps = gp.find_gaps(user_rows, comp_rows, copies["user"], rules)[: k["table_rows"]]
    pool: dict[str, int] = {}
    for r in user_rows + comp_rows:
        pool[r["keyword"]] = max(pool.get(r["keyword"], 0), r.get("search_volume") or 0)
    top = sorted(pool.items(), key=lambda kv: (-kv[1], kv[0]))[: k["coverage_top"]]

    # Keywords are matched against body text only (each piece carries its heading). A title, meta description or
    # bare heading names a topic without answering it, so it can't count as covering a search.
    secs = {}
    for r in ("user", "competitor"):
        all_secs = split_page(pages[r], sem["section_words"], sem["max_sections"])
        secs[r] = [s_ for s_ in all_secs if s_.kind == "body"] or all_secs
    kws = sorted({g["keyword"] for g in gaps} | {kw for kw, _ in top})
    target = keyword.strip().lower()
    texts = [s.embed_text for s in secs["user"]] + [s.embed_text for s in secs["competitor"]] + kws + [target]
    vecs = embedder.embed(texts)
    nu, nc = len(secs["user"]), len(secs["competitor"])
    su, sc, kv, tv = vecs[:nu], vecs[nu:nu + nc], vecs[nu + nc:nu + nc + len(kws)], vecs[-1]
    kidx = {kw: i for i, kw in enumerate(kws)}

    def best(sv: np.ndarray, i: int) -> tuple[int | None, float]:
        if len(sv) == 0:
            return None, 0.0
        s = sv @ kv[i]
        j = int(np.argmax(s))
        return j, float(s[j])

    match: dict[str, dict] = {}
    for kw in kws:
        i = kidx[kw]
        ju, you = best(su, i)
        jc, them = best(sc, i)
        exact_u = copies["user"].in_copy(kw, k["partly_share"]) == "yes"
        exact_c = copies["competitor"].in_copy(kw, k["partly_share"]) == "yes"
        match[kw] = {
            "you": you, "them": them,
            "exact": exact_u,
            "user": label(you, them, exact_u, sem), "competitor": label(them, you, exact_c, sem),
            "evidence": _evidence(secs["user"][ju], you) if ju is not None else None,
            "comp_evidence": _evidence(secs["competitor"][jc], them) if jc is not None else None,
            "comp_section": secs["competitor"][jc] if jc is not None else None,
            "relevance": float(kv[i] @ tv),
        }

    total = sum(max(v, 1) for _, v in top)
    coverage = {"keywords": len(top), "method": "meaning"}
    for role in ("user", "competitor"):
        got = sum(max(v, 1) * WEIGHT[match[kw][role]] for kw, v in top)
        coverage[role] = round(got / total, 4) if top else None

    # Gap rows: the meaning fields, keyed by keyword (the report merges them into its own gap rows).
    rows: dict[str, dict] = {}
    for g in gaps:
        m = match[g["keyword"]]
        rows[g["keyword"]] = {"coverage": m["user"], "sim_user": round(m["you"], 3), "sim_comp": round(m["them"], 3),
                              "evidence": m["evidence"], "comp_evidence": m["comp_evidence"],
                              "relevance": round(m["relevance"], 3), "exact": m["exact"],
                              "variant_of": None, "topic": None}

    # Near-duplicates fold under the bigger keyword (gaps are already sorted by searches).
    primaries: list[str] = []
    by_key: dict[tuple, str] = {}
    for g in gaps:
        kw = g["keyword"]
        key = dup_key(kw)
        host = by_key.get(key)
        if host is None:
            for p in primaries:
                if float(kv[kidx[kw]] @ kv[kidx[p]]) >= sem["duplicate_similarity"]:
                    host = p
                    break
        if host is None:
            primaries.append(kw)
            by_key.setdefault(key, kw)
        else:
            rows[kw]["variant_of"] = host
    variants: dict[str, list[str]] = {p: [] for p in primaries}
    for kw, r in rows.items():
        if r["variant_of"]:
            variants[r["variant_of"]].append(kw)

    # Topic clusters over the primary keywords.
    gap_by_kw = {g["keyword"]: g for g in gaps}
    groups = agglomerate(np.stack([kv[kidx[p]] for p in primaries]), sem["cluster_similarity"]) if primaries else []
    vols = [sum(gap_by_kw[primaries[i]]["search_volume"] or 0 for i in grp) for grp in groups]
    max_vol = max(vols, default=0)
    clusters = []
    for grp, vol in zip(groups, vols):
        heads = sorted((primaries[i] for i in grp), key=lambda kw: (-(gap_by_kw[kw]["search_volume"] or 0), kw))
        members = [gap_by_kw[kw] for kw in heads]
        all_kws = [kw for h in heads for kw in [h, *variants[h]]]
        user_cov = round(100 * _weighted(members, lambda r: WEIGHT[match[r["keyword"]]["user"]]))
        comp_cov = round(100 * _weighted(members, lambda r: WEIGHT[match[r["keyword"]]["competitor"]]))
        rel = _weighted(members, lambda r: match[r["keyword"]]["relevance"])
        diffs = [r["difficulty"] for r in members if r.get("difficulty") is not None]
        # Suggested heading: the competitor's own heading for the section that matches this topic best.
        votes: dict[str, float] = {}
        mine: dict[str, float] = {}
        for r in members:
            s = match[r["keyword"]]["comp_section"]
            w = max(r.get("search_volume") or 0, 1)
            if s is not None and s.heading and s.kind in ("heading", "body"):
                votes[s.heading] = votes.get(s.heading, 0) + w
            ev = match[r["keyword"]]["evidence"]
            if ev and ev["heading"]:
                mine[ev["heading"]] = mine.get(ev["heading"], 0) + w
        comp_heading = max(votes.items(), key=lambda kv_: kv_[1])[0] if votes else None
        your_section = max(mine.items(), key=lambda kv_: kv_[1])[0] if mine else None
        status = "covered" if user_cov >= 75 else "missing" if user_cov < 25 else "thin"
        cid = len(clusters) + 1
        for kw in all_kws:
            rows[kw]["topic"] = cid
        clusters.append({
            "id": cid,
            "label": heads[0],
            "keywords": all_kws,
            "primary_keywords": heads,
            "single": len(all_kws) == 1,
            "volume": vol,
            "difficulty": [min(diffs), max(diffs)] if diffs else None,
            "user_coverage": user_cov,
            "competitor_coverage": comp_cov,
            "relevance": round(rel, 3),
            "gap_score": gap_score(user_cov, comp_cov, vol, max_vol, rel, sem),
            "status": status,
            "missing_keywords": [kw for kw in all_kws if rows[kw]["coverage"] == "missing"],
            "suggested_heading": comp_heading or heads[0][:1].upper() + heads[0][1:],
            "heading_from_competitor": comp_heading is not None,
            "your_section": your_section,
        })
    clusters.sort(key=lambda c: (c["single"], -c["gap_score"], -c["volume"]))

    counts = {lb: sum(1 for r in rows.values() if r["coverage"] == lb) for lb in LABELS}
    return {
        "available": True,
        "model": embedder.name,
        "provisional": bool(sem.get("provisional", True)),
        "thresholds": {key: sem[key] for key in ("missing_below", "covered_margin", "covered_at",
                                                  "cluster_similarity", "duplicate_similarity")},
        "sections": {"user": nu, "competitor": nc},
        "rows": rows,
        "counts": counts,
        "coverage": coverage,
        "clusters": clusters,
        "embedded": getattr(embedder, "stats", None),
    }
