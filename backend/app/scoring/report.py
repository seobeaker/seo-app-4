"""Builds the saved report payload from two analysed pages. Everything the report screen shows comes from
this payload, so a saved run reopens exactly as it was without fetching or calling any API."""
from __future__ import annotations

from ..core.tokenizer import words
from ..analyzers.phrases import keyword_words, related
from . import plain_language as pl
from .scorer import score_page


def _fmt_int(n: int | None) -> str:
    return "-" if n is None else f"{n:,}"


def _yn(v: bool | None) -> str:
    return "n/a" if v is None else "Yes" if v else "No"


def page_view(page: dict, results: dict, rules: dict) -> dict:
    z, m = results["zipf"].findings, results["metrics"].findings
    a, r = pl.alpha_band(z["alpha"], rules), pl.r2_band(z["r2"], rules)
    return {
        "page": page,
        "zipf": {**{k: z[k] for k in ("alpha", "r2", "n_points", "trimmed", "low_sample", "words")},
                 "chart": results["zipf"].chart_data},
        "overused": results["overused"].findings,
        "phrases": results["phrases"].findings,
        "metrics": m,
        "labels": {"alpha": a, "r2": r, "alpha_short": pl.SHORT_ALPHA[a["zone"]], "r2_short": pl.SHORT_R2[r["zone"]]},
    }


def _ratio_text(user_words: int, comp_words: int) -> tuple[str, str]:
    if user_words == 0:
        return "No text", "found on your page"
    r = comp_words / user_words
    if r >= 1.25:
        return f"{r:.1f}x less", "content than the competitor"
    if r <= 0.8:
        return f"{1 / r:.1f}x more", "content than the competitor"
    return "Similar", "amount of content on both pages"


def verdict(u: dict, c: dict, su: dict, sc: dict, keyword: str, rules: dict) -> list[str]:
    out = []
    diff = su["score"] - sc["score"]
    if diff <= -10:
        out.append("Your page is thinner than the page that ranks.")
    elif diff >= 10:
        out.append("On content alone your page scores higher than the page that ranks, so the gap is "
                   "likely elsewhere (links, authority or keyword coverage).")
    else:
        out.append("On content alone the two pages are close.")
    uw, cw = u["metrics"]["words"], c["metrics"]["words"]
    if cw >= 1.25 * max(uw, 1):
        out.append(f"It has {cw / max(uw, 1):.1f}x less text ({_fmt_int(uw)} words against {_fmt_int(cw)}), so it "
                   "has less room to answer the questions people search for.")
    uz = u["labels"]["alpha"]["zone"]
    top_over = [w["word"] for w in u["overused"]["words"][:3]]
    d = u["metrics"]["keyword_density"]
    if d > rules["density"]["ideal_high"]:
        out.append(f'The keyword "{keyword}" makes up {d:.1f}% of the words, which reads as repetition.')
    elif u["metrics"]["keyword_occurrences"] == 0:
        out.append(f'The keyword "{keyword}" does not appear in the main text at all.')
    elif uz == "above" and top_over:
        out.append("It leans on a few words: " + ", ".join(f'"{w}"' for w in top_over) + ".")
    elif uz == "below":
        out.append("Its words are scattered like a list or product grid, with little connected copy.")
    up, cp = u["labels"]["r2"]["percent"], c["labels"]["r2"]["percent"]
    if up is not None and cp is not None and cp - up >= 5 and len(out) < 3:
        out.append(f"Its writing reads less naturally ({up}% against {cp}%).")
    ul, cl = u["phrases"]["long_phrases"], c["phrases"]["long_phrases"]
    if cl > ul * 1.5 and len(out) < 3:
        out.append(f"It covers {ul} long phrases tied to the keyword, against {cl} on the competitor.")
    return out[:3]


