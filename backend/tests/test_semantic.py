"""Phase 3 meaning matching: sections, labels, near-duplicates, topic clusters, cache, API, export, calibration."""
import csv
import io
import zipfile

import numpy as np
import pytest
from openpyxl import load_workbook

from app.analyzers import semantic as sm
from app.calibrate import fit, read_labels, report as calib_report, score, sheet_csv
from app.config import Settings
from app.core.embed import CachedEmbedder, EmbeddingError, HashEmbedder, make_embedder, normalise
from app.core.extractor import Page
from app.core.sections import split_page
from app.db import Database
from app.export import gap_table
from app.rules import get_rules

from .test_api import COMP, fake_web, start

SEM = get_rules()["semantic"]


def page(role, title, heads, body_lines, meta=""):
    text = []
    for h, lines in zip(heads, body_lines):
        text.append(h)
        text += lines
    return Page(role=role, url=f"https://example.com/{role}", title=title, meta_description=meta,
                headings=[{"level": 2, "text": h} for h in heads], text="\n".join(text))


USER = page("user", "Super for sole traders | Acme Super",
            ["Super for the self-employed", "Our super products"],
            [["Sole traders and the self-employed don't get employer super, so super for sole traders is up to you."],
             ["Choose a fund that suits you. Our balanced option invests in shares and property."]],
            meta="Super for sole traders from Acme.")
COMPETITOR = page("competitor", "Superannuation for sole traders",
                  ["How sole traders make super contributions", "Do sole traders have to pay super?",
                   "ATO rules for sole trader superannuation"],
                  [["Sole trader super contributions are voluntary. You can make super contributions as a sole trader "
                    "and claim a tax deduction for self employed superannuation contributions up to the cap."],
                   ["Do I have to pay super as a sole trader? No, but you should. If you pay super to a sole trader "
                    "contractor, the rules differ."],
                   ["The ATO sets the rules for sole trader superannuation, including the notice of intent to claim."]])


def rows(spec):
    return [{"keyword": k, "search_volume": v, "difficulty": d, "intent": "informational", "rank": r,
             "url": "", "etv": 0} for k, v, d, r in spec]


COMP_ROWS = rows([
    ("super for sole traders", 720, 0, 6), ("sole trader super contributions", 210, 0, 6),
    ("super contributions for sole traders", 210, 0, 6), ("self employed superannuation contributions", 170, 0, 4),
    ("do i have to pay super as a sole trader", 50, 2, 11), ("ato sole trader superannuation", 70, 40, 12),
    ("sole trader superannuation ato", 70, 27, 12), ("tax benefits of self employment", 50, 3, 20),
    ("tax benefits of self-employment", 50, 3, 20), ("quantum chromodynamics lattice", 10, 50, 40),
])
USER_ROWS = rows([("acme super", 90, 5, 1)])


@pytest.fixture
def emb():
    return CachedEmbedder(HashEmbedder(), Database(":memory:"))


def run_analysis(emb, user=USER):
    return sm.analyze({"user": user, "competitor": COMPETITOR}, USER_ROWS, COMP_ROWS, "super for sole traders", emb,
                      get_rules())


# ---- sections ---------------------------------------------------------------------------------------------------
def test_sections_follow_headings_and_size():
    long_para = " ".join(f"word{i}." for i in range(300))
    p = page("user", "Title here", ["First part", "Second part"], [["Intro line.", long_para], ["Short end."]],
             meta="A meta line.")
    secs = split_page(p, size=120)
    kinds = [s.kind for s in secs]
    assert kinds[:2] == ["title", "meta"] and kinds.count("heading") == 2
    body = [s for s in secs if s.kind == "body"]
    assert all(len(s.text.split()) <= 120 for s in body) and len(body) >= 4
    assert body[0].heading == "First part" and body[0].embed_text.startswith("First part. ")
    assert body[-1].heading == "Second part"
    # Repeated blocks are kept once; the limit holds.
    dup = page("user", "", ["A"], [["Same line.", "Same line."]])
    assert sum(s.text == "Same line. Same line." or s.text == "Same line." for s in split_page(dup)) == 1
    assert len(split_page(p, size=20, limit=5)) == 5


def test_headings_not_in_text_still_count():
    p = Page(role="user", url="u", headings=[{"level": 2, "text": "Only in headings"}], text="Body text here.")
    assert any(s.kind == "heading" and s.text == "Only in headings" for s in split_page(p))


