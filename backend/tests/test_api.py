import httpx

from .pages import FULL, THIN

USER = "https://93.184.215.14/collections/midi-dresses"
COMP = "https://93.184.215.15/dresses/midi"


def fake_web(blocked: set[str] = frozenset()):
    def handler(req: httpx.Request):
        url = str(req.url)
        if url in blocked:
            return httpx.Response(403)
        html = THIN if url == USER else FULL
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=html)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def start(client, **kw):
    body = {"user_url": USER, "keyword": "midi dress", "competitor_url": COMP, "location_code": 2036,
            "language_code": "en", "project": "Acme", **kw}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_health_and_markets_without_login(client):
    assert client.get("/api/health").json()["ok"] is True
    m = client.get("/api/markets").json()
    assert m["default"]["location_name"] == "Australia"


def test_full_run_saved_and_reopened(client):
    client.app.state.audits.http = fake_web()
    run_id = start(client)
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "done", run["progress"]
    assert run["location_name"] == "Australia" and "scores_json" not in run and "page_json" not in str(run)
    rep = client.get(f"/api/runs/{run_id}/report").json()
    assert rep["scores"]["user"]["score"] < rep["scores"]["competitor"]["score"]
    assert rep["scores"]["user"]["partial"] is False  # keyword coverage is in the score (sample data mode)
    kd = rep["keyword_data"]
    assert kd["available"] and kd["ranked"]["competitor"] > 0 and kd["gap_total"] == kd["tabs"]["all"]["count"]
    assert sum(kd["tabs"][g]["count"] for g in ("short", "medium", "long")) == kd["gap_total"]
    assert all(g["in_copy"] in {"yes", "partly", "no"} and g["group"] in {"short", "medium", "long"} for g in kd["gaps"])
    assert all(g["difficulty"] is not None and g["intent"] for g in kd["gaps"])  # filled by the follow-up lookups
    assert rep["actions"] and {a["priority"] for a in rep["actions"]} <= {"High", "Medium", "Low"}
    # Topic actions follow the meaning-matching topics: one per topic with a gap (none when all are covered).
    topics = kd["semantic"]["clusters"]
    want = {t["id"] for t in topics if t["status"] != "covered" and t["gap_score"] > 0}
    got = {a["topic"] for a in rep["actions"] if a["kind"] == "cluster"}
    assert got <= want and len(got) == min(len(want), 5)
    ranked = next(r for r in rep["metrics_table"] if r["key"] == "ranked")
    assert ranked["competitor"] == kd["ranked"]["competitor"]
    assert rep["verdict"] and len(rep["stats"]) == 3
    # Plain-English verdict: one sentence with the main problem highlighted, four check cards, score words.
    assert [k["key"] for k in rep["checks"]] == ["length", "repetition", "natural", "variety"]
    assert all(k["status"] in {"Ahead", "On par", "Behind"} and k["do"]["text"] for k in rep["checks"])
    assert sum(p["em"] for p in rep["headline"]) <= 1 and "".join(p["text"] for p in rep["headline"]).endswith(".")
    assert rep["score_words"]["user"] in {"Strong", "Good", "Fair", "Needs work"}
    v = rep["checks"][3]
    assert v["scale"]["low"] == 0.8 and v["scale"]["high"] == 1.2 and isinstance(v["rough"], bool)
    assert "blocks" not in {r["key"] for r in rep["metrics_table"]} and "FAQ" not in str(rep["headline"])
    bank = rep["pages"]["user"]["bank"]
    assert bank["top_share"] + bank["next_share"] + bank["rest_share"] == 100 and bank["top_words"]
    # One grouped comparison table (verdict cards merged in), one status vocabulary, advice on every row.
    assert [r["key"] for r in rep["metrics_table"]] == ["words", "unique", "subheadings", "long", "variety", "natural",
                                                       "repetition", "density", "basics", "ranked"]
    assert [r["group"] for r in rep["metrics_table"]] == ["length"] * 4 + ["reading"] * 3 + ["keyword"] * 3
    assert all(r["status"] in {"Ahead", "On par", "Behind", "Quick fix"} and r["do"] for r in rep["metrics_table"])
    assert all(r["do"] == "Nothing to do." for r in rep["metrics_table"]
               if r["status"] in {"On par", "Ahead"} and r["key"] != "variety")  # variety can advise when both are off
    basics = next(r for r in rep["metrics_table"] if r["key"] == "basics")
    assert basics["status"] == "Quick fix" and basics["do"].startswith("Quick fix: put it in the")
    assert rep["pages"]["user"]["zipf"]["low_sample"] is True
    assert "midi" in {w["word"] for w in rep["pages"]["user"]["overused"]["words"]}
    # Reopening uses stored data only: no fetch client needed any more.
    client.app.state.audits.http = None
    assert client.get(f"/api/runs/{run_id}/report").json() == rep
    text = client.get(f"/api/runs/{run_id}/pages/user/text").json()
    assert "Buy midi dresses online" in text["text"]
    lst = client.get("/api/runs", params={"q": "midi"}).json()
    assert lst["runs"][0]["id"] == run_id and lst["projects"] == ["Acme"]


