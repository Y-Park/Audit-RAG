# scripts/rag_pipeline.py
"""
전체 RAG 파이프라인. 모든 서비스가 실행 중이어야 한다.
필요 서비스: vLLM 생성(8000), 임베딩(8001), 리랭커(8002), Qdrant(6333)
"""

import os
import math
from pathlib import Path

import requests
from dotenv import load_dotenv
from qdrant_client import QdrantClient

# === 환경변수 로드 (config/.env) ===
_env_path = Path(__file__).resolve().parent.parent / "config" / ".env"
load_dotenv(_env_path)

# === 서비스 연결 설정 (config/.env에서 읽음) ===
GENERATION_URL = os.environ.get("GENERATION_URL", "http://localhost:8000/v1/chat/completions")
EMBEDDING_URL = os.environ.get("EMBEDDING_URL", "http://localhost:8001/v1/embeddings")
RERANKER_URL = os.environ.get("RERANKER_URL", "http://localhost:8002/v1/completions")
QDRANT_HOST = os.environ.get("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.environ.get("QDRANT_PORT", "6333"))
COLLECTION = os.environ.get("COLLECTION_NAME", "financial_docs")

EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "/models/Qwen3-Embedding-8B")
GENERATION_MODEL = os.environ.get("GENERATION_MODEL", "/models/Qwen3.5-35B-A3B-AWQ")
RERANKER_MODEL = os.environ.get("RERANKER_MODEL", "/models/Qwen3-Reranker-8B")

qclient = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)


def embed(text: str) -> list[float]:
    """텍스트를 벡터로 변환"""
    resp = requests.post(
        EMBEDDING_URL,
        json={
            "model": EMBEDDING_MODEL,
            "input": text,
        },
    )
    return resp.json()["data"][0]["embedding"]


def search_documents(query: str, top_k: int = 20) -> list[dict]:
    """Qdrant에서 유사 문서 검색"""
    query_vector = embed(query)
    results = qclient.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=top_k,
    )
    return [
        {
            "text": r.payload["text"],
            "source": r.payload["source"],
            "page": r.payload["page"],
            "score": r.score,
        }
        for r in results.points
    ]


def rerank(query: str, documents: list[dict], top_k: int = 5) -> list[dict]:
    """리랭커로 문서 관련성 재평가 후 상위 K개 선별 (yes/no logprob 방식)"""
    for doc in documents:
        prompt = (
            "<|im_start|>system\n"
            "Judge whether the Document meets the requirements based on the Query "
            'and the Instruct provided. Note that the answer can only be "yes" or "no".'
            "<|im_end|>\n<|im_start|>user\n"
            "<Instruct>: Given a web search query, retrieve relevant passages that answer the query\n"
            f"<Query>: {query}\n"
            f"<Document>: {doc['text']}<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        )
        resp = requests.post(
            RERANKER_URL,
            json={
                "model": RERANKER_MODEL,
                "prompt": prompt,
                "max_tokens": 1,
                "logprobs": 5,
                "temperature": 0,
            },
        )
        result = resp.json()
        top_logprobs = result["choices"][0]["logprobs"]["top_logprobs"][0]
        yes_logprob = top_logprobs.get("yes", top_logprobs.get(" yes", -100))
        no_logprob = top_logprobs.get("no", top_logprobs.get(" no", -100))
        yes_prob = math.exp(yes_logprob)
        no_prob = math.exp(no_logprob)
        doc["rerank_score"] = yes_prob / (yes_prob + no_prob) if (yes_prob + no_prob) > 0 else 0

    ranked = sorted(documents, key=lambda x: x["rerank_score"], reverse=True)
    return ranked[:top_k]


def generate_answer(query: str, context_docs: list[dict]) -> str:
    """검색된 문서를 바탕으로 답변 생성"""
    context_parts = []
    for i, doc in enumerate(context_docs, 1):
        context_parts.append(
            f"[출처{i}] (문서: {doc['source']}, {doc['page']}페이지)\n{doc['text']}"
        )
    context = "\n\n".join(context_parts)

    system_prompt = """당신은 금융 규제 전문가입니다. 아래 규칙을 반드시 따르세요:
1. 제공된 참고 문서에 있는 내용만 사용하여 답변하세요.
2. 답변에 사용한 출처를 [출처N] 형태로 반드시 표기하세요.
3. 참고 문서에 답변할 수 있는 내용이 없으면 "제공된 문서에서 해당 내용을 찾을 수 없습니다."라고 답하세요.
4. 추측하거나 학습된 지식으로 보충하지 마세요."""

    user_prompt = f"""참고 문서:
{context}

질문: {query}

위 참고 문서를 바탕으로 답변해주세요. 출처를 반드시 표기하세요."""

    resp = requests.post(
        GENERATION_URL,
        json={
            "model": GENERATION_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 2048,
            "temperature": 0.3,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    return resp.json()["choices"][0]["message"]["content"]


def ask(query: str) -> dict:
    """전체 RAG 파이프라인 실행"""
    print(f"질문: {query}")

    # [1-2] 벡터 검색
    print("  → 문서 검색 중...")
    candidates = search_documents(query, top_k=20)
    print(f"  → {len(candidates)}개 후보 문서 검색됨")

    # [3] 리랭킹
    print("  → 리랭킹 중...")
    top_docs = rerank(query, candidates, top_k=5)
    print(f"  → 상위 {len(top_docs)}개 문서 선별")

    # [4-5] 답변 생성
    print("  → 답변 생성 중...")
    answer = generate_answer(query, top_docs)

    return {
        "query": query,
        "answer": answer,
        "sources": [
            {"source": d["source"], "page": d["page"], "score": d["rerank_score"]} for d in top_docs
        ],
    }


# === 실행 ===
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="금융 RAG 파이프라인")
    parser.add_argument("question", nargs="?", help="질문 (미입력 시 대화형 모드)")
    args = parser.parse_args()

    def print_result(result):
        print("\n" + "=" * 60)
        print(f"답변:\n{result['answer']}")
        print("\n참조 문서:")
        for s in result["sources"]:
            print(f"  - {s['source']} {s['page']}p (점수: {s['score']:.4f})")
        print("=" * 60)

    if args.question:
        print_result(ask(args.question))
    else:
        print("금융 RAG 파이프라인 (종료: q)")
        while True:
            query = input("\n질문: ").strip()
            if not query or query.lower() == "q":
                break
            print_result(ask(query))