def metric_rows(u: dict, c: dict, keyword: str, rules: dict) -> list[dict]:
    um, cm = u["metrics"], c["metrics"]

    def gap(a: float, b: float) -> str:
        return "Gap" if b > 0 and a < 0.6 * b else "OK"

    d = rules["density"]
    dens = um["keyword_density"]
    dens_status = "High" if dens > d["ideal_high"] else "Low" if dens < d["ideal_low"] else "OK"
    missing = [n for n, k in (("title", "in_title"), ("H1", "in_h1"), ("meta", "in_meta")) if um[k] is False]
    blocks_gap = any(cm["blocks"][k] and not um["blocks"][k] for k in um["blocks"])
    labels = {k: v["label"] for k, v in rules["blocks"].items()}

    def blocks(m: dict) -> str:
        have = [labels[k] for k, v in m["blocks"].items() if v]
        return " + ".join(have) if have else "None"

    up, cp = u["labels"]["r2"]["percent"], c["labels"]["r2"]["percent"]
    return [
        {"key": "words", "label": "Words", "user": um["words"], "competitor": cm["words"],
         "meaning": "Main copy after menus, header and footer are removed", "status": gap(um["words"], cm["words"])},
        {"key": "unique", "label": "Unique words", "user": um["unique_words"], "competitor": cm["unique_words"],
         "meaning": "Breadth of vocabulary on the page", "status": gap(um["unique_words"], cm["unique_words"])},
        {"key": "variety", "label": "Word variety", "user": u["labels"]["alpha_short"], "competitor": c["labels"]["alpha_short"],
         "meaning": "Whether a few words dominate the page",
         "status": "OK" if u["labels"]["alpha"]["zone"] == "natural" else "Off"},
        {"key": "natural", "label": "Natural writing score", "user": f"{up}%" if up is not None else "-",
         "competitor": f"{cp}%" if cp is not None else "-", "meaning": "How closely the text matches everyday writing",
         "status": "Low" if u["labels"]["r2"]["zone"] == "unusual" else "OK"},
        {"key": "density", "label": f'"{keyword}" density', "user": f"{dens:.1f}%",
         "competitor": f"{cm['keyword_density']:.1f}%",
         "meaning": f"Over {d['ideal_high']:g}% reads as repetition", "status": dens_status},
        {"key": "long", "label": "Long phrases tied to the keyword", "user": u["phrases"]["long_phrases"],
         "competitor": c["phrases"]["long_phrases"],
         "meaning": f"Different {rules['phrases']['long_phrase_words']}-word phrases that include a keyword word",
         "status": gap(u["phrases"]["long_phrases"], c["phrases"]["long_phrases"])},
        {"key": "subheadings", "label": "Subheadings (H2/H3)", "user": um["subheadings"], "competitor": cm["subheadings"],
         "meaning": "Structure that lets one page answer many questions",
         "status": gap(um["subheadings"], cm["subheadings"])},
        {"key": "ranked", "label": "Keywords ranked", "user": None, "competitor": None,
         "meaning": "From DataForSEO ranked-keywords data", "status": "Phase 2"},
        {"key": "basics", "label": "Keyword in title / H1 / meta",
         "user": f"{_yn(um['in_title'])} / {_yn(um['in_h1'])} / {_yn(um['in_meta'])}",
         "competitor": f"{_yn(cm['in_title'])} / {_yn(cm['in_h1'])} / {_yn(cm['in_meta'])}",
         "meaning": "Basic on-page signals", "status": ("Fix " + ", ".join(missing)) if missing else "OK"},
        {"key": "blocks", "label": "FAQ and size guide blocks", "user": blocks(um), "competitor": blocks(cm),
         "meaning": "Answers common buying questions on the page", "status": "Gap" if blocks_gap else "OK"},
    ]


def phrases_reading(u: dict, c: dict, user_text: str, keyword: str) -> str:
    kw = keyword_words(keyword)
    ut, ct = u["phrases"]["top"], c["phrases"]["top"]
    if not ut and not ct:
        return "Neither page repeats any phrase often enough to stand out."
    norm_user = " " + " ".join(words(user_text, min_length=1)) + " "
    missing = [p["phrase"] for p in ct if f" {p['phrase']} " not in norm_user][:3]
    u_kw = sum(1 for p in ut if related(p["phrase"], kw))
    c_kw = sum(1 for p in ct if related(p["phrase"], kw))
    parts = []
    if ut and u_kw >= len(ut) / 2 and c_kw < len(ct) / 2:
        parts.append("Most of your top phrases are versions of the keyword, while the competitor spends its "
                     "words on related topics.")
    elif ut and u_kw >= len(ut) / 2:
        parts.append("Both pages spend many of their words on the keyword itself.")
    else:
        parts.append("Your page's top phrases show what it talks about most.")
    if missing:
        parts.append("The competitor repeats " + ", ".join(f'"{m}"' for m in missing) +
                     ", which your page never mentions.")
    return " ".join(parts)


