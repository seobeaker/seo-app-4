"""Pull the readable parts out of a page: title, meta description, headings, main text, image and link
counts. Main text comes from trafilatura (main-content extraction); plain tag stripping is the fallback."""
from __future__ import annotations

import copy
import json
import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

import lxml.html
import trafilatura

from ..rules import get_rules
from .tokenizer import words

DROP_ALWAYS = ("script", "style", "noscript", "template", "svg", "iframe", "object", "embed", "canvas")
DROP_CHROME = ("nav", "header", "footer", "aside", "form", "dialog", "button", "select")
CHROME_ROLES = ("navigation", "banner", "contentinfo", "search", "dialog", "complementary")
BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "br", "tr", "td", "th", "table", "h1", "h2",
         "h3", "h4", "h5", "h6", "blockquote", "dd", "dt", "figcaption", "summary", "details", "pre", "hr"}
_WS = re.compile(r"[ \t ]+")


@dataclass
class Page:
    role: str
    url: str
    final_url: str = ""
    fetch_method: str = "http"     # http | dataforseo | paste
    http_status: int | None = None
    fetched_at: str = ""
    title: str = ""
    meta_description: str = ""
    lang: str = ""
    headings: list[dict] = field(default_factory=list)   # [{"level": 2, "text": "..."}]
    text: str = ""
    extraction: str = ""          # main | plain | dataforseo | pasted
    images: dict = field(default_factory=lambda: {"total": 0, "with_alt": 0})
    links: dict = field(default_factory=lambda: {"internal": 0, "external": 0})
    schema_types: list[str] = field(default_factory=list)
    title_available: bool = True  # False when the fetch method can't see the <head>
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class ExtractionError(Exception):
    pass


def _clean(s: str | None) -> str:
    return _WS.sub(" ", s or "").strip()


def _drop(root, tags: tuple[str, ...], roles: tuple[str, ...] = ()) -> None:
    for el in list(root.iter()):
        if not isinstance(el.tag, str):
            el.drop_tree() if el.getparent() is not None else None
            continue
        if el.getparent() is None:
            continue
        if el.tag in tags or (roles and (el.get("role") or "").lower() in roles):
            el.drop_tree()


def _block_text(root) -> str:
    for el in root.iter():
        if isinstance(el.tag, str) and el.tag in BLOCK:
            el.tail = "\n" + (el.tail or "")
            if el.tag in ("li", "td", "th", "br", "h1", "h2", "h3", "h4", "h5", "h6", "p"):
                el.text = "\n" + (el.text or "")
    lines = (_clean(line) for line in root.text_content().splitlines())
    return "\n".join(line for line in lines if line)


def _schema_types(doc) -> list[str]:
    found: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            t = node.get("@type")
            for v in (t if isinstance(t, list) else [t]):
                if isinstance(v, str):
                    found.add(v)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for s in doc.xpath('//script[@type="application/ld+json"]'):
        try:
            walk(json.loads(s.text or ""))
        except (ValueError, TypeError):
            continue
    return sorted(found)


def extract_html(html: str, page: Page) -> Page:
    """Fill `page` from raw HTML."""
    if not html or not html.strip():
        raise ExtractionError("The page came back empty.")
    try:
        doc = lxml.html.fromstring(html.encode("utf-8", errors="replace"))
    except (ValueError, lxml.etree.ParserError) as e:
        raise ExtractionError(f"The page could not be read as HTML ({e}).") from None

    page.title = _clean(doc.findtext(".//title"))
    for m in doc.iter("meta"):
        if (m.get("name") or m.get("property") or "").lower() in ("description", "og:description"):
            if not page.meta_description or (m.get("name") or "").lower() == "description":
                page.meta_description = _clean(m.get("content"))
    html_el = doc if doc.tag == "html" else doc.getroottree().getroot()
    page.lang = (html_el.get("lang") or "").strip().lower()
    page.schema_types = _schema_types(doc)

    # Headings: keep <header> (articles often put the H1 there) but drop menus, footers and sidebars.
    hdoc = copy.deepcopy(doc)
    _drop(hdoc, DROP_ALWAYS + ("nav", "footer", "aside", "form", "dialog"), ("navigation", "contentinfo", "dialog"))
    page.headings = [{"level": int(h.tag[1]), "text": t} for h in hdoc.iter("h1", "h2", "h3", "h4", "h5", "h6")
                     if (t := _clean(h.text_content()))]

    body = copy.deepcopy(doc)
    _drop(body, DROP_ALWAYS + DROP_CHROME, CHROME_ROLES)
    host = (urlsplit(page.final_url or page.url).hostname or "").lower().removeprefix("www.")
    imgs = list(body.iter("img"))
    page.images = {"total": len(imgs), "with_alt": sum(1 for i in imgs if _clean(i.get("alt")))}
    internal = external = 0
    for a in body.iter("a"):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        h = (urlsplit(href).hostname or "").lower().removeprefix("www.")
        if not h or h == host or h.endswith("." + host):
            internal += 1
        else:
            external += 1
    page.links = {"internal": internal, "external": external}

    plain = _block_text(body)
    main = trafilatura.extract(html, include_comments=False, include_tables=True, favor_recall=True,
                               deduplicate=False) or ""
    plain_words, main_words = len(words(plain)), len(words(main))
    share = get_rules()["extract"]["min_main_share"]
    if main_words and main_words >= share * plain_words:
        page.text, page.extraction = main, "main"
    else:
        page.text, page.extraction = plain, "plain"
    if not words(page.text):
        raise ExtractionError("No readable text was found on the page. It may be built with JavaScript.")
    return page