# ---- labels, duplicates, clusters, gap score ---------------------------------------------------------------------
def test_labels():
    assert sm.label(0.2, 0.9, True, SEM) == "covered"            # exact phrase wins
    assert sm.label(SEM["missing_below"] - 0.01, 0.9, False, SEM) == "missing"
    assert sm.label(0.5, 0.52, False, SEM) == "covered"          # about as good as the competitor
    assert sm.label(0.5, 0.8, False, SEM) == "thin"
    assert sm.label(SEM["covered_at"], 0.99, False, SEM) == "covered"


def test_dup_key_ignores_order_hyphens_and_plurals():
    assert sm.dup_key("sole trader superannuation ato") == sm.dup_key("ato sole trader superannuation")
    assert sm.dup_key("tax benefits of self-employment") == sm.dup_key("tax benefits of self employment")
    assert sm.dup_key("do i have to pay super to a sole trader") != sm.dup_key("do i have to pay super as a sole trader")


def test_agglomerate_groups_and_leaves_outliers():
    a, b, c = np.eye(3)
    vecs = normalise(np.stack([a + 0.1 * b, a + 0.15 * b, b + 0.1 * a, b + 0.12 * a, c]))
    groups = sm.agglomerate(vecs, 0.9)
    assert sorted(map(tuple, groups)) == [(0, 1), (2, 3), (4,)]
    assert sm.agglomerate(vecs, 0.0) == [[0, 1, 2, 3, 4]] or len(sm.agglomerate(vecs, 0.0)) <= 2
    assert sm.agglomerate(np.zeros((0, 3)), 0.5) == []


def test_gap_score():
    assert sm.gap_score(80, 80, 1000, 1000, 0.8, SEM) == 0                 # no lead, no gap
    hi = sm.gap_score(0, 100, 1000, 1000, 0.8, SEM)
    assert hi == 100
    assert sm.gap_score(0, 100, 10, 1000, 0.8, SEM) < hi                  # fewer searches
    assert sm.gap_score(0, 100, 1000, 1000, 0.1, SEM) < hi                # off-topic
    assert sm.gap_score(50, 100, 1000, 1000, 0.8, SEM) == 50


# ---- whole analysis ----------------------------------------------------------------------------------------------
def test_analyze_labels_fold_and_cluster(emb):
    out = run_analysis(emb)
    r = out["rows"]
    assert out["available"] and out["model"] == "hash/256" and out["provisional"] is True
    assert r["super for sole traders"]["coverage"] == "covered" and r["super for sole traders"]["exact"]
    assert r["quantum chromodynamics lattice"]["coverage"] == "missing"
    assert r["sole trader super contributions"]["sim_comp"] > r["sole trader super contributions"]["sim_user"]
    ev = r["sole trader super contributions"]["evidence"]
    assert ev["heading"] and ev["text"] and 0 <= ev["similarity"] <= 1
    # Near-duplicates fold under the bigger (or first) keyword.
    assert r["sole trader superannuation ato"]["variant_of"] == "ato sole trader superannuation"
    assert r["tax benefits of self-employment"]["variant_of"] == "tax benefits of self employment"
    assert sum(out["counts"].values()) == len(r) == len(COMP_ROWS)
    # Every gap has a topic; variants share their host's topic; volume counts hosts only.
    topics = {t["id"]: t for t in out["clusters"]}
    assert all(v["topic"] in topics for v in r.values())
    assert r["sole trader superannuation ato"]["topic"] == r["ato sole trader superannuation"]["topic"]
    ato = topics[r["ato sole trader superannuation"]["topic"]]
    assert "sole trader superannuation ato" in ato["keywords"] and "sole trader superannuation ato" not in ato["primary_keywords"]
    assert ato["volume"] == sum(g["search_volume"] for g in COMP_ROWS if g["keyword"] in ato["primary_keywords"])
    for t in out["clusters"]:
        assert 0 <= t["user_coverage"] <= 100 and 0 <= t["competitor_coverage"] <= 100 and 0 <= t["gap_score"] <= 100
        assert t["status"] in sm.LABELS and t["suggested_heading"]
    # Sorted: grouped topics first, biggest gap first.
    grouped = [t for t in out["clusters"] if not t["single"]]
    assert grouped == sorted(grouped, key=lambda t: (-t["gap_score"], -t["volume"]))
    # The off-topic keyword stays on its own.
    assert topics[r["quantum chromodynamics lattice"]["topic"]]["single"]
    # Suggested headings come from the competitor's own headings.
    comp_heads = {h["text"] for h in COMPETITOR.headings}
    assert any(t["heading_from_competitor"] and t["suggested_heading"] in comp_heads for t in out["clusters"])
    assert out["coverage"]["method"] == "meaning" and out["coverage"]["user"] < out["coverage"]["competitor"]


