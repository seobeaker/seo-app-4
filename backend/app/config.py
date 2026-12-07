"""App settings, read from environment variables / the .env file.

DataForSEO credentials normally come from the in-app Settings page (saved in the local SQLite file,
never committed). DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD in .env still work as a fallback.
Analysis thresholds, weights and wording live in rules.toml, not here.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Optional fallback credentials (the Settings page takes priority). Never sent to the browser.
    dataforseo_login: str = ""
    dataforseo_password: str = ""
    dataforseo_base_url: str = "https://api.dataforseo.com/v3"

    # Serve bundled sample responses instead of calling the API (no creds, no cost).
    dataforseo_mock: bool = False

    # Storage
    database_path: str = str(ROOT / "data" / "app.db")
    cache_ttl_days: int = 7
    locations_ttl_days: int = 30

    # Spend control (USD). 0 = no cap.
    daily_spend_cap_usd: float = 2.0

    # DataForSEO page fetch (On-Page content parsing, used only when you choose it for a blocked page).
    # Used only for the estimate shown before you click. The real cost is read from the response.
    # Check https://dataforseo.com/pricing/on-page/onpage-api.
    price_content_parsing: float = 0.0015
    # Instant Pages (same fallback): title, meta description and headings, which content parsing doesn't return.
    price_instant_pages: float = 0.0015

    # Keyword data (DataForSEO Labs ranked keywords). Price per call and per returned keyword, used only for the
    # estimate; the real cost is read from the response. Check https://dataforseo.com/pricing/dataforseo-labs.
    keyword_data: bool = True      # false = content checks only (no ranked keywords, no cost for them)
    ranked_keywords_limit: int = 500
    price_labs_task: float = 0.012
    price_labs_item: float = 0.00012
    # Keywords missing difficulty or intent in the ranked-keywords answer are looked up for at most this many gaps.
    enrich_limit: int = 100

    # How pages are read. "dataforseo" (default): both pages through DataForSEO On-Page (content parsing +
    # Instant Pages), so they are always read the same way (about $0.003 a page). "auto": a free normal fetch first,
    # DataForSEO only when you choose it for a blocked page. Sample data mode always uses "auto".
    read_pages_via: str = "dataforseo"

    # Meaning matching (Phase 3): "In your copy?" labels and topic clusters from text embeddings.
    # local = a small model that runs on this computer through fastembed (ONNX, no PyTorch, no API cost; downloaded
    # once, about 90 MB, into EMBEDDING_CACHE_DIR). openai = OpenAI's API (needs OPENAI_API_KEY; about $0.0004 an
    # audit). hash = a word-overlap stand-in with no model, for tests only. off = word matching only (Phase 2).
    # Vectors from different models are never mixed: the cache is keyed by model, so changing the model simply
    # embeds again.
    embedding_provider: str = "local"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    # Used for markets whose language isn't English.
    embedding_model_multilingual: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_cache_dir: str = ""          # empty = a "models" folder next to the database
    openai_api_key: str = ""
    openai_embedding_model: str = "text-embedding-3-small"

    # Page fetching
    fetch_timeout_seconds: float = 20.0
    fetch_max_bytes: int = 5_000_000
    fetch_max_redirects: int = 5
    # Only for tests and local development: allow fetching localhost / private network addresses.
    allow_private_urls: bool = False

    # Defaults for the UI
    default_country_iso: str = "AU"
    default_language_code: str = "en"

    cors_origins: str = "http://localhost:5176"


@lru_cache
def get_settings() -> Settings:
    return Settings()
