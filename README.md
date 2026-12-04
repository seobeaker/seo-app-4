# Search Lab: Zipf Content Gap Auditor (seo-app-4)

Compare your page with a page that already ranks for your keyword, and see in plain English why yours may be
thinner: how much it says, how varied the writing is, and which phrases it leans on. Same Search Lab look and
setup as seo-app-1 to seo-app-3.

![Report (sample pages)](docs/screenshot.png)

**Status: Phase 2** (content analysis plus keyword data). Both pages' ranked keywords come from DataForSEO, with
keyword gaps, search intent, difficulty, rule-based actions and Excel / CSV export. Phase 3 adds comparing two runs
and tracking action status in the app.

## What it does

1. You enter **your URL**, the **target keyword**, a **competitor URL** that ranks for it, and the **market**
   (default Australia, English). A project / client label and notes are optional.
2. The app reads **both pages through DataForSEO** (On-Page content parsing for the text, Instant Pages for the
   title, meta description and headings), so both are always read the same way. About $0.003 a page, so about
   $0.006 an audit. Then it counts the words and runs the checks below.
3. The report is saved automatically. Open it again from **Saved audits** exactly as it was: reopening never
   fetches the pages again.

Report sections, written for readers who aren't SEOs: a **verdict** in one plain sentence with two
scores (each with a word such as "Needs work" or "Good") and four check cards (Length, Repetition, Reads
naturally, Word variety), each marked Ahead / On par / Behind with one thing to do (the Word variety card shows the
number on a small scale: closer to 1 = more natural); side-by-side metrics with plain statuses; the **Word bank**
(different words used, how much of the page its top 10 words take up, the most-repeated words with every over-used
word outlined, and one **Show the maths** toggle with the Zipf chart, alpha and R² and the score breakdown);
**Short vs long searches** each page ranks for (stacked bars, Short = 1 to 2 words, Medium = 3, Long = 4+);
**Keyword gaps** in tabs (All / Short / Medium / Long) with searches a month, difficulty, both ranks, whether the
phrase is already in your copy and search intent; most-used phrases; **Recommended actions** (High / Medium / Low
cards made by fixed rules); notes; and a method footer that says how and when each page was read (with the exact text it read).

### When DataForSEO can't read a page

The run stops for that page and offers:

- **Try DataForSEO again**
- **Try the normal fetch (free)**: the app's own browser-like request. Some shops block it (`403 Forbidden`).
- **Paste the page text**: copy the main text (or the HTML from View Source) into the box.

The report warns when the two pages ended up being read different ways. To read pages with the free normal fetch by
default instead, set `READ_PAGES_VIA=auto` in `.env`.

### The checks, in plain English

| Shown as | What it is |
| --- | --- |
| **Word variety** | The Zipf slope (alpha): how fast word counts fall from the most-used word down. Below 0.8 = too scattered / list-like, 0.8 to 1.2 = natural mix, above 1.2 = repeats a few words a lot. |
| **Natural writing score** | R squared of the Zipf fit, as a percentage. 90%+ reads naturally, 80 to 90% mostly natural, under 80% unusual pattern. |
| **Over-used words** | Words your page uses at least 2.5x as often (as a share of all words) as the page that ranks. Shown outlined in the Word bank. |
| **Most-used phrases** | 2- and 3-word phrases that start and end with a real word ("add to cart", "wedding guest"). |
| **Long phrases tied to the keyword** | Different 4-word phrases on the page that include a word from the keyword. |
| **Keyword gaps** | Searches the competitor's page ranks for (top 100) where yours doesn't rank, or ranks below position 20 (`weak_rank` in `rules.toml`). "In your copy?" is Yes when the phrase is in your text, Partly when at least half of its main words are. |
| **Recommended actions** | Gap searches grouped by the word they share ("Cover \"linen\" searches"), ranked by monthly searches / difficulty, plus fixed rules: thin copy, keyword over-use, keyword missing from the title, H1 or meta description. No AI: every number comes from the report. |
| **Score (0 to 100, A to D)** | Writing pattern 25, content depth 25, keyword balance 15, coverage 25 (how much of the top 100 searches either page ranks for, weighted by searches, appear in the page's copy), on-page basics 10. If keyword data isn't available, the score is worked out from the other 75. The score measures content, not ranking: a page that ranks lower (on links or authority) can still score higher. A title or meta description that couldn't be read is left out, not counted as missing. |

These are rules of thumb from ordinary writing, **not Google ranking factors**. Zipf's law is a diagnostic
lens. Every threshold, weight and label lives in [`backend/app/rules.toml`](backend/app/rules.toml), so you can
tune them without touching code. Pages under about 300 words are flagged as "treat as rough".

## 1. Start it (Docker, simplest)

Open Docker Desktop first, then in Terminal:

```bash
cd ~/Documents/SEO_Apps          # or wherever you keep the apps
git clone https://github.com/seobeaker/seo-app-4.git
cd seo-app-4
docker compose up -d --build
```

Open **http://localhost:8083**. It uses 8083 so it runs next to seo-app-1 (8080), seo-app-2 (8081) and
seo-app-3 (8082).

## 2. DataForSEO login (needed)

Pages are read through DataForSEO, so add your login before the first audit. Open **Settings** (gear icon), paste your **API** login and
**API** password from https://app.dataforseo.com/api-access, press **Test connection** (free), then **Save**. It is
saved only in `./data/app.db` on your computer. `.env` works too (`cp .env.example .env`).

`DATAFORSEO_MOCK=true` in `.env` makes DataForSEO calls return built-in samples for free. In that mode pages are
read with the normal fetch, so you can still try the app without spending.

## 3. Cost and safety

- An audit: about **$0.006** (two pages at about $0.003). The cost is shown before you run and the real cost,
  read from DataForSEO's response, is shown on the report.
- Daily spend cap (default $2, `DAILY_SPEND_CAP_USD`). DataForSEO answers are cached for 7 days.
- The backend refuses addresses on your computer or private network (basic SSRF protection), follows at most 5
  redirects (each one checked), stops at 5 MB, and treats page text as data only.

## Your data and backups

Everything (audits, the text each page had when it was read, cache, saved login) is in `./data/app.db` inside
the app folder. Back it up by copying that file while the app is stopped. To keep it in a synced folder, change
the `./data:/data` line in `docker-compose.yml` to that folder, for example
`~/Library/CloudStorage/OneDrive/seo-app-4-data:/data`. A "Download database" button comes in Phase 3.

## Development

```bash
# backend (Python 3.12)
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest                                    # 50 tests, no network
uvicorn app.main:app --reload --port 8004

# frontend (Node 22)
cd frontend && npm ci && npm test && npm run dev   # http://localhost:5176, proxies /api to :8004
```

Tech: Python FastAPI + httpx + trafilatura + NumPy + SQLite, React + TypeScript + Vite, Caddy in Docker.
How it works inside: [docs/PLAN.md](docs/PLAN.md). VPS deploy: [docs/DEPLOY.md](docs/DEPLOY.md).
