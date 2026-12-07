"""SQLite storage: audits and page snapshots, API response cache, spend log, markets and saved credentials.

Plain sqlite3 like the other Search Lab apps. Tables follow the spec's data model, and one run holds many
page snapshots (by role), so multi-page audits later are a loop, not a new schema."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_cache (
    key TEXT PRIMARY KEY,
    endpoint TEXT NOT NULL,
    request_json TEXT NOT NULL,
    response_json TEXT NOT NULL,
    cost REAL NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    day TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    cost REAL NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_api_calls_day ON api_calls(day);
CREATE TABLE IF NOT EXISTS markets (
    location_code INTEGER NOT NULL,
    language_code TEXT NOT NULL,
    location_name TEXT NOT NULL,
    language_name TEXT NOT NULL,
    country_iso_code TEXT,
    PRIMARY KEY (location_code, language_code)
);
CREATE TABLE IF NOT EXISTS embedding_cache (
    model TEXT NOT NULL,               -- provider/model: vectors from different models never mix
    text_hash TEXT NOT NULL,           -- sha256 of the embedded text
    dims INTEGER NOT NULL,
    vector BLOB NOT NULL,              -- float16, unit length
    created_at TEXT NOT NULL,
    PRIMARY KEY (model, text_hash)
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS project (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_run (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER REFERENCES project(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    keyword TEXT NOT NULL,
    location_code INTEGER,
    location_name TEXT,
    language_code TEXT,
    language_name TEXT,
    status TEXT NOT NULL,              -- running | needs_input | done | failed
    progress_json TEXT NOT NULL DEFAULT '{}',
    inputs_json TEXT NOT NULL,
    scores_json TEXT,
    report_json TEXT,
    estimated_cost REAL NOT NULL DEFAULT 0,
    actual_cost REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_run_created ON audit_run(created_at);
CREATE TABLE IF NOT EXISTS page_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES audit_run(id) ON DELETE CASCADE,
    role TEXT NOT NULL,                -- user | competitor
    url TEXT NOT NULL,
    status TEXT NOT NULL,              -- pending | ok | error
    error_json TEXT,
    fetched_at TEXT,
    fetch_method TEXT,
    http_status INTEGER,
    title TEXT,
    meta_description TEXT,
    headings_json TEXT,
    extracted_text TEXT,
    word_count INTEGER,
    page_json TEXT,
    metrics_json TEXT,
    zipf_json TEXT,
    phrases_json TEXT,
    overused_json TEXT,
    UNIQUE(run_id, role)
);
CREATE TABLE IF NOT EXISTS keyword_row (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES audit_run(id) ON DELETE CASCADE,
    keyword TEXT NOT NULL,
    word_count INTEGER,
    grp TEXT,
    search_volume INTEGER,
    difficulty INTEGER,
    intent TEXT,
    user_rank INTEGER,
    competitor_rank INTEGER,
    in_user_copy TEXT,
    is_gap INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS action (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES audit_run(id) ON DELETE CASCADE,
    priority TEXT NOT NULL,
    title TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    linked_keywords_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'todo'
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cache_key(endpoint: str, body: Any) -> str:
    raw = endpoint + "|" + json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


class Database:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self.path = path
        self._conn.row_factory = sqlite3.Row
        if path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # ---- cache -------------------------------------------------------------
    def cache_get(self, key: str, ttl_days: int) -> dict | None:
        rows = self._all("SELECT response_json, fetched_at FROM api_cache WHERE key = ?", (key,))
        if not rows:
            return None
        fetched_at = datetime.fromisoformat(rows[0]["fetched_at"])
        if utcnow() - fetched_at > timedelta(days=ttl_days):
            return None
        return {"response": json.loads(rows[0]["response_json"]), "fetched_at": rows[0]["fetched_at"]}

    def cache_put(self, key: str, endpoint: str, body: Any, response: dict, cost: float) -> str:
        fetched_at = utcnow().isoformat()
        self._exec(
            "INSERT OR REPLACE INTO api_cache(key, endpoint, request_json, response_json, cost, fetched_at)"
            " VALUES (?,?,?,?,?,?)",
            (key, endpoint, json.dumps(body), json.dumps(response), cost, fetched_at),
        )
        return fetched_at

    # ---- embeddings (Phase 3) -----------------------------------------------
    def embeddings_get(self, model: str, hashes: list[str]) -> dict[str, tuple[int, bytes]]:
        out: dict[str, tuple[int, bytes]] = {}
        for i in range(0, len(hashes), 500):
            part = hashes[i:i + 500]
            q = ",".join("?" * len(part))
            for r in self._all(f"SELECT text_hash, dims, vector FROM embedding_cache WHERE model = ? AND text_hash IN ({q})",
                               (model, *part)):
                out[r["text_hash"]] = (int(r["dims"]), bytes(r["vector"]))
        return out

    def embeddings_put(self, model: str, rows: list[tuple[str, int, bytes]]) -> None:
        if not rows:
            return
        now = utcnow().isoformat()
        with self._lock:
            self._conn.executemany(
                "INSERT OR REPLACE INTO embedding_cache(model, text_hash, dims, vector, created_at) VALUES (?,?,?,?,?)",
                [(model, h, d, v, now) for h, d, v in rows])
            self._conn.commit()

    def embeddings_count(self, model: str | None = None) -> int:
        if model:
            return int(self._all("SELECT COUNT(*) AS n FROM embedding_cache WHERE model = ?", (model,))[0]["n"])
        return int(self._all("SELECT COUNT(*) AS n FROM embedding_cache")[0]["n"])

    # ---- spend -------------------------------------------------------------
    def log_call(self, endpoint: str, cost: float) -> None:
        now = utcnow()
        self._exec(
            "INSERT INTO api_calls(ts, day, endpoint, cost) VALUES (?,?,?,?)",
            (now.isoformat(), now.date().isoformat(), endpoint, cost),
        )

    def spend_today(self) -> float:
        rows = self._all(
            "SELECT COALESCE(SUM(cost), 0) AS s FROM api_calls WHERE day = ?", (utcnow().date().isoformat(),)
        )
        return float(rows[0]["s"])

    def spend_total(self) -> float:
        return float(self._all("SELECT COALESCE(SUM(cost), 0) AS s FROM api_calls")[0]["s"])

    # ---- meta (also holds the saved credentials) ----------------------------
    def meta_get(self, key: str) -> str | None:
        rows = self._all("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None

    def meta_set(self, key: str, value: str) -> None:
        self._exec("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, value))

    def meta_delete(self, key: str) -> None:
        self._exec("DELETE FROM meta WHERE key = ?", (key,))

    # ---- markets -----------------------------------------------------------
    def replace_markets(self, rows: list[dict]) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM markets")
            self._conn.executemany(
                "INSERT OR REPLACE INTO markets VALUES (?,?,?,?,?)",
                [(r["location_code"], r["language_code"], r["location_name"], r["language_name"],
                  r.get("country_iso_code")) for r in rows],
            )
            self._conn.commit()

    def markets(self) -> list[dict]:
        rows = self._all("SELECT * FROM markets ORDER BY location_name, language_name")
        return [dict(r) for r in rows]

    def market(self, location_code: int, language_code: str) -> dict | None:
        rows = self._all("SELECT * FROM markets WHERE location_code = ? AND language_code = ?",
                         (location_code, language_code))
        return dict(rows[0]) if rows else None

    # ---- audits ------------------------------------------------------------
    def project_id(self, name: str) -> int | None:
        name = (name or "").strip()
        if not name:
            return None
        self._exec("INSERT OR IGNORE INTO project(name, created_at) VALUES (?, ?)", (name, utcnow().isoformat()))
        return int(self._all("SELECT id FROM project WHERE name = ?", (name,))[0]["id"])

    def create_run(self, inputs: dict) -> int:
        now = utcnow().isoformat()
        cur = self._exec(
            "INSERT INTO audit_run(project_id, created_at, updated_at, keyword, location_code, location_name,"
            " language_code, language_name, status, progress_json, inputs_json, notes, tags)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (self.project_id(inputs.get("project", "")), now, now, inputs["keyword"], inputs.get("location_code"),
             inputs.get("location_name"), inputs.get("language_code"), inputs.get("language_name"), "running",
             json.dumps({"step": "Starting", "pct": 0}), json.dumps(inputs), inputs.get("notes", ""),
             ",".join(inputs.get("tags") or [])),
        )
        run_id = int(cur.lastrowid)
        for role, url in (("user", inputs["user_url"]), ("competitor", inputs["competitor_url"])):
            self._exec("INSERT INTO page_snapshot(run_id, role, url, status) VALUES (?,?,?, 'pending')",
                       (run_id, role, url))
        return run_id

    def update_run(self, run_id: int, **fields: Any) -> None:
        cols, vals = [], []
        for k, v in fields.items():
            if k in ("progress", "scores", "report"):
                k, v = f"{k}_json", json.dumps(v)
            cols.append(f"{k} = ?")
            vals.append(v)
        cols.append("updated_at = ?")
        vals.append(utcnow().isoformat())
        self._exec(f"UPDATE audit_run SET {', '.join(cols)} WHERE id = ?", (*vals, run_id))

    def add_run_cost(self, run_id: int, cost: float) -> None:
        self._exec("UPDATE audit_run SET actual_cost = actual_cost + ? WHERE id = ?", (cost, run_id))

    def save_page(self, run_id: int, role: str, *, status: str, error: dict | None = None, page: dict | None = None,
                  text: str | None = None, analysis: dict | None = None) -> None:
        p = page or {}
        a = analysis or {}
        self._exec(
            "UPDATE page_snapshot SET status=?, error_json=?, fetched_at=?, fetch_method=?, http_status=?, title=?,"
            " meta_description=?, headings_json=?, extracted_text=?, word_count=?, page_json=?, metrics_json=?,"
            " zipf_json=?, phrases_json=?, overused_json=? WHERE run_id=? AND role=?",
            (status, json.dumps(error) if error else None, p.get("fetched_at"), p.get("fetch_method"),
             p.get("http_status"), p.get("title"), p.get("meta_description"),
             json.dumps(p.get("headings")) if page else None, text,
             (a.get("metrics") or {}).get("words"), json.dumps(p) if page else None,
             json.dumps(a.get("metrics")) if a else None, json.dumps(a.get("zipf")) if a else None,
             json.dumps(a.get("phrases")) if a else None, json.dumps(a.get("overused")) if a else None,
             run_id, role),
        )

    def pages(self, run_id: int) -> dict[str, dict]:
        out = {}
        for r in self._all("SELECT * FROM page_snapshot WHERE run_id = ?", (run_id,)):
            d = dict(r)
            err, page = d.pop("error_json", None), d.pop("page_json", None)
            d["error"] = json.loads(err) if err else None
            d["page"] = json.loads(page) if page else None
            out[d["role"]] = d
        return out

    def get_run(self, run_id: int) -> dict | None:
        rows = self._all("SELECT r.*, p.name AS project FROM audit_run r LEFT JOIN project p ON p.id = r.project_id"
                         " WHERE r.id = ?", (run_id,))
        if not rows:
            return None
        return self._run_dict(rows[0])

    @staticmethod
    def _run_dict(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["inputs"] = json.loads(d.pop("inputs_json"))
        d["progress"] = json.loads(d.pop("progress_json") or "{}")
        sc = d.pop("scores_json", None)
        d["scores"] = json.loads(sc) if sc else None
        rep = d.pop("report_json", None)
        d["report"] = json.loads(rep) if rep else None
        d["tags"] = [t for t in (d.get("tags") or "").split(",") if t]
        return d

    def list_runs(self, q: str = "", project: str = "", date_from: str = "", date_to: str = "",
                  limit: int = 200) -> list[dict]:
        sql = ("SELECT r.id, r.created_at, r.keyword, r.location_name, r.language_code, r.status, r.scores_json,"
               " r.inputs_json, r.notes, r.tags, r.actual_cost, p.name AS project"
               " FROM audit_run r LEFT JOIN project p ON p.id = r.project_id WHERE 1=1")
        args: list[Any] = []
        if q:
            like = f"%{q.lower()}%"
            sql += " AND (lower(r.keyword) LIKE ? OR lower(r.inputs_json) LIKE ? OR lower(r.notes) LIKE ? OR lower(r.tags) LIKE ?)"
            args += [like, like, like, like]
        if project:
            sql += " AND p.name = ?"
            args.append(project)
        if date_from:
            sql += " AND r.created_at >= ?"
            args.append(date_from)
        if date_to:
            sql += " AND r.created_at < ?"
            args.append(date_to + "T99")
        sql += " ORDER BY r.id DESC LIMIT ?"
        args.append(limit)
        out = []
        for r in self._all(sql, tuple(args)):
            d = dict(r)
            inputs = json.loads(d.pop("inputs_json"))
            d["user_url"], d["competitor_url"] = inputs["user_url"], inputs["competitor_url"]
            sc = d.pop("scores_json", None)
            d["scores"] = json.loads(sc) if sc else None
            d["tags"] = [t for t in (d.get("tags") or "").split(",") if t]
            out.append(d)
        return out

    def projects(self) -> list[str]:
        return [r["name"] for r in self._all("SELECT name FROM project ORDER BY name")]

    def delete_run(self, run_id: int) -> bool:
        return self._exec("DELETE FROM audit_run WHERE id = ?", (run_id,)).rowcount > 0
