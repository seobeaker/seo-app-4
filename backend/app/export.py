"""Excel and CSV export, built only from a saved report (never calls DataForSEO)."""
from __future__ import annotations

import csv
import io
import zipfile

from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

DARK = PatternFill("solid", fgColor="111318")
WHITE_BOLD = Font(bold=True, color="FFFFFF")
ORANGE, BLUE = "FF6B4A", "2F7CF0"
FILLS = {"ok": PatternFill("solid", fgColor="E5F6EE"), "warn": PatternFill("solid", fgColor="FDF4DD"),
         "bad": PatternFill("solid", fgColor="FBE9E9")}
STATUS = {"Ahead": "ok", "Good": "ok", "Quick fix": "warn", "Too rare": "warn", "Behind": "bad", "Too often": "bad",
          "High": "bad", "Medium": "warn", "Low": "ok"}
IN_COPY = {"yes": "Yes", "partly": "Partly", "no": "No"}
GROUP = {"short": "Short (1-2 words)", "medium": "Medium (3 words)", "long": "Long (4+ words)"}
COVERAGE = {"covered": "Covered", "thin": "Thin", "missing": "Missing"}
FIT = {"good": "Good fit", "weak": "Weak fit", "poor": "Better on another page"}
STATUS.update({"Covered": "ok", "Thin": "warn", "Missing": "bad"})

GAP_HEADERS = ["Keyword", "Group", "Searches/mo", "Difficulty (0-100)", "Competitor rank", "Your rank", "In your copy?",
               "Search intent"]
SEM_HEADERS = ["In your copy? (meaning)", "Match: you", "Match: competitor", "Closest section on your page", "Topic",
               "Variant of", "Fits this page?", "Intent check"]
TOPIC_HEADERS = ["Topic", "Keywords", "Searches/mo", "Your coverage (0-100)", "Competitor coverage (0-100)",
                 "Gap score (0-100)", "Status", "Suggested heading", "Missing keywords", "Fits this page?"]
SECTION_HEADERS = ["Competitor heading", "Words", "What it says", "Best match on your page (0-1)",
                   "Closest section on your page", "Gap keywords under it", "Searches/mo"]
REPEAT_HEADERS = ["Similarity (0-1)", "Section A", "Section B"]


METRIC_HEADERS = ["Group", "What we checked", "You", "Competitor", "Status", "What to do", "What it measures"]
METRIC_GROUP = {"length": "Length and depth", "reading": "How it reads", "keyword": "Keyword and basics"}


def metric_sheet_rows(rep: dict) -> list[list]:
    """The comparison table as rows; reports saved before the grouped table have no group or advice."""
    return [[METRIC_GROUP.get(m.get("group"), ""), m["label"], _val(m["user"]), _val(m["competitor"]), m["status"],
             m.get("do") or "", m["meaning"]] for m in rep["metrics_table"]]


def gap_table(kd: dict, xlsx: bool = False) -> tuple[list[str], list[list]]:
    """Keyword gap headers and rows; meaning-matching columns are added when the report has them (Phase 3)."""
    sem = kd.get("semantic") or {}
    on = bool(sem.get("available"))
    names = {t["id"]: t["label"] for t in sem.get("clusters") or []}
    rows = []
    for g in kd.get("gaps") or []:
        num = (lambda v: v) if xlsx else _val
        row = [g["keyword"], GROUP[g["group"]], num(g["search_volume"]), num(g["difficulty"]), num(g["competitor_rank"]),
               g["user_rank"] if g["user_rank"] is not None else "Not ranking", IN_COPY[g["in_copy"]],
               ((g["intent"] or "").capitalize() or "-") if xlsx else (g["intent"] or "")]
        if on:
            ev = g.get("evidence") or {}
            row += [COVERAGE.get(g.get("coverage"), "-"), g.get("sim_user"), g.get("sim_comp"),
                    _join(ev.get("heading"), ev.get("text")),
                    names.get(g.get("topic"), ""), g.get("variant_of") or "",
                    FIT.get(g.get("fit_label"), "-"), _intent_note(g)]
        rows.append(row)
    return GAP_HEADERS + (SEM_HEADERS if on else []), rows


