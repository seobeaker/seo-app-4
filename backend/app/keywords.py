"""Keyword data from DataForSEO Labs (Phase 2): the keywords each page ranks for, with searches, difficulty and
search intent. Difficulty and intent come from the same ranked-keywords answer; only keywords missing them are
looked up separately (bulk keyword difficulty, search intent), capped by `enrich_limit`."""
from __future__ import annotations

import logging
from urllib.parse import urlsplit

from .config import Settings
from .dataforseo import DataForSEOClient, DataForSEOError

log = logging.getLogger(__name__)

EP_RANKED = "dataforseo_labs/google/ranked_keywords/live"
EP_DIFFICULTY = "dataforseo_labs/google/bulk_keyword_difficulty/live"
EP_INTENT = "dataforseo_labs/google/search_intent/live"


def page_target(url: str) -> str:
    """A page target must start with https:// (or www.), otherwise DataForSEO returns the whole domain."""
    u = url.strip()
    if u.startswith("http://"):
        u = "https://" + u[len("http://"):]
    if not u.startswith("https://"):
        u = "https://" + u
    parts = urlsplit(u)
    return u if parts.path or parts.query else u.rstrip("/") + "/"


def ranked_estimate(s: Settings) -> float:
    """Most a ranked-keywords call can cost (one task plus `limit` keywords)."""
    return round(s.price_labs_task + s.ranked_keywords_limit * s.price_labs_item, 5)


def _get(d: dict | None, *path: str):
    for k in path:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def parse_ranked(result: list) -> list[dict]:
    """Flatten ranked-keywords items into rows, one per keyword (best position kept)."""
    rows: dict[str, dict] = {}
    for res in result or []:
        for it in (res or {}).get("items") or []:
            kd = it.get("keyword_data") or {}
            kw = (kd.get("keyword") or "").strip().lower()
            if not kw:
                continue
            serp = _get(it, "ranked_serp_element", "serp_item") or {}
            rank = serp.get("rank_group") or serp.get("rank_absolute")
            row = {
                "keyword": kw,
                "search_volume": _get(kd, "keyword_info", "search_volume"),
                "difficulty": _get(kd, "keyword_properties", "keyword_difficulty"),
                "intent": _get(kd, "search_intent_info", "main_intent"),
                "rank": int(rank) if rank else None,
                "url": serp.get("url"),
                "etv": serp.get("etv"),
            }
            old = rows.get(kw)
            if old is None or (row["rank"] or 999) < (old["rank"] or 999):
                rows[kw] = row
    return sorted(rows.values(), key=lambda r: (-(r["search_volume"] or 0), r["keyword"]))


async def ranked_keywords(client: DataForSEOClient, s: Settings, url: str, location_code: int,
                          language_code: str) -> dict:
    """{"rows", "cost", "fetched_at", "cached"} for one page. Raises DataForSEOError."""
    task = {
        "target": page_target(url),
        "location_code": location_code,
        "language_code": language_code,
        "limit": s.ranked_keywords_limit,
        "item_types": ["organic"],
        "order_by": ["keyword_data.keyword_info.search_volume,desc"],
    }
    res = await client.call(EP_RANKED, task, estimate=ranked_estimate(s))
    return {"rows": parse_ranked(res["result"]), "cost": res["cost"], "fetched_at": res["fetched_at"],
            "cached": res["cached"]}


async def enrich(client: DataForSEOClient, s: Settings, rows: list[dict], location_code: int,
                 language_code: str) -> float:
    """Fill missing difficulty / intent in place for up to `enrich_limit` rows. Returns the cost. Never raises."""
    cost = 0.0
    need_kd = [r["keyword"] for r in rows if r.get("difficulty") is None][: s.enrich_limit]
    need_in = [r["keyword"] for r in rows if not r.get("intent")][: s.enrich_limit]
    by_kw = {r["keyword"]: r for r in rows}
    if need_kd:
        try:
            res = await client.call(EP_DIFFICULTY, {"keywords": need_kd, "location_code": location_code,
                                                    "language_code": language_code},
                                    estimate=s.price_labs_task + len(need_kd) * s.price_labs_item)
            cost += res["cost"]
            for r in res["result"] or []:
                for it in (r or {}).get("items") or []:
                    row = by_kw.get((it.get("keyword") or "").lower())
                    if row is not None and it.get("keyword_difficulty") is not None:
                        row["difficulty"] = it["keyword_difficulty"]
        except DataForSEOError as e:
            log.warning("keyword difficulty lookup failed: %s", e)
    if need_in:
        try:
            res = await client.call(EP_INTENT, {"keywords": need_in, "language_code": language_code},
                                    estimate=s.price_labs_task + len(need_in) * s.price_labs_item)
            cost += res["cost"]
            for r in res["result"] or []:
                for it in (r or {}).get("items") or []:
                    row = by_kw.get((it.get("keyword") or "").lower())
                    label = _get(it, "keyword_intent", "label")
                    if row is not None and label:
                        row["intent"] = label
        except DataForSEOError as e:
            log.warning("search intent lookup failed: %s", e)
    return cost
