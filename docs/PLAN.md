# How seo-app-4 works

## Pipeline

```
Inputs -> fetch both pages -> extract main content -> tokenize -> analyzers (each page)
       -> plain-language labels -> score -> report payload -> saved in SQLite -> report screen
```

A run is created with status `running` and processed in a FastAPI background task. The page polls
`GET /api/runs/{id}`. If a page can't be fetched the run becomes `needs_input` and the report screen offers
Try again / DataForSEO page fetch / paste for that page (`POST /api/runs/{id}/pages/{role}/retry`). When both
pages are read, the analysis runs and the full report payload is stored in `audit_run.report_json`, so
reopening a run renders stored data only.

## Code map

| Path | Job |
| --- | --- |
| `backend/app/rules.toml` | Every threshold, weight, label and block pattern |
| `core/safety.py` | URL checks (http/https only, no private / loopback / link-local / metadata addresses, re-checked on every redirect) |
| `core/fetcher.py` | Browser-like request, 20 s timeout, 5 MB cap, plain error codes: `blocked`, `not_found`, `timeout`, `network`, `not_html`, `too_large`, `unsafe_url` |
| `core/extractor.py` | Title, meta description, headings, image alt and link counts, JSON-LD types; main text by trafilatura with plain tag stripping as fallback (used when trafilatura keeps under 40% of the words, common on category pages); DataForSEO content parsing and pasted text |
| `core/tokenizer.py` | `tokens_all` (stop words kept), `tokens_content` (removed), sentence segments, phrase counts |
| `analyzers/` | `zipf`, `overused`, `phrases`, `metrics`. Each is `analyze(page, tokens, ctx) -> {scores, findings, chart_data}` and runs in order from `analyzers/base.py` |
| `scoring/` | `plain_language.py` (bands), `scorer.py` (0 to 100 and grade, every part returned), `report.py` (verdict, stats, metrics table, reading sentences) |
| `db.py` | SQLite tables from the spec: `project`, `audit_run`, `page_snapshot` (one per role, holds the extracted text), `keyword_row` and `action` (Phase 2), `api_cache`, `api_calls`, `markets`, `meta` |
| `dataforseo.py` | Same client as seo-app-3: retries, cache, real cost from the response, daily cap, sample mode |

## Choices made in Phase 1

- **Zipf fit** uses words used at least twice (the flat tail of single-use words bends the slope on short
  pages). `trim_single_use_tail = false` in `rules.toml` fits all ranks. Tested with generated text of known slope.
- **Tied counts** share their average rank.
- **Over-used words** compare each word's share of your page with its share of the page that ranks
  (chosen with Deepu on 3 Dec 2026). The spec's original rule, comparing with the page's own fitted curve, is kept
  as `method = "zipf_curve"`; it rarely flags the most repeated words because they set the top of the curve.
- **Phrases** are counted inside sentences and must start and end with a content word, so "add to cart" stays
  readable instead of becoming "add cart".
- **Keyword density** = keyword phrase occurrences (last word may be plural) / all words x 100.
- **Score in Phase 1** leaves out the 25-point coverage part and scales the other 75 to 100 ("content-only").

## DataForSEO calls

| When | Endpoint | Cost |
| --- | --- | --- |
| Country list (cached 30 days; built-in list without a login) | `GET /v3/dataforseo_labs/locations_and_languages` | free |
| Test connection | `GET /v3/appendix/user_data` | free |
| Reading each page (default `READ_PAGES_VIA=dataforseo`; with `auto` only when clicked for a blocked page) | `POST /v3/on_page/content_parsing/live` (body text) + `POST /v3/on_page/instant_pages` (title, meta, headings), both with `enable_javascript: true` | about $0.003 |

Phase 2 adds `dataforseo_labs/google/ranked_keywords/live` for both page URLs (the page target must start with
`https://` or DataForSEO returns the whole domain), with intent and difficulty read from the same response and
`search_intent/live` / `bulk_keyword_difficulty/live` only for keywords missing them.
