"""Text embeddings for meaning matching (Phase 3).

An embedder turns texts into unit-length vectors, so the cosine similarity of two texts is a dot product.

- `LocalEmbedder`: a small sentence model run on this computer through fastembed (ONNX Runtime, no PyTorch, no GPU).
  The default is all-MiniLM-L6-v2 (384 numbers per text). The model is downloaded once (about 90 MB).
- `OpenAIEmbedder`: OpenAI's embeddings API, for when a stronger model is wanted.
- `HashEmbedder`: no model at all. Word and letter-pattern overlap hashed into a vector. Only for tests and as a
  stand-in where no model can be loaded; it does not understand meaning.

`CachedEmbedder` wraps any of them with the `embedding_cache` table, keyed by model name and a hash of the text, so
the same keyword or section is never embedded twice and vectors from different models never mix.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from pathlib import Path
from typing import Protocol

import numpy as np

log = logging.getLogger(__name__)


class EmbeddingError(Exception):
    pass


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> np.ndarray: ...


def normalise(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    if m.ndim == 1:
        m = m[None, :]
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


def clean(text: str) -> str:
    """The form of a text that gets embedded and cached: single spaces, trimmed, lower case."""
    return re.sub(r"\s+", " ", text or "").strip().lower()


class LocalEmbedder:
    """fastembed model, loaded on first use (the first audit after install downloads it)."""

    _lock = threading.Lock()
    _models: dict[tuple[str, str], object] = {}

    def __init__(self, model: str, cache_dir: str):
        self.model = model
        self.cache_dir = cache_dir
        self.name = f"local/{model}"

    def _load(self):
        key = (self.model, self.cache_dir)
        with self._lock:
            if key not in self._models:
                try:
                    from fastembed import TextEmbedding
                except ImportError as e:  # pragma: no cover - installed with the app
                    raise EmbeddingError("fastembed is not installed (pip install -r requirements.txt).") from e
                Path(self.cache_dir).mkdir(parents=True, exist_ok=True)
                try:
                    self._models[key] = TextEmbedding(self.model, cache_dir=self.cache_dir)
                except Exception as e:  # noqa: BLE001 - download or load failure
                    raise EmbeddingError(f"The meaning model {self.model} could not be loaded: {e}") from e
            return self._models[key]

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        model = self._load()
        try:
            return normalise(np.array(list(model.embed(texts, batch_size=64))))
        except Exception as e:  # noqa: BLE001
            raise EmbeddingError(f"The meaning model failed: {e}") from e


class OpenAIEmbedder:
    URL = "https://api.openai.com/v1/embeddings"

    def __init__(self, api_key: str, model: str):
        if not api_key:
            raise EmbeddingError("EMBEDDING_PROVIDER=openai needs OPENAI_API_KEY in .env.")
        self.api_key, self.model = api_key, model
        self.name = f"openai/{model}"

    def embed(self, texts: list[str]) -> np.ndarray:
        import httpx
        out = []
        try:
            with httpx.Client(timeout=60) as c:
                for i in range(0, len(texts), 512):
                    r = c.post(self.URL, headers={"Authorization": f"Bearer {self.api_key}"},
                               json={"model": self.model, "input": texts[i:i + 512]})
                    r.raise_for_status()
                    out += [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        except httpx.HTTPError as e:
            raise EmbeddingError(f"OpenAI embeddings failed: {e}") from e
        return normalise(np.array(out))


_TOKEN = re.compile(r"[a-z0-9]+")


def _stem(w: str) -> str:
    for suf in ("ation", "ions", "ion", "ing", "ies", "es", "ed", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


class HashEmbedder:
    """Deterministic stand-in: words (roughly stemmed) and 4-letter pieces hashed into `dims` slots."""

    def __init__(self, dims: int = 256):
        self.dims = dims
        self.name = f"hash/{dims}"

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dims, dtype=np.float32)
        for w in _TOKEN.findall(text.lower()):
            s = _stem(w)
            v[int(hashlib.md5(s.encode()).hexdigest(), 16) % self.dims] += 2.0
            padded = f"#{s}#"
            for i in range(max(1, len(padded) - 3)):
                v[int(hashlib.md5(padded[i:i + 4].encode()).hexdigest(), 16) % self.dims] += 0.5
        return v

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dims), dtype=np.float32)
        return normalise(np.stack([self._vec(t) for t in texts]))


class CachedEmbedder:
    """Looks texts up in the embedding cache first and embeds only the new ones."""

    def __init__(self, inner: Embedder, db):
        self.inner, self.db = inner, db
        self.name = inner.name
        self.stats = {"cached": 0, "embedded": 0}

    @staticmethod
    def _hash(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def embed(self, texts: list[str]) -> np.ndarray:
        texts = [clean(t) for t in texts]
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        hashes = [self._hash(t) for t in texts]
        found = self.db.embeddings_get(self.name, sorted(set(hashes))) if self.db else {}
        todo = sorted({t for t, h in zip(texts, hashes) if h not in found})
        vecs: dict[str, np.ndarray] = {h: np.frombuffer(b, dtype=np.float16).astype(np.float32)
                                       for h, (_, b) in found.items()}
        if todo:
            new = self.inner.embed(todo)
            rows = []
            for t, v in zip(todo, new):
                h = self._hash(t)
                vecs[h] = v.astype(np.float32)
                rows.append((h, int(v.shape[0]), v.astype(np.float16).tobytes()))
            if self.db:
                self.db.embeddings_put(self.name, rows)
        self.stats["cached"] += len(set(hashes)) - len(todo)
        self.stats["embedded"] += len(todo)
        return normalise(np.stack([vecs[h] for h in hashes]))


def make_embedder(settings, db, language_code: str = "en") -> CachedEmbedder | None:
    """The configured embedder wrapped in the cache, or None when meaning matching is switched off."""
    p = (settings.embedding_provider or "local").strip().lower()
    if p in ("off", "none", ""):
        return None
    if p == "hash":
        inner: Embedder = HashEmbedder()
    elif p == "openai":
        inner = OpenAIEmbedder(settings.openai_api_key, settings.openai_embedding_model)
    elif p == "local":
        model = settings.embedding_model if (language_code or "en").lower().startswith("en") \
            else settings.embedding_model_multilingual
        cache_dir = settings.embedding_cache_dir or str(Path(settings.database_path).resolve().parent / "models")
        inner = LocalEmbedder(model, cache_dir)
    else:
        raise EmbeddingError(f"Unknown EMBEDDING_PROVIDER {settings.embedding_provider!r} (use local, openai or off).")
    return CachedEmbedder(inner, db)
