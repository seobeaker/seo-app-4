from app.analyzers.gaps import Copy, coverage, find_gaps, group_of, length_mix, tab_summary
from app.keywords import page_target, parse_ranked
from app.rules import get_rules
from app.scoring.actions import build_actions, cluster_gaps

R = get_rules()


def row(kw, vol, rank, kd=30, intent="commercial"):
    return {"keyword": kw, "search_volume": vol, "difficulty": kd, "intent": intent, "rank": rank}


def test_page_target_keeps_the_page():
    assert page_target("http://shop.com/a/b") == "https://shop.com/a/b"
    assert page_target("shop.com") == "https://shop.com/"


def test_parse_ranked_keeps_best_rank_and_sorts_by_volume():
    item = lambda kw, vol, rank: {"keyword_data": {"keyword": kw, "keyword_info": {"search_volume": vol},
                                                   "keyword_properties": {"keyword_difficulty": 40},
                                                   "search_intent_info": {"main_intent": "commercial"}},
                                  "ranked_serp_element": {"serp_item": {"rank_group": rank, "url": "u"}}}
    rows = parse_ranked([{"items": [item("A b", 10, 9), item("a b", 10, 3), item("c", 50, 1)]}])
    assert [r["keyword"] for r in rows] == ["c", "a b"] and rows[1]["rank"] == 3 and rows[1]["difficulty"] == 40


def test_groups_by_phrase_length():
    assert [group_of(k, R) for k in ("dress", "midi dress", "black midi dress", "how long is a midi dress")] == \
        ["short", "short", "medium", "long"]


def test_gaps_in_copy_and_tabs():
    copy = Copy("Our linen midi dresses come in black. Shop linen today.")
    user = [row("midi dress", 1000, 5), row("red dress", 50, 40)]
    comp = [row("midi dress", 1000, 2), row("red dress", 50, 3), row("black linen midi dress", 90, 4),
            row("satin skirt", 70, 8, intent="informational")]
    gaps = find_gaps(user, comp, copy, R)
    assert [g["keyword"] for g in gaps] == ["black linen midi dress", "satin skirt", "red dress"]  # rank 5 isn't a gap
    by = {g["keyword"]: g for g in gaps}
    assert by["black linen midi dress"]["in_copy"] == "partly" and by["satin skirt"]["in_copy"] == "no"
    assert by["red dress"]["user_rank"] == 40
    tabs = tab_summary(gaps, R)
    assert tabs["all"]["count"] == 3 and tabs["all"]["volume"] == 210 and tabs["long"]["count"] == 1
    assert {m["intent"] for m in tabs["all"]["intent_mix"]} == {"commercial", "informational"}
    mix = length_mix(comp, R)
    assert mix["total"] == 4 and mix["groups"]["short"]["keywords"] == 3


def test_coverage_is_search_weighted():
    cov = coverage([row("midi dress", 900, 1)], [row("satin skirt", 100, 1)],
                   {"user": Copy("a midi dress"), "competitor": Copy("satin skirt and midi dress")}, R)
    assert cov["user"] == 0.9 and cov["competitor"] == 1.0


def test_actions_group_gaps_by_shared_word():
    gaps = [dict(row(k, v, 5), in_copy="no", user_rank=None, competitor_rank=5, group="medium", words=3)
            for k, v in (("linen midi dress", 500), ("linen midi dresses", 200), ("satin midi dress", 300))]
    cl = cluster_gaps(gaps, "midi dress")
    assert cl[0]["word"] == "linen" and len(cl[0]["keywords"]) == 2
    page = lambda words, dens, meta: {"metrics": {"words": words, "keyword_density": dens, "in_title": True,
                                                  "in_h1": True, "in_meta": meta}}
    acts = build_actions(page(100, 5.0, False), page(800, 1.0, True), gaps, "midi dress", R)
    titles = [a["title"] for a in acts]
    assert 'Cover "linen" searches' in titles and any(t.startswith("Expand the copy") for t in titles)
    assert any("less often" in t for t in titles) and any("meta description" in t for t in titles)
    linen = next(a for a in acts if a["title"] == 'Cover "linen" searches')
    assert linen["volume"] == 700 and "700 searches a month" in linen["detail"] and linen["priority"] == "High"
