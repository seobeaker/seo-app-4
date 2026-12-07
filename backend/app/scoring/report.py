"""Builds the saved report payload from two analysed pages. Everything the report screen shows comes from
this payload, so a saved run reopens exactly as it was without fetching or calling any API."""
from __future__ import annotations

from ..core.tokenizer import words
from ..analyzers import gaps as gp
from ..analyzers.phrases import keyword_words, related
from .actions import build_actions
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
        "bank": z["bank"],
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

SCORE_WORD_FALLBACK = "Needs work"


def score_word(score: float, rules: dict) -> str:
    for word, minimum in sorted(rules["score_words"].items(), key=lambda kv: -kv[1]):
        if score >= minimum:
            return word
    return SCORE_WORD_FALLBACK


def compare(a: float, b: float, rules: dict) -> str:
    """Ahead / On par / Behind for counts where more is better (words, subheadings, phrases)."""
    wb = rules["word_bank"]
    if b <= 0:
        return "Ahead" if a > 0 else "On par"
    r = a / b
    return "Ahead" if r >= wb["ahead_ratio"] else "Behind" if r < wb["behind_ratio"] else "On par"


def natural_status(u: dict, c: dict, rules: dict) -> str:
    up, cp = u["labels"]["r2"]["percent"], c["labels"]["r2"]["percent"]
    if up is None or cp is None:
        return "On par"
    pts = rules["word_bank"]["natural_points"]
    if u["labels"]["r2"]["zone"] == "unusual" and c["labels"]["r2"]["zone"] != "unusual":
        return "Behind"
    return "Behind" if cp - up >= pts else "Ahead" if up - cp >= pts else "On par"


def _quote_list(ws: list[str]) -> str:
    q = [f'"{w}"' for w in ws]
    return q[0] if len(q) == 1 else ", ".join(q[:-1]) + " and " + q[-1]


def variety_status(uz: str | None, cz: str | None) -> str:
    if uz == "natural" and cz not in ("natural", None):
        return "Ahead"
    if uz not in ("natural", None) and cz == "natural":
        return "Behind"
    return "On par"


