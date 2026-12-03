"""Content score (0 to 100, grade A to D) from weighted sub-scores. Every part is returned so the report
can show the arithmetic. Parts that need data we don't have yet (coverage, Phase 2) are left out and the
total is worked out from the parts that are available."""
from __future__ import annotations


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def writing_part(alpha: float | None, r2: float | None, rules: dict) -> float | None:
    if alpha is None or r2 is None:
        return None
    lo, hi = rules["labels"]["alpha"]["low"], rules["labels"]["alpha"]["high"]
    sw = rules["score"]["writing"]
    dist = max(0.0, lo - alpha, alpha - hi)
    a = _clamp(1 - dist / sw["alpha_zero_distance"])
    nat = rules["labels"]["r2"]["natural"]
    r = _clamp((r2 - sw["r2_zero_at"]) / (nat - sw["r2_zero_at"]))
    return 0.5 * a + 0.5 * r


def depth_part(own_words: int, other_words: int) -> float:
    if other_words <= 0:
        return 1.0 if own_words > 0 else 0.0
    return _clamp(own_words / other_words)


def density_part(density: float, rules: dict) -> float:
    d = rules["density"]
    if density <= 0:
        return 0.0
    if density < d["ideal_low"]:
        return _clamp(density / d["ideal_low"])
    if density <= d["ideal_high"]:
        return 1.0
    return _clamp(1 - (density - d["ideal_high"]) / (d["zero_at"] - d["ideal_high"]))


def basics_part(m: dict, rules: dict) -> float:
    """Keyword in title, H1, meta + subheadings. A field that couldn't be read (None, e.g. a page read through
    DataForSEO without its <head>) is left out of the total instead of counting as missing."""
    b = rules["score"]["basics"]
    total = b["h1"] + b["headings"]
    got = (b["h1"] if m.get("in_h1") else 0) + b["headings"] * _clamp(m.get("subheadings", 0) / b["headings_full_at"])
    for key, field in (("title", "in_title"), ("meta", "in_meta")):
        if m.get(field) is None:
            continue
        total += b[key]
        got += b[key] if m[field] else 0
    return got / total


def grade(score: float, rules: dict) -> str:
    g = rules["grades"]
    return "A" if score >= g["A"] else "B" if score >= g["B"] else "C" if score >= g["C"] else "D"


PART_LABELS = {
    "writing": "Writing pattern",
    "depth": "Content depth",
    "density": "Keyword balance",
    "coverage": "Covers the competitor's ranked phrases",
    "basics": "On-page basics",
}


def score_page(own: dict, other: dict, rules: dict, coverage: float | None = None) -> dict:
    """own / other: {"zipf": findings, "metrics": findings}. Returns total, grade and every part."""
    w = rules["score"]["weights"]
    fractions = {
        "writing": writing_part(own["zipf"]["alpha"], own["zipf"]["r2"], rules),
        "depth": depth_part(own["metrics"]["words"], other["metrics"]["words"]),
        "density": density_part(own["metrics"]["keyword_density"], rules),
        "coverage": coverage,
        "basics": basics_part(own["metrics"], rules),
    }
    parts = []
    got = possible = 0.0
    for key, frac in fractions.items():
        weight = w[key]
        avail = frac is not None
        pts = round(frac * weight, 1) if avail else None
        if avail:
            got += frac * weight
            possible += weight
        parts.append({"key": key, "label": PART_LABELS[key], "weight": weight, "points": pts, "available": avail})
    total = round(100 * got / possible) if possible else 0
    return {"score": total, "grade": grade(total, rules), "parts": parts,
            "partial": any(not p["available"] for p in parts), "points": round(got, 1), "possible": possible}
