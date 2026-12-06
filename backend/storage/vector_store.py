"""Persistent FAISS vector store with SentenceTransformer embeddings and safe NumPy fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

try:
    import faiss  # type: ignore
    _FAISS_AVAILABLE = True
except Exception as exc:  # pragma: no cover - platform DLL fallback
    faiss = None  # type: ignore
    _FAISS_AVAILABLE = False
    logging.getLogger(__name__).warning("FAISS unavailable (%s); using NumPy FlatIP fallback.", exc)

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 384


class _NumpyFlatIP:
    """Drop-in exact inner-product index fallback matching faiss.IndexFlatIP API."""

    def __init__(self, dim: int) -> None:
        self.dim = dim
        self._vectors = np.zeros((0, dim), dtype=np.float32)

    @property
    def ntotal(self) -> int:
        return int(self._vectors.shape[0])

    def add(self, vecs: np.ndarray) -> None:
        arr = np.asarray(vecs, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if self._vectors.shape[0] == 0:
            self._vectors = arr.copy()
        else:
            self._vectors = np.vstack([self._vectors, arr])

    def search(self, query: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
        if self.ntotal == 0 or k <= 0:
            return np.zeros((1, 0), dtype=np.float32), np.zeros((1, 0), dtype=np.int64)
        q = np.asarray(query, dtype=np.float32).reshape(-1)
        sims = self._vectors @ q
        k_eff = min(k, self.ntotal)
        top_idx = np.argsort(-sims)[:k_eff]
        return sims[top_idx].reshape(1, -1), top_idx.reshape(1, -1)


class EmbeddingBackend:
    """Generates normalized embeddings with text-hash caching and deterministic fallback."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2", use_transformer: bool = True) -> None:
        self.model_name = model_name
        self.use_transformer = use_transformer
        self._model = None
        self._model_load_failed = False
        self._cache: Dict[str, np.ndarray] = {}

    def _get_model(self):
        if not self.use_transformer or self._model_load_failed:
            return None
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name, local_files_only=True)
            except Exception:
                try:
                    from sentence_transformers import SentenceTransformer
                    self._model = SentenceTransformer(self.model_name)
                except Exception as exc:
                    logger.warning("SentenceTransformer unavailable (%s); using deterministic hash embeddings.", exc)
                    self._model_load_failed = True
                    return None
        return self._model

    def warmup(self) -> bool:
        """Preload the SentenceTransformer model gracefully without raising on failure."""
        if not self.use_transformer:
            return False
        return self._get_model() is not None

    def embed(self, text: str) -> np.ndarray:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if key in self._cache:
            return self._cache[key]

        model = self._get_model()
        if model is not None:
            vec = model.encode([text], normalize_embeddings=True)[0]
            arr = np.asarray(vec, dtype=np.float32)
        else:
            arr = self._deterministic_embed(text)

        self._cache[key] = arr
        return arr

    @staticmethod
    def _deterministic_embed(text: str) -> np.ndarray:
        """Deterministic 384-d bag-of-tokens + char-3gram hashed embedding (L2-normalized)."""
        vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
        tokens = re.findall(r"[a-z0-9_.]+", text.lower())
        for tok in tokens:
            idx = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % EMBEDDING_DIM
            vec[idx] += 2.0
            if len(tok) >= 3:
                for i in range(len(tok) - 2):
                    gram = tok[i : i + 3]
                    g_idx = int(hashlib.md5(gram.encode("utf-8")).hexdigest(), 16) % EMBEDDING_DIM
                    vec[g_idx] += 0.5
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec


class VectorStore:
    """FAISS IndexFlatIP store with persistent index + memory_id mapping."""

    def __init__(
        self,
        index_dir: Path,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
        use_transformer: bool = True,
    ) -> None:
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.index_dir / "memories.faiss"
        self.npy_file = self.index_dir / "memories.npy"
        self.meta_file = self.index_dir / "memory_ids.json"
        self.embedder = EmbeddingBackend(model_name=embedding_model, use_transformer=use_transformer)
        self.index = self._new_index()
        self.memory_ids: List[str] = []
        self.text_hashes: Dict[str, str] = {}
        self._load()

    def warmup(self) -> bool:
        """Preload the configured embedding backend without failing app startup."""
        return self.embedder.warmup()

    @staticmethod
    def _new_index():
        if _FAISS_AVAILABLE and faiss is not None:
            return faiss.IndexFlatIP(EMBEDDING_DIM)
        return _NumpyFlatIP(EMBEDDING_DIM)

    def _load(self) -> None:
        if not self.meta_file.exists():
            return
        try:
            meta = json.loads(self.meta_file.read_text(encoding="utf-8"))
            if _FAISS_AVAILABLE and faiss is not None and self.index_file.exists():
                self.index = faiss.read_index(str(self.index_file))
            elif self.npy_file.exists():
                idx = _NumpyFlatIP(EMBEDDING_DIM)
                idx._vectors = np.load(str(self.npy_file))
                self.index = idx
            else:
                return
            self.memory_ids = meta.get("memory_ids", [])
            self.text_hashes = meta.get("text_hashes", {})
            if self.index.ntotal != len(self.memory_ids):
                raise ValueError(
                    f"Vector count ({self.index.ntotal}) does not match metadata count ({len(self.memory_ids)})."
                )
        except Exception as exc:
            logger.warning("Could not load existing vector index (%s); starting fresh.", exc)
            self.index = self._new_index()
            self.memory_ids = []
            self.text_hashes = {}

    def save(self) -> None:
        if _FAISS_AVAILABLE and faiss is not None and not isinstance(self.index, _NumpyFlatIP):
            faiss.write_index(self.index, str(self.index_file))
        elif isinstance(self.index, _NumpyFlatIP):
            np.save(str(self.npy_file), self.index._vectors)
        self.meta_file.write_text(
            json.dumps({"memory_ids": self.memory_ids, "text_hashes": self.text_hashes}),
            encoding="utf-8",
        )

    def add_memory(self, memory_id: str, text: str) -> None:
        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if memory_id in self.text_hashes and self.text_hashes[memory_id] == text_hash:
            return
        vec = self.embedder.embed(text).reshape(1, -1)
        self.index.add(vec)
        self.memory_ids.append(memory_id)
        self.text_hashes[memory_id] = text_hash
        self.save()

    def search(self, query_text: str, top_k: int = 10) -> List[Tuple[str, float]]:
        if self.index.ntotal == 0 or not query_text.strip():
            return []
        k = min(top_k, self.index.ntotal)
        vec = self.embedder.embed(query_text).reshape(1, -1)
        scores, indices = self.index.search(vec, k)
        results: List[Tuple[str, float]] = []
        seen = set()
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.memory_ids):
                continue
            mid = self.memory_ids[idx]
            if mid not in seen:
                seen.add(mid)
                results.append((mid, float(score)))
        return results

    def rebuild(self, memory_texts: List[Tuple[str, str]]) -> None:
        self.index = self._new_index()
        self.memory_ids = []
        self.text_hashes = {}
        if memory_texts:
            vectors = np.vstack([self.embedder.embed(t) for _, t in memory_texts])
            self.index.add(vectors)
            for mid, text in memory_texts:
                self.memory_ids.append(mid)
                self.text_hashes[mid] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self.save()
