"""Recommended actions, by deterministic rules (no AI). Every number and keyword comes from the report data.

- With meaning matching (Phase 3), each topic cluster with a gap becomes one action, ranked by its gap score, with
  the competitor's own heading for that topic as the suggested section heading. Topics that don't fit the page's
  purpose ("Better on another page") are listed together in one Low note instead. Competitor sections with no close
  match on your page add up to max_section_actions "Add a section like ..." actions (Medium).
- Without it, gap keywords are grouped by the distinctive word they share (a word that isn't part of the target keyword or a
  common word). Each group becomes one "Cover ..." action, ranked by monthly searches / average difficulty.
- Fixed rules: thin copy, keyword over-use, keyword missing from the title, H1 or meta description.
- Priority: the top third of group actions by value are High, the next third Medium, the rest Low. Quick fixes
  (title, H1, meta) are boosted.
"""
from __future__ import annotations

from collections import defaultdict

from ..core.tokenizer import stopwords, words


def _fmt(n: int | float | None) -> str:
    return "-" if n is None else f"{round(n):,}"


def _quote(ws: list[str]) -> str:
    q = [f'"{w}"' for w in ws]
    return q[0] if len(q) == 1 else ", ".join(q[:-1]) + " and " + q[-1]


def cluster_gaps(gaps: list[dict], keyword: str) -> list[dict]:
    """Greedy grouping: pick the distinctive word with the most searches, take every gap that contains it, repeat."""
    sw = stopwords()
    base = set(words(keyword, min_length=1))

    def distinct(kw: str) -> set[str]:
        return {w for w in words(kw, min_length=2) if w not in sw and w not in base and not w.isdigit()}

    left = [g for g in gaps]
    clusters = []
    while left:
        weight: dict[str, int] = defaultdict(int)
        for g in left:
            for w in distinct(g["keyword"]):
                weight[w] += max(g["search_volume"] or 0, 1)
        if not weight:
            break
        word = max(weight.items(), key=lambda kv: (kv[1], kv[0]))[0]
        members = [g for g in left if word in distinct(g["keyword"])]
        left = [g for g in left if g not in members]
        clusters.append({"word": word, "keywords": members})
    if left:
        clusters.append({"word": None, "keywords": left})  # versions of the target keyword itself
    return clusters


def _cluster_action(c: dict, keyword: str) -> dict:
    ks = c["keywords"]
    vol = sum(g["search_volume"] or 0 for g in ks)
    diffs = [g["difficulty"] for g in ks if g["difficulty"] is not None]
    avg = sum(diffs) / len(diffs) if diffs else 50
    top = [g["keyword"] for g in ks[:3]]
    drange = f"difficulty {min(diffs)} to {max(diffs)}" if diffs and min(diffs) != max(diffs) else \
        f"difficulty {diffs[0]}" if diffs else "difficulty not known"
    absent = sum(1 for g in ks if g["in_copy"] != "yes")
    one = len(ks) == 1
    if one:
        title = f'Cover "{ks[0]["keyword"]}"'
    else:
        title = f'Cover "{c["word"]}" searches' if c["word"] else f'Cover more versions of "{keyword}"'
    more = f" and {len(ks) - 3} more" if len(ks) > 3 else ""
    if absent == 0:
        tail = ("Your copy already uses it, but the page doesn't rank for it yet: give it its own heading."
                if one else "Your copy already uses them, but the page doesn't rank for them yet: give them their own "
                            "section or heading.")
    elif one:
        tail = "Your copy doesn't use this phrase yet. Add a section or paragraph that answers it."
    else:
        tail = (f"{absent} of these {'is' if absent == 1 else 'are'} not in your copy word for word. "
                "Add a section that answers them.")
    detail = f"The competitor ranks for {_quote(top)}{more} ({_fmt(vol)} searches a month, {drange}). {tail}"
    return {"kind": "cluster", "title": title, "detail": detail, "keywords": [g["keyword"] for g in ks],
            "volume": vol, "difficulty": round(avg) if diffs else None, "value": vol / max(avg, 10)}


def _topic_action(t: dict) -> dict:
    """One action for a meaning-based topic cluster (analyzers/semantic.py)."""
    ks = t["keywords"]
    one = len(ks) == 1
    top = t["primary_keywords"][:3]
    more = f" and {len(t['primary_keywords']) - 3} more" if len(t["primary_keywords"]) > 3 else ""
    d = t["difficulty"]
    drange = "difficulty not known" if not d else f"difficulty {d[0]}" if d[0] == d[1] else f"difficulty {d[0]} to {d[1]}"
    head = t["suggested_heading"]
    if t["status"] == "missing":
        title = f'Answer "{ks[0]}" on the page' if one else f'Add a section: "{head}"'
        yours = "Your page has nothing close."
    else:
        where = f'"{t["your_section"]}"' if t["your_section"] else "your copy"
        title = f'Expand {where} to cover "{t["label"]}"'
        yours = f"Your page only touches on it in {where}."
    theirs = (f'The competitor covers it under "{head}"' if t["heading_from_competitor"]
              else "The competitor's page covers it")
    detail = (f"{theirs}: {_quote(top)}{more} ({_fmt(t['volume'])} searches a month, {drange}). {yours} "
              f"Coverage {t['user_coverage']} against {t['competitor_coverage']} for the competitor; "
              f"gap score {t['gap_score']}.")
    return {"kind": "cluster", "title": title, "detail": detail, "keywords": ks, "volume": t["volume"],
            "difficulty": round(sum(d) / 2) if d else None, "value": t["gap_score"], "topic": t["id"],
            "heading": head if t["status"] == "missing" and not one else None, "gap_score": t["gap_score"]}


