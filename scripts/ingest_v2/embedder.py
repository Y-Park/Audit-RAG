"""Embedder: vLLM 임베딩 서버를 호출하여 텍스트를 벡터로 변환한다."""

from __future__ import annotations

import logging
import os
import time

import requests

from .chunker import Chunk

logger = logging.getLogger(__name__)


class Embedder:
    """vLLM /v1/embeddings 엔드포인트를 호출하는 배치 임베더.

    배치 단위로 임베딩을 생성하며, 실패 시 최대 3회 재시도한다.
    """

    def __init__(
        self,
        url: str = os.environ.get("EMBEDDING_URL", "http://localhost:8001/v1/embeddings"),
        model: str = os.environ.get("EMBEDDING_MODEL", "/models/Qwen3-Embedding-8B"),
        batch_size: int = 32,
        timeout: int = 60,
        max_retries: int = 3,
    ) -> None:
        self.url = url
        self.model = model
        self.batch_size = batch_size
        self.timeout = timeout
        self.max_retries = max_retries
        self._dim: int | None = None

    def get_dimension(self) -> int:
        """임베딩 차원 수를 자동 감지한다."""
        if self._dim is not None:
            return self._dim

        resp = requests.post(
            self.url,
            json={"model": self.model, "input": "dimension probe"},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        self._dim = len(resp.json()["data"][0]["embedding"])
        logger.info(f"임베딩 차원: {self._dim}")
        return self._dim

    def embed_chunks(self, chunks: list[Chunk]) -> list[list[float]]:
        """청크 리스트를 임베딩 벡터 리스트로 변환한다.

        Args:
            chunks: Chunk 리스트

        Returns:
            각 청크에 대응하는 임베딩 벡터 리스트
        """
        texts = [c.text for c in chunks]
        all_vectors: list[list[float]] = []

        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            vectors = self._embed_batch(batch)
            all_vectors.extend(vectors)

            if start + self.batch_size < len(texts):
                logger.debug(
                    f"  임베딩 진행: {min(start + self.batch_size, len(texts))}/{len(texts)}"
                )

        logger.info(f"  임베딩 완료: {len(all_vectors)}개 벡터 생성")
        return all_vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """텍스트 배치를 임베딩한다. 실패 시 재시도."""
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = requests.post(
                    self.url,
                    json={"model": self.model, "input": texts},
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                return [d["embedding"] for d in resp.json()["data"]]
            except (requests.RequestException, KeyError) as e:
                if attempt < self.max_retries:
                    wait = 2**attempt
                    logger.warning(
                        f"  임베딩 재시도 {attempt}/{self.max_retries}: {e} ({wait}초 후 재시도)"
                    )
                    time.sleep(wait)
                else:
                    raise RuntimeError(
                        f"임베딩 실패 (최대 재시도 초과): {e}\n"
                        f"URL: {self.url}, 배치 크기: {len(texts)}"
                    ) from e
        return []  # unreachable
