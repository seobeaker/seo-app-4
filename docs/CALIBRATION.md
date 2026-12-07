# Calibrating "In your copy?" (Covered / Thin / Missing)

The cut-offs that turn a similarity score into Covered, Thin or Missing are **provisional**. They were set from how
`all-MiniLM-L6-v2` usually scores short searches against paragraphs, not from your pages. About 60 rows labelled by
you set them properly. It takes about 30 minutes.

## 1. Get the sheets

1. Run (or Re-run) two or three audits you know well, ideally different kinds of page (a guide, a product or
   service page, a category page). Re-running reuses the cached keyword data, so it costs about $0.006.
2. At the bottom of each report, under **Method and data sources**, click **Download labelling sheet**. It also
   works on audits saved before Phase 3 (it re-matches the saved text; nothing is fetched).

## 2. Label about 60 rows in total

Open the CSV in Excel. For each row, read `keyword`, then `your_section` / `your_text` (the closest part of your
page) and `competitor_section` / `competitor_text`. Put one word in **your_label**:

| your_label | When |
| --- | --- |
| `covered` (or `c`) | Your page already answers this search about as well as the competitor's. |
| `thin` (or `t`) | Your page touches on it, but the competitor answers it clearly better. |
| `missing` (or `m`) | Nothing on your page answers it. |

Judge the whole page, not only the section shown: if another part of your page answers it, label it covered and
say so in `notes`. Leave rows you're unsure about empty; they are skipped. Aim for a mix: a sheet where everything
is "missing" can't set the cut-offs. Don't look at `app_label` first if you can avoid it.

## 3. Calibrate

Either send the filled sheets back in the project thread, or run it yourself: copy the sheets into the app's `data`
folder, then

```bash
docker compose exec backend python -m app.calibrate /data/labelling-audit-12.csv /data/labelling-audit-15.csv
```

It prints how often the current cut-offs agree with you, the best cut-offs it can find, the disagreements, and the
three lines to paste into `backend/app/rules.toml` under `[semantic]` (then set `provisional = false` and rebuild).

**Pass mark:** at least 80% agreement, with no label on more than 70% of the app's rows. If the local model can't
reach it, the next step is trying `EMBEDDING_PROVIDER=openai` on the same sheets, before changing anything else.

## Sections, fit and intent (3c, 3d)

Also provisional, checked by eye for now: `section_missing_below` 0.55, `section_relevance_min` 0.30,
`repeat_similarity` 0.90, `fit_good` 0.50, `fit_weak` 0.35, `intent_k` 5, `intent_margin` 0.05. If the "Sections the
competitor has that you don't" card lists sections you clearly cover, lower `section_missing_below`; if useful
keywords show "Better on another page", lower `fit_weak`. If the intent check flags too much, raise `intent_margin` or
add better examples to `intent_examples.toml`.

## Topic clusters

Clusters use `cluster_similarity` (0.70) and near-duplicates `duplicate_similarity` (0.93), both provisional too.
Check them by eye on the Topics card: if unrelated searches share a topic, raise `cluster_similarity` (0.75); if
obvious siblings sit apart, lower it (0.65).
