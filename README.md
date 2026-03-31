[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-green.svg)](https://www.python.org/)
[![Lint](https://github.com/Y-Park/AuditRAG/actions/workflows/lint.yml/badge.svg)](https://github.com/Y-Park/AuditRAG/actions/workflows/lint.yml)

# AuditRAG

금융규제 문서 RAG (Retrieval-Augmented Generation) 시스템.
NVIDIA DGX Spark 온프레미스 환경에서 바젤III, 은행법, 전자금융거래법 등 금융규제 문서를 검색하고 질의응답한다.

---

## 사전 요구사항

| 항목 | 요구 |
|------|------|
| GPU | NVIDIA GPU (CUDA 지원, 통합/전용 메모리 합산 80GB 이상 권장) |
| OS | Linux (Ubuntu 22.04+ / DGX OS) |
| Docker | Docker Engine 24+ with NVIDIA Container Toolkit |
| Python | 3.12+ |
| 디스크 | 모델 저장용 ~60GB + Qdrant 데이터 여유 공간 |

---

## 초기 설정

### 1단계: 리포지토리 클론 및 Python 환경

```bash
git clone https://github.com/Y-Park/AuditRAG.git
cd AuditRAG

# Python 가상환경 생성 및 의존성 설치
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2단계: AI 모델 다운로드

3개 모델을 `~/models/` 디렉토리에 다운로드한다. Docker Compose가 이 경로를 컨테이너에 마운트한다.

```bash
# Hugging Face CLI 로그인 (일부 모델이 게이트 적용된 경우)
.venv/bin/huggingface-cli login

# 1) 생성 모델 — Qwen3.5-35B-A3B-AWQ (AWQ 4bit 양자화, ~24GB)
.venv/bin/huggingface-cli download \
  QuantTrio/Qwen3.5-35B-A3B-AWQ \
  --local-dir ~/models/Qwen3.5-35B-A3B-AWQ

# 2) 임베딩 모델 — Qwen3-Embedding-8B (FP16, ~14GB)
.venv/bin/huggingface-cli download \
  Qwen/Qwen3-Embedding-8B \
  --local-dir ~/models/Qwen3-Embedding-8B

# 3) 리랭커 모델 — Qwen3-Reranker-8B (FP16, ~15GB)
.venv/bin/huggingface-cli download \
  Qwen/Qwen3-Reranker-8B \
  --local-dir ~/models/Qwen3-Reranker-8B
```

다운로드 후 확인:

```bash
ls ~/models/
# Qwen3.5-35B-A3B-AWQ/  Qwen3-Embedding-8B/  Qwen3-Reranker-8B/
```

> **주의:** 모델 3개 합산 ~53GB. 네트워크 환경에 따라 다운로드에 시간이 걸릴 수 있다.

### 3단계: Docker 환경 설정

#### NVIDIA Container Toolkit 확인

```bash
# GPU가 Docker 안에서 보이는지 확인
docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi
```

위 명령이 실패하면 [NVIDIA Container Toolkit 설치 가이드](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)를 따른다.

#### Docker 그룹 권한 (sudo 없이 실행)

```bash
# 현재 사용자를 docker 그룹에 추가 (이미 추가되어 있으면 생략)
sudo usermod -aG docker $USER

# 그룹 권한 적용 (재로그인 또는)
newgrp docker
```

#### Qdrant 데이터 디렉토리 생성

```bash
mkdir -p ~/qdrant-data
```

### 4단계: Docker Compose 구조 확인

`docker-compose.yml`은 4개 서비스를 순차 부팅으로 정의한다:

```
vllm-generation (:8000)  ──healthy──→  vllm-embedding (:8001)  ──healthy──→  vllm-reranker (:8002)
qdrant (:6333)  ← 즉시 시작 (의존 관계 없음)
```

> **순차 부팅이 필수인 이유:** 3개 vLLM 프로세스가 동일한 GPU 메모리 풀을 공유한다.
> 동시 시작 시 KV 캐시 사전할당이 겹쳐 OOM이 발생한다.

메모리 예산 (128GB 통합 메모리 기준):

```
Generation  : 가중치 ~22GB + KV 캐시 ~15GB = ~37GB
Embedding   : 가중치 ~14GB + KV 캐시  ~1GB = ~15GB
Reranker    : 가중치 ~15GB + KV 캐시  ~5GB = ~20GB
Qdrant + OS : ~20GB
────────────────────────────────────────
합계        : ~93GB / 128GB (여유 ~35GB)
```

---

## 빠른 시작

모든 명령은 `run.sh`로 실행한다. **가상환경(`.venv`) 활성화 불필요.**

```bash
chmod +x run.sh   # 최초 1회
```

### 1. Docker 서비스 기동

```bash
./run.sh start
```

- 이미 실행 중이면 아무것도 하지 않음
- 일부만 실행 중이면 전체 재기동
- 순차 부팅: generation → embedding → reranker (~4분 소요)

### 2. 헬스 체크

```bash
./run.sh health
```

4개 컨테이너 모두 `healthy / OK` 상태인지 확인한다.

### 3. 문서 인덱싱

> **참고:** `data/raw_pdfs/`는 용량 및 저작권 문제로 git에 포함되지 않습니다.
> 인덱싱을 실행하려면 금융규제 PDF 파일을 직접 `data/raw_pdfs/` 디렉토리에 배치해야 합니다.
> 한국 법령은 [국가법령정보센터](https://www.law.go.kr/)에서, 바젤 기준서는 [BIS](https://www.bis.org/)에서 다운로드할 수 있습니다.

```bash
# 전체 인덱싱 (최초 또는 재구축 시)
./run.sh ingest --pdf-dir data/raw_pdfs --force

# 증분 인덱싱 (변경/추가된 파일만 처리)
./run.sh ingest --pdf-dir data/raw_pdfs

# 결과만 확인 (Qdrant 저장 없이)
./run.sh ingest --pdf-dir data/raw_pdfs --dry-run
```

### 4. RAG 질의

```bash
# 단일 질문
./run.sh ask "바젤III 자본 적정성 비율은?"

# 대화형 모드
./run.sh ask
```

### 5. Docker 서비스 종료

```bash
./run.sh stop
```

- 실행 중이 아니면 아무것도 하지 않음
- 종료 시 ~93GB 메모리 전체 해제됨

---

## 서비스 구성

| 서비스 | 포트 | 모델 | 역할 |
|--------|------|------|------|
| vllm-generation | 8000 | Qwen3.5-35B-A3B-AWQ | 답변 생성 |
| vllm-embedding | 8001 | Qwen3-Embedding-8B | 텍스트 → 벡터 |
| vllm-reranker | 8002 | Qwen3-Reranker-8B | 검색 결과 재순위화 |
| qdrant | 6333 | - | 벡터 DB |

## RAG 파이프라인 흐름

```
사용자 질문
  ↓
[임베딩] 질문 → 4096차원 벡터 (port 8001)
  ↓
[검색] Qdrant 벡터 유사도 검색 → 상위 20개 후보 (port 6333)
  ↓
[리랭킹] yes/no logprob 기반 관련성 재평가 → 상위 5개 선별 (port 8002)
  ↓
[생성] 선별 문서 + 질문 → 출처 포함 답변 생성 (port 8000)
  ↓
답변 + [출처1][출처2]... 출력
```

## 인덱싱 파이프라인 흐름

```
data/raw_pdfs/*.pdf
  ↓
[스캔] SHA-256 해시로 변경 감지 (증분 처리)
  ↓
[추출] pypdf로 페이지별 텍스트 추출 (OCR 선택적)
  ↓
[메타데이터] 파일명에서 제목/날짜/문서유형 추출
  ↓
[청킹] 조항 인식 하이브리드 청킹 (제N조, Article, Annex 등)
  ↓
[임베딩] vLLM 배치 임베딩 (4096차원, port 8001)
  ↓
[저장] Qdrant에 벡터 + 메타데이터 저장 (port 6333)
```

## run.sh 명령어 요약

| 명령 | 설명 |
|------|------|
| `./run.sh start` | Docker 서비스 상태 확인 후 미실행 시 순차 기동 |
| `./run.sh stop` | Docker 서비스 상태 확인 후 실행 중이면 안전 종료 |
| `./run.sh health` | 컨테이너 상태 + 서비스 응답 확인 |
| `./run.sh ingest [옵션]` | 문서 인덱싱 파이프라인 실행 |
| `./run.sh ask [질문]` | RAG 질의 (질문 생략 시 대화형 모드) |

## ingest_v2 CLI 옵션

| 옵션 | 기본값 | 설명 |
|------|--------|------|
| `--pdf-dir` | (필수) | PDF 루트 디렉토리 |
| `--collection` | `financial_docs` | Qdrant 컬렉션 이름 |
| `--chunk-size` | `500` | 청크 최대 크기 (문자) |
| `--chunk-overlap` | `100` | 청크 오버랩 |
| `--batch-size` | `32` | 임베딩 배치 크기 |
| `--force` | off | 해시 무관 전체 재처리 |
| `--dry-run` | off | Qdrant 저장 없이 결과 확인 |
| `--ocr` | off | OCR 폴백 활성화 |

## 디렉토리 구조

```
AuditRAG/
├── run.sh                 # 단일 진입점 (start/stop/health/ingest/ask)
├── docker-compose.yml     # 4개 서비스 정의 (순차 부팅)
├── requirements.txt       # Python 의존성
├── data/
│   ├── raw_pdfs/          # 인덱싱 대상 PDF (laws, regulations, reports, basel, aml_fatf)
│   ├── collection/        # 원본 보관 (local + international)
│   └── ingest_log.json    # 인제스트 이력 (SHA-256 기반 증분 처리)
├── scripts/
│   ├── rag_pipeline.py    # RAG 질의 파이프라인
│   ├── ingest_v2/         # 인덱싱 파이프라인 (활성)
│   ├── ingest.py          # (레거시 — 사용하지 않음)
│   └── collectors/        # 문서 수집 스크립트
├── config/
│   └── .env.example       # 환경변수 템플릿
├── docs/                  # 프로젝트 문서 (계획서, 실행 로그, 스펙)
└── tests/                 # 테스트
```

## 트러블슈팅

### Docker 서비스가 시작되지 않음

```bash
# GPU가 Docker에서 보이는지 확인
docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi

# Docker 그룹 권한 확인 (Permission denied 에러 시)
groups  # docker가 목록에 있는지 확인
sg docker -c "docker ps"  # 또는 newgrp docker
```

### OOM으로 컨테이너가 종료됨

순차 부팅이 보장되는지 확인. `docker compose up -d`로 실행하면 `depends_on` + `healthcheck` 체인이 자동으로 순서를 보장한다. 메모리가 80GB 미만이면 `docker-compose.yml`의 `gpu-memory-utilization` 값을 낮춰야 한다.

### `./run.sh` 실행 시 `.venv` 관련 에러

```bash
# .venv가 없거나 손상된 경우 재생성
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 라이선스

[MIT License](LICENSE)
