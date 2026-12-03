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
    raise ValueError(f"mock: no sample for {endpoint}")