def overused_line(u: dict, c: dict) -> str:
    if u["overused"].get("method") == "other_page":
        nc = c["overused"]["total"]
        if not nc:
            return "Measured the other way round, the competitor has no word it uses far more than your page does."
        top = ", ".join(f'"{w["word"]}" ({w["multiple"]}x)' for w in c["overused"]["words"][:3])
        return f"Measured the other way round, the competitor leans on {top} more than your page does."
    nu, nc = u["overused"]["total"], c["overused"]["total"]
    if nc == 0:
        return "The competitor has no words above the over-use line." if nu else \
            "Neither page has words above the over-use line."
    top = ", ".join(f'"{w["word"]}" ({w["multiple"]}x)' for w in c["overused"]["words"][:3])
    return f"The competitor has {nc} word{'s' if nc != 1 else ''} above the line: {top}."


def build_report(inputs: dict, pages: dict, results: dict, rules: dict, created_at: str) -> dict:
    u = page_view(pages["user"].to_dict(), results["user"], rules)
    c = page_view(pages["competitor"].to_dict(), results["competitor"], rules)
    for v, p in ((u, pages["user"]), (c, pages["competitor"])):
        v["page"].pop("text", None)
        v["page"]["word_preview"] = p.text[:600]
    su = score_page({"zipf": u["zipf"], "metrics": u["metrics"]}, {"zipf": c["zipf"], "metrics": c["metrics"]}, rules)
    sc = score_page({"zipf": c["zipf"], "metrics": c["metrics"]}, {"zipf": u["zipf"], "metrics": u["metrics"]}, rules)
    kw = inputs["keyword"]
    big, small = _ratio_text(u["metrics"]["words"], c["metrics"]["words"])
    stats = [
        {"value": big, "label": small},
        {"value": f"{u['phrases']['long_phrases']} vs {c['phrases']['long_phrases']}",
         "label": "long phrases tied to the keyword"},
        {"value": f"{_fmt_int(u['metrics']['unique_words'])} vs {_fmt_int(c['metrics']['unique_words'])}",
         "label": "different words used"},
    ]
    warnings = []
    for role, v in (("Your page", u), ("Competitor", c)):
        if v["zipf"]["low_sample"]:
            warnings.append(f"{role} is short (under {rules['zipf']['low_sample_words']} words): treat these results as rough.")
        if v["metrics"]["maybe_not_english"]:
            warnings.append(f"{role} may not be in English, so the word checks may not apply.")
        warnings += [f"{role}: {w}" for w in v["page"].get("warnings", [])]
    mu, mc = pages["user"].fetch_method, pages["competitor"].fetch_method
    if mu != mc:
        names = {"http": "a normal fetch", "dataforseo": "the DataForSEO page fetch", "paste": "pasted text"}
        warnings.append(f"The two pages were read different ways (your page by {names.get(mu, mu)}, the competitor by "
                        f"{names.get(mc, mc)}), so word counts and phrases may not line up exactly. Check "
                        "\"View the text the app read\" at the bottom of the report.")
    return {
        "version": 1,
        "created_at": created_at,
        "inputs": inputs,
        "pages": {"user": u, "competitor": c},
        "scores": {"user": su, "competitor": sc},
        "verdict": verdict(u, c, su, sc, kw, rules),
        "stats": stats,
        "metrics_table": metric_rows(u, c, kw, rules),
        "phrases_reading": phrases_reading(u, c, pages["user"].text, kw),
        "overused_line": overused_line(u, c),
        "warnings": warnings,
        "keyword_data": {"available": False, "note": "Keyword gaps, phrase-length mix and actions arrive in Phase 2."},
        "thresholds": {"alpha": rules["labels"]["alpha"], "r2": rules["labels"]["r2"], "density": rules["density"],
                       "overused": rules["overused"], "zipf": rules["zipf"]},
        "sentences": {"alpha": pl.ALPHA_SENTENCE, "r2": pl.R2_SENTENCE},
        "sources": ["Page fetch"] + (["DataForSEO page fetch"] if "dataforseo" in
                                     {pages["user"].fetch_method, pages["competitor"].fetch_method} else []),
    }