def _intent_note(g: dict) -> str:
    """The intent check never replaces DataForSEO's label: it only says when the text reads differently."""
    if not g.get("intent_check"):
        return ""
    return f"Reads more {g['intent_check']} than {g.get('intent') or 'labelled'}"


def section_rows(kd: dict) -> tuple[list[list], list[list]]:
    """Competitor sections with no close match on your page, and sections on your page that repeat each other."""
    sem = kd.get("semantic") or {}
    if not sem.get("available"):
        return [], []
    miss = [[m["heading"], m["words"], m["text"], m["match"],
             _join((m.get("closest") or {}).get("heading"), (m.get("closest") or {}).get("text")),
             ", ".join(m["keywords"]), m["volume"]] for m in sem.get("missing_sections") or []]
    reps = [[r["similarity"], _join(r["a"]["heading"], r["a"]["text"]), _join(r["b"]["heading"], r["b"]["text"])]
            for r in sem.get("repeats") or []]
    return miss, reps


def _join(heading: str | None, text: str | None) -> str:
    """Heading and text as one cell: "Heading: text", without doubling the heading's own punctuation."""
    h, t = (heading or "").strip(), (text or "").strip()
    if not h:
        return t
    return f"{h} {t}" if h[-1] in ".?!:" else f"{h}: {t}"


def topic_rows(kd: dict) -> list[list]:
    sem = kd.get("semantic") or {}
    return [[t["label"], ", ".join(t["keywords"]), t["volume"], t["user_coverage"], t["competitor_coverage"],
             t["gap_score"], COVERAGE[t["status"]], t["suggested_heading"], ", ".join(t["missing_keywords"]),
             FIT.get(t.get("fit_label"), "-")]
            for t in sem.get("clusters") or []] if sem.get("available") else []


def _status_fill(v: str) -> PatternFill | None:
    if v.startswith("Add to"):
        return FILLS["warn"]
    k = STATUS.get(v)
    return FILLS[k] if k else None


def _table(ws, headers: list[str], rows: list[list], widths: list[int], status_col: int | None = None,
           filters: bool = True, start_row: int = 1) -> None:
    for i, h in enumerate(headers, start=1):
        c = ws.cell(row=start_row, column=i, value=h)
        c.fill, c.font = DARK, WHITE_BOLD
        c.alignment = Alignment(vertical="center")
    for r, row in enumerate(rows, start=start_row + 1):
        for i, v in enumerate(row, start=1):
            c = ws.cell(row=r, column=i, value=v)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                c.number_format = "#,##0" if float(v).is_integer() else "#,##0.00"
            if status_col == i and isinstance(v, str):
                f = _status_fill(v)
                if f:
                    c.fill = f
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    if start_row == 1:
        ws.freeze_panes = "A2"
    if filters and rows:
        ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(headers))}{start_row + len(rows)}"


def headline_text(rep: dict) -> str:
    if rep.get("headline"):
        return "".join(p["text"] for p in rep["headline"])
    return " ".join(rep.get("verdict") or [])


def _val(v):
    return "-" if v is None else v


