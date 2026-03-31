#!/usr/bin/env python3
"""ingest_v2 CLI — 금융규제 문서 인덱싱 파이프라인 v2.

사용법:
    python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs
    python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --dry-run
    python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --no-ocr --force
"""

from __future__ import annotations

import argparse
import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import QdrantClient

from .chunker import HybridChunker
from .embedder import Embedder
from .metadata import MetadataExtractor
from .pdf_processor import PDFProcessor
from .scanner import FileScanner, FileStatus
from .stale_deleter import StaleDeleter
from .store import IngestLog, QdrantStore

# 환경변수 로드 (config/.env)
_env_path = Path(__file__).resolve().parent.parent.parent / "config" / ".env"
load_dotenv(_env_path)

logger = logging.getLogger("ingest_v2")


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="[%(asctime)s] %(levelname)-8s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ingest_v2: 금융규제 문서 인덱싱 파이프라인",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--pdf-dir", required=True, type=Path, help="PDF 루트 디렉토리")
    parser.add_argument("--collection", default="financial_docs", help="Qdrant 컬렉션 이름")
    parser.add_argument("--chunk-size", type=int, default=500, help="청크 최대 크기")
    parser.add_argument("--chunk-overlap", type=int, default=100, help="청크 오버랩")
    parser.add_argument("--batch-size", type=int, default=32, help="임베딩 배치 크기")
    parser.add_argument("--force", action="store_true", help="해시 무관 전체 재처리")
    parser.add_argument("--dry-run", action="store_true", help="Qdrant 저장 없이 결과 확인")
    parser.add_argument("--no-ocr", action="store_true", help="OCR 폴백 비활성화 (기본: 비활성)")
    parser.add_argument("--ocr", action="store_true", help="OCR 폴백 활성화")
    parser.add_argument(
        "--qdrant-host", default=os.environ.get("QDRANT_HOST", "localhost"), help="Qdrant 호스트"
    )
    parser.add_argument(
        "--qdrant-port",
        type=int,
        default=int(os.environ.get("QDRANT_PORT", "6333")),
        help="Qdrant 포트",
    )
    parser.add_argument(
        "--embed-url",
        default=os.environ.get("EMBEDDING_URL", "http://localhost:8001/v1/embeddings"),
        help="임베딩 서버 URL",
    )
    parser.add_argument(
        "--embed-model",
        default=os.environ.get("EMBEDDING_MODEL", "/models/Qwen3-Embedding-8B"),
        help="임베딩 모델 경로",
    )
    parser.add_argument(
        "--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"]
    )
    parser.add_argument(
        "--ingest-log", type=Path, default=Path("data/ingest_log.json"), help="인제스트 로그 경로"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    setup_logging(args.log_level)

    logger.info("=" * 60)
    logger.info("ingest_v2 파이프라인 시작")
    logger.info("=" * 60)
    logger.info(f"  PDF 디렉토리: {args.pdf_dir}")
    logger.info(f"  컬렉션: {args.collection}")
    logger.info(f"  청크 크기: {args.chunk_size}, 오버랩: {args.chunk_overlap}")
    logger.info(f"  OCR: {'활성' if args.ocr else '비활성'}")
    logger.info(f"  모드: {'dry-run' if args.dry_run else 'force' if args.force else '증분'}")
    start_time = time.time()

    # ── 컴포넌트 초기화 ──
    ingest_log = IngestLog(args.ingest_log)
    scanner = FileScanner(ingest_log.data)
    pdf_processor = PDFProcessor(ocr_enabled=args.ocr)
    meta_extractor = MetadataExtractor()
    chunker = HybridChunker(chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)
    embedder = Embedder(url=args.embed_url, model=args.embed_model, batch_size=args.batch_size)

    if not args.dry_run:
        qclient = QdrantClient(host=args.qdrant_host, port=args.qdrant_port)
        stale_deleter = StaleDeleter(qclient, args.collection)
        store = QdrantStore(qclient, args.collection)
        dim = embedder.get_dimension()
        store.ensure_collection(dim)
    else:
        qclient = None
        stale_deleter = None
        store = None

    # ── 1단계: 스캔 ──
    logger.info("")
    logger.info("── 1단계: 파일 스캔 ──")
    scan_results = scanner.scan(args.pdf_dir)

    if args.force:
        # --force: 모든 파일을 NEW로 취급
        for r in scan_results:
            r.status = FileStatus.NEW
        logger.info("--force 모드: 모든 파일을 신규로 처리")

    to_process = [r for r in scan_results if r.status != FileStatus.UNCHANGED]
    skipped = [r for r in scan_results if r.status == FileStatus.UNCHANGED]

    if not to_process:
        logger.info("처리할 파일이 없습니다 (모든 파일 미변경)")
        logger.info(f"총 소요시간: {time.time() - start_time:.1f}초")
        return

    logger.info(f"처리 대상: {len(to_process)}건, 스킵: {len(skipped)}건")

    # ── 2~5단계: 파일별 처리 ──
    stats = {
        "processed": 0,
        "skipped": len(skipped),
        "failed": 0,
        "chunks_total": 0,
        "points_total": 0,
    }

    for idx, scan in enumerate(to_process, 1):
        logger.info("")
        logger.info(f"── [{idx}/{len(to_process)}] {scan.doc_id} ({scan.status.value}) ──")

        try:
            # 2단계: 기존 포인트 삭제 (변경된 파일)
            if scan.status == FileStatus.CHANGED and stale_deleter:
                stale_deleter.delete_by_doc_id(scan.doc_id)

            # 3단계: 텍스트 추출
            pages = pdf_processor.extract(scan.path)
            if not pages:
                logger.warning(f"  텍스트 추출 실패 (빈 결과): {scan.path.name}")
                stats["failed"] += 1
                continue

            # 4단계: 메타데이터 추출
            doc_meta = meta_extractor.extract(scan.path, scan.doc_id, scan.sha256, pages)

            # 5단계: 청킹
            chunks = chunker.chunk(pages, doc_meta)
            if not chunks:
                logger.warning(f"  청킹 결과 없음: {scan.path.name}")
                stats["failed"] += 1
                continue

            stats["chunks_total"] += len(chunks)

            if args.dry_run:
                logger.info(f"  [DRY-RUN] {len(chunks)}개 청크 생성 (저장하지 않음)")
                stats["processed"] += 1
                continue

            # 6단계: 임베딩
            vectors = embedder.embed_chunks(chunks)

            # 7단계: Qdrant 저장
            chunk_payloads = []
            for c in chunks:
                chunk_payloads.append(
                    {
                        "text": c.text,
                        "page": c.page_num,
                        "chunk_index": c.chunk_index,
                        "article_ref": c.article_ref,
                        "parent_article": c.parent_article,
                        "article_title": c.article_title,
                    }
                )

            doc_meta_dict = doc_meta.to_dict()
            # doc_id, file_hash는 store.upsert_chunks에서 별도 추가
            doc_meta_dict.pop("doc_id", None)
            doc_meta_dict.pop("file_hash", None)

            n_stored = store.upsert_chunks(
                chunks=chunk_payloads,
                vectors=vectors,
                doc_id=scan.doc_id,
                file_hash=scan.sha256,
                doc_meta=doc_meta_dict,
            )
            stats["points_total"] += n_stored

            # 8단계: IngestLog 갱신
            ingest_log.update(scan.doc_id, scan.sha256, len(chunks))

            stats["processed"] += 1
            logger.info(f"  완료: {len(chunks)}개 청크 → {n_stored}개 포인트 저장")

        except Exception as e:
            logger.error(f"  [ERROR] {scan.doc_id}: {e}")
            stats["failed"] += 1
            continue

    # ── IngestLog 저장 ──
    if not args.dry_run:
        ingest_log.save()

    # ── 결과 요약 ──
    elapsed = time.time() - start_time
    logger.info("")
    logger.info("=" * 60)
    logger.info("ingest_v2 파이프라인 완료")
    logger.info("=" * 60)
    logger.info(f"  처리: {stats['processed']}건")
    logger.info(f"  스킵: {stats['skipped']}건 (미변경)")
    logger.info(f"  실패: {stats['failed']}건")
    logger.info(f"  총 청크: {stats['chunks_total']}개")
    logger.info(f"  총 포인트: {stats['points_total']}개")
    logger.info(f"  소요시간: {elapsed:.1f}초")
    if args.dry_run:
        logger.info("  (dry-run 모드: Qdrant에 저장되지 않았음)")


if __name__ == "__main__":
    main()