def checks(u: dict, c: dict, rules: dict) -> list[dict]:
    """The four plain check cards on the verdict: Length, Repetition, Reads naturally, Word variety.
    Each has a status (ahead / par / behind), both numbers and one thing to do."""
    wb = rules["word_bank"]
    um, cm = u["metrics"], c["metrics"]
    out = []

    st = compare(um["words"], cm["words"], rules)
    do = {"Ahead": ("Keep it.", "Length isn't your problem."),
          "On par": ("Fine.", "Both pages are a similar length."),
          "Behind": ("Do:", f"add about {_fmt_int(cm['words'] - um['words'])} words of useful detail, the kind "
                            "of thing the page that ranks covers and yours doesn't.")}[st]
    out.append({"key": "length", "title": "Length", "status": st,
                "user": {"value": _fmt_int(um["words"]), "caption": "words, you"},
                "competitor": {"value": _fmt_int(cm["words"]), "caption": "words, competitor"},
                "do": {"lead": do[0], "text": do[1]}})

    ut, ct = u["bank"]["top_share"], c["bank"]["top_share"]
    pts = wb["repetition_points"]
    st = "Behind" if ut - ct >= pts else "Ahead" if ct - ut >= pts else "On par"
    if st == "Behind":
        mine = [w["word"] for w in u["overused"]["words"][:2]] or [w["word"] for w in u["bank"]["top_words"][:2]]
        theirs = [w["word"] for w in c["overused"]["words"][:3]]
        text = (f"swap some {_quote_list(mine)} mentions for " if mine else "use your most repeated words less, and use ") + \
            (f"words the page that ranks uses, such as {_quote_list(theirs)}." if theirs else
             "words that describe details, uses and who it's for.")
        do = ("Do:", text)
    else:
        do = {"Ahead": ("Good.", "Your page repeats itself less than the competitor."),
              "On par": ("Fine.", "Both pages lean on their top words about as much.")}[st]
    out.append({"key": "repetition", "title": "Repetition", "status": st,
                "user": {"value": f"{ut}%", "caption": f"of your page is {wb['top_words']} words"},
                "competitor": {"value": f"{ct}%", "caption": "competitor"},
                "do": {"lead": do[0], "text": do[1]}})

    up, cp = u["labels"]["r2"]["percent"], c["labels"]["r2"]["percent"]
    st = natural_status(u, c, rules)
    if st == "Behind":
        do = ("Do:", "write connected sentences about what you sell, instead of lists of names and labels.")
    elif st == "Ahead":
        do = ("Good.", "Yours reads more naturally.")
    elif u["labels"]["r2"]["zone"] == "natural" and c["labels"]["r2"]["zone"] == "natural":
        do = ("Fine.", "Both read like normal writing.")
    else:
        do = ("Close.", "Both pages read about the same.")
    out.append({"key": "natural", "title": "Reads naturally", "status": st,
                "user": {"value": "-" if up is None else f"{up}%", "caption": "you"},
                "competitor": {"value": "-" if cp is None else f"{cp}%", "caption": "competitor"},
                "do": {"lead": do[0], "text": do[1]}})

    ua, ca = u["zipf"]["alpha"], c["zipf"]["alpha"]
    uz, cz = u["labels"]["alpha"]["zone"], c["labels"]["alpha"]["zone"]
    st = variety_status(uz, cz)
    if uz == "below":
        do = ("Do:", "add a few connected paragraphs, so the page isn't just a list of product names.")
    elif uz == "above":
        do = ("Do:", "use your most repeated words less (see Repetition).")
    elif uz == "natural":
        do = ("Good.", "Your page has a natural mix of words.") if st == "Ahead" else ("Fine.", "Both pages have a natural mix of words.")
    else:
        do = ("Note:", "there isn't enough text on your page to tell.")
    lim = rules["labels"]["alpha"]
    out.append({"key": "variety", "title": "Word variety", "status": st,
                "user": {"value": "-" if ua is None else f"{ua:.2f}", "caption": f"you · {u['labels']['alpha_short']}"},
                "competitor": {"value": "-" if ca is None else f"{ca:.2f}", "caption": f"competitor · {c['labels']['alpha_short']}"},
                "do": {"lead": do[0], "text": do[1]},
                "scale": {"user": ua, "competitor": ca, "low": lim["low"], "high": lim["high"], "min": 0.4, "max": 1.6},
                "rough": bool(u["zipf"]["low_sample"] or c["zipf"]["low_sample"] or uz == "below")})
    return out


def headline(u: dict, c: dict, cards: list[dict], rules: dict, gaps_info: dict | None = None) -> list[dict]:
    """The verdict as one plain sentence, in parts so the screen can highlight the main problem:
    [{"text": ..., "em": bool}]."""
    st = {k["key"]: k["status"] for k in cards}
    um, cm = u["metrics"], c["metrics"]
    clauses: list[tuple[str, str]] = []  # (highlighted part, rest)
    if st["length"] == "Behind":
        clauses.append(("has less to say", f" ({_fmt_int(um['words'])} words against {_fmt_int(cm['words'])})"))
    if gaps_info and gaps_info["count"]:
        clauses.append((f"misses {gaps_info['count']:,} searches the competitor ranks for",
                        f" ({gaps_info['volume']:,} a month)"))
    if st["repetition"] == "Behind":
        clauses.append(("repeats the same few words", " more than the page that ranks"))
    if st["natural"] == "Behind":
        up, cp = u["labels"]["r2"]["percent"], c["labels"]["r2"]["percent"]
        clauses.append(("reads less naturally", f" ({up}% against {cp}%)"))
    if st["variety"] == "Behind":
        if u["labels"]["alpha"]["zone"] == "below":
            clauses.append(("reads like a scattered list", " rather than connected writing"))
        elif st["repetition"] != "Behind":
            clauses.append(("leans on a few words a lot", ""))
    if not clauses:
        return [{"text": "Your page is level with or ahead of the page that ranks on every check below, so "
                         "the gap is likely elsewhere, such as links or site strength.",
                 "em": False}]
    if st["length"] == "Ahead":
        lead = "Your page has plenty of words, but it "
    elif st["length"] == "On par":
        lead = "Your page is about as long as the page that ranks, but it "
    else:
        lead = "Your page "
    parts = [{"text": lead, "em": False}]
    for i, (em, rest) in enumerate(clauses):
        if i:
            parts.append({"text": ", and it " if i == len(clauses) - 1 else ", it ", "em": False})
        parts.append({"text": em, "em": i == 0})
        parts.append({"text": rest, "em": False})
    parts.append({"text": ".", "em": False})
    return parts


