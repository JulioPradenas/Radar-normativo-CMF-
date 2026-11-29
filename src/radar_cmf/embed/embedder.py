import hashlib
import os
import time
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential

from radar_cmf.config import EMBED_BATCH_SIZE, EMBEDDING_DIM, EMBEDDING_MODEL, GEMINI_EMBED_MIN_INTERVAL_SECONDS
from radar_cmf.models import Chunk

TaskType = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


class Embedder(Protocol):
    def embed(self, texts: list[str], task_type: TaskType = "RETRIEVAL_DOCUMENT") -> list[list[float]]: ...


def _normalize(vector: np.ndarray) -> list[float]:
    return (vector / np.linalg.norm(vector)).tolist()


class FakeEmbedder:
    """Deterministic embeddings derived from the text hash, for offline tests."""

    def __init__(self, dim: int = 16) -> None:
        self.dim = dim

    def embed(self, texts: list[str], task_type: TaskType = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        vectors = []
        for text in texts:
            seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)
            vectors.append(_normalize(np.random.default_rng(seed).normal(size=self.dim)))
        return vectors


def _is_rate_limited(error: BaseException) -> bool:
    return isinstance(error, errors.APIError) and error.code == 429


class GeminiEmbedder:
    """Gemini API embeddings (free tier): waits between requests and retries 429 with backoff."""

    def __init__(
        self,
        model: str = EMBEDDING_MODEL,
        dim: int = EMBEDDING_DIM,
        min_interval_seconds: float = GEMINI_EMBED_MIN_INTERVAL_SECONDS,
    ) -> None:
        load_dotenv()
        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        self.model = model
        self.dim = dim
        self.min_interval_seconds = min_interval_seconds
        self._last_request = 0.0

    def embed(self, texts: list[str], task_type: TaskType = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        def attempt() -> list[list[float]]:
            wait = self._last_request + self.min_interval_seconds - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            response = self.client.models.embed_content(
                model=self.model,
                contents=texts,
                config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dim),
            )
            return [_normalize(np.array(embedding.values)) for embedding in response.embeddings]

        retrying = Retrying(
            retry=retry_if_exception(_is_rate_limited),
            stop=stop_after_attempt(2),
            wait=wait_exponential(multiplier=30, max=60),
            reraise=True,
        )
        return retrying(attempt)


def embed_chunks(chunks: list[Chunk], embedder: Embedder, cache_path: Path, batch_size: int = EMBED_BATCH_SIZE) -> pd.DataFrame:
    """Embeddings of the chunks; only texts whose hash is missing from the parquet cache reach the embedder.

    The cache is rewritten after every batch so a quota error mid-run loses nothing.
    """
    hashes = [hashlib.sha256(chunk.text.encode("utf-8")).hexdigest() for chunk in chunks]
    cached: dict[str, list[float]] = {}
    if cache_path.exists():
        frame = pd.read_parquet(cache_path)
        cached = dict(zip(frame["text_sha256"], (list(vector) for vector in frame["embedding"]), strict=True))

    pending = list(dict.fromkeys(sha for sha in hashes if sha not in cached))
    text_by_hash = {sha: chunk.text for sha, chunk in zip(hashes, chunks, strict=True)}
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        vectors = embedder.embed([text_by_hash[sha] for sha in batch], "RETRIEVAL_DOCUMENT")
        cached.update(zip(batch, vectors, strict=True))
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"text_sha256": list(cached), "embedding": list(cached.values())}).to_parquet(cache_path, index=False)

    return pd.DataFrame(
        {"chunk_id": [chunk.chunk_id for chunk in chunks], "text_sha256": hashes, "embedding": [cached[sha] for sha in hashes]}
    )