def test_better_copy_scores_higher(emb):
    better = page("user", "Super for sole traders", [h["text"] for h in COMPETITOR.headings],
                  [["Sole trader super contributions and self employed superannuation contributions explained."],
                   ["Do I have to pay super as a sole trader? Here is the answer."],
                   ["ATO sole trader superannuation rules."]])
    assert run_analysis(emb, better)["coverage"]["user"] > run_analysis(emb)["coverage"]["user"]


# ---- embedder and cache ------------------------------------------------------------------------------------------
def test_cache_reuses_vectors_and_keys_by_model():
    db = Database(":memory:")
    e = CachedEmbedder(HashEmbedder(), db)
    v1 = e.embed(["Super for sole traders", "ATO rules"])
    assert e.stats == {"cached": 0, "embedded": 2} and db.embeddings_count("hash/256") == 2
    v2 = e.embed(["super  for SOLE traders", "ATO rules", "new text"])   # same text after cleaning
    assert e.stats == {"cached": 2, "embedded": 3}
    assert np.allclose(v1[0], v2[0], atol=1e-3) and np.allclose(np.linalg.norm(v2, axis=1), 1, atol=1e-3)
    other = CachedEmbedder(HashEmbedder(dims=64), db)                    # another model never reuses these
    other.embed(["ATO rules"])
    assert other.stats["embedded"] == 1 and db.embeddings_count() == 4


def test_make_embedder_choices(tmp_path):
    base = dict(_env_file=None, database_path=str(tmp_path / "x.db"))
    assert make_embedder(Settings(**base, embedding_provider="off"), None) is None
    assert make_embedder(Settings(**base, embedding_provider="hash"), None).name == "hash/256"
    loc = make_embedder(Settings(**base), None)
    assert loc.name == "local/sentence-transformers/all-MiniLM-L6-v2"
    assert loc.inner.cache_dir == str((tmp_path / "models").resolve())
    assert "multilingual" in make_embedder(Settings(**base), None, "fr").name
    with pytest.raises(EmbeddingError):
        make_embedder(Settings(**base, embedding_provider="openai"), None)
    with pytest.raises(EmbeddingError):
        make_embedder(Settings(**base, embedding_provider="nonsense"), None)


def test_old_database_gets_cache_table(tmp_path):
    path = str(tmp_path / "old.db")
    old = Database(path)  # a Phase 2 database: same tables, no embedding cache, one saved audit
    old._exec("DROP TABLE embedding_cache")
    old.create_run({"keyword": "kept", "user_url": "https://a.example/", "competitor_url": "https://b.example/"})
    old._conn.close()
    db = Database(path)
    assert db.embeddings_count() == 0
    assert db._all("SELECT keyword FROM audit_run")[0]["keyword"] == "kept"