NOTHING = "Nothing to do."


def metric_rows(u: dict, c: dict, keyword: str, rules: dict, kw: dict | None = None) -> list[dict]:
    """The one comparison table, in three groups (length, reading, keyword), each row with a status from one
    vocabulary (Ahead / On par / Behind / Quick fix, or Not available) and one thing to do."""
    um, cm = u["metrics"], c["metrics"]

    def gap(a: float, b: float) -> str:
        return compare(a, b, rules)

    d = rules["density"]
    dens = um["keyword_density"]
    missing = [n for n, k in (("title", "in_title"), ("main heading", "in_h1"), ("meta description", "in_meta"))
               if um[k] is False]
    cards = {k["key"]: k for k in checks(u, c, rules)}

    def card_do(key: str) -> str:
        k = cards[key]
        if k["do"]["lead"] in ("Do:", "Note:"):
            t = k["do"]["text"]
            return t[0].upper() + t[1:]
        return NOTHING

    words_st = gap(um["words"], cm["words"])
    rows = [
        {"group": "length", "key": "words", "label": "Words on the page", "user": um["words"], "competitor": cm["words"],
         "meaning": "Main copy after menus, header and footer are removed", "status": words_st,
         "do": (f"Add about {_fmt_int(cm['words'] - um['words'])} words of useful detail: the things the competitor "
                "covers and you don't (see Keyword gaps)." if words_st == "Behind" else NOTHING)},
        {"group": "length", "key": "unique", "label": "Unique words", "user": um["unique_words"],
         "competitor": cm["unique_words"], "meaning": "Breadth of vocabulary on the page",
         "status": gap(um["unique_words"], cm["unique_words"])},
        {"group": "length", "key": "subheadings", "label": "Subheadings (H2/H3)", "user": um["subheadings"],
         "competitor": cm["subheadings"], "meaning": "Structure that lets one page answer many questions",
         "status": gap(um["subheadings"], cm["subheadings"])},
        {"group": "length", "key": "long", "label": "Long phrases tied to the keyword", "user": u["phrases"]["long_phrases"],
         "competitor": c["phrases"]["long_phrases"],
         "meaning": f"Different {rules['phrases']['long_phrase_words']}-word phrases that include a keyword word",
         "status": gap(u["phrases"]["long_phrases"], c["phrases"]["long_phrases"])},
    ]
    rows[1]["do"] = ("Comes with the extra words above. No separate fix." if rows[1]["status"] == "Behind" and
                     words_st == "Behind" else "Use more specific words: details, uses and who it suits."
                     if rows[1]["status"] == "Behind" else NOTHING)
    rows[2]["do"] = "Split the page into sections, one per question a searcher has." if rows[2]["status"] == "Behind" else NOTHING
    rows[3]["do"] = "Answer more specific questions around the keyword." if rows[3]["status"] == "Behind" else NOTHING

    ua, ca = u["zipf"]["alpha"], c["zipf"]["alpha"]
    lim = rules["labels"]["alpha"]
    up, cp = u["labels"]["r2"]["percent"], c["labels"]["r2"]["percent"]
    ut, ct = u["bank"]["top_share"], c["bank"]["top_share"]
    rough = " Short pages and product grids often score low here, so treat it as rough." if cards["variety"].get("rough") else ""
    rows += [
        {"group": "reading", "key": "variety", "label": "Word variety",
         "user": "-" if ua is None else f"{ua:.2f}", "competitor": "-" if ca is None else f"{ca:.2f}",
         "meaning": f"Whether a few words dominate the page. Closer to 1 is more natural: below {lim['low']} reads like a "
                    f"list, above {lim['high']} repeats a few words a lot. You: {u['labels']['alpha_short']}, "
                    f"competitor: {c['labels']['alpha_short']}.{rough}",
         "status": cards["variety"]["status"], "do": card_do("variety")},
        {"group": "reading", "key": "natural", "label": "Reads naturally",
         "user": f"{up}%" if up is not None else "-", "competitor": f"{cp}%" if cp is not None else "-",
         "meaning": "How closely the text matches everyday writing (natural writing score)",
         "status": cards["natural"]["status"], "do": card_do("natural")},
        {"group": "reading", "key": "repetition", "label": f"Repetition (top {rules['word_bank']['top_words']} words)",
         "user": f"{ut}%", "competitor": f"{ct}%",
         "meaning": f"Share of the page taken up by its {rules['word_bank']['top_words']} most used words",
         "status": cards["repetition"]["status"], "do": card_do("repetition")},
    ]

    dens_st = "Quick fix" if dens > d["ideal_high"] or dens < d["ideal_low"] else "On par"
    rows.append({"group": "keyword", "key": "density", "label": f'"{keyword}" share of words', "user": f"{dens:.1f}%",
                 "competitor": f"{cm['keyword_density']:.1f}%",
                 "meaning": f"How often the exact keyword appears. Over {d['ideal_high']:g}% reads as repetition",
                 "status": dens_st,
                 "do": (f"Use it less: over {d['ideal_high']:g}% reads as repetition." if dens > d["ideal_high"] else
                        f"Use the keyword a few times in the copy (well under {d['ideal_high']:g}%)."
                        if dens < d["ideal_low"] else NOTHING)})
    c_missing = sum(1 for k in ("in_title", "in_h1", "in_meta") if cm[k] is False)
    rows.append({"group": "keyword", "key": "basics", "label": "Keyword in title / H1 / meta",
                 "user": f"{_yn(um['in_title'])} / {_yn(um['in_h1'])} / {_yn(um['in_meta'])}",
                 "competitor": f"{_yn(cm['in_title'])} / {_yn(cm['in_h1'])} / {_yn(cm['in_meta'])}",
                 "meaning": "Basic on-page signals",
                 "status": "Quick fix" if missing else "Ahead" if c_missing else "On par",
                 "do": ("Quick fix: put it in the " + _join_and(missing) + ".") if missing else NOTHING})
    if kw and kw.get("available"):
        st = gap(kw["ranked"]["user"], kw["ranked"]["competitor"])
        gaps_n = kw.get("gap_total") or 0
        rows.append({"group": "keyword", "key": "ranked", "label": "Keywords the page ranks for",
                     "user": kw["ranked"]["user"], "competitor": kw["ranked"]["competitor"],
                     "meaning": "Google searches (top 100) where each page shows, from DataForSEO", "status": st,
                     "do": (f"See Keyword gaps below: {_fmt_int(gaps_n)} searches the competitor ranks for and you don't." if gaps_n
                            else "See Keyword gaps below.") if st == "Behind" else NOTHING})
    else:
        rows.append({"group": "keyword", "key": "ranked", "label": "Keywords the page ranks for", "user": None,
                     "competitor": None, "meaning": (kw or {}).get("note") or "From DataForSEO ranked-keywords data",
                     "status": "Not available", "do": "Run the audit with keyword data to see this."})
    return rows


