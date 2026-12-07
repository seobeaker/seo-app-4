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

3c  Sections they have that you don't: competitor headings whose text has no close match anywhere on your page
    (average best match below `section_missing_below`, and on topic: similarity to the target keyword at least
    `section_relevance_min`). Plus pairs of sections on your page that say much the same thing (`repeat_similarity`).
3d  Fits this page?: each gap compared with what your page is for (title, H1, meta description and the target
    keyword). Good / Weak / Poor at `fit_good` and `fit_weak`; topics that fit poorly leave the actions with a
    "better on another page" note. Intent check: each gap compared with example searches for each intent
    (intent_examples.toml); when they point clearly (`intent_margin`) to another intent than DataForSEO's label, the
    row gets a check mark. The label itself is never changed.

No text is generated: topic names are their biggest keyword, suggested headings are the competitor's own heading.
"""
from __future__ import annotations

import math
import tomllib
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..core.sections import Section, split_page
from ..core.tokenizer import words
from . import gaps as gp

LABELS = ("covered", "thin", "missing")
WEIGHT = {"covered": 1.0, "thin": 0.5, "missing": 0.0}
_FILLER = {"the", "a", "an", "for", "of", "in", "on", "and"}


INTENT_FILE = Path(__file__).resolve().parents[1] / "intent_examples.toml"


@lru_cache
def intent_examples() -> dict[str, list[str]]:
    with INTENT_FILE.open("rb") as f:
        data = tomllib.load(f)
    return {k: [str(x) for x in v] for k, v in data.items() if isinstance(v, list) and v}


def fit_label(fit: float, sem: dict) -> str:
    return "good" if fit >= sem["fit_good"] else "weak" if fit >= sem["fit_weak"] else "poor"


def intent_guess(sims: dict[str, np.ndarray], k: int) -> dict[str, float]:
    """Score per intent: the mean of the k closest examples."""
    return {i: float(np.sort(v)[-k:].mean()) for i, v in sims.items() if len(v)}


def page_purpose(page, keyword: str) -> str:
    h1 = next((h["text"] for h in (page.headings or []) if h.get("level") == 1), "")
    parts = [page.title, h1, page.meta_description, keyword]
    seen, out = set(), []
    for p in parts:
        p = (p or "").strip().rstrip(".!?:;, ")
        if p and p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return ". ".join(out)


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
    purpose = page_purpose(pages["user"], keyword)
    examples = intent_examples()
    ex_texts = [t for v in examples.values() for t in v]
    texts = ([s.embed_text for s in secs["user"]] + [s.embed_text for s in secs["competitor"]] + kws
             + ex_texts + [purpose, target])
    vecs = embedder.embed(texts)
    nu, nc, nk = len(secs["user"]), len(secs["competitor"]), len(kws)
    su, sc, kv = vecs[:nu], vecs[nu:nu + nc], vecs[nu + nc:nu + nc + nk]
    ev_ = vecs[nu + nc + nk:nu + nc + nk + len(ex_texts)]
    pv, tv = vecs[-2], vecs[-1]
    ex_vecs, pos = {}, 0
    for intent, items in examples.items():
        ex_vecs[intent] = ev_[pos:pos + len(items)]
        pos += len(items)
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
        kvec = kv[kidx[g["keyword"]]]
        fit = float(kvec @ pv)
        scores = intent_guess({i: v @ kvec for i, v in ex_vecs.items()}, sem["intent_k"])
        guess = max(scores, key=scores.get) if scores else None
        given = (g.get("intent") or "").lower() or None
        check = None
        if guess and given and guess != given and scores[guess] - scores.get(given, 0.0) >= sem["intent_margin"]:
            check = guess
        rows[g["keyword"]] = {"fit": round(fit, 3), "fit_label": fit_label(fit, sem), "intent_check": check,
                              "intent_guess": guess, "coverage": m["user"], "sim_user": round(m["you"], 3), "sim_comp": round(m["them"], 3),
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
        tfit = _weighted(members, lambda r: rows[r["keyword"]]["fit"])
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
            "fit": round(tfit, 3),
            "fit_label": fit_label(tfit, sem),
            "better_elsewhere": fit_label(tfit, sem) == "poor",
        })
    clusters.sort(key=lambda c: (c["single"], -c["gap_score"], -c["volume"]))

    missing_sections = _missing_sections(secs, su, sc, tv, rows, gap_by_kw, sem)
    repeats = _repeats(secs["user"], su, sem)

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
        "missing_sections": missing_sections,
        "repeats": repeats,
        "page_purpose": purpose,
        "fit_counts": {lb: sum(1 for r in rows.values() if r["fit_label"] == lb) for lb in ("good", "weak", "poor")},
        "intent_checks": sum(1 for r in rows.values() if r["intent_check"]),
        "embedded": getattr(embedder, "stats", None),
    }


def _missing_sections(secs: dict, su: np.ndarray, sc: np.ndarray, tv: np.ndarray, rows: dict, gap_by_kw: dict,
                      sem: dict) -> list[dict]:
    """Competitor headings whose text has no close match anywhere on your page (3c)."""
    if len(sc) == 0:
        return []
    best = (sc @ su.T).max(axis=1) if len(su) else np.zeros(len(sc))
    arg = (sc @ su.T).argmax(axis=1) if len(su) else None
    by_head: dict[str, list[int]] = {}
    for i, s_ in enumerate(secs["competitor"]):
        if s_.heading:
            by_head.setdefault(s_.heading, []).append(i)
    out = []
    for head, idx in by_head.items():
        match = float(np.mean(best[idx]))
        relevance = float(max(sc[i] @ tv for i in idx))
        if match >= sem["section_missing_below"] or relevance < sem["section_relevance_min"]:
            continue
        top = max(idx, key=lambda i: best[i])
        closest = secs["user"][int(arg[top])] if arg is not None else None
        kws = sorted((kw for kw, r in rows.items() if (r.get("comp_evidence") or {}).get("heading") == head),
                     key=lambda kw: -(gap_by_kw.get(kw, {}).get("search_volume") or 0))
        out.append({
            "heading": head,
            "words": int(sum(len(secs["competitor"][i].text.split()) for i in idx)),
            "text": _snippet(secs["competitor"][idx[0]], 220),
            "match": round(match, 3),
            "relevance": round(relevance, 3),
            "closest": {"heading": closest.heading, "text": _snippet(closest, 120),
                        "similarity": round(float(best[top]), 3)} if closest else None,
            "keywords": kws,
            "volume": int(sum(gap_by_kw.get(kw, {}).get("search_volume") or 0 for kw in kws)),
        })
    out.sort(key=lambda m: (-m["volume"], m["match"], -m["words"]))
    return out[: sem["section_max"]]


def _repeats(user_secs: list[Section], su: np.ndarray, sem: dict) -> list[dict]:
    """Pairs of sections on your page, under different headings, that say much the same thing (3c)."""
    if len(su) < 2:
        return []
    sim = su @ su.T
    seen, out = set(), []
    pairs = sorted(((float(sim[i, j]), i, j) for i in range(len(su)) for j in range(i + 1, len(su))
                    if sim[i, j] >= sem["repeat_similarity"]), reverse=True)
    for v, i, j in pairs:
        a, b = user_secs[i], user_secs[j]
        if a.heading == b.heading:
            continue
        key = tuple(sorted((a.heading, b.heading)))
        if key in seen:
            continue
        seen.add(key)
        out.append({"similarity": round(v, 3),
                    "a": {"heading": a.heading, "text": _snippet(a, 120)},
                    "b": {"heading": b.heading, "text": _snippet(b, 120)}})
        if len(out) >= 5:
            break
    return out