# ---- report, API and export --------------------------------------------------------------------------------------
def test_full_run_has_meaning_matching(client):
    client.app.state.audits.http = fake_web()
    run_id = start(client)
    rep = client.get(f"/api/runs/{run_id}/report").json()
    kd = rep["keyword_data"]
    sem = kd["semantic"]
    assert rep["version"] == 4 and sem["available"] and "rows" not in sem
    assert kd["coverage"]["method"] == "meaning" and "words" in kd["coverage"]
    assert all(g["coverage"] in sm.LABELS and g["in_copy"] in {"yes", "partly", "no"} for g in kd["gaps"])
    assert all(g["topic"] is not None for g in kd["gaps"])
    assert sum(sem["counts"].values()) == len(kd["gaps"])
    topic_ids = {t["id"] for t in sem["clusters"]}
    cl = [a for a in rep["actions"] if a["kind"] == "cluster"]
    assert all(a["topic"] in topic_ids and "gap score" in a["detail"] for a in cl)
    assert any("Meaning matching" in s for s in rep["sources"])
    assert rep["scores"]["user"]["partial"] is False

    xlsx = load_workbook(io.BytesIO(client.get(f"/api/runs/{run_id}/export.xlsx").content))
    assert "Topics" in xlsx.sheetnames
    header = [c.value for c in xlsx["Keyword Gaps"][1]]
    assert "In your copy? (meaning)" in header and "Closest section on your page" in header
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/runs/{run_id}/export.csv").content))
    assert {"keyword-gaps.csv", "metrics.csv", "topics.csv"} <= set(z.namelist())

    r = client.get(f"/api/runs/{run_id}/labelling.csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    sheet = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(sheet) == len(kd["gaps"]) and sheet[0]["your_label"] == ""
    assert {"app_label", "match_you", "match_competitor", "your_section", "competitor_section"} <= set(sheet[0])


def test_model_failure_falls_back_to_word_matching(client, monkeypatch):
    import app.services as services

    def broken(*a, **k):
        raise EmbeddingError("no network")
    monkeypatch.setattr(services, "make_embedder", broken)
    client.app.state.audits.http = fake_web()
    run_id = start(client)
    rep = client.get(f"/api/runs/{run_id}/report").json()
    kd = rep["keyword_data"]
    assert kd["available"] and kd["semantic"]["available"] is False and "no network" in kd["semantic"]["note"]
    assert "method" not in kd["coverage"] and all("coverage" not in g for g in kd["gaps"])
    assert any(a["kind"] == "cluster" and "topic" not in a for a in rep["actions"])
    assert rep["scores"]["user"]["partial"] is False


def test_labelling_sheet_errors(client):
    assert client.get("/api/runs/999/labelling.csv").status_code == 404


def test_export_of_reports_without_meaning_matching():
    kd = {"gaps": [{"keyword": "a b", "group": "short", "search_volume": 10, "difficulty": None, "competitor_rank": 3,
                    "user_rank": None, "in_copy": "partly", "intent": None}]}
    headers, body = gap_table(kd)
    assert len(headers) == 8 and body[0][6] == "Partly" and body[0][3] == "-"


# ---- calibration -------------------------------------------------------------------------------------------------
def test_calibration_finds_better_thresholds(tmp_path):
    rng = np.random.default_rng(1)
    rows = []
    for _ in range(20):
        rows.append({"keyword": "c", "label": "covered", "you": rng.uniform(0.6, 0.8), "them": rng.uniform(0.6, 0.8),
                     "exact": False, "model": "m"})
        rows.append({"keyword": "t", "label": "thin", "you": rng.uniform(0.42, 0.5), "them": rng.uniform(0.7, 0.85),
                     "exact": False, "model": "m"})
        rows.append({"keyword": "m", "label": "missing", "you": rng.uniform(0.15, 0.38), "them": rng.uniform(0.6, 0.8),
                     "exact": False, "model": "m"})
    bad = {**SEM, "missing_below": 0.6}
    assert score(rows, bad)[0] < 0.7
    best = fit(rows, bad)
    assert score(rows, best)[0] >= 0.95
    assert "PASSED" in calib_report(rows, bad)

    # Round trip through the sheet: blank labels are skipped, c / t / m shorthands work.
    sheet = sheet_csv([{"keyword": "x", "app_label": "thin", "exact_phrase": "no", "match_you": 0.4,
                        "match_competitor": 0.8, "model": "m"}] * 3).decode("utf-8-sig").splitlines()
    filled = [sheet[0]] + [line.replace(",thin,,", f",thin,{lab},", 1) for line, lab in zip(sheet[1:], ["t", "", "missing"])]
    p = tmp_path / "s.csv"
    p.write_text("\n".join(filled), encoding="utf-8")
    got = read_labels([str(p)])
    assert [g["label"] for g in got] == ["thin", "missing"] and got[0]["you"] == 0.4
    assert "No labelled rows" in calib_report([], SEM)


def test_export_joins_heading_and_text():
    from app.export import _join
    assert _join("Enjoy the security of super.", "When you're self-employed") == "Enjoy the security of super. When you're self-employed"
    assert _join("How to pay", "Join today") == "How to pay: Join today" and _join("", "Text") == "Text"


# ---- 3c: missing and repeated sections ----------------------------------------------------------------------------
def test_missing_sections_are_far_from_your_page_and_on_topic(emb):
    r = run_analysis(emb)
    heads = {h["text"] for h in COMPETITOR.headings}
    assert r["missing_sections"], "the ATO and 'have to pay' sections have nothing close on the user page"
    for m in r["missing_sections"]:
        assert m["heading"] in heads
        assert m["match"] < SEM["section_missing_below"] and m["relevance"] >= SEM["section_relevance_min"]
        assert m["closest"]["heading"] in {h["text"] for h in USER.headings}
        assert m["volume"] == sum(g["search_volume"] for g in COMP_ROWS if g["keyword"] in m["keywords"])
    assert len(r["missing_sections"]) <= SEM["section_max"]
    # A section the user page already says, word for word, is not missing.
    copy = page("user", USER.title, list(heads), [[l] for l in COMPETITOR.text.split("\n") if l not in heads])
    assert run_analysis(emb, user=copy)["missing_sections"] == []


def test_repeats_need_different_headings(emb):
    same = "Sole traders choose how much super to pay and when to pay it each year."
    user = page("user", USER.title, ["Paying super", "How much super", "Our funds"],
                [[same], [same + " Really."], ["Our balanced option invests in shares and property."]])
    reps = run_analysis(emb, user=user)["repeats"]
    assert len(reps) == 1 and {reps[0]["a"]["heading"], reps[0]["b"]["heading"]} == {"Paying super", "How much super"}
    assert reps[0]["similarity"] >= SEM["repeat_similarity"]
    assert run_analysis(emb)["repeats"] == []


# ---- 3d: fit and intent check -------------------------------------------------------------------------------------
def test_page_purpose_joins_title_h1_meta_and_keyword():
    p = Page(role="user", url="u", title="Super | Acme.", meta_description="Super for sole traders.",
             headings=[{"level": 1, "text": "super | acme"}], text="")
    assert sm.page_purpose(p, "super for sole traders") == "Super | Acme. Super for sole traders"


def test_fit_labels_and_better_elsewhere(emb):
    r = run_analysis(emb)
    assert sm.fit_label(SEM["fit_good"], SEM) == "good" and sm.fit_label(SEM["fit_weak"], SEM) == "weak"
    assert sm.fit_label(SEM["fit_weak"] - 0.01, SEM) == "poor"
    assert r["rows"]["super for sole traders"]["fit_label"] == "good"
    assert r["rows"]["quantum chromodynamics lattice"]["fit_label"] == "poor"
    for t in r["clusters"]:
        assert t["better_elsewhere"] == (t["fit_label"] == "poor")
    assert sum(r["fit_counts"].values()) == len(r["rows"])


def test_intent_check_only_flags_clear_differences(emb):
    sims = {"informational": np.array([0.9, 0.1, 0.8]), "transactional": np.array([0.2, 0.3])}
    assert sm.intent_guess(sims, 2) == pytest.approx({"informational": 0.85, "transactional": 0.25})
    cr = rows([("buy super online", 100, 10, 3), ("what is super", 100, 10, 3)])
    cr[0]["intent"] = "informational"          # DataForSEO's label, deliberately off
    cr[1]["intent"] = None                      # no label: never flagged
    r = sm.analyze({"user": USER, "competitor": COMPETITOR}, USER_ROWS, cr, "super", emb, get_rules())
    for kw, row in r["rows"].items():
        assert row["intent_check"] in (None, row["intent_guess"])
    assert r["rows"]["what is super"]["intent_check"] is None
    assert r["intent_checks"] == sum(1 for x in r["rows"].values() if x["intent_check"])
    assert set(sm.intent_examples()) == {"informational", "commercial", "transactional", "navigational"}


def test_actions_move_poor_fit_topics_and_add_sections():
    from app.scoring.actions import build_actions
    rules = get_rules()
    view = {"metrics": {"words": 1000, "keyword_density": 1.0, "in_title": True, "in_h1": True, "in_meta": True}}

    def topic(i, fit, heading):
        return {"id": i, "label": f"topic {i}", "keywords": [f"kw {i}"], "primary_keywords": [f"kw {i}"],
                "single": True, "volume": 500, "difficulty": [10, 10], "user_coverage": 0, "competitor_coverage": 80,
                "gap_score": 50 + i, "status": "missing", "suggested_heading": heading, "heading_from_competitor": True,
                "your_section": None, "fit": 0.6, "fit_label": fit, "better_elsewhere": fit == "poor"}

    topics = [topic(1, "good", "Heading A"), topic(2, "poor", "Heading B")]
    secs = [{"heading": h, "words": 100, "text": "t", "match": 0.3, "relevance": 0.5, "keywords": [],
             "volume": 0, "closest": None} for h in ("Heading A", "S1", "S2", "S3", "S4")]
    acts = build_actions(view, view, [], "kw", rules, topics, secs)
    kinds = [a["kind"] for a in acts]
    assert kinds.count("cluster") == 1 and acts[kinds.index("cluster")]["topic"] == 1
    assert kinds.count("elsewhere") == 1 and acts[kinds.index("elsewhere")]["topics"] == [2]
    sec = [a for a in acts if a["kind"] == "section"]
    assert len(sec) == rules["actions"]["max_section_actions"]
    assert all(a["heading"] != "Heading A" for a in sec)   # already a topic action