def _join_and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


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


def keyword_section(kw_in: dict | None, pages: dict, rules: dict,
                    semantic: dict | None = None) -> tuple[dict, list[dict], dict | None]:
    """Keyword payload, the gap rows, and coverage. kw_in: {"available", "user", "competitor" (rows), "fetched_at",
    "cost", "note"} from the service, or None when keyword data wasn't requested. semantic: the meaning-matching
    result (analyzers/semantic.py) or {"available": False, "note"}; when available its labels replace word matching
    in the coverage points and its fields are added to each gap row."""
    if not kw_in or not kw_in.get("available"):
        note = (kw_in or {}).get("note") or "Keyword data was not pulled for this audit."
        return {"available": False, "note": note}, [], None
    ur, cr = kw_in["user"], kw_in["competitor"]
    copies = {"user": gp.Copy(pages["user"].text), "competitor": gp.Copy(pages["competitor"].text)}
    gaps = gp.find_gaps(ur, cr, copies["user"], rules)
    cov = gp.coverage(ur, cr, copies, rules)
    sem_block: dict = {"available": False, "note": (semantic or {}).get("note") or "Meaning matching was not run."}
    if semantic and semantic.get("available"):
        for g in gaps:
            extra = semantic["rows"].get(g["keyword"])
            if extra:
                g.update(extra)
        cov = {**semantic["coverage"], "words": cov}
        sem_block = {kk: v for kk, v in semantic.items() if kk != "rows"}
    tabs = gp.tab_summary(gaps, rules)
    data = {
        "available": True,
        "fetched_at": kw_in.get("fetched_at"),
        "cost": kw_in.get("cost", 0.0),
        "weak_rank": rules["keywords"]["weak_rank"],
        "ranked": {"user": len(ur), "competitor": len(cr)},
        "ranked_volume": {"user": sum(r.get("search_volume") or 0 for r in ur),
                          "competitor": sum(r.get("search_volume") or 0 for r in cr)},
        "mix": {"user": gp.length_mix(ur, rules), "competitor": gp.length_mix(cr, rules)},
        "tabs": tabs,
        "gaps": gaps[: rules["keywords"]["table_rows"]],
        "gap_total": len(gaps),
        "coverage": cov,
        "semantic": sem_block,
        "top_ranked": {"user": ur[:10], "competitor": cr[:10]},
    }
    return data, gaps, cov


