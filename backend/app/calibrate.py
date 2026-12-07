"""Calibrate the meaning-matching thresholds from hand-labelled rows (docs/CALIBRATION.md).

1. In the app, open a finished audit and choose "Download labelling sheet" (or GET /api/runs/<id>/labelling.csv).
2. Fill the `your_label` column with covered, thin or missing (c / t / m also work) for about 60 rows in total,
   across two or three audits. Leave a row empty to skip it.
3. Run:  docker compose exec backend python -m app.calibrate /data/labelling-audit-12.csv /data/labelling-audit-15.csv
   (copy the sheets into the ./data folder first), or send the filled sheets back to be calibrated.

It prints how often the current thresholds agree with your labels, the best thresholds it can find, and the lines to
paste into rules.toml under [semantic]. Pass mark: at least 80% agreement and no label on more than 70% of rows.
"""
from __future__ import annotations

import csv
import io
import sys
from collections import Counter
from itertools import product

from .analyzers.semantic import LABELS, label
from .rules import get_rules

COLUMNS = ["keyword", "searches", "competitor_rank", "app_label", "your_label", "notes", "exact_phrase", "match_you",
           "match_competitor", "your_section", "your_text", "competitor_section", "competitor_text", "variant_of",
           "model"]
SHORT = {"c": "covered", "t": "thin", "m": "missing"}


def sheet_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**r, "your_label": "", "notes": ""})
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM so Excel reads it as UTF-8


def read_labels(paths: list[str]) -> list[dict]:
    out = []
    for p in paths:
        with open(p, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                lab = (r.get("your_label") or "").strip().lower()
                lab = SHORT.get(lab, lab)
                if lab not in LABELS:
                    continue
                try:
                    out.append({"keyword": r["keyword"], "label": lab, "you": float(r["match_you"]),
                                "them": float(r["match_competitor"]),
                                "exact": (r.get("exact_phrase") or "").lower() == "yes", "model": r.get("model", "")})
                except (KeyError, ValueError):
                    continue
    return out


def score(rows: list[dict], sem: dict) -> tuple[float, Counter, Counter]:
    pred = [label(r["you"], r["them"], r["exact"], sem) for r in rows]
    agree = sum(p == r["label"] for p, r in zip(pred, rows))
    confusion = Counter((r["label"], p) for p, r in zip(pred, rows))
    return (agree / len(rows) if rows else 0.0), Counter(pred), confusion


def fit(rows: list[dict], current: dict) -> dict:
    """Grid search over the three label thresholds; ties go to the setting nearest the current one."""
    best, best_key = dict(current), None
    for mb, cm, ca in product([x / 100 for x in range(15, 66)], [x / 100 for x in range(0, 21)],
                              [x / 100 for x in range(55, 100, 5)]):
        sem = {**current, "missing_below": mb, "covered_margin": cm, "covered_at": ca}
        acc, dist, _ = score(rows, sem)
        top_share = max(dist.values()) / len(rows) if rows else 1
        dist_ok = top_share <= 0.7
        near = abs(mb - current["missing_below"]) + abs(cm - current["covered_margin"]) + abs(ca - current["covered_at"])
        key = (acc, dist_ok, -near)
        if best_key is None or key > best_key:
            best, best_key = sem, key
    return best


def report(rows: list[dict], current: dict) -> str:
    if not rows:
        return "No labelled rows found: fill the your_label column with covered, thin or missing."
    models = {r["model"] for r in rows if r["model"]}
    lines = [f"{len(rows)} labelled rows" + (f" from model {', '.join(sorted(models))}" if models else "") + ".",
             f"Your labels: {dict(Counter(r['label'] for r in rows))}"]
    if len(models) > 1:
        lines.append("Warning: the sheets come from different models. Calibrate one model at a time.")
    acc, dist, _ = score(rows, current)
    lines.append(f"Current thresholds agree on {acc:.0%} of rows; the app's labels would be {dict(dist)}.")
    best = fit(rows, current)
    acc2, dist2, conf = score(rows, best)
    top = max(dist2.values()) / len(rows)
    lines.append(f"Best thresholds agree on {acc2:.0%} of rows; labels {dict(dist2)}.")
    lines.append("Pass mark (80% agreement, no label over 70% of rows): " +
                 ("PASSED" if acc2 >= 0.8 and top <= 0.7 else "NOT MET"))
    misses = [f"  you said {a}, app says {b}: {n}" for (a, b), n in sorted(conf.items()) if a != b]
    if misses:
        lines.append("Disagreements:\n" + "\n".join(misses))
    lines.append("\nPaste into rules.toml under [semantic] (and set provisional = false):")
    for k in ("missing_below", "covered_margin", "covered_at"):
        lines.append(f"{k} = {best[k]:.2f}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 1
    rows = read_labels(argv)
    print(report(rows, dict(get_rules()["semantic"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
