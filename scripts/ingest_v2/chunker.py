"""HybridChunker: 조항 단위 + 길이 기반 하이브리드 청킹."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from .metadata import DocumentMeta
from .pdf_processor import PageContent

logger = logging.getLogger(__name__)

# 조항 헤더 감지 정규식
ARTICLE_PATTERNS = [
    re.compile(r"^(제\d+조(?:의\d+)?)\s*(?:\(([^)]+)\))?"),  # 제1조, 제12조의3 (제목)
    re.compile(r"^(§\s*\d+(?:\.\d+)*)\s*(.+)?"),  # §1.1, §12.3.4
    re.compile(r"^(별표\s*\d+|서식\s*\d+)"),  # 별표 1, 서식 3
    re.compile(r"^(Annex\s+\w+)"),  # Annex A (BIS 문서)
    re.compile(r"^(Chapter\s+\d+|Part\s+\d+)", re.IGNORECASE),  # Chapter 1, Part 2
    re.compile(r"^(Article\s+\d+)", re.IGNORECASE),  # Article 12
]


@dataclass
class Chunk:
    text: str
    page_num: int
    chunk_index: int
    article_ref: str | None
    parent_article: str | None
    article_title: str | None


class HybridChunker:
    """조항 헤더를 감지하여 1차 분할 후, 크기 초과 시 재분할한다.

    - separators에서 "." 제거 (소수점/조항번호 보호)
    - 재분할 시 parent_article, article_title 상속
    """

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 100) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", " "],  # "." 의도적으로 제외
        )

    def chunk(self, pages: list[PageContent], doc_meta: DocumentMeta) -> list[Chunk]:
        """페이지 리스트를 청크 리스트로 변환한다."""
        if not pages:
            return []

        # 페이지 텍스트를 연결하되, 페이지 번호 추적을 위한 매핑 구성
        page_map = self._build_page_map(pages)
        full_text = "\n\n".join(p.text for p in pages)

        # 조항 세그먼트로 1차 분할
        segments = self._split_by_articles(full_text)
        logger.debug(f"  조항 세그먼트: {len(segments)}개 (문서: {doc_meta.source})")

        # 각 세그먼트를 청크로 변환
        chunks: list[Chunk] = []
        chunk_index = 0

        for article_ref, article_title, segment_text in segments:
            page_num = self._find_page_num(segment_text, page_map, pages)

            if len(segment_text) <= self.chunk_size:
                # 크기 이하: 단일 청크
                chunks.append(
                    Chunk(
                        text=segment_text.strip(),
                        page_num=page_num,
                        chunk_index=chunk_index,
                        article_ref=article_ref,
                        parent_article=None,
                        article_title=article_title,
                    )
                )
                chunk_index += 1
            else:
                # 크기 초과: 재분할 + 메타데이터 상속
                sub_texts = self._splitter.split_text(segment_text)
                for sub_text in sub_texts:
                    chunks.append(
                        Chunk(
                            text=sub_text.strip(),
                            page_num=page_num,
                            chunk_index=chunk_index,
                            article_ref=article_ref,
                            parent_article=article_ref,
                            article_title=article_title,
                        )
                    )
                    chunk_index += 1

        logger.info(
            f"  청킹 완료: {doc_meta.source} — {len(segments)}개 세그먼트 → {len(chunks)}개 청크"
        )
        return chunks

    def _split_by_articles(self, text: str) -> list[tuple[str | None, str | None, str]]:
        """텍스트를 조항 헤더 기준으로 분할한다.

        Returns:
            list of (article_ref, article_title, segment_text)
        """
        lines = text.split("\n")
        segments: list[tuple[str | None, str | None, str]] = []
        current_lines: list[str] = []
        current_ref: str | None = None
        current_title: str | None = None

        for line in lines:
            matched = False
            stripped = line.strip()

            for pattern in ARTICLE_PATTERNS:
                m = pattern.match(stripped)
                if m:
                    # 이전 누적분을 세그먼트로 확정
                    if current_lines:
                        segment_text = "\n".join(current_lines)
                        if segment_text.strip():
                            segments.append((current_ref, current_title, segment_text))

                    # 새 세그먼트 시작
                    current_ref = m.group(1)
                    current_title = m.group(2) if m.lastindex and m.lastindex >= 2 else None
                    current_lines = [line]
                    matched = True
                    break

            if not matched:
                current_lines.append(line)

        # 마지막 세그먼트
        if current_lines:
            segment_text = "\n".join(current_lines)
            if segment_text.strip():
                segments.append((current_ref, current_title, segment_text))

        return segments

    def _build_page_map(self, pages: list[PageContent]) -> dict[str, int]:
        """텍스트 → 페이지 번호 매핑. 첫 50자를 키로 사용."""
        page_map = {}
        for page in pages:
            key = page.text[:50].strip()
            if key:
                page_map[key] = page.page_num
        return page_map

    def _find_page_num(
        self,
        segment_text: str,
        page_map: dict[str, int],
        pages: list[PageContent],
    ) -> int:
        """세그먼트 텍스트가 어느 페이지에 속하는지 찾는다."""
        segment_start = segment_text[:50].strip()
        for key, page_num in page_map.items():
            if segment_start in key or key in segment_start:
                return page_num

        # 폴백: 텍스트 포함 여부로 검색
        for page in pages:
            if segment_text[:100] in page.text:
                return page.page_num

        return 1  # 찾지 못하면 1페이지로 기본값
