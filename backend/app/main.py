"""FastAPI app: JSON API under /api. DataForSEO credentials stay on the server and are never sent back."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from .config import Settings, get_settings
from .dataforseo import DataForSEOClient, DataForSEOError
from .db import Database
from .export import build_csv_zip, build_xlsx
from .services import (AuditError, AuditRequest, AuditService, CredentialsIn, CredentialStore, MarketService,
                       RetryIn, RunPatch, TestIn, test_connection)

logging.basicConfig(level=logging.INFO)


def create_app(settings: Settings | None = None, client: DataForSEOClient | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.database_path)
        creds = CredentialStore(settings, db)
        c = client or DataForSEOClient(settings, db, get_auth=creds.auth)
        c.db = db
        c.get_auth = creds.auth
        app.state.db = db
        app.state.creds = creds
        app.state.client = c
        app.state.markets = MarketService(settings, db, c)
        app.state.audits = AuditService(settings, db, c, app.state.markets)
        yield
        await c.aclose()

    app = FastAPI(title="Search Lab: Zipf Content Gap Auditor", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DataForSEOError)
    async def dfs_error(_: Request, exc: DataForSEOError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    @app.exception_handler(AuditError)
    async def audit_error(_: Request, exc: AuditError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    def audits(request: Request) -> AuditService:
        return request.app.state.audits

    @app.get("/api/health")
    async def health(request: Request):
        st = request.app.state.creds.status()
        return {"ok": True, "mock": settings.dataforseo_mock, "credentials_set": st["password_set"],
                "phase": 2, "fallback_page_usd": round(settings.price_content_parsing + settings.price_instant_pages, 5),
                "read_via": request.app.state.audits.read_via(), "keyword_data": settings.keyword_data,
                "keywords_page_usd": round(settings.price_labs_task, 4),
                "keywords_max_usd": round(2 * (settings.price_labs_task
                                               + settings.ranked_keywords_limit * settings.price_labs_item), 4)}

    @app.get("/api/usage")
    async def usage(request: Request):
        db: Database = request.app.state.db
        return {"spent_today_usd": round(db.spend_today(), 4), "spent_total_usd": round(db.spend_total(), 4),
                "cap_usd": settings.daily_spend_cap_usd}

    # ---- settings ----------------------------------------------------------
    @app.get("/api/settings")
    async def get_creds(request: Request):
        return request.app.state.creds.status()

    @app.put("/api/settings")
    async def save_creds(body: CredentialsIn, request: Request):
        creds: CredentialStore = request.app.state.creds
        if not body.password and creds.status()["source"] != "app":
            raise HTTPException(400, "Enter your API password.")
        creds.save(body.login, body.password or None)
        return creds.status()

    @app.delete("/api/settings")
    async def clear_creds(request: Request):
        request.app.state.creds.clear()
        return request.app.state.creds.status()

    @app.post("/api/settings/test")
    async def test_creds(body: TestIn, request: Request):
        return await test_connection(request.app.state.client, request.app.state.creds, body)

    # ---- markets -----------------------------------------------------------
    @app.get("/api/markets")
    async def markets(request: Request, refresh: bool = False):
        svc: MarketService = request.app.state.markets
        if refresh:
            await svc.ensure(force=True)
        return await svc.list()

    # ---- audits ------------------------------------------------------------
    @app.post("/api/runs/estimate")
    async def estimate(request: Request):
        return audits(request).estimate()

    @app.post("/api/runs")
    async def create_run(body: AuditRequest, request: Request, bg: BackgroundTasks):
        svc = audits(request)
        run_id = await svc.create(body)
        bg.add_task(svc.process, run_id)
        return svc.public_run(run_id)

    @app.get("/api/runs")
    async def list_runs(request: Request, q: str = "", project: str = "", date_from: str = "", date_to: str = ""):
        db: Database = request.app.state.db
        return {"runs": db.list_runs(q=q, project=project, date_from=date_from, date_to=date_to),
                "projects": db.projects()}

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: int, request: Request):
        return audits(request).public_run(run_id)

    @app.get("/api/runs/{run_id}/report")
    async def get_report(run_id: int, request: Request):
        run = audits(request).public_run(run_id)
        if not run["report"]:
            raise HTTPException(409, "This audit has no report yet.")
        return run["report"]

    def _export_run(request: Request, run_id: int) -> dict:
        run = audits(request).public_run(run_id)
        if not run["report"]:
            raise HTTPException(409, "This audit has no report yet.")
        return run

    def _name(run: dict, ext: str) -> str:
        slug = "".join(ch if ch.isalnum() else "-" for ch in run["keyword"].lower()).strip("-")[:40] or "audit"
        return f"content-gap-{slug}-{run['id']}.{ext}"

    @app.get("/api/runs/{run_id}/export.xlsx")
    async def export_xlsx(run_id: int, request: Request):
        run = _export_run(request, run_id)
        return Response(build_xlsx(run),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{_name(run, "xlsx")}"'})

    @app.get("/api/runs/{run_id}/export.csv")
    async def export_csv(run_id: int, request: Request):
        run = _export_run(request, run_id)
        return Response(build_csv_zip(run), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{_name(run, "zip")}"'})

    @app.get("/api/runs/{run_id}/labelling.csv")
    async def labelling_csv(run_id: int, request: Request):
        """Calibration sheet for the meaning-matching thresholds (see docs/CALIBRATION.md)."""
        import asyncio
        from .calibrate import sheet_csv
        rows = await asyncio.to_thread(audits(request).labelling_rows, run_id)
        return Response(sheet_csv(rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="labelling-audit-{run_id}.csv"'})

    @app.get("/api/runs/{run_id}/pages/{role}/text")
    async def page_text(run_id: int, role: str, request: Request):
        return audits(request).page_text(run_id, role)

    @app.post("/api/runs/{run_id}/pages/{role}/retry")
    async def retry_page(run_id: int, role: str, body: RetryIn, request: Request):
        return await audits(request).retry(run_id, role, body)

    @app.post("/api/runs/{run_id}/rerun")
    async def rerun(run_id: int, request: Request, bg: BackgroundTasks):
        svc = audits(request)
        new_id = svc.rerun(run_id)
        bg.add_task(svc.process, new_id)
        return svc.public_run(new_id)

    @app.patch("/api/runs/{run_id}")
    async def patch_run(run_id: int, body: RunPatch, request: Request):
        return audits(request).patch(run_id, body)

    @app.delete("/api/runs/{run_id}")
    async def delete_run(run_id: int, request: Request):
        if not request.app.state.db.delete_run(run_id):
            raise HTTPException(404, "That audit was not found.")
        return {"ok": True}

    return app


app = create_app()
