"""StaleDeleter: doc_id 기반으로 Qdrant에서 기존 포인트를 삭제한다."""

from __future__ import annotations

import logging

from qdrant_client import QdrantClient
from qdrant_client.models import (
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
)

logger = logging.getLogger(__name__)


class StaleDeleter:
    """문서 업데이트 시 기존 청크를 doc_id 기준으로 일괄 삭제한다.

    filter-delete 방식으로 doc_id가 일치하는 모든 포인트를 제거하여
    고아 데이터(orphan)를 방지한다.
    """

    def __init__(self, client: QdrantClient, collection: str) -> None:
        self.client = client
        self.collection = collection

    def delete_by_doc_id(self, doc_id: str) -> int:
        """특정 doc_id의 모든 포인트를 삭제한다.

        Returns:
            삭제 요청이 수행되었으면 1, 아니면 0 (Qdrant는 삭제 건수를 반환하지 않음)
        """
        self.client.delete(
            collection_name=self.collection,
            points_selector=FilterSelector(
                filter=Filter(must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))])
            ),
        )
        logger.info(f"  StaleDeleter: doc_id='{doc_id}' 삭제 완료")
        return 1

    def delete_by_doc_ids(self, doc_ids: list[str]) -> dict[str, int]:
        """여러 doc_id의 포인트를 일괄 삭제한다."""
        results = {}
        for doc_id in doc_ids:
            results[doc_id] = self.delete_by_doc_id(doc_id)
        return results