def build_report(inputs: dict, pages: dict, results: dict, rules: dict, created_at: str,
                 keywords: dict | None = None, semantic: dict | None = None) -> dict:
    u = page_view(pages["user"].to_dict(), results["user"], rules)
    c = page_view(pages["competitor"].to_dict(), results["competitor"], rules)
    for v, p in ((u, pages["user"]), (c, pages["competitor"])):
        v["page"].pop("text", None)
        v["page"]["word_preview"] = p.text[:600]
    kw_data, gaps, cov = keyword_section(keywords, pages, rules, semantic)
    sem = kw_data.get("semantic") or {}
    su = score_page({"zipf": u["zipf"], "metrics": u["metrics"]}, {"zipf": c["zipf"], "metrics": c["metrics"]}, rules,
                    coverage=cov["user"] if cov else None)
    sc = score_page({"zipf": c["zipf"], "metrics": c["metrics"]}, {"zipf": u["zipf"], "metrics": u["metrics"]}, rules,
                    coverage=cov["competitor"] if cov else None)
    kw = inputs["keyword"]
    cards = checks(u, c, rules)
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
        "version": 4,
        "created_at": created_at,
        "inputs": inputs,
        "pages": {"user": u, "competitor": c},
        "scores": {"user": su, "competitor": sc},
        "verdict": verdict(u, c, su, sc, kw, rules),
        "headline": headline(u, c, cards, rules,
                             kw_data["tabs"]["all"] if kw_data["available"] else None),
        "checks": cards,
        "score_words": {"user": score_word(su["score"], rules), "competitor": score_word(sc["score"], rules)},
        "stats": stats,
        "metrics_table": metric_rows(u, c, kw, rules, kw_data),
        "actions": build_actions(u, c, gaps, kw, rules, sem.get("clusters") if sem.get("available") else None,
                                 sem.get("missing_sections") if sem.get("available") else None),
        "phrases_reading": phrases_reading(u, c, pages["user"].text, kw),
        "overused_line": overused_line(u, c),
        "warnings": warnings,
        "keyword_data": kw_data,
        "thresholds": {"alpha": rules["labels"]["alpha"], "r2": rules["labels"]["r2"], "density": rules["density"],
                       "overused": rules["overused"], "zipf": rules["zipf"],
                       "word_bank": rules["word_bank"]},
        "sentences": {"alpha": pl.ALPHA_SENTENCE, "r2": pl.R2_SENTENCE},
        "sources": ["Page fetch"] + (["DataForSEO page fetch"] if "dataforseo" in
                                     {pages["user"].fetch_method, pages["competitor"].fetch_method} else [])
                   + (["DataForSEO Labs ranked keywords"] if kw_data["available"] else [])
                   + ([f"Meaning matching: {sem['model']} (thresholds "
                       f"{'provisional' if sem.get('provisional') else 'calibrated'})"] if sem.get("available") else []),
    }