def _section_action(m: dict) -> dict:
    """One action for a competitor section with no close match on your page (3c)."""
    kws = m["keywords"]
    searches = (f" It holds {_quote(kws[:3])}{' and more' if len(kws) > 3 else ''} "
                f"({_fmt(m['volume'])} searches a month).") if kws else ""
    closest = (f' The closest thing on your page is "{m["closest"]["heading"]}" (match {m["closest"]["similarity"]}).'
               if m.get("closest") and m["closest"].get("heading") else " Nothing on your page is close.")
    return {"kind": "section", "title": f'Add a section like the competitor\'s "{m["heading"]}"',
            "detail": f"The competitor spends about {m['words']:,} words on this.{searches}{closest}",
            "keywords": kws, "volume": m["volume"] or None, "difficulty": None, "heading": m["heading"],
            "priority": "Medium"}


def _elsewhere_action(ts: list[dict]) -> dict:
    """Topics the competitor ranks for that don't fit your page's purpose (3d): a note, not a to-do for this page."""
    labels = [t["label"] for t in ts]
    return {"kind": "elsewhere", "priority": "Low",
            "title": "Better on another page: " + _quote(labels[:3]) + (" and more" if len(labels) > 3 else ""),
            "detail": "The competitor ranks for these, but they sit far from what your page is about (its title, "
                      "main heading and keyword). Cover them on another page and link to it, rather than adding "
                      "them here.",
            "keywords": [k for t in ts for k in t["keywords"]], "volume": sum(t["volume"] for t in ts) or None,
            "difficulty": None, "topics": [t["id"] for t in ts]}


def build_actions(u: dict, c: dict, gaps: list[dict], keyword: str, rules: dict,
                  topics: list[dict] | None = None, sections: list[dict] | None = None) -> list[dict]:
    """u / c: page views (metrics). gaps: from find_gaps (may be empty when keyword data isn't available).
    topics: meaning-based clusters when meaning matching ran; otherwise gaps are grouped by shared words.
    sections: competitor sections with no close match on your page (meaning matching only)."""
    a = rules["actions"]
    out: list[dict] = []
    later: list[dict] = []
    if topics is not None:
        open_ = [t for t in topics
                 if t["status"] != "covered" and t["gap_score"] > 0 and t["volume"] >= a["min_cluster_volume"]]
        elsewhere = [t for t in open_ if t.get("better_elsewhere")]
        acts = [_topic_action(t) for t in open_ if not t.get("better_elsewhere")]
        acts = sorted(acts, key=lambda x: (-x["value"], -(x["volume"] or 0)))[: a["max_cluster_actions"]]
        if elsewhere:
            later.append(_elsewhere_action(sorted(elsewhere, key=lambda t: -t["gap_score"])))
        chosen = {x["topic"] for x in acts}
        taken = {(t["suggested_heading"] or "").lower() for t in open_ if t["id"] in chosen}
        for m in sections or []:
            if len([x for x in later if x["kind"] == "section"]) >= a.get("max_section_actions", 3):
                break
            if m["heading"].lower() not in taken:
                later.append(_section_action(m))
    else:
        clusters = [cl for cl in cluster_gaps(gaps, keyword)
                    if sum(g["search_volume"] or 0 for g in cl["keywords"]) >= a["min_cluster_volume"]]
        acts = sorted((_cluster_action(cl, keyword) for cl in clusters), key=lambda x: -x["value"])[: a["max_cluster_actions"]]
    n = len(acts)
    for i, act in enumerate(acts):
        act["priority"] = "High" if i < max(1, round(n / 3)) else "Medium" if i < max(2, round(2 * n / 3)) else "Low"
    out += acts + later

    um, cm = u["metrics"], c["metrics"]
    if cm["words"] and um["words"] < a["expand_below"] * cm["words"]:
        target = int(round(cm["words"] * 0.8, -1))
        out.append({"kind": "length", "priority": "High", "title": f"Expand the copy toward about {target:,} words",
                    "detail": f"Your page has {um['words']:,} words against {cm['words']:,} on the page that ranks. "
                              "Use the extra words for the gap searches above, not for repeating the keyword.",
                    "keywords": [], "volume": None, "difficulty": None})
    if um["keyword_density"] > rules["density"]["ideal_high"]:
        out.append({"kind": "density", "priority": "Medium", "title": f'Use "{keyword}" less often',
                    "detail": f'"{keyword}" makes up {um["keyword_density"]:.1f}% of your words (over '
                              f'{rules["density"]["ideal_high"]:g}% reads as repetition). Rewrite repeated sales '
                              "phrases with details: what it is, what it's for and who it suits.",
                    "keywords": [keyword], "volume": None, "difficulty": None})
    for field, label, prio, how in (("in_title", "page title", "High", "Put it near the start of the title."),
                                    ("in_h1", "main heading (H1)", "High", "Use it in the main heading."),
                                    ("in_meta", "meta description", "Medium",
                                     "Write a meta description of about 150 characters that uses it once.")):
        if um.get(field) is False:
            out.append({"kind": "basics", "priority": prio, "title": f'Add "{keyword}" to the {label}',
                        "detail": f"Quick fix. {how}", "keywords": [keyword], "volume": None, "difficulty": None})
    order = {"High": 0, "Medium": 1, "Low": 2}
    out.sort(key=lambda x: order[x["priority"]])
    for i, act in enumerate(out, start=1):
        act["id"] = i
        act.pop("value", None)
    return out