def extract_text(text: str, page: Page) -> Page:
    """Pasted content: HTML is parsed as usual, plain text is used as is (lines starting with # are headings)."""
    if re.search(r"<(html|body|div|p|h[1-6])\b", text or "", re.I):
        page = extract_html(text, page)
        page.extraction = "pasted"
        return page
    lines = [ln.rstrip() for ln in (text or "").splitlines()]
    heads, body = [], []
    for ln in lines:
        m = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            heads.append({"level": len(m.group(1)), "text": _clean(m.group(2))})
            body.append(m.group(2))
        else:
            body.append(ln)
    page.headings = heads
    page.text = "\n".join(body).strip()
    page.extraction = "pasted"
    page.title_available = False
    if not words(page.text):
        raise ExtractionError("The pasted text has no words in it.")
    return page


def from_content_parsing(result: dict, page: Page) -> Page:
    """Build a page from a DataForSEO On-Page content parsing result (tasks[0].result[0])."""
    items = (result or {}).get("items") or []
    item = items[0] if items else {}
    pc = (item or {}).get("page_content") or {}
    heads: list[dict] = []
    parts: list[str] = []

    def take(block):
        for c in (block or {}).get("primary_content") or []:
            if c and c.get("text"):
                parts.append(_clean(c["text"]))
        for c in (block or {}).get("secondary_content") or []:
            if c and c.get("text"):
                parts.append(_clean(c["text"]))

    for topic in (pc.get("main_topic") or []) + (pc.get("secondary_topic") or []):
        if not topic:
            continue
        if topic.get("h_title"):
            heads.append({"level": int(topic.get("level") or 2), "text": _clean(topic["h_title"])})
            parts.append(_clean(topic["h_title"]))
        take(topic)
    page.headings = heads
    page.text = "\n".join(p for p in parts if p)
    page.http_status = item.get("status_code") if item else None
    page.extraction = "dataforseo"
    page.title_available = False
    h1 = next((h["text"] for h in heads if h["level"] == 1), "")
    page.title = h1
    if not words(page.text):
        raise ExtractionError("DataForSEO could not find readable text on that page either.")
    return page


def apply_instant_pages(result: dict, page: Page) -> Page:
    """Add title, meta description and headings from a DataForSEO On-Page Instant Pages result
    (tasks[0].result[0]). Accepts items[].meta or items[].html_page.meta."""
    items = (result or {}).get("items") or []
    item = (items[0] if items else None) or {}
    meta = item.get("meta") or (item.get("html_page") or {}).get("meta") or {}
    if not meta:
        page.warnings.append("The page title and meta description could not be read, so they are left out of the score.")
        return page
    page.title = _clean(meta.get("title"))
    page.meta_description = _clean(meta.get("description"))
    page.title_available = True
    htags = meta.get("htags") or {}
    heads = [{"level": int(k[1]), "text": _clean(t)} for k in ("h1", "h2", "h3", "h4", "h5", "h6")
             for t in (htags.get(k) or []) if isinstance(t, str) and _clean(t)]
    if heads:
        page.headings = heads
    return page
