"""Built-in sample responses for DATAFORSEO_MOCK=true (no credentials, no cost)."""
from __future__ import annotations

LOCATIONS = [
    (2036, "Australia", "AU", [("en", "English")]),
    (2554, "New Zealand", "NZ", [("en", "English")]),
    (2826, "United Kingdom", "GB", [("en", "English")]),
    (2840, "United States", "US", [("en", "English"), ("es", "Spanish")]),
    (2124, "Canada", "CA", [("en", "English"), ("fr", "French")]),
    (2356, "India", "IN", [("en", "English"), ("hi", "Hindi")]),
    (2702, "Singapore", "SG", [("en", "English")]),
]

SAMPLE_PAGE = {
    "main_topic": [
        {"h_title": "Sample page fetched in sample data mode", "level": 1, "primary_content": [
            {"text": "This is sample text returned because DATAFORSEO_MOCK is on. Turn it off in the .env file "
                     "to fetch the real page through DataForSEO."}]},
        {"h_title": "What this sample shows", "level": 2, "primary_content": [
            {"text": "The page fetch fallback works end to end. The words here are placeholders, so the scores "
                     "for this page are not meaningful."}]},
    ],
    "secondary_topic": [],
}


# Sample searches for ranked keywords. Each sample page "ranks" for a different, repeatable subset, so the gap
# table has something to show. Numbers are made up.
SAMPLE_KEYWORDS = [
    ("midi dress", 40500, 72, "commercial"), ("midi dresses", 33100, 70, "commercial"),
    ("black midi dress", 9900, 48, "commercial"), ("white midi dress", 8100, 45, "commercial"),
    ("midi dress australia", 2900, 38, "transactional"), ("linen midi dress", 2400, 31, "commercial"),
    ("floral midi dress", 2400, 33, "commercial"), ("satin midi dress", 1900, 35, "commercial"),
    ("wedding guest midi dress", 1600, 29, "commercial"), ("midi dress with sleeves", 1300, 22, "commercial"),
    ("what shoes to wear with a midi dress", 1000, 12, "informational"), ("how long is a midi dress", 880, 9, "informational"),
    ("midi dress for wedding guest", 720, 27, "commercial"), ("summer midi dress", 1600, 30, "commercial"),
    ("red midi dress", 1900, 34, "commercial"), ("knit midi dress", 880, 24, "commercial"),
    ("midi dress sale", 720, 40, "transactional"), ("buy midi dress online", 390, 36, "transactional"),
    ("long sleeve midi dress", 1300, 28, "commercial"), ("linen midi dress with pockets", 210, 11, None),
    ("how to style a midi dress for winter", 320, 8, "informational"), ("midi dress petite", 590, 19, "commercial"),
    ("plus size midi dress", 1000, 26, "commercial"), ("cotton midi dress", 720, 21, None),
    ("midi dress vs maxi dress", 260, 6, "informational"), ("green satin midi dress", 480, None, "commercial"),
]


def _ranked(target: str) -> list[dict]:
    import random
    rnd = random.Random(target)
    keep = 0.75 if "full" in target or "midi" in target.rsplit("/", 1)[-1] else 0.4
    items = []
    for kw, vol, kd, intent in SAMPLE_KEYWORDS:
        if rnd.random() > keep:
            continue
        rank = rnd.randint(1, 60)
        items.append({
            "keyword_data": {"keyword": kw, "keyword_info": {"search_volume": vol},
                             "keyword_properties": {"keyword_difficulty": kd},
                             "search_intent_info": {"main_intent": intent} if intent else None},
            "ranked_serp_element": {"serp_item": {"type": "organic", "rank_group": rank, "rank_absolute": rank + 1,
                                                  "url": target, "etv": round(vol * 0.02 / rank, 2)}},
        })
    return items


def _ok(result: list, cost: float = 0.0) -> dict:
    return {"status_code": 20000, "status_message": "Ok.", "cost": cost,
            "tasks": [{"status_code": 20000, "status_message": "Ok.", "cost": cost, "result": result}]}


def respond(endpoint: str, body: list | None) -> dict:
    if endpoint == "dataforseo_labs/locations_and_languages":
        return _ok([
            {"location_code": code, "location_name": name, "country_iso_code": iso, "location_type": "Country",
             "available_languages": [{"language_code": lc, "language_name": ln, "available_sources": ["google"]}
                                     for lc, ln in langs]}
            for code, name, iso, langs in LOCATIONS
        ])
    if endpoint == "appendix/user_data":
        return _ok([{"login": "sample@example.com", "money": {"balance": 48.2}}])
    if endpoint == "on_page/content_parsing/live":
        t = (body or [{}])[0]
        return _ok([{"crawl_progress": "finished", "items_count": 1,
                     "items": [{"type": "content_parsing_element", "fetch_time": "2026-12-03 00:00:00 +00:00",
                                "status_code": 200, "url": t.get("url"), "page_content": SAMPLE_PAGE}]}], 0.0015)
    if endpoint == "on_page/instant_pages":
        t = (body or [{}])[0]
        return _ok([{"crawl_progress": "finished", "items_count": 1, "items": [{
            "resource_type": "html", "status_code": 200, "url": t.get("url"),
            "meta": {"title": "Sample page title", "description": "Sample meta description.",
                     "htags": {"h1": ["Sample page fetched in sample data mode"], "h2": ["What this sample shows"]}}}]}],
                   0.0015)
    if endpoint == "dataforseo_labs/google/ranked_keywords/live":
        t = (body or [{}])[0]
        items = _ranked(t.get("target", ""))
        return _ok([{"target": t.get("target"), "total_count": len(items), "items_count": len(items), "items": items}],
                   round(0.012 + 0.00012 * len(items), 5))
    if endpoint == "dataforseo_labs/google/bulk_keyword_difficulty/live":
        kws = (body or [{}])[0].get("keywords", [])
        return _ok([{"items": [{"keyword": k, "keyword_difficulty": 20} for k in kws]}], 0.012)
    if endpoint == "dataforseo_labs/google/search_intent/live":
        kws = (body or [{}])[0].get("keywords", [])
        return _ok([{"items": [{"keyword": k, "keyword_intent": {"label": "commercial", "probability": 0.8}}
                               for k in kws]}], 0.012)
    raise ValueError(f"mock: no sample for {endpoint}")
