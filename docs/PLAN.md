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
| `scoring/` | `plain_language.py` (bands), `scorer.py` (0 to 100 and grade, every part returned), `report.py` (verdict, check cards, metrics table, keyword section), `actions.py` (rule-based actions) |
| `keywords.py` | Ranked keywords for a page URL (DataForSEO Labs), flattened to rows; difficulty / intent lookups for keywords missing them |
| `core/embed.py` | Embedders (local fastembed model, OpenAI, a hashing stand-in for tests) and the `embedding_cache` wrapper |
| `core/sections.py` | Splits a page into title, meta, headings and ~120-word pieces under their heading |
| `analyzers/semantic.py` | Phase 3: closest section per keyword, Covered / Thin / Missing, coverage, near-duplicates, topic clusters, gap scores, missing and repeated sections, "Fits this page?", intent check |
| `intent_examples.toml` | Example searches per intent, used only for the intent check flag |
| `calibrate.py` | Labelling sheet and threshold fitting (`python -m app.calibrate sheet.csv`) |
| `analyzers/gaps.py` | Short / Medium / Long groups, gap rows, "in your copy?", tab summaries, coverage for the score |
| `export.py` | Excel workbook (Summary, Metrics, Keyword Gaps, Topics, Missing sections, Phrases, Over-used words, Actions, Vocabulary chart, Method) and CSV zip, from the saved report only |
| `db.py` | SQLite tables from the spec: `project`, `audit_run`, `page_snapshot` (one per role, holds the extracted text), `keyword_row` and `action` (unused: keyword rows and actions are stored in the report payload), `api_cache`, `api_calls`, `markets`, `meta` |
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
- **Coverage (25 points)**: the top 100 searches either page ranks for (by searches); each page gets the
  search-weighted share found in its copy (Yes = 1, Partly = 0.5). Without keyword data the other 75 points are scaled to 100.
- **Gaps**: competitor ranks top 100, you don't rank or rank below 20. Computed in app code from the two lists.
- **Actions**: gap keywords grouped greedily by the distinctive word with the most searches; value = searches /
  average difficulty (min 10); top third High. Plus thin copy, keyword over-use and missing title / H1 / meta.

## Choices made in Phase 3 (3a + 3b)

Plan and decisions: the Phase 3 plan doc reviewed with Deepu on 7 Dec 2026.

- **Model:** `all-MiniLM-L6-v2` through fastembed (ONNX Runtime), not sentence-transformers, to avoid PyTorch
  (1 GB+). Downloaded on first use into `data/models`. OpenAI is an option; the provider is one class.
- **Labels:** relative to the competitor, not one fixed number, because short keywords match everything loosely.
  Exact phrase on the page = Covered. Cut-offs in `rules.toml` `[semantic]`, provisional until calibrated.
- **Clusters:** average-link clustering in numpy with a similarity cut-off (no cluster count, outliers stay alone),
  not KMeans; no scikit-learn.
- **Storage:** results live in the saved report like the rest of Phase 2; vectors live once in `embedding_cache`
  (float16, keyed by model + text hash). The unused `keyword_row` / `action` tables are left as they are.
- **No AI text:** topic names are the biggest keyword, suggested headings are the competitor's own heading.
- **Fallback:** if the model can't run, the report keeps word matching and says why.

## Choices made in Phase 3 (3c + 3d)

- **Missing sections:** competitor body pieces are grouped by their heading; a heading is listed when the average
  best match of its pieces with any section of your page is below `section_missing_below` (0.55) and its closest piece
  is at least `section_relevance_min` (0.30) from the target keyword. At most `section_max` (8). Each becomes an
  "Add a section like ..." action (Medium, at most `max_section_actions` = 3), skipped when a topic action already
  suggests the same heading.
- **Repeats:** two pieces of your page under different headings with similarity at least `repeat_similarity` (0.90).
- **Fits this page?:** similarity of the keyword (or a topic's primary keywords) with the page purpose: title, H1,
  meta description and keyword. Good at `fit_good` (0.50), weak at `fit_weak` (0.35), below that "Better on another
  page". Those topics get no action of their own; they are listed together in one Low "Better on another page" note.
- **Intent check:** the keyword is compared with the example searches per intent in `intent_examples.toml` (mean of
  the `intent_k` = 5 closest). A flag shows only when the best intent beats DataForSEO's label by `intent_margin`
  (0.05). DataForSEO's label is never replaced, and no flag shows when it has no label.
- All of these cut-offs are provisional, like the 3a ones.

## DataForSEO calls

| When | Endpoint | Cost |
| --- | --- | --- |
| Country list (cached 30 days; built-in list without a login) | `GET /v3/dataforseo_labs/locations_and_languages` | free |
| Test connection | `GET /v3/appendix/user_data` | free |
| Reading each page (default `READ_PAGES_VIA=dataforseo`; with `auto` only when clicked for a blocked page) | `POST /v3/on_page/content_parsing/live` (body text) + `POST /v3/on_page/instant_pages` (title, meta, headings), both with `enable_javascript: true` | about $0.003 |

Keyword data (after both pages are read; cached 7 days, so retries and re-runs inside a week don't pay again):

| When | Endpoint | Cost |
| --- | --- | --- |
| Each page | `POST /v3/dataforseo_labs/google/ranked_keywords/live` (target = the page URL with `https://`, or DataForSEO returns the whole domain; organic, top 500 by searches) | $0.012 + $0.00012 per keyword returned |
| Gap keywords missing difficulty (up to 100) | `POST /v3/dataforseo_labs/google/bulk_keyword_difficulty/live` | $0.012 + $0.00012 per keyword |
| Gap keywords missing intent (up to 100) | `POST /v3/dataforseo_labs/google/search_intent/live` | $0.012 + $0.00012 per keyword |
