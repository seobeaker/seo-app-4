"""Business logic: saved credentials, the markets list, and running an audit (fetch, extract, analyse, save)."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import fields
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from . import mock
from .analyzers.base import AuditContext, run_all
from .config import Settings
from .core.extractor import (ExtractionError, Page, apply_instant_pages, extract_html, extract_text,
                             from_content_parsing)
from .core.fetcher import FetchError, fetch_html, now_iso
from .core.safety import UnsafeURL, check_url_shape
from .core.tokenizer import tokenize
from .dataforseo import DataForSEOClient, DataForSEOError
from .db import Database, utcnow
from .rules import get_rules
from .keywords import enrich, ranked_estimate, ranked_keywords
from .scoring.report import build_report
from .analyzers import semantic as semantic_mod
from .core.embed import EmbeddingError, make_embedder

log = logging.getLogger(__name__)

EP_LOCATIONS = "dataforseo_labs/locations_and_languages"
EP_USER = "appendix/user_data"
EP_CONTENT = "on_page/content_parsing/live"
EP_INSTANT = "on_page/instant_pages"
ROLES = ("user", "competitor")


# ---------------------------------------------------------------------------
# Credentials (Settings page). Stored only in the local SQLite file under ./data, which git ignores.
# ---------------------------------------------------------------------------
class CredentialStore:
    LOGIN, PASSWORD = "dfs_login", "dfs_password"

    def __init__(self, settings: Settings, db: Database):
        self.s, self.db = settings, db

    def auth(self) -> tuple[str, str]:
        login, pw = self.db.meta_get(self.LOGIN), self.db.meta_get(self.PASSWORD)
        if login and pw:
            return login, pw
        return self.s.dataforseo_login, self.s.dataforseo_password

    def status(self) -> dict:
        saved = bool(self.db.meta_get(self.LOGIN) and self.db.meta_get(self.PASSWORD))
        env = bool(self.s.dataforseo_login and self.s.dataforseo_password)
        login = self.auth()[0]
        return {
            "login": login or "",
            "password_set": saved or env,
            "source": "app" if saved else "env" if env else "none",
            "mock": self.s.dataforseo_mock,
        }

    def save(self, login: str, password: str | None) -> None:
        self.db.meta_set(self.LOGIN, login.strip())
        if password:
            self.db.meta_set(self.PASSWORD, password)

    def clear(self) -> None:
        self.db.meta_delete(self.LOGIN)
        self.db.meta_delete(self.PASSWORD)


class CredentialsIn(BaseModel):
    login: str = Field(min_length=3, max_length=200)
    # Empty = keep the saved password (the page never receives it back).
    password: str = Field(default="", max_length=200)


class TestIn(BaseModel):
    login: str = Field(default="", max_length=200)
    password: str = Field(default="", max_length=200)


async def test_connection(client: DataForSEOClient, creds: CredentialStore, body: TestIn) -> dict:
    saved_login, saved_pw = creds.auth()
    login = body.login.strip() or saved_login
    password = body.password or (saved_pw if login == saved_login else "")
    if not client.mock and not (login and password):
        raise DataForSEOError("Enter your API login and API password first.", 400)
    res = await client.call(EP_USER, None, method="GET", use_cache=False, auth=(login, password))
    info = (res["result"] or [{}])[0] or {}
    money = info.get("money") or {}
    return {"ok": True, "login": info.get("login") or login, "balance_usd": money.get("balance"),
            "mock": client.mock}


# ---------------------------------------------------------------------------
# Markets
# ---------------------------------------------------------------------------
class MarketService:
    def __init__(self, settings: Settings, db: Database, client: DataForSEOClient):
        self.s, self.db, self.client = settings, db, client

    def _auth(self) -> tuple[str, str]:
        return self.client.get_auth()

    async def ensure(self, force: bool = False) -> None:
        stamp = self.db.meta_get("markets_fetched_at")
        fresh = stamp and utcnow() - datetime.fromisoformat(stamp) < timedelta(days=self.s.locations_ttl_days)
        if fresh and not force and self.db.markets():
            return
        if not fresh and self.db.markets() and not self.client.mock and not all(self._auth()):
            return  # built-in list already loaded and still no login
        try:
            res = await self.client.call(EP_LOCATIONS, None, method="GET", ttl_days=self.s.locations_ttl_days,
                                         refresh=force)
            real = True
        except DataForSEOError:
            # No login yet (Phase 1 works without one): use a short built-in list until the real one loads.
            if self.db.markets():
                return
            res, real = mock.respond(EP_LOCATIONS, None)["tasks"][0], False
        rows = []
        for loc in res["result"] or []:
            if not loc or not loc.get("location_code"):
                continue
            for lang in loc.get("available_languages") or []:
                code = (lang or {}).get("language_code")
                if not code:
                    continue
                rows.append({
                    "location_code": int(loc["location_code"]), "location_name": loc.get("location_name") or "",
                    "country_iso_code": loc.get("country_iso_code"), "language_code": code,
                    "language_name": lang.get("language_name") or code,
                })
        if rows:
            self.db.replace_markets(rows)
            if real:
                self.db.meta_set("markets_fetched_at", utcnow().isoformat())

    async def list(self) -> dict:
        await self.ensure()
        markets = self.db.markets()
        default = next((m for m in markets if m["country_iso_code"] == self.s.default_country_iso
                        and m["language_code"] == self.s.default_language_code), None)
        return {"markets": markets, "default": default or (markets[0] if markets else None)}


# ---------------------------------------------------------------------------
# Audits
# ---------------------------------------------------------------------------
class AuditRequest(BaseModel):
    user_url: str = Field(min_length=8, max_length=2048)
    keyword: str = Field(min_length=1, max_length=120)
    competitor_url: str = Field(min_length=8, max_length=2048)
    location_code: int = 2036
    language_code: str = Field(default="en", max_length=10)
    project: str = Field(default="", max_length=120)
    notes: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    # "auto": normal fetch first, DataForSEO only if you choose it for a blocked page.
    # "dataforseo": read both pages through DataForSEO, so they are read the same way.
    read_via: Literal["auto", "dataforseo"] | None = None  # None = the READ_PAGES_VIA setting

    @field_validator("user_url", "competitor_url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if v and "://" not in v:
            v = "https://" + v
        try:
            return check_url_shape(v)
        except UnsafeURL as e:
            raise ValueError(str(e)) from None

    @field_validator("keyword", "project")
    @classmethod
    def _trim(cls, v: str) -> str:
        return " ".join(v.split())


class RetryIn(BaseModel):
    method: Literal["fetch", "dataforseo", "paste"]
    text: str = Field(default="", max_length=2_000_000)


class RunPatch(BaseModel):
    notes: str | None = Field(default=None, max_length=4000)
    tags: list[str] | None = Field(default=None, max_length=20)
    project: str | None = Field(default=None, max_length=120)


class AuditError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def page_from_snapshot(snap: dict) -> Page:
    names = {f.name for f in fields(Page)}
    data = {k: v for k, v in (snap.get("page") or {}).items() if k in names}
    return Page(**{**data, "text": snap.get("extracted_text") or ""})


class AuditService:
    def __init__(self, settings: Settings, db: Database, client: DataForSEOClient, markets: MarketService):
        self.s, self.db, self.client, self.markets = settings, db, client, markets
        self.http = None  # optional httpx.AsyncClient for page fetches (tests inject a fake one)

    def read_via(self) -> str:
        """Default way to read pages. Sample data mode can't read real pages through DataForSEO, so it uses "auto"."""
        if self.client.mock:
            return "auto"
        return "dataforseo" if self.s.read_pages_via == "dataforseo" else "auto"

    def estimate(self, read_via: str | None = None) -> dict:
        read_via = read_via or self.read_via()
        fallback = round(self.s.price_content_parsing + self.s.price_instant_pages, 5)
        pages = 2 * fallback if read_via == "dataforseo" else 0.0
        kw_max = 2 * ranked_estimate(self.s) if self.s.keyword_data else 0.0
        kw_typical = 2 * (self.s.price_labs_task + 100 * self.s.price_labs_item) if self.s.keyword_data else 0.0
        return {"estimated_usd": round(pages + kw_typical, 4), "max_usd": round(pages + kw_max, 4),
                "pages_usd": round(pages, 4), "keywords_usd": round(kw_typical, 4), "keywords_max_usd": round(kw_max, 4),
                "fallback_page_usd": fallback,
                "note": "Keyword data costs $0.012 a page plus $0.00012 for each keyword it returns, so most audits "
                        f"cost a few cents and at most about ${pages + kw_max:.2f}."}

    async def create(self, req: AuditRequest) -> int:
        try:
            await self.markets.ensure()
        except DataForSEOError:
            pass
        req.read_via = req.read_via or self.read_via()
        if req.read_via == "dataforseo" and not self.client.mock and not all(self.client.get_auth()):
            raise AuditError("The app reads both pages through DataForSEO, so it needs your DataForSEO API login. "
                             "Add it on the Settings page.")
        if req.user_url.rstrip("/") == req.competitor_url.rstrip("/"):
            raise AuditError("Your URL and the competitor URL are the same page.")
        market = self.db.market(req.location_code, req.language_code) or {}
        inputs = {**req.model_dump(), "location_name": market.get("location_name") or str(req.location_code),
                  "language_name": market.get("language_name") or req.language_code}
        return self.db.create_run(inputs)

    def rerun(self, run_id: int) -> int:
        run = self.db.get_run(run_id)
        if not run:
            raise AuditError("That audit was not found.", 404)
        return self.db.create_run({**run["inputs"], "project": run.get("project") or "", "notes": run["notes"],
                                   "tags": run["tags"]})

    def public_run(self, run_id: int) -> dict:
        run = self.db.get_run(run_id)
        if not run:
            raise AuditError("That audit was not found.", 404)
        pages = self.db.pages(run_id)
        run["pages"] = {role: {"url": p["url"], "status": p["status"], "error": p["error"],
                               "fetch_method": p["fetch_method"], "word_count": p["word_count"]}
                        for role, p in pages.items()}
        return run

    def page_text(self, run_id: int, role: str) -> dict:
        snap = self.db.pages(run_id).get(role)
        if not snap:
            raise AuditError("That page was not found.", 404)
        return {"url": snap["url"], "fetched_at": snap["fetched_at"], "fetch_method": snap["fetch_method"],
                "text": snap["extracted_text"] or ""}

    def patch(self, run_id: int, body: RunPatch) -> dict:
        if not self.db.get_run(run_id):
            raise AuditError("That audit was not found.", 404)
        fields_: dict = {}
        if body.notes is not None:
            fields_["notes"] = body.notes
        if body.tags is not None:
            fields_["tags"] = ",".join(t.strip().replace(",", " ") for t in body.tags if t.strip())
        if body.project is not None:
            fields_["project_id"] = self.db.project_id(body.project)
        if fields_:
            self.db.update_run(run_id, **fields_)
        return self.public_run(run_id)

    # ---- the pipeline ----------------------------------------------------
    async def process(self, run_id: int) -> None:
        """Fetch any page not yet fetched, then analyse when both are ready. Never raises."""
        try:
            pages = self.db.pages(run_id)
            run_via = (self.db.get_run(run_id) or {}).get("inputs", {}).get("read_via", "auto")
            for i, role in enumerate(ROLES):
                snap = pages[role]
                if snap["status"] == "ok":
                    continue
                who = "your page" if role == "user" else "the competitor page"
                self.db.update_run(run_id, status="running", progress={"step": f"Fetching {who}", "pct": 10 + 35 * i})
                if run_via == "dataforseo":
                    await self._fetch_dataforseo(run_id, role, snap["url"])
                else:
                    await self._fetch_one(run_id, role, snap["url"])
            await self._finish(run_id)
        except Exception as e:  # noqa: BLE001 - the run must end in a readable state
            log.exception("audit %s failed", run_id)
            self.db.update_run(run_id, status="failed",
                               progress={"step": "Something went wrong while analysing", "pct": 100, "error": str(e)})

    async def _fetch_one(self, run_id: int, role: str, url: str) -> None:
        page = Page(role=role, url=url)
        try:
            res = await fetch_html(url, self.s, self.http)
            page.final_url, page.http_status, page.fetched_at = res.url, res.http_status, res.fetched_at
            page = extract_html(res.html, page)
            self._save_ok(run_id, page)
        except FetchError as e:
            self.db.save_page(run_id, role, status="error", error=e.to_dict())
        except ExtractionError as e:
            self.db.save_page(run_id, role, status="error",
                              error={"code": "empty", "message": str(e),
                                     "hint": "Try the DataForSEO page fetch (it can run JavaScript), or paste the text."})

    async def _fetch_dataforseo(self, run_id: int, role: str, url: str) -> None:
        """Read a page through DataForSEO: content parsing for the text, Instant Pages for title, meta, headings."""
        try:
            res = await self.client.call(EP_CONTENT, {"url": url, "enable_javascript": True},
                                         estimate=self.s.price_content_parsing)
        except DataForSEOError as e:
            self.db.save_page(run_id, role, status="error",
                              error={"code": "dataforseo", "message": f"DataForSEO could not read the page: {e}",
                                     "hint": "Try the normal fetch, or paste the page text yourself."})
            return
        self.db.add_run_cost(run_id, res["cost"])
        page = Page(role=role, url=url, final_url=url, fetch_method="dataforseo", fetched_at=res["fetched_at"])
        head: dict = {}
        try:
            ip = await self.client.call(EP_INSTANT, {"url": url, "enable_javascript": True},
                                        estimate=self.s.price_instant_pages)
            self.db.add_run_cost(run_id, ip["cost"])
            head = (ip["result"] or [{}])[0] or {}
        except DataForSEOError as e:
            log.warning("instant_pages failed for %s: %s", url, e)
        try:
            page = from_content_parsing((res["result"] or [{}])[0], page)
            apply_instant_pages(head, page)
        except ExtractionError as e:
            self.db.save_page(run_id, role, status="error",
                              error={"code": "empty", "message": str(e), "hint": "Paste the page text yourself."})
            return
        self._save_ok(run_id, page)

    def _save_ok(self, run_id: int, page: Page) -> None:
        d = page.to_dict()
        text = d.pop("text")
        self.db.save_page(run_id, page.role, status="ok", page=d, text=text)

    async def _finish(self, run_id: int) -> None:
        pages = self.db.pages(run_id)
        if any(p["status"] != "ok" for p in pages.values()):
            self.db.update_run(run_id, status="needs_input",
                               progress={"step": "A page could not be fetched. Choose another way below.", "pct": 50})
            return
        self.db.update_run(run_id, status="running", progress={"step": "Analysing the writing", "pct": 85})
        run = self.db.get_run(run_id)
        rules = get_rules()
        page_objs, results = {}, {}
        tokens = {}
        for role in ROLES:
            page_objs[role] = page_from_snapshot(pages[role])
            tokens[role] = tokenize(page_objs[role].text)
        for role, other in (("user", "competitor"), ("competitor", "user")):
            ctx = AuditContext(keyword=run["keyword"], rules=rules, other_tokens=tokens[other])
            page = page_objs[role]
            results[role] = run_all(page, tokens[role], ctx)
            self.db.save_page(run_id, role, status="ok", page={k: v for k, v in page.to_dict().items() if k != "text"},
                              text=page.text, analysis={k: r.findings for k, r in results[role].items()})
        self.db.update_run(run_id, status="running",
                           progress={"step": "Getting the searches each page ranks for", "pct": 90})
        keywords = await self._keywords(run_id, run)
        semantic = None
        if keywords.get("available"):
            self.db.update_run(run_id, status="running",
                               progress={"step": "Matching keywords to page sections by meaning", "pct": 95})
            semantic = await self.semantic(run, page_objs, keywords, rules)
        report = build_report(run["inputs"], page_objs, results, rules, run["created_at"], keywords, semantic)
        report["actual_cost"] = round(self.db.get_run(run_id)["actual_cost"], 5)
        scores = {role: {"score": report["scores"][role]["score"], "grade": report["scores"][role]["grade"]}
                  for role in ROLES}
        self.db.update_run(run_id, status="done", scores=scores, report=report,
                           progress={"step": "Done", "pct": 100})

    async def semantic(self, run: dict, page_objs: dict, keywords: dict, rules: dict) -> dict:
        """Meaning matching (Phase 3). Never raises: if the model can't run, the report keeps word matching."""
        try:
            emb = make_embedder(self.s, self.db, run["inputs"].get("language_code") or "en")
            if emb is None:
                return {"available": False, "note": "Meaning matching is switched off (EMBEDDING_PROVIDER=off)."}
            return await asyncio.to_thread(semantic_mod.analyze, page_objs, keywords["user"], keywords["competitor"],
                                           run["keyword"], emb, rules)
        except EmbeddingError as e:
            log.warning("meaning matching failed for run %s: %s", run.get("id"), e)
            return {"available": False, "note": f"Meaning matching could not run, so \"In your copy?\" uses word "
                                                f"matching: {e}"}

    def labelling_rows(self, run_id: int) -> list[dict]:
        """Rows for the calibration sheet: every gap of a finished audit with its provisional label and evidence.
        Works on audits saved before Phase 3 too: the saved page text and keyword rows are matched again here
        (no DataForSEO call; the model runs locally)."""
        run = self.db.get_run(run_id)
        if not run:
            raise AuditError("That audit was not found.", 404)
        kd = (run.get("report") or {}).get("keyword_data") or {}
        if run["status"] != "done" or not kd.get("available"):
            raise AuditError("This audit has no keyword gaps to label.", 409)
        pages = {role: page_from_snapshot(p) for role, p in self.db.pages(run_id).items()}
        cache_user = self._cached_rows(run, "user")
        cache_comp = self._cached_rows(run, "competitor")
        if cache_user is None or cache_comp is None:
            raise AuditError("The keyword data for this audit is no longer cached. Re-run it, then download the "
                             "sheet from the new report.", 409)
        emb = make_embedder(self.s, self.db, run["inputs"].get("language_code") or "en")
        if emb is None:
            raise AuditError("Meaning matching is switched off (EMBEDDING_PROVIDER=off).", 409)
        try:
            sem = semantic_mod.analyze(pages, cache_user, cache_comp, run["keyword"], emb, get_rules())
        except EmbeddingError as e:
            raise AuditError(str(e), 503) from None
        gaps = {g["keyword"]: g for g in kd.get("gaps") or []}
        out = []
        for kw, r in sem["rows"].items():
            g = gaps.get(kw, {})
            ev, cev = r["evidence"] or {}, r["comp_evidence"] or {}
            out.append({"keyword": kw, "searches": g.get("search_volume"), "competitor_rank": g.get("competitor_rank"),
                        "app_label": r["coverage"], "exact_phrase": "yes" if r["exact"] else "no", "match_you": r["sim_user"], "match_competitor": r["sim_comp"],
                        "your_section": ev.get("heading", ""), "your_text": ev.get("text", ""),
                        "competitor_section": cev.get("heading", ""), "competitor_text": cev.get("text", ""),
                        "variant_of": r["variant_of"] or "", "model": sem["model"]})
        out.sort(key=lambda x: -(x["searches"] or 0))
        return out

    def _cached_rows(self, run: dict, role: str) -> list[dict] | None:
        """Ranked-keyword rows for a page from the API cache (any age), without calling DataForSEO."""
        from .keywords import EP_RANKED, page_target, parse_ranked
        from .db import cache_key
        url = self.db.pages(run["id"])[role]["url"]
        task = {"target": page_target(url), "location_code": int(run["inputs"].get("location_code") or 2036),
                "language_code": run["inputs"].get("language_code") or "en", "limit": self.s.ranked_keywords_limit,
                "item_types": ["organic"], "order_by": ["keyword_data.keyword_info.search_volume,desc"]}
        hit = self.db.cache_get(cache_key(EP_RANKED, [task]), ttl_days=3650)
        return None if hit is None else parse_ranked(hit["response"].get("result") or [])

    async def _keywords(self, run_id: int, run: dict) -> dict:
        """Ranked keywords for both pages (cached for CACHE_TTL_DAYS, so retries and re-runs don't pay twice).
        Never raises: if DataForSEO can't answer, the report still has the content checks."""
        if not self.s.keyword_data:
            return {"available": False, "note": "Keyword data is switched off (KEYWORD_DATA=false in .env)."}
        if not self.client.mock and not all(self.client.get_auth()):
            return {"available": False, "note": "Add your DataForSEO login on the Settings page to get keyword gaps."}
        inp = run["inputs"]
        loc, lang = int(inp.get("location_code") or 2036), inp.get("language_code") or "en"
        pages = self.db.pages(run_id)
        out: dict = {"available": True, "cost": 0.0, "fetched_at": None}
        try:
            for role in ROLES:
                res = await ranked_keywords(self.client, self.s, pages[role]["url"], loc, lang)
                out[role] = res["rows"]
                out["cost"] += res["cost"]
                out["fetched_at"] = min(filter(None, [out["fetched_at"], res["fetched_at"]]))
                self.db.add_run_cost(run_id, res["cost"])
            mine = {r["keyword"] for r in out["user"]}
            gap_rows = [r for r in out["competitor"] if r["keyword"] not in mine]
            extra = await enrich(self.client, self.s, gap_rows, loc, lang)
            out["cost"] += extra
            self.db.add_run_cost(run_id, extra)
        except DataForSEOError as e:
            log.warning("keyword data failed for run %s: %s", run_id, e)
            return {"available": False, "note": f"Keyword data could not be pulled from DataForSEO: {e}"}
        return out

    async def retry(self, run_id: int, role: str, body: RetryIn) -> dict:
        if role not in ROLES:
            raise AuditError("Unknown page.", 404)
        run = self.db.get_run(run_id)
        if not run:
            raise AuditError("That audit was not found.", 404)
        if run["status"] == "running":
            raise AuditError("This audit is still running.", 409)
        if run["status"] == "done" and body.method != "dataforseo":
            raise AuditError("This audit is finished. Use Re-run for a fresh one.", 409)
        url = self.db.pages(run_id)[role]["url"]
        if body.method == "fetch":
            await self._fetch_one(run_id, role, url)
        elif body.method == "paste":
            page = Page(role=role, url=url, fetch_method="paste", fetched_at=now_iso())
            try:
                page = extract_text(body.text, page)
            except ExtractionError as e:
                raise AuditError(str(e)) from None
            self._save_ok(run_id, page)
        else:
            await self._fetch_dataforseo(run_id, role, url)
        await self._finish(run_id)
        return self.public_run(run_id)
