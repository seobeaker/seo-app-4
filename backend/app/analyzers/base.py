"""The analyzer contract. Each analyzer takes one page and returns scores, findings and chart data.
New analyzers (internal-link Zipf, thin-page detection) are added to ANALYZERS without touching the core."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..core.extractor import Page
from ..core.tokenizer import Tokens


@dataclass
class AuditContext:
    keyword: str
    rules: dict
    # The other page in the audit (the competitor for your page, and the other way round), for comparisons.
    other_tokens: Tokens | None = None
    # Results of analyzers that already ran for this page, by name (e.g. over-used words read the Zipf fit).
    results: dict[str, "AnalyzerResult"] = field(default_factory=dict)


@dataclass
class AnalyzerResult:
    name: str
    scores: dict[str, Any] = field(default_factory=dict)
    findings: dict[str, Any] = field(default_factory=dict)
    chart_data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"scores": self.scores, "findings": self.findings, "chart_data": self.chart_data}


Analyzer = Callable[[Page, Tokens, AuditContext], AnalyzerResult]


def run_all(page: Page, tokens: Tokens, ctx: AuditContext) -> dict[str, AnalyzerResult]:
    from . import metrics, overused, phrases, zipf  # noqa: PLC0415 (import order = run order)

    for analyzer in (zipf.analyze, overused.analyze, phrases.analyze, metrics.analyze):
        res = analyzer(page, tokens, ctx)
        ctx.results[res.name] = res
    return dict(ctx.results)