def build_xlsx(run: dict) -> bytes:
    rep = run["report"]
    u, c = rep["pages"]["user"], rep["pages"]["competitor"]
    kd = rep.get("keyword_data") or {}
    wb = Workbook()

    # Summary
    ws = wb.active
    ws.title = "Summary"
    words = rep.get("score_words") or {}
    info = [
        ("Keyword", run["keyword"]),
        ("Your page", u["page"]["url"]),
        ("Competitor", c["page"]["url"]),
        ("Market", f'{run.get("location_name") or ""}, {run.get("language_name") or ""}'),
        ("Run date", run["created_at"][:16].replace("T", " ") + " UTC"),
        ("Keyword data pulled", (kd.get("fetched_at") or "")[:16].replace("T", " ") or "Not available"),
        ("Your score", rep["scores"]["user"]["score"]),
        ("Your grade", f'{rep["scores"]["user"]["grade"]} ({words.get("user", "")})'.replace(" ()", "")),
        ("Competitor score", rep["scores"]["competitor"]["score"]),
        ("Competitor grade", f'{rep["scores"]["competitor"]["grade"]} ({words.get("competitor", "")})'.replace(" ()", "")),
        ("Verdict", headline_text(rep)),
        ("DataForSEO cost (USD)", rep.get("actual_cost", 0)),
    ]
    _table(ws, ["Item", "Value"], [list(r) for r in info], [24, 110], filters=False)
    ws["B12"].alignment = Alignment(wrap_text=True, vertical="top")
    ws["B2"].font, ws["B3"].font = Font(color=ORANGE), Font(color=BLUE)
    ws["B13"].number_format = "$0.0000"
    top = (rep.get("actions") or [])[:5]
    r0 = len(info) + 3
    ws.cell(row=r0, column=1, value="Top actions").font = Font(bold=True)
    _table(ws, ["Priority", "Action"], [[a["priority"], a["title"]] for a in top], [24, 110], status_col=1,
           filters=False, start_row=r0 + 1)

    # Metrics
    ws = wb.create_sheet("Metrics")
    rows = metric_sheet_rows(rep)
    rows += [["How it reads", "Zipf slope (alpha)", _val(u["zipf"]["alpha"]), _val(c["zipf"]["alpha"]), "", "",
              "How fast word counts fall from the most-used word down (natural about 0.8 to 1.2)"],
             ["How it reads", "Zipf fit (R squared)", _val(u["zipf"]["r2"]), _val(c["zipf"]["r2"]), "", "",
              "How closely the page follows that pattern (natural 0.90 and above)"]]
    _table(ws, METRIC_HEADERS, rows, [18, 34, 16, 16, 14, 60, 70],
           status_col=5)
    ws["C1"].fill, ws["D1"].fill = PatternFill("solid", fgColor=ORANGE), PatternFill("solid", fgColor=BLUE)
    for row in ws.iter_rows(min_row=2, max_col=7):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    # Keyword gaps
    ws = wb.create_sheet("Keyword Gaps")
    headers, rows = gap_table(kd, xlsx=True)
    _table(ws, headers, rows, [44, 18, 14, 18, 16, 14, 14, 16, 20, 12, 16, 70, 34, 30, 22, 30][: len(headers)],
           status_col=9 if len(headers) > len(GAP_HEADERS) else None)
    if not kd.get("available"):
        ws["A2"] = kd.get("note") or "Keyword data was not available for this audit."

    # Topics (Phase 3 meaning matching)
    trows = topic_rows(kd)
    if trows:
        ws = wb.create_sheet("Topics")
        _table(ws, TOPIC_HEADERS, trows, [36, 70, 14, 16, 18, 14, 12, 40, 50, 22], status_col=7)
        for row in ws.iter_rows(min_row=2, max_col=10):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")

    # Missing sections and repeats (Phase 3c)
    miss, reps = section_rows(kd)
    if miss or reps:
        ws = wb.create_sheet("Missing sections")
        _table(ws, SECTION_HEADERS, miss, [34, 10, 70, 16, 60, 50, 14])
        if not miss:
            ws["A2"] = "Every competitor section has a close match on your page."
        for row in ws.iter_rows(min_row=2, max_col=7):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        if reps:
            start = ws.max_row + 3
            ws.cell(row=start - 1, column=1, value="Sections on your page that repeat each other").font = Font(bold=True)
            for j, h in enumerate(REPEAT_HEADERS, start=1):
                ws.cell(row=start, column=j, value=h).font = Font(bold=True)
            for i, r in enumerate(reps, start=start + 1):
                for j, v in enumerate(r, start=1):
                    ws.cell(row=i, column=j, value=v).alignment = Alignment(wrap_text=True, vertical="top")

    # Phrases
    ws = wb.create_sheet("Phrases")
    up, cp = u["phrases"]["top"], c["phrases"]["top"]
    rows = []
    for i in range(max(len(up), len(cp))):
        a = up[i] if i < len(up) else None
        b = cp[i] if i < len(cp) else None
        rows.append([a["phrase"] if a else None, a["count"] if a else None, b["phrase"] if b else None,
                     b["count"] if b else None])
    _table(ws, ["Your phrase", "Times", "Competitor phrase", "Times"], rows, [34, 10, 34, 10], filters=False)

    # Over-used words
    ws = wb.create_sheet("Over-used words")
    rows = [[w["word"], w["count"], w["expected"], w["multiple"], w.get("other_count")] for w in u["overused"]["words"]]
    _table(ws, ["Word", "Times used", "Expected", "Multiple", "On competitor"], rows, [22, 12, 12, 12, 16])

    # Actions
    ws = wb.create_sheet("Actions")
    acts = rep.get("actions") or []
    rows = [[a["priority"], a["title"], a["detail"], ", ".join(a["keywords"]), a["volume"], "To do"] for a in acts]
    _table(ws, ["Priority", "Action", "Detail", "Linked keywords", "Searches/mo", "Status"], rows,
           [11, 44, 90, 60, 14, 12], status_col=1)
    if acts:
        dv = DataValidation(type="list", formula1='"To do,Doing,Done"', allow_blank=False)
        ws.add_data_validation(dv)
        dv.add(f"F2:F{len(acts) + 1}")
    for row in ws.iter_rows(min_row=2, max_col=4):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    # Vocabulary chart (native, editable)
    ws = wb.create_sheet("Vocabulary")
    pu, pc = u["zipf"]["chart"]["points"], c["zipf"]["chart"]["points"]
    rows = []
    for i in range(max(len(pu), len(pc))):
        a = pu[i] if i < len(pu) else (None, None)
        b = pc[i] if i < len(pc) else (None, None)
        rows.append([a[0], a[1], b[0], b[1]])
    _table(ws, ["Your word rank", "Times used", "Competitor word rank", "Times used"], rows, [16, 12, 22, 12],
           filters=False)
    if pu and pc:
        ch = ScatterChart()
        ch.title = "How far each page's vocabulary stretches"
        ch.style = 13
        ch.x_axis.title, ch.y_axis.title = "Word rank (log scale)", "Times used (log scale)"
        ch.x_axis.scaling.logBase = 10
        ch.y_axis.scaling.logBase = 10
        for col, n, colour, title in ((1, len(pu), ORANGE, "Your page"), (3, len(pc), BLUE, "Competitor")):
            xs = Reference(ws, min_col=col, min_row=2, max_row=n + 1)
            ys = Reference(ws, min_col=col + 1, min_row=2, max_row=n + 1)
            s = Series(ys, xs, title=title)
            s.graphicalProperties.line.solidFill = colour
            s.marker.symbol = "none"
            ch.series.append(s)
        ch.width, ch.height = 22, 12
        ws.add_chart(ch, "F2")

    # Method and notes
    ws = wb.create_sheet("Method and notes")
    th = rep.get("thresholds") or {}
    notes = [
        ("Pages", "Main text only: menus, header and footer removed. Words of 2+ letters. Common words are kept for "
                  "the word-pattern checks and left out of phrases and over-used words."),
        ("Word variety", f"Zipf slope (alpha). Natural range {th.get('alpha', {}).get('low', 0.8)} to "
                         f"{th.get('alpha', {}).get('high', 1.2)}: closer to 1 is more natural."),
        ("Natural writing score", "R squared of the Zipf fit, as a percentage. 90% and above reads naturally."),
        ("Over-used words", "Words your page uses at least 2.5x as often (as a share of all words) as the competitor."),
        ("Keyword gaps", f"Keywords the competitor's page ranks for (top 100) where your page doesn't rank or ranks "
                         f"below position {kd.get('weak_rank', 20)}. Short = 1 to 2 words, Medium = 3, Long = 4+."),
        ("In your copy?", "Yes: the phrase is in your text. Partly: at least half of its main words are. No: neither."),
        *([("In your copy? (meaning)",
            "Each keyword and each section of both pages is turned into a vector by "
            f"{(kd.get('semantic') or {}).get('model')}; the match is the cosine similarity with the closest section. "
            "Covered: the phrase is on your page or you match about as well as the competitor. Thin: the competitor "
            "matches clearly better. Missing: nothing on your page comes close. The coverage score uses these labels. "
            + ("Thresholds are provisional until calibrated." if (kd.get("semantic") or {}).get("provisional") else "")),
           ("Topics", "Gap keywords grouped by meaning (average-link clustering). Near-duplicates are folded under the "
                      "bigger keyword. Gap score (0 to 100) weighs the competitor's coverage lead, searches and "
                      "relevance to the target keyword. Suggested headings are the competitor's own heading."),
           ("Fits this page?", "How close a keyword or topic is to what your page is about (its title, main heading, "
                               "meta description and keyword). Better on another page: the competitor ranks for it, "
                               "but it is far from your page's purpose, so cover it elsewhere and link to it."),
           ("Intent check", "The keyword's text compared with example searches for each intent "
                            "(app/intent_examples.toml). Shown only when it reads clearly differently from "
                            "DataForSEO's label, which is never changed."),
           ("Missing sections", "Competitor sections (by heading) whose text has no close match anywhere on your page "
                                "and that relate to the keyword. Repeats: two sections on your page, under different "
                                "headings, that say much the same thing.")]
          if (kd.get("semantic") or {}).get("available") else []),
        ("Difficulty", "DataForSEO keyword difficulty, 0 (easy) to 100 (hard)."),
        ("Search intent", "What the searcher wants: informational (learn), commercial (compare), transactional (buy), "
                          "navigational (a specific site)."),
        ("Score", "Writing pattern 25, content depth 25, keyword balance 15, coverage of ranked phrases 25, on-page "
                  "basics 10. Content checks are rules of thumb, not Google ranking factors."),
        ("Data sources", " + ".join(rep.get("sources") or [])),
    ]
    _table(ws, ["Topic", "How it was worked out"], [list(n) for n in notes], [24, 120], filters=False)
    for row in ws.iter_rows(min_row=2, max_col=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _csv(headers: list[str], rows: list[list]) -> bytes:
    s = io.StringIO()
    w = csv.writer(s)
    w.writerow(headers)
    w.writerows(rows)
    return ("﻿" + s.getvalue()).encode("utf-8")  # BOM so Excel reads UTF-8


def build_csv_zip(run: dict) -> bytes:
    rep = run["report"]
    kd = rep.get("keyword_data") or {}
    gap_headers, gaps = gap_table(kd)
    trows = topic_rows(kd)
    metrics = metric_sheet_rows(rep)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("keyword-gaps.csv", _csv(gap_headers, gaps))
        if trows:
            z.writestr("topics.csv", _csv(TOPIC_HEADERS, trows))
        miss, reps = section_rows(kd)
        if miss:
            z.writestr("missing-sections.csv", _csv(SECTION_HEADERS, miss))
        if reps:
            z.writestr("repeated-sections.csv", _csv(REPEAT_HEADERS, reps))
        z.writestr("metrics.csv", _csv(METRIC_HEADERS, metrics))
    return buf.getvalue()
