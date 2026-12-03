"""Fetch a page's HTML: a normal browser-like request first. When a site blocks it, the run stops for
that page and offers the fallbacks (DataForSEO page fetch, or paste the text), never a stack trace."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urljoin

import httpx

from ..config import Settings
from .safety import UnsafeURL, check_url_shape, check_url_target

BROWSER_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0.0.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}


@dataclass
class FetchResult:
    url: str             # final URL after redirects
    html: str
    http_status: int
    fetched_at: str
    method: str = "http"


class FetchError(Exception):
    """code: unsafe_url | blocked | not_found | http_error | timeout | network | not_html | too_large"""

    def __init__(self, code: str, message: str, hint: str = "", http_status: int | None = None):
        super().__init__(message)
        self.code, self.message, self.hint, self.http_status = code, message, hint, http_status

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "hint": self.hint, "http_status": self.http_status}


FALLBACK_HINT = "Try the DataForSEO page fetch, or paste the page text yourself."


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def fetch_html(url: str, settings: Settings, http: httpx.AsyncClient | None = None) -> FetchResult:
    try:
        url = check_url_shape(url)
    except UnsafeURL as e:
        raise FetchError("unsafe_url", str(e), "Check the address and try again.") from None

    own = http is None
    client = http or httpx.AsyncClient(headers=BROWSER_HEADERS, follow_redirects=False,
                                       timeout=httpx.Timeout(settings.fetch_timeout_seconds, connect=10.0))
    try:
        current = url
        for _ in range(settings.fetch_max_redirects + 1):
            try:
                await check_url_target(current, settings.allow_private_urls)
            except UnsafeURL as e:
                raise FetchError("unsafe_url", str(e), "Use the public address of the page.") from None
            try:
                async with client.stream("GET", current, headers=BROWSER_HEADERS) as r:
                    if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                        current = check_url_shape(urljoin(current, r.headers["location"]))
                        continue
                    _raise_for_status(r.status_code)
                    ctype = r.headers.get("content-type", "").lower()
                    if ctype and "html" not in ctype and "xml" not in ctype:
                        raise FetchError("not_html", f"That address returned a {ctype.split(';')[0]} file, not a web page.",
                                         "Check you copied the page address, not a file or image link.")
                    body = bytearray()
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) > settings.fetch_max_bytes:
                            raise FetchError("too_large", "That page is larger than the size limit.",
                                             "Paste the main text of the page instead.")
                    html = body.decode(r.encoding or "utf-8", errors="replace")
                    return FetchResult(url=str(r.url), html=html, http_status=r.status_code, fetched_at=now_iso())
            except UnsafeURL as e:
                raise FetchError("unsafe_url", str(e), "Use the public address of the page.") from None
            except httpx.TimeoutException:
                raise FetchError("timeout", "The site took too long to answer.", FALLBACK_HINT) from None
            except httpx.ConnectError as e:
                msg = str(e).lower()
                if "name or service" in msg or "nodename" in msg or "getaddrinfo" in msg or "resolve" in msg:
                    raise FetchError("network", "That website name could not be found.",
                                     "Check the spelling of the address.") from None
                raise FetchError("network", "Could not connect to that website.", FALLBACK_HINT) from None
            except httpx.HTTPError as e:
                raise FetchError("network", f"The request failed: {type(e).__name__}.", FALLBACK_HINT) from None
        raise FetchError("http_error", "The page redirected too many times.", FALLBACK_HINT)
    finally:
        if own:
            await client.aclose()


def _raise_for_status(status: int) -> None:
    if status < 400:
        return
    if status in (401, 403, 406, 429, 451, 503):
        raise FetchError("blocked", f"The site refused the request ({status}). Many shops block automated visits.",
                         FALLBACK_HINT, status)
    if status in (404, 410):
        raise FetchError("not_found", f"That page was not found ({status}).", "Check the address.", status)
    raise FetchError("http_error", f"The site answered with an error ({status}).", FALLBACK_HINT, status)