def test_blocked_page_then_paste(client):
    client.app.state.audits.http = fake_web(blocked={COMP})
    run_id = start(client)
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "needs_input"
    err = run["pages"]["competitor"]["error"]
    assert err["code"] == "blocked" and "403" in err["message"] and err["hint"]
    r = client.post(f"/api/runs/{run_id}/pages/competitor/retry",
                    json={"method": "paste", "text": "# Midi dresses\nA midi dress for every occasion. " * 20})
    assert r.status_code == 200 and r.json()["status"] == "done"
    assert r.json()["pages"]["competitor"]["fetch_method"] == "paste"


def test_dataforseo_page_fetch_fallback_in_sample_mode(client):
    client.app.state.audits.http = fake_web(blocked={COMP})
    run_id = start(client)
    r = client.post(f"/api/runs/{run_id}/pages/competitor/retry", json={"method": "dataforseo"}).json()
    assert r["status"] == "done" and r["pages"]["competitor"]["fetch_method"] == "dataforseo"
    kw_cost = r["report"]["keyword_data"]["cost"]
    assert abs(r["actual_cost"] - (0.003 + kw_cost)) < 1e-6  # content parsing + instant pages + keyword data
    comp = r["report"]["pages"]["competitor"]
    assert comp["page"]["title"] == "Sample page title" and comp["metrics"]["in_title"] is False
    assert comp["page"]["headings"][0] == {"level": 1, "text": "Sample page fetched in sample data mode"}
    assert any("read different ways" in w for w in r["report"]["warnings"])


def test_validation_and_same_url(client):
    r = client.post("/api/runs", json={"user_url": "ftp://x.com/a", "keyword": "k", "competitor_url": COMP})
    assert r.status_code == 422
    r = client.post("/api/runs", json={"user_url": USER, "keyword": "k", "competitor_url": USER})
    assert r.status_code == 400 and "same page" in r.json()["detail"]


def test_private_address_refused_in_run(client):
    run_id = start(client, user_url="http://127.0.0.1:8080/admin")
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["pages"]["user"]["error"]["code"] == "unsafe_url"


def test_patch_rerun_delete(client):
    client.app.state.audits.http = fake_web()
    run_id = start(client)
    r = client.patch(f"/api/runs/{run_id}", json={"notes": "before edits", "tags": ["q4", "dresses"], "project": "Beta"})
    assert r.json()["notes"] == "before edits" and r.json()["tags"] == ["q4", "dresses"] and r.json()["project"] == "Beta"
    new = client.post(f"/api/runs/{run_id}/rerun").json()
    assert new["id"] != run_id and client.get(f"/api/runs/{new['id']}").json()["status"] == "done"
    assert client.delete(f"/api/runs/{run_id}").json() == {"ok": True}
    assert client.get(f"/api/runs/{run_id}").status_code == 404


def test_both_pages_read_through_dataforseo(client):
    client.app.state.audits.http = None  # no normal fetch at all
    run_id = start(client, read_via="dataforseo")
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "done"
    assert {p["fetch_method"] for p in run["pages"].values()} == {"dataforseo"}
    assert abs(run["actual_cost"] - (0.006 + run["report"]["keyword_data"]["cost"])) < 1e-6
    assert not any("read different ways" in w for w in run["report"]["warnings"])


def test_dataforseo_default_needs_a_login(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from .conftest import make_settings
    with TestClient(create_app(make_settings(tmp_path, dataforseo_mock=False))) as c:
        assert c.get("/api/health").json()["read_via"] == "dataforseo"
        r = c.post("/api/runs", json={"user_url": USER, "keyword": "k", "competitor_url": COMP})
        assert r.status_code == 400 and "Settings" in r.json()["detail"]


def test_excel_and_csv_export(client):
    import io
    import zipfile

    from openpyxl import load_workbook

    client.app.state.audits.http = fake_web()
    run_id = start(client)
    calls_before = client.app.state.db.spend_total()
    client.app.state.audits.http = None
    r = client.get(f"/api/runs/{run_id}/export.xlsx")
    assert r.status_code == 200 and "content-gap-midi-dress" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    sem = client.get(f"/api/runs/{run_id}").json()["report"]["keyword_data"]["semantic"]
    has_sec = bool(sem.get("missing_sections") or sem.get("repeats"))
    assert wb.sheetnames == ["Summary", "Metrics", "Keyword Gaps", "Topics"] + (["Missing sections"] if has_sec else []) + \
        ["Phrases", "Over-used words", "Actions", "Vocabulary", "Method and notes"]
    assert [c.value for c in wb["Keyword Gaps"][1]][-2:] == ["Fits this page?", "Intent check"]
    gaps = wb["Keyword Gaps"]
    assert [c.value for c in gaps[1]][:3] == ["Keyword", "Group", "Searches/mo"]
    assert isinstance(gaps["C2"].value, int) and gaps.auto_filter.ref and gaps.freeze_panes == "A2"
    assert wb["Actions"].data_validations.dataValidation[0].formula1 == '"To do,Doing,Done"'
    assert wb["Vocabulary"]._charts
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/runs/{run_id}/export.csv").content))
    want = {"keyword-gaps.csv", "metrics.csv", "topics.csv"}
    want |= {"missing-sections.csv"} if sem.get("missing_sections") else set()
    want |= {"repeated-sections.csv"} if sem.get("repeats") else set()
    assert set(z.namelist()) == want
    assert z.read("keyword-gaps.csv").decode("utf-8-sig").startswith("Keyword,Group,Searches/mo")
    assert client.app.state.db.spend_total() == calls_before  # export never calls DataForSEO
