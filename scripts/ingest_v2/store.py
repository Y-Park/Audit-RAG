"""IngestLog + QdrantStore: 인제스트 이력 관리 및 Qdrant 벡터 저장."""

from __future__ import annotations

import json
import logging
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

logger = logging.getLogger(__name__)


class IngestLog:
    """JSON 파일 기반 인제스트 이력 관리.

    구조: { doc_id: { file_hash, chunk_count, timestamp } }
    """

    def __init__(self, path: Path = Path("data/ingest_log.json")) -> None:
        self.path = path
        self._data: dict[str, dict] = {}
        self.load()

    def load(self) -> dict[str, dict]:
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
                logger.info(f"IngestLog 로드: {len(self._data)}건 ({self.path})")
            except (json.JSONDecodeError, ValueError) as e:
                logger.warning(f"IngestLog 손상, 초기화: {e}")
                self._data = {}
        else:
            self._data = {}
        return self._data

    def save(self) -> None:
        """원자적 저장: 임시파일 → rename으로 손상 방지."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            tmp = tempfile.NamedTemporaryFile(
                mode="w",
                dir=self.path.parent,
                suffix=".tmp",
                delete=False,
                encoding="utf-8",
            )
            json.dump(self._data, tmp, ensure_ascii=False, indent=2)
            tmp.close()
            Path(tmp.name).replace(self.path)
            logger.debug(f"IngestLog 저장 완료: {len(self._data)}건")
        except Exception:
            if tmp:
                Path(tmp.name).unlink(missing_ok=True)
            raise

    def update(self, doc_id: str, file_hash: str, chunk_count: int) -> None:
        self._data[doc_id] = {
            "file_hash": file_hash,
            "chunk_count": chunk_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def get_hash(self, doc_id: str) -> str | None:
        entry = self._data.get(doc_id)
        return entry["file_hash"] if entry else None

    def remove(self, doc_id: str) -> None:
        self._data.pop(doc_id, None)

    @property
    def data(self) -> dict[str, dict]:
        return self._data


class QdrantStore:
    """Qdrant 벡터 저장소. UUID v4 point_id 사용."""

    def __init__(self, client: QdrantClient, collection: str) -> None:
        self.client = client
        self.collection = collection

    def ensure_collection(self, dim: int) -> None:
        """컬렉션이 없으면 생성, 있으면 스킵."""
        collections = [c.name for c in self.client.get_collections().collections]
        if self.collection not in collections:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
            logger.info(f"컬렉션 '{self.collection}' 생성 (dim={dim})")
        else:
            logger.info(f"컬렉션 '{self.collection}' 이미 존재")

    UPSERT_BATCH_SIZE = 100  # Qdrant 32MB payload 제한 회피용

    def upsert_chunks(
        self,
        chunks: list[dict],
        vectors: list[list[float]],
        doc_id: str,
        file_hash: str,
        doc_meta: dict,
    ) -> int:
        """청크와 벡터를 Qdrant에 배치 단위로 저장한다.

        Args:
            chunks: 청크 payload 리스트 (text, page, chunk_index, ...)
            vectors: 임베딩 벡터 리스트
            doc_id: 문서 식별자 (filter-delete 키)
            file_hash: SHA-256 해시
            doc_meta: 문서 메타데이터 (doc_type, doc_date 등)

        Returns:
            저장된 포인트 수
        """
        if not chunks:
            return 0

        now = datetime.now(timezone.utc).isoformat()
        points = []
        for chunk, vector in zip(chunks, vectors):
            payload = {
                "doc_id": doc_id,
                "file_hash": file_hash,
                "ingest_ts": now,
                **doc_meta,
                **chunk,
            }
            points.append(
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vector,
                    payload=payload,
                )
            )

        # 배치 분할 upsert (Qdrant 32MB payload 제한 회피)
        total_stored = 0
        for start in range(0, len(points), self.UPSERT_BATCH_SIZE):
            batch = points[start : start + self.UPSERT_BATCH_SIZE]
            self.client.upsert(collection_name=self.collection, points=batch)
            total_stored += len(batch)

        logger.debug(f"  upsert 완료: {total_stored}개 포인트 (doc_id={doc_id})")
        return total_stored
