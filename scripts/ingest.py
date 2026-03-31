# scripts/ingest.py
"""
PDF 문서를 읽어서 청킹 → 임베딩 → Qdrant 저장까지 한 번에 수행한다.
사용법: python scripts/ingest.py --pdf-dir ./data/raw_pdfs
"""

import argparse
import glob
import os
from pathlib import Path

from pypdf import PdfReader  # pypdf: PDF 텍스트 추출 (BSD-3)
import requests
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, Distance, VectorParams
from langchain_text_splitters import RecursiveCharacterTextSplitter

# 환경변수 로드 (config/.env)
_env_path = Path(__file__).resolve().parent.parent / "config" / ".env"
load_dotenv(_env_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-dir", required=True, help="PDF 파일이 있는 디렉토리")
    parser.add_argument("--collection", default="financial_docs", help="Qdrant 컬렉션 이름")
    parser.add_argument("--chunk-size", type=int, default=500)
    parser.add_argument("--chunk-overlap", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    # ── 1단계: Qdrant 연결 및 컬렉션 생성 ──
    qdrant_host = os.environ.get("QDRANT_HOST", "localhost")
    qdrant_port = int(os.environ.get("QDRANT_PORT", "6333"))
    embed_url = os.environ.get("EMBEDDING_URL", "http://localhost:8001/v1/embeddings")
    embed_model = os.environ.get("EMBEDDING_MODEL", "/models/Qwen3-Embedding-8B")

    qclient = QdrantClient(host=qdrant_host, port=qdrant_port)

    # 임베딩 차원 수를 자동 감지 (모델마다 다르므로 직접 확인)
    resp = requests.post(embed_url, json={"model": embed_model, "input": "test"})
    dim = len(resp.json()["data"][0]["embedding"])
    print(f"임베딩 차원: {dim}")

    collections = [c.name for c in qclient.get_collections().collections]
    if args.collection not in collections:
        qclient.create_collection(
            collection_name=args.collection,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
        )
        print(f"컬렉션 '{args.collection}' 생성 완료")
    else:
        print(f"컬렉션 '{args.collection}' 이미 존재")

    # ── 2단계: PDF 텍스트 추출 ──
    pdf_files = sorted(glob.glob(f"{args.pdf_dir}/*.pdf"))
    print(f"PDF 파일 {len(pdf_files)}개 발견")

    if not pdf_files:
        print("경고: PDF 파일이 없습니다. --pdf-dir 경로를 확인하세요.")
        return

    # ── 3단계: 청킹 (텍스트 분할) ──
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        separators=["\n\n", "\n", ".", " "],
    )

    all_chunks = []
    for pdf_path in pdf_files:
        reader = PdfReader(pdf_path)
        page_count = len(reader.pages)
        for page_num, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if not text.strip():
                continue
            chunks = splitter.split_text(text)
            for chunk in chunks:
                all_chunks.append(
                    {
                        "text": chunk,
                        "page": page_num + 1,
                        "source": pdf_path.split("/")[-1],
                    }
                )
        print(f"  {pdf_path.split('/')[-1]}: {page_count} 페이지 처리")

    print(f"총 청크: {len(all_chunks)}개")

    if not all_chunks:
        print("경고: 추출된 텍스트가 없습니다.")
        return

    # ── 4단계: 임베딩 생성 + Qdrant 저장 ──
    point_id = 0
    for start in range(0, len(all_chunks), args.batch_size):
        batch = all_chunks[start : start + args.batch_size]
        texts = [c["text"] for c in batch]

        resp = requests.post(
            embed_url,
            json={
                "model": embed_model,
                "input": texts,
            },
        )
        vectors = [d["embedding"] for d in resp.json()["data"]]

        points = [
            PointStruct(id=point_id + i, vector=vec, payload=chunk)
            for i, (chunk, vec) in enumerate(zip(batch, vectors))
        ]
        qclient.upsert(collection_name=args.collection, points=points)
        point_id += len(batch)
        print(f"  저장 진행: {point_id}/{len(all_chunks)}")

    print(f"\n완료: {point_id}개 벡터가 '{args.collection}'에 저장됨")


if __name__ == "__main__":
    main()
