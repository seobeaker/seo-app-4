"""Turns page text into the two token lists the analyzers use.

- tokens_all: every word, lower case, letters only, length >= min_length (stop words KEPT). Used for the
  Zipf fit, word counts and keyword density.
- tokens_content: tokens_all without common English words. Used for over-used words.
- phrase_counts(): 2-, 3- and 4-word phrases that start and end with a content word.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..rules import get_rules

_APOS = re.compile(r"(?<=[^\W\d_])['’](?=[^\W\d_])")
_WORD = re.compile(r"[^\W\d_]+")
# Sentence / block breaks: phrases never run across these.
_BREAK = re.compile(r"[.!?;:\n\r•|]+")


@lru_cache
def stopwords() -> frozenset[str]:
    text = Path(__file__).with_name("stopwords.txt").read_text(encoding="utf-8")
    words = []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        words += line.split()
    return frozenset(words)


def words(text: str, min_length: int | None = None) -> list[str]:
    n = get_rules()["tokens"]["min_length"] if min_length is None else min_length
    text = _APOS.sub("", text.lower())
    return [w for w in _WORD.findall(text) if len(w) >= n]


@dataclass
class Tokens:
    all: list[str]
    content: list[str]
    segments: list[list[str]] = field(default_factory=list)  # tokens_all split at sentence breaks

    @property
    def word_count(self) -> int:
        return len(self.all)

    @property
    def unique_count(self) -> int:
        return len(set(self.all))


def tokenize(text: str) -> Tokens:
    sw = stopwords()
    segments = [s for s in (words(part) for part in _BREAK.split(text)) if s]
    all_tokens = [w for s in segments for w in s]
    return Tokens(all=all_tokens, content=[w for w in all_tokens if w not in sw], segments=segments)


def phrase_counts(tokens: Tokens, n: int) -> Counter:
    """n-word phrases within one sentence that start and end with a content word.

    Stop words may sit in the middle ("add to cart", "mother of the bride"), so phrases stay readable
    instead of the run-together pairs you get after deleting stop words ("add cart").
    """
    sw = stopwords()
    c: Counter = Counter()
    for seg in tokens.segments:
        for i in range(len(seg) - n + 1):
            gram = seg[i:i + n]
            if gram[0] in sw or gram[-1] in sw:
                continue
            c[" ".join(gram)] += 1
    return c


def stopword_share(tokens: Tokens) -> float:
    return 0.0 if not tokens.all else 1 - len(tokens.content) / len(tokens.all)
