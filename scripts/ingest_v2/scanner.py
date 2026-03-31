"""FileScanner: PDF 디렉토리를 스캔하여 신규/변경/미변경 파일을 분류한다."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


class FileStatus(Enum):
    NEW = "new"
    CHANGED = "changed"
    UNCHANGED = "unchanged"


@dataclass
class ScanResult:
    path: Path
    status: FileStatus
    doc_id: str
    sha256: str


class FileScanner:
    """PDF 디렉토리를 스캔하고 IngestLog와 비교하여 처리 대상을 결정한다."""

    def __init__(self, ingest_log: dict[str, dict]) -> None:
        self._log = ingest_log

    def scan(self, pdf_dir: Path, recursive: bool = True) -> list[ScanResult]:
        """pdf_dir 내 모든 PDF를 스캔하여 ScanResult 리스트를 반환한다."""
        if not pdf_dir.is_dir():
            raise FileNotFoundError(f"디렉토리가 존재하지 않습니다: {pdf_dir}")

        pattern = "**/*.pdf" if recursive else "*.pdf"
        pdf_files = sorted(pdf_dir.glob(pattern))
        logger.info(f"스캔 대상 디렉토리: {pdf_dir} ({len(pdf_files)}개 PDF)")

        results: list[ScanResult] = []
        for path in pdf_files:
            doc_id = self.make_doc_id(path, pdf_dir)
            sha256 = self.compute_hash(path)

            prev_hash = self._log.get(doc_id, {}).get("file_hash")
            if prev_hash is None:
                status = FileStatus.NEW
            elif prev_hash != sha256:
                status = FileStatus.CHANGED
            else:
                status = FileStatus.UNCHANGED

            results.append(ScanResult(path=path, status=status, doc_id=doc_id, sha256=sha256))
            logger.debug(f"  [{status.value:>9}] {doc_id}")

        new = sum(1 for r in results if r.status == FileStatus.NEW)
        changed = sum(1 for r in results if r.status == FileStatus.CHANGED)
        unchanged = sum(1 for r in results if r.status == FileStatus.UNCHANGED)
        logger.info(f"스캔 결과: 신규 {new}, 변경 {changed}, 미변경 {unchanged}")

        return results

    @staticmethod
    def compute_hash(path: Path) -> str:
        """SHA-256 hex digest. 4MB 청크 단위로 읽어 메모리 효율적 처리."""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(4 * 1024 * 1024):
                h.update(chunk)
        return h.hexdigest()

    @staticmethod
    def make_doc_id(path: Path, base_dir: Path) -> str:
        """base_dir 기준 상대 경로를 정규화하여 doc_id 생성.

        예: base_dir=/data/raw_pdfs, path=/data/raw_pdfs/laws/은행법.pdf
            → doc_id = "laws/은행법.pdf"
        """
        return str(path.relative_to(base_dir))
