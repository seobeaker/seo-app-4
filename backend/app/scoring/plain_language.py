"""Turns alpha and R squared into plain-English labels using the bands in rules.toml."""
from __future__ import annotations


def alpha_band(alpha: float | None, rules: dict) -> dict:
    b = rules["labels"]["alpha"]
    if alpha is None:
        return {"zone": None, "label": "Not enough text"}
    if alpha < b["low"]:
        return {"zone": "below", "label": b["below"]}
    if alpha > b["high"]:
        return {"zone": "above", "label": b["above"]}
    return {"zone": "natural", "label": b["natural"]}


def r2_band(r2: float | None, rules: dict) -> dict:
    b = rules["labels"]["r2"]
    if r2 is None:
        return {"zone": None, "label": "Not enough text", "percent": None}
    pct = round(r2 * 100)
    if r2 >= b["natural"]:
        return {"zone": "natural", "label": b["natural_label"], "percent": pct}
    if r2 >= b["mostly"]:
        return {"zone": "mostly", "label": b["mostly_label"], "percent": pct}
    return {"zone": "unusual", "label": b["unusual_label"], "percent": pct}


SHORT_ALPHA = {"below": "Too scattered", "natural": "Natural mix", "above": "Repeats a lot", None: "Not enough text"}
SHORT_R2 = {"natural": "Natural", "mostly": "Mostly natural", "unusual": "Unusual pattern", None: "Not enough text"}

ALPHA_SENTENCE = {
    "below": "uses many words only once or twice, like a list or a product grid.",
    "natural": "spreads its words across many topics, like normal writing.",
    "above": "leans on a few words a lot.",
}
R2_SENTENCE = {
    "natural": "A good match to everyday writing.",
    "mostly": "Close to everyday writing, with a few odd spots.",
    "unusual": "The text looks repetitive or templated, which can read as thin or stuffed.",
}
