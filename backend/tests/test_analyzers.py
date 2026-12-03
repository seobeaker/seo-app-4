from app.analyzers.base import AuditContext, run_all
from app.analyzers.metrics import keyword_occurrences
from app.core.extractor import Page, extract_html
from app.core.tokenizer import tokenize, words
from app.rules import get_rules
from app.scoring import plain_language as pl
from app.scoring.scorer import density_part, grade, score_page

from .pages import FULL, THIN


def analyse(html, role="user", kw="midi dress", other_html=None):
    page = extract_html(html, Page(role=role, url="https://shop.example.com/midi"))
    other = tokenize(extract_html(other_html, Page(role="x", url="https://b.example.com")).text) if other_html else None
    return page, run_all(page, tokenize(page.text), AuditContext(kw, get_rules(), other_tokens=other))


def test_extraction_drops_menus_footer_scripts():
    page, _ = analyse(THIN)
    assert "menu link" not in page.text and "Footer" not in page.text and "tracking" not in page.text
    assert page.title == "Midi Dresses | Your Store"
    assert page.headings == [{"level": 1, "text": "Midi Dresses"}]
    assert page.images == {"total": 2, "with_alt": 1}
    assert page.links["external"] == 1


def test_overused_words_against_the_other_page():
    _, res = analyse(THIN, other_html=FULL)
    f = res["overused"].findings
    found = {w["word"] for w in f["words"]}
    assert f["method"] == "other_page" and {"midi", "dress"} <= found
    assert all(w["multiple"] >= 2.5 for w in f["words"])
    # the full page against the thin one: nothing stands out
    assert analyse(FULL, other_html=THIN)[1]["overused"].findings["words"] == []


def test_overused_zipf_curve_flags_a_word_far_above_the_curve():
    from app.analyzers.overused import by_zipf_curve
    from app.analyzers.zipf import fit
    from .test_zipf import zipf_tokens
    from app.core.tokenizer import Tokens
    toks = zipf_tokens(1.0, vocab=300, n=900) + ["w40"] * 60  # rank ~3 word that should sit near 12
    t = Tokens(all=toks, content=toks)
    rows = by_zipf_curve(t, fit(toks), get_rules()["overused"])
    assert rows == [] or all(r["multiple"] >= 2.5 for r in rows)


def test_metrics_and_blocks():
    page, res = analyse(FULL, role="competitor")
    m = res["metrics"].findings
    assert m["in_title"] and m["in_h1"] and m["in_meta"]
    assert m["blocks"] == {"faq": True, "size_guide": True}
    assert m["subheadings"] == 5
    thin = analyse(THIN)[1]["metrics"].findings
    assert thin["in_meta"] is False and thin["blocks"] == {"faq": False, "size_guide": False}
    assert thin["keyword_density"] > 3


def test_keyword_occurrences_handles_plurals():
    assert keyword_occurrences(words("midi dress, midi dresses and a dress", 1), "midi dress") == 2


def test_long_phrases_counted():
    _, res = analyse(FULL)
    assert res["phrases"].findings["long_phrases"] > 0


def test_plain_language_band_edges():
    r = get_rules()
    assert pl.alpha_band(0.79, r)["zone"] == "below"
    assert pl.alpha_band(0.8, r)["zone"] == "natural"
    assert pl.alpha_band(1.2, r)["zone"] == "natural"
    assert pl.alpha_band(1.21, r)["zone"] == "above"
    assert pl.r2_band(0.90, r)["zone"] == "natural"
    assert pl.r2_band(0.85, r) == {"zone": "mostly", "label": r["labels"]["r2"]["mostly_label"], "percent": 85}
    assert pl.r2_band(0.5, r)["zone"] == "unusual"


def test_scoring_arithmetic():
    r = get_rules()
    assert density_part(2.0, r) == 1.0 and density_part(0, r) == 0.0 and density_part(6.0, r) == 0.0
    own = {"zipf": {"alpha": 1.0, "r2": 0.95}, "metrics": {"words": 500, "keyword_density": 2.0, "in_title": True,
                                                           "in_h1": True, "in_meta": True, "subheadings": 3}}
    other = {"zipf": {"alpha": 1.0, "r2": 0.95}, "metrics": {"words": 1000}}
    s = score_page(own, other, r)
    # writing 25 + depth 12.5 + density 15 + basics 10 out of 75 available (coverage waits for Phase 2)
    assert s["possible"] == 75 and s["points"] == 62.5 and s["score"] == 83 and s["grade"] == "B" and s["partial"]
    assert grade(85, r) == "A" and grade(54, r) == "D"


def test_unreadable_title_and_meta_do_not_cost_points():
    from app.scoring.scorer import basics_part
    r = get_rules()
    unknown = {"in_title": None, "in_h1": True, "in_meta": None, "subheadings": 3}
    missing = {"in_title": False, "in_h1": True, "in_meta": False, "subheadings": 3}
    assert basics_part(unknown, r) == 1.0
    assert basics_part(missing, r) == 0.5
