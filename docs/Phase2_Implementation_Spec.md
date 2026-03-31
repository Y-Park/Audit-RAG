# Phase 2 기술 구현 계획서: 금융 규제 PDF 수집 및 인제스트 파이프라인

> **문서 요약:** Phase 2(3~5주차) 실행을 위한 확정 기술 명세. 금융 규제 PDF 수집 대상(law.go.kr, bis.org, fss.or.kr 등 ~117건), ingest_v2 파이프라인 아키텍처(FileScanner → StaleDeleter → PDFProcessor → HybridChunker → Embedder → QdrantStore), 메타데이터 스키마, 청킹/OCR/중복 방지 전략, 품질 관리 기준, 3주 실행 계획, 리스크 매트릭스를 포함한다. 에이전트 논의 과정은 `agent_review/Phase2_Discussion_Minutes.md` 참조.

**작성일:** 2026-03-09
**버전:** 1.0 (확정본)
**기반:** agent_review/Phase2_Discussion_Minutes.md (2차 비판적 검토 반영)
**참여:** Researcher, Architect, Coder, Writer, Reviewer

---

## 목차

1. [선행 조건 및 제약사항](#1-선행-조건-및-제약사항)
2. [수집 대상 및 소스](#2-수집-대상-및-소스)
3. [파이프라인 아키텍처](#3-파이프라인-아키텍처)
4. [메타데이터 스키마](#4-메타데이터-스키마)
5. [청킹 전략](#5-청킹-전략)
6. [중복 방지 및 증분 인제스트](#6-중복-방지-및-증분-인제스트)
7. [OCR 전략](#7-ocr-전략)
8. [구현 상세](#8-구현-상세)
9. [품질 관리](#9-품질-관리)
10. [실행 계획](#10-실행-계획)
11. [리스크 매트릭스](#11-리스크-매트릭스)
12. [핵심 기술 결정](#12-핵심-기술-결정)

---

## 1. 선행 조건 및 제약사항

### 인프라 선행 조건

| 항목 | 확인 방법 | 요구 상태 |
|------|----------|----------|
| Docker Compose 4개 서비스 가동 | `curl localhost:{8000,8001,8002}/health`, `curl localhost:6333` | 모두 200 응답 |
| Qdrant `financial_docs` 컬렉션 | `curl localhost:6333/collections/financial_docs` | status: green |
| 디스크 여유 공간 | `df -h ~` | 최소 5GB 여유 |
| Python venv | `source .venv/bin/activate` | pymupdf, qdrant-client, langchain-text-splitters 설치 확인 |

### 환경 제약

- ARM64 (aarch64) 전용 패키지만 사용
- 통합 메모리 128GB 중 ~97GB 사용 중 (여유 ~24GB)
- 인제스트는 vLLM 임베딩 서버와 KV 캐시를 공유하므로 서비스 시간 외 배치 권장
- K-IFRS (kasb.or.kr)는 IFRS Foundation 저작권 미확인 → Phase 2 수집 대상에서 제외

---

## 2. 수집 대상 및 소스

### 2.1 Phase 2a — 즉시 수집 (1주차)

#### 카테고리 A: 감독규정 (law.go.kr)

| 문서명 | 발행기관 | 파일 형식 | 예상 페이지 |
|--------|---------|---------|-----------|
| 은행업감독규정 | 금융위원회 | PDF (텍스트) | ~80p |
| 은행업감독업무시행세칙 | 금융감독원 | PDF (텍스트) | ~150p |
| 금융지주회사감독규정 | 금융위원회 | PDF (텍스트) | ~60p |
| 금융지주회사감독규정 시행세칙 | 금융감독원 | PDF (텍스트) | ~80p |

소계: 4건, ~370p, ~15MB. 수동 다운로드 (law.go.kr 웹에서 PDF 직접 다운로드).

#### 카테고리 B: BIS Basel 원문 (bis.org)

| 문서명 | 다운로드 URL | 저장 파일명 |
|--------|------------|-----------|
| Basel Framework 통합본 | `https://www.bis.org/baselframework/BaselFramework.pdf` | `BaselFramework.pdf` |
| Basel III Finalising (d424) | `https://www.bis.org/bcbs/publ/d424.pdf` | `bcbs_d424_finalising.pdf` |
| Basel III Monitoring (d599) | `https://www.bis.org/bcbs/publ/d599.pdf` | `bcbs_d599_monitoring.pdf` |
| Basel III Monitoring 2025.03 (d592) | `https://www.bis.org/bcbs/publ/d592.pdf` | `bcbs_d592_monitoring_2025.pdf` |
| Basel III Executive Summary | `https://www.bis.org/fsi/fsisummaries/b3_rpcr.pdf` | `basel3_executive_summary.pdf` |
| Monitoring Instructions v5.5 | `https://www.bis.org/bcbs/qis/biiiimplmoninstr_5.5.pdf` | `bcbs_monitoring_instructions_5.5.pdf` |

소계: 6건, ~2,200p, ~70MB. `wget` 스크립트로 일괄 다운로드.

### 2.2 Phase 2b — 2주차 수집

#### 카테고리 C: 금감원 검사업무 안내서 (fss.or.kr)

- **URL:** `https://www.fss.or.kr/fss/bbs/B0000167/list.do?menuNo=200177`
- **대상:** 148건 중 PDF 파일 기준 ~80~100건 (HWP 제외)
- **방법:** Python 스크래핑 스크립트 (`scripts/scrape_fss.py`)
- **주의:** 2015년 이전 문서는 스캔본 비율 높음 → OCR 처리 필요

### 2.3 Phase 2c — 3주차 수집

| 문서 | 출처 | 수집 방법 |
|------|------|----------|
| 전자금융감독규정 + 시행세칙 | law.go.kr | 수동 다운로드 |
| 자본시장법 시행령 | law.go.kr | 수동 다운로드 |
| 금융안정보고서 (2023~2025, 4건) | bok.or.kr | 수동 다운로드 |

### 2.4 전체 수집 규모

| Phase | 문서 수 | 예상 페이지 | 예상 용량 |
|-------|--------|-----------|---------|
| 2a | 10건 | ~2,570p | ~85MB |
| 2b | ~80~100건 | ~2,000~5,000p | ~200MB |
| 2c | 7건 | ~640p | ~30MB |
| **합계** | **~97~117건** | **~5,200~8,200p** | **~315MB** |

4TB SSD 대비 0.01% 미만. 용량 제약 없음.

### 2.5 법적·라이선스

| 출처 | 이용 조건 | 라이선스 코드 |
|------|----------|-------------|
| law.go.kr | 자유 이용 (저작권법 제24조의2, 공공누리 1유형) | `PUBLIC-KR` |
| fss.or.kr | 자유 이용 (공공저작물) | `PUBLIC-KR` |
| bok.or.kr | 자유 이용 (출처 표기 필수) | `PUBLIC-KR` |
| bis.org | 비상업적 자유 이용 | `BIS` |
| kasb.or.kr | 라이선스 확인 필요 | `RESTRICTED` (인제스트 금지) |

### 2.6 디렉토리 구조 및 파일 명명 규칙

```
data/raw_pdfs/
├── 감독규정/
│   ├── 은행업감독규정_20260101.pdf
│   ├── 은행업감독업무시행세칙_20260101.pdf
│   ├── 금융지주회사감독규정_20250701.pdf
│   └── 금융지주회사감독규정시행세칙_20250701.pdf
├── 바젤III/
│   ├── BaselFramework.pdf
│   ├── bcbs_d424_finalising.pdf
│   ├── bcbs_d599_monitoring.pdf
│   ├── bcbs_d592_monitoring_2025.pdf
│   ├── basel3_executive_summary.pdf
│   └── bcbs_monitoring_instructions_5.5.pdf
├── 검사안내서/
│   ├── 001_은행검사매뉴얼_20240501.pdf
│   └── ...
└── 보고서/
    ├── 금융안정보고서_202512.pdf
    └── ...
```

**명명 규칙:** `{문서명}_{발행일YYYYMMDD}.pdf` (공백 없음, 특수문자 제거)
- BIS 문서: 공식 번호 기반 (`bcbs_{번호}_{간략설명}.pdf`)
- 검사안내서: 순번 접두어 (`{순번:03d}_{문서명}_{발행일}.pdf`)

---

## 3. 파이프라인 아키텍처

### 3.1 전체 파이프라인 흐름

```mermaid
flowchart TD
    A[PDF 디렉토리 스캔] --> B[FileScanner]

    subgraph SCAN["스캔 단계"]
        B -->|해시 일치| C[SKIP]
        B -->|신규 파일| E[처리 대상 등록]
        B -->|해시 불일치| D[StaleDeleter: doc_id filter-delete]
        D --> E
    end

    subgraph EXTRACT["추출 단계"]
        E --> F[PDFProcessor: PyMuPDF]
        F -->|페이지당 50자 이상| G[텍스트 직접 사용]
        F -->|페이지당 50자 미만| H[Tesseract OCR 폴백]
        G --> I[MetadataExtractor]
        H --> I
    end

    subgraph CHUNK["청킹 단계"]
        I --> J[HybridChunker]
        J -->|조항 헤더 감지| K[조항 단위 분할]
        K -->|크기 <= 500| L[청크 확정]
        K -->|크기 > 500| M[재분할 + 메타데이터 상속]
        M --> L
    end

    subgraph STORE["저장 단계"]
        L --> N[Embedder: 배치 임베딩 vLLM:8001]
        N --> O[QdrantStore: UUID v4 upsert]
        O --> P[IngestLog 갱신]
    end
```

### 3.2 모듈 디렉토리 구조

```
scripts/
├── ingest.py                  # 기존 유지 (즉시 조치 버그 수정 적용)
├── ingest_v2/
│   ├── __init__.py
│   ├── run.py                 # CLI 진입점
│   ├── scanner.py             # FileScanner: SHA-256 해시, 신규/변경/스킵 분류
│   ├── stale_deleter.py       # StaleDeleter: doc_id filter-delete
│   ├── pdf_processor.py       # PDFProcessor: 텍스트 추출 + OCR 폴백
│   ├── metadata.py            # MetadataExtractor: 제목/날짜/규정번호
│   ├── chunker.py             # HybridChunker: 조항 + 길이 + 메타데이터 상속
│   ├── embedder.py            # Embedder: 배치 임베딩
│   └── store.py               # QdrantStore + IngestLog
├── download_bis.sh            # BIS PDF wget 스크립트
├── scrape_fss.py              # 금감원 검사안내서 스크래핑
└── rag_pipeline.py            # 기존 유지
```

### 3.3 컴포넌트 인터페이스 요약

| 컴포넌트 | 입력 | 출력 | 의존성 |
|----------|------|------|--------|
| `FileScanner` | `pdf_dir: Path` | `list[ScanResult(path, status, doc_id, sha256)]` | `IngestLog`, `hashlib` |
| `StaleDeleter` | `doc_id: str` | `deleted_count: int` | `qdrant-client` |
| `PDFProcessor` | `file_path: Path` | `list[PageContent(page_num, text, is_ocr)]` | `PyMuPDF`, `pytesseract`, `Pillow` |
| `MetadataExtractor` | `file_path, doc_id, pages` | `DocumentMeta(doc_id, title, date, type, ...)` | `re`, `datetime` |
| `HybridChunker` | `pages, doc_meta` | `list[Chunk(text, page, chunk_index, article_ref, ...)]` | `langchain-text-splitters` |
| `Embedder` | `chunks: list[Chunk]` | `list[list[float]]` | `requests` (vLLM:8001) |
| `QdrantStore` | `chunks, vectors, doc_meta` | (Qdrant upsert) | `qdrant-client`, `uuid` |
| `IngestLog` | `doc_id, file_hash` | JSON 파일 I/O | `json`, `pathlib` |

---

## 4. 메타데이터 스키마 (Qdrant Payload)

```python
{
    # === 식별 및 중복 관리 ===
    "doc_id":         str,         # 정규화 경로 기반 식별자 (filter-delete 키)
    "text":           str,         # 청크 본문
    "source":         str,         # 파일명 (basename)
    "file_hash":      str,         # SHA-256 hex digest
    "page":           int,         # 페이지 번호 (1-based)
    "chunk_index":    int,         # 문서 내 청크 순번 (0-based)

    # === 문서 분류 ===
    "doc_type":       str,         # "감독규정" | "바젤III" | "검사안내서" | "보고서" | "기타"
    "regulation_id":  str | None,  # 규정 번호 (예: "금감원공시2024-001")
    "doc_date":       str | None,  # ISO 8601 (예: "2026-01-01")
    "doc_title":      str | None,  # 문서 제목

    # === 조항 추적 ===
    "article_ref":    str | None,  # 조항 참조 (예: "제12조 제3항")
    "parent_article": str | None,  # 상위 조항 (크기 초과 재분할 시)
    "article_title":  str | None,  # 조항 제목 (예: "자기자본비율의 산출")

    # === 처리 정보 ===
    "is_ocr":         bool,        # OCR 처리 여부
    "ingest_ts":      str,         # UTC ISO 8601 타임스탬프
}
```

**Qdrant 인덱스 권장 필드:**

| 필드 | 인덱스 타입 | 용도 |
|------|-------------|------|
| `doc_id` | `keyword` | StaleDeleter filter-delete, 문서별 검색 |
| `doc_type` | `keyword` | 카테고리 필터 검색 |
| `doc_date` | `keyword` | 날짜 범위 검색 |
| `is_ocr` | `bool` | OCR 품질 필터링 |

---

## 5. 청킹 전략: HybridChunker

### 5.1 기존 문제 및 해결

| 문제 | 심각도 | 해결 |
|------|--------|------|
| `"."` 분리자로 소수점/조항번호 절단 | Major (즉시 수정) | `separators`에서 `"."` 제거 |
| 조항 경계 무시 | Major | 조항 헤더 정규식으로 1차 분할 |
| 하위 청크 메타데이터 단절 | Major | `parent_article`, `article_title` 상속 |

### 5.2 조항 헤더 감지 패턴

```python
ARTICLE_PATTERNS = [
    r"^(제\d+조(?:의\d+)?)\s*(?:\(([^)]+)\))?",   # 제1조, 제12조의3 (제목)
    r"^(§\s*\d+(?:\.\d+)*)\s*(.+)?",               # §1.1, §12.3.4
    r"^(별표\s*\d+|서식\s*\d+)",                     # 별표 1, 서식 3
    r"^(Annex\s+\w+)",                               # Annex A (BIS 문서)
]
```

### 5.3 청킹 알고리즘

```
1. 전체 페이지 텍스트를 연결하여 문서 단위 텍스트 구성
2. 줄 단위로 순회하며 조항 헤더 감지
3. 헤더 감지 시 이전 누적 텍스트를 조항 세그먼트로 확정
4. 각 세그먼트에 대해:
   a. 크기 <= chunk_size(500): 단일 Chunk 생성 (parent_article = None)
   b. 크기 > chunk_size: RecursiveCharacterTextSplitter 재분할
      - separators = ["\n\n", "\n", " "]  ("." 제외)
      - 모든 하위 Chunk에 parent_article, article_title 상속
5. chunk_index는 문서 전체 기준 단조 증가
```

### 5.4 메타데이터 상속 예시

조항 "제12조 (자기자본비율의 산출)"이 3개 하위 청크로 재분할될 때:

| chunk_index | article_ref | parent_article | article_title |
|-------------|-------------|----------------|---------------|
| 5 | "제12조" | "제12조" | "자기자본비율의 산출" |
| 6 | "제12조" | "제12조" | "자기자본비율의 산출" |
| 7 | "제12조" | "제12조" | "자기자본비율의 산출" |

조항 패턴이 없는 문서(BIS 보고서 등)는 길이 기준으로만 분할. `article_ref = None`.

---

## 6. 중복 방지 및 증분 인제스트

### 6.1 세 가지 식별자의 역할

| 식별자 | 위치 | 역할 |
|--------|------|------|
| SHA-256 | IngestLog | 파일 변경 감지 (내용 기반) |
| `doc_id` | Qdrant payload | 고아 데이터 방지 (filter-delete 키) |
| UUID v4 | Qdrant point_id | 청크 고유 식별 (비결정론적, 충돌 없음) |

### 6.2 인제스트 플로우

```
1. 파일 스캔 → SHA-256 계산
2. IngestLog에서 doc_id 조회
   ├─ 없음 (신규) → 청킹 → UUID v4 upsert
   ├─ 해시 일치 (미변경) → SKIP
   └─ 해시 불일치 (업데이트) →
       └─ StaleDeleter: client.delete(filter=doc_id 매치)
       └─ 새로 청킹 → 새 UUID v4로 upsert
3. IngestLog 갱신 (doc_id, file_hash, chunk_count, timestamp)
```

### 6.3 UUID v4 채택 근거

UUID v5(`uuid5(doc_id, str(chunk_index))`)는 결정론적이라 동일 파일에 대해 같은 point_id를 생성할 수 있으나, **청킹 파라미터 변경 시 chunk_index 매핑이 달라져 구 포인트가 고아로 잔존**한다. UUID v4 + filter-delete는 재인제스트 전 기존 포인트를 확실히 삭제하므로 청킹 파라미터 변경에 강건하다.

### 6.4 StaleDeleter 구현

```python
from qdrant_client.models import FilterSelector, Filter, FieldCondition, MatchValue

client.delete(
    collection_name=collection,
    points_selector=FilterSelector(
        filter=Filter(
            must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
        )
    )
)
```

qdrant-client 1.17.0에서 `client.delete(filter=FilterSelector(...))` API 확인됨.

---

## 7. OCR 전략

### 7.1 Tesseract 통합

OCR은 `PDFProcessor` 내부에서만 수행된다. 다른 컴포넌트는 `is_ocr` 플래그만 인지.

```
page.get_text("text") 호출
├─ len(text.strip()) >= 50 → 텍스트 직접 사용
└─ len(text.strip()) < 50 → OCR 폴백:
    page.get_pixmap(dpi=300) → PIL.Image → pytesseract.image_to_string(lang="kor+eng")
```

### 7.2 설치 요구사항

```bash
# ARM64 Ubuntu 24.04
sudo apt install -y tesseract-ocr tesseract-ocr-kor
pip install pytesseract Pillow
```

### 7.3 처리 시간 추정

| 문서 유형 | ARM64 CPU 20코어 |
|-----------|-----------------|
| 텍스트 PDF 100p | ~30초 |
| 스캔 PDF 100p (OCR) | 5~10분 |
| 500문서 (스캔 30% 가정) | 3~6시간 |

OCR은 CPU 전용이므로 GPU 메모리에 영향 없음.

---

## 8. 구현 상세

### 8.1 즉시 조치: 기존 ingest.py 패치

Phase 2 진입 전 `scripts/ingest.py`에 적용할 6개 수정:

**패치 1 — `"."` 분리자 제거 (line 56)**
```python
# Before
separators=["\n\n", "\n", ".", " "],
# After
separators=["\n\n", "\n", " "],
```

**패치 2 — UUID v4 point_id (line 84, 95, 99)**
```python
import uuid  # 상단 import 추가

# 배치 루프 내 points 생성
points = [
    PointStruct(id=str(uuid.uuid4()), vector=vec, payload=chunk)
    for chunk, vec in zip(batch, vectors)
]
```

**패치 3 — raise_for_status + timeout (line 28-31, 89-92)**
```python
resp = requests.post(..., timeout=60)
resp.raise_for_status()
```

**패치 4 — PDF 파일 단위 try/except (line 61-74)**
```python
for pdf_path in pdf_files:
    try:
        doc = fitz.open(pdf_path)
        # ... 기존 처리 코드 ...
        doc.close()
    except Exception as e:
        print(f"  [SKIP] {pdf_path.split('/')[-1]}: {e}")
        continue
```

**패치 5 — .gitignore 추가**
```
data/raw_pdfs/
data/ingest_log.json
```

**패치 6 — requirements.txt 버전 고정**
```bash
pip show pymupdf qdrant-client langchain-text-splitters requests | grep -E "^(Name|Version):"
```

### 8.2 모듈 인터페이스

#### FileScanner (`scanner.py`)

```python
class FileStatus(Enum):
    NEW = "new"
    CHANGED = "changed"
    UNCHANGED = "unchanged"

class FileScanner:
    def __init__(self, ingest_log: dict[str, dict]) -> None: ...
    def scan(self, pdf_dir: Path) -> list[ScanResult]: ...

    @staticmethod
    def compute_hash(path: Path) -> str:
        """SHA-256 hex digest. 4MB 단위 청크 읽기."""

    @staticmethod
    def make_doc_id(path: Path, base_dir: Path) -> str:
        """base_dir 기준 상대 경로를 정규화하여 doc_id 생성."""
```

#### StaleDeleter (`stale_deleter.py`)

```python
class StaleDeleter:
    def __init__(self, client: QdrantClient, collection: str) -> None: ...
    def delete_by_doc_id(self, doc_id: str) -> int: ...
    def delete_by_doc_ids(self, doc_ids: list[str]) -> dict[str, int]: ...
```

#### PDFProcessor (`pdf_processor.py`)

```python
@dataclass
class PageContent:
    page_num: int    # 1-based
    text: str
    is_ocr: bool

class PDFProcessor:
    OCR_THRESHOLD = 50

    def __init__(self, ocr_enabled: bool = True, ocr_lang: str = "kor+eng") -> None: ...
    def extract(self, path: Path) -> list[PageContent]: ...
```

#### MetadataExtractor (`metadata.py`)

```python
@dataclass
class DocumentMeta:
    doc_id: str
    doc_title: str | None
    doc_date: str | None       # ISO 8601
    doc_type: str              # "감독규정" | "바젤III" | "검사안내서" | "보고서" | "기타"
    regulation_id: str | None
    source: str
    file_hash: str

class MetadataExtractor:
    def extract(self, file_path: str, doc_id: str, pages: list[PageContent]) -> DocumentMeta: ...
```

날짜 추출 우선순위: 파일명 `_YYYYMMDD.pdf` → PyMuPDF `creationDate` → 본문 정규식
doc_type 분류: 파일 경로의 부모 디렉토리명 기준 (`감독규정/` → `"감독규정"`)

#### HybridChunker (`chunker.py`)

```python
@dataclass
class Chunk:
    text: str
    page_num: int
    chunk_index: int
    article_ref: str | None
    parent_article: str | None
    article_title: str | None

class HybridChunker:
    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 100) -> None: ...
    def chunk(self, pages: list[PageContent], doc_meta: DocumentMeta) -> list[Chunk]: ...
```

#### Embedder (`embedder.py`)

```python
class Embedder:
    def __init__(self, url: str = "http://localhost:8001/v1/embeddings",
                 model: str = "/models/Qwen3-Embedding-8B",
                 batch_size: int = 32, timeout: int = 60) -> None: ...
    def embed_chunks(self, chunks: list[Chunk]) -> list[list[float]]: ...
    def get_dimension(self) -> int: ...
```

#### QdrantStore + IngestLog (`store.py`)

```python
class IngestLog:
    def __init__(self, path: Path = Path("data/ingest_log.json")) -> None: ...
    def load(self) -> dict[str, dict]: ...
    def save(self) -> None: ...
    def update(self, doc_id: str, file_hash: str, chunk_count: int) -> None: ...
    def get_hash(self, doc_id: str) -> str | None: ...

class QdrantStore:
    def __init__(self, client: QdrantClient, collection: str) -> None: ...
    def ensure_collection(self, dim: int) -> None: ...
    def upsert(self, chunks, vectors, doc_meta, file_hash) -> int: ...
```

### 8.3 CLI 인터페이스 (`run.py`)

```
python -m scripts.ingest_v2.run [OPTIONS]

  --pdf-dir       PATH   PDF 루트 디렉토리 (필수)
  --collection    NAME   Qdrant 컬렉션 (기본: financial_docs)
  --chunk-size    INT    청크 최대 크기 (기본: 500)
  --chunk-overlap INT    청크 오버랩 (기본: 100)
  --batch-size    INT    임베딩 배치 크기 (기본: 32)
  --force                해시 무관 전체 재처리
  --dry-run              Qdrant 저장 없이 결과 확인
  --no-ocr               OCR 폴백 비활성화
  --qdrant-host   HOST   Qdrant 호스트 (기본: localhost)
  --qdrant-port   INT    Qdrant 포트 (기본: 6333)
  --embed-url     URL    임베딩 서버 URL (기본: http://localhost:8001/v1/embeddings)
  --log-level     LEVEL  DEBUG | INFO | WARN | ERROR (기본: INFO)
```

### 8.4 BIS 다운로드 스크립트 (`scripts/download_bis.sh`)

```bash
#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="data/raw_pdfs/바젤III"
mkdir -p "$TARGET_DIR"

download() {
    local url="$1" filename="$2" dest="$TARGET_DIR/$filename"
    [ -f "$dest" ] && echo "  [SKIP] $filename" && return
    echo "  [GET] $filename"
    wget --quiet --show-progress --timeout=120 --tries=3 \
         --user-agent="Mozilla/5.0 (compatible; research-bot)" \
         -O "$dest" "$url"
    file "$dest" | grep -q "PDF" || { echo "  [WARN] $filename: 유효하지 않은 PDF"; rm -f "$dest"; }
}

download "https://www.bis.org/baselframework/BaselFramework.pdf" "BaselFramework.pdf"
download "https://www.bis.org/bcbs/publ/d424.pdf" "bcbs_d424_finalising.pdf"
download "https://www.bis.org/bcbs/publ/d599.pdf" "bcbs_d599_monitoring.pdf"
download "https://www.bis.org/bcbs/publ/d592.pdf" "bcbs_d592_monitoring_2025.pdf"
download "https://www.bis.org/fsi/fsisummaries/b3_rpcr.pdf" "basel3_executive_summary.pdf"
download "https://www.bis.org/bcbs/qis/biiiimplmoninstr_5.5.pdf" "bcbs_monitoring_instructions_5.5.pdf"

echo "완료:" && ls -lh "$TARGET_DIR"
```

### 8.5 에러 처리 전략

| 컴포넌트 | 에러 유형 | 처리 | 파이프라인 영향 |
|----------|-----------|------|----------------|
| FileScanner | 디렉토리 없음 | Fatal 후 종료 | 전체 중단 |
| StaleDeleter | Qdrant 연결 실패 | RuntimeError | 전체 중단 |
| PDFProcessor | 손상/암호화 PDF | ERROR 로그, 스킵 | 파일 단위 |
| PDFProcessor | Tesseract 미설치 | Fatal 후 종료 | 전체 중단 |
| MetadataExtractor | 추출 실패 | WARN, None 대체 | 계속 처리 |
| Embedder | HTTP 오류/타임아웃 | 최대 3회 재시도 | 배치 단위 |
| QdrantStore | upsert 실패 | RuntimeError | 전체 중단 |
| IngestLog | JSON 파일 손상 | 빈 로그로 초기화 | 전체 재처리 |

### 8.6 필요 패키지

**Python (pip):**
```
pymupdf>=1.24.0
qdrant-client>=1.17.0
langchain-text-splitters>=0.3.0
requests>=2.32.0
pytesseract>=0.3.13      # 신규
Pillow>=10.0.0            # 신규
```

**시스템 (apt):**
```bash
sudo apt install -y tesseract-ocr tesseract-ocr-kor
```

---

## 9. 품질 관리

### 9.1 텍스트 추출 품질 등급

| 등급 | 기준 | 처리 |
|------|------|------|
| `high` | 텍스트 PDF, 한글 비율 >= 80%, 페이지당 >= 150자 | 즉시 인제스트 |
| `medium` | 텍스트 추출 성공, 한글 비율 60~79% 또는 일부 표 손실 | 인제스트 (비고 기록) |
| `low` | OCR 처리, 한글 비율 50~59% 또는 오인식률 >= 5% | 수동 검토 후 결정 |
| `reject` | 텍스트 불가, 한글 비율 < 50%, 파일 손상 | 인제스트 제외 |

### 9.2 자동 판별 로직

```python
def classify_quality(avg_chars_per_page, korean_ratio, ocr_error_rate=None, is_korean_doc=True):
    if avg_chars_per_page < 50:
        if ocr_error_rate is None: return "pending_ocr"
        if ocr_error_rate >= 0.05: return "low"
        return "low" if korean_ratio >= 0.50 else "reject"
    if avg_chars_per_page < 150:
        if ocr_error_rate and ocr_error_rate >= 0.05: return "low"
        return "medium"
    if not is_korean_doc: return "high"
    if korean_ratio >= 0.80: return "high"
    elif korean_ratio >= 0.60: return "medium"
    elif korean_ratio >= 0.50: return "low"
    else: return "reject"
```

### 9.3 테스트 전략

#### 수집 후 파일 무결성 (전수 검사)

| 항목 | 통과 기준 |
|------|---------|
| 파일 크기 | > 0 바이트 |
| PDF 매직 바이트 | 첫 4바이트 == `%PDF` |
| 암호화 여부 | `doc.is_encrypted == False` |
| SHA-256 계산 | 성공 |

#### 인제스트 후 청크 품질

| 항목 | 통과 기준 |
|------|---------|
| 빈 청크 비율 | < 5% |
| 최소 청크 (< 30자) 비율 | < 3% |
| 필수 메타데이터 완결성 | 100% |
| `article_ref` 감지율 (감독규정) | >= 60% |

#### 골든셋 Q&A 검증

- 최소 20개 질문-정답 쌍 (`docs/corpus/Golden_QA.md`)
- **통과 기준:** Recall@5 >= 80%, 응답 시간 P90 <= 3초 (생성 제외)

### 9.4 문서 관리 체계

| 파일 | 내용 |
|------|------|
| `docs/corpus/Document_Inventory.md` | 수집 문서 전체 목록 (ID, 문서명, 기관, 카테고리, 버전, SHA-256, 품질 등급, 상태) |
| `docs/corpus/Source_License.md` | 출처별 라이선스 코드 (`PUBLIC-KR` / `BIS` / `RESTRICTED`) |
| `docs/corpus/Golden_QA.md` | 골든셋 Q&A (최소 20개) |
| `docs/corpus/Quality_Checklist.md` | 인제스트 전 5단계 품질 검증 체크리스트 |

---

## 10. 실행 계획

### 10.1 즉시 조치 (Phase 2 진입 전, ~2시간)

| # | 작업 | 대상 | 완료 정의 |
|---|------|------|----------|
| 1 | `.gitignore`에 `data/raw_pdfs/`, `data/ingest_log.json` 추가 | `.gitignore` | `git check-ignore data/raw_pdfs/test.pdf` 통과 |
| 2 | `"."` 분리자 제거 | `ingest.py` L56 | `"3.5%"` 미분리 확인 |
| 3 | point_id → UUID v4 | `ingest.py` L84-99 | `import uuid` + `str(uuid.uuid4())` |
| 4 | try/except 파일 단위 | `ingest.py` L61-74 | 손상 PDF 스킵 확인 |
| 5 | raise_for_status + timeout | `ingest.py`, `rag_pipeline.py` | 서비스 중단 시 명시적 오류 |
| 6 | requirements.txt 버전 고정 | `requirements.txt` | `pip freeze` 반영 |

### 10.2 주차별 계획

#### 1주차: 인프라 정비 + 1순위 문서 수집 + 핵심 모듈

| Task | 작업 | 완료 정의 |
|------|------|----------|
| 1-1 | 즉시 조치 6개 항목 | git diff 확인 |
| 1-2 | Tesseract 설치 | `tesseract --list-langs \| grep kor` |
| 1-3 | BIS PDF 수집 (6건) | 6개 파일 존재, `file *.pdf` = PDF document |
| 1-4 | law.go.kr 감독규정 수동 수집 (4건+) | 텍스트 레이어 존재 확인 |
| 1-5 | `scanner.py` + `stale_deleter.py` + `store.py` | import 성공, 동일 파일 2회 scan → UNCHANGED |

#### 2주차: OCR + 메타데이터 + 검사안내서 수집

| Task | 작업 | 완료 정의 |
|------|------|----------|
| 2-1 | `pdf_processor.py` 구현 | 텍스트 PDF → is_ocr=False, 스캔 PDF → OCR 처리 |
| 2-2 | `metadata.py` 구현 | BIS → doc_type="바젤III", 날짜 추출 확인 |
| 2-3 | fss.or.kr 스크래핑 (50건+) | PDF 50건 이상, HWP 미포함 |
| 2-4 | 품질 관리 문서 작성 | Quality_Checklist.md, Document_Inventory.md |

#### 3주차: HybridChunker + CLI + 통합 테스트

| Task | 작업 | 완료 정의 |
|------|------|----------|
| 3-1 | `chunker.py` (HybridChunker) | 조항 헤더 감지, parent_article 상속, "." 미포함 |
| 3-2 | `run.py` (CLI) | `--help` 출력, `--dry-run` 동작 |
| 3-3 | 전체 인제스트 실행 | 20건+ 처리, 오류 5% 미만, vectors_count > 0 |
| 3-4 | 골든셋 Q&A 검증 | Recall@5 >= 80% |

### 10.3 구현 순서 (총 10~15시간)

```
즉시 조치 (0.5h) → scanner + store (2~3h) → stale_deleter (1h)
→ pdf_processor (2~3h) → metadata (1h) → chunker (2~3h)
→ embedder (1h) → run.py (1~2h) → 통합 테스트 (2~3h)
```

---

## 11. 리스크 매트릭스

| # | 리스크 | 가능성 | 영향 | 대응 |
|---|--------|-------|------|------|
| R1 | OCR 품질 저하 (구형 스캔본) | M | H | `reject` 등급 격리, DPI 300→600 재시도 |
| R2 | 메모리 압박 (인제스트 중 KV 캐시 경합) | M | H | 야간 배치, batch_size 32→8 축소 |
| R3 | fss.or.kr 스크래핑 차단 (IP/429) | M | M | sleep 1~3초, 지수 백오프, 수동 대체 |
| R4 | BIS URL 만료 | L | M | Content-Type 검증, DOI 대안 경로 |
| R5 | 표 데이터 손실 (`get_text("text")`) | H | M | Phase 2는 허용, Phase 3에서 블록 좌표 기반 추출 |
| R6 | 문서 버전 충돌 (구/신 혼재) | M | H | `doc_date` 필수 저장, 최신 우선 필터 |
| R7 | qdrant-client API 변경 | L | H | `requirements.txt` 버전 고정 |
| R8 | ingest_log.json 손상 | M | M | 원자적 갱신 (임시파일 → rename), 백업 |
| R9 | OCR 처리 시간 초과 | M | L | `--dry-run`으로 사전 집계, 텍스트 PDF 우선 처리 |
| R10 | 골든셋 정확도 미달 (< 80%) | M | H | 청킹 파라미터 조정, top_k 확대, 정규식 보완 |

---

## 12. 핵심 기술 결정

| 항목 | 결정 | 근거 | 기각 대안 |
|------|------|------|----------|
| OCR 엔진 | Tesseract + kor | ARM64 apt, 간단 설치 | PaddleOCR (pip 불안정), EasyOCR (미검증) |
| 변경 감지 | SHA-256 파일 해시 | 내용 기반, 파일명 무관 | mtime (복사 시 오탐) |
| 고아 방지 | `doc_id` + filter-delete | 업데이트 시 확실 삭제 | upsert 덮어쓰기 (청크 수 변화 시 잔존) |
| point_id | UUID v4 | 충돌 없음, 파라미터 변경에 강건 | UUID v5 (chunk_index 종속 → 고아 발생) |
| 청킹 | HybridChunker (조항+길이+상속) | 규정 구조 보존, 출처 추적 | RecursiveCharacterTextSplitter (조항 무시, "." 절단) |
| 인제스트 | 문서 단위 스트림 처리 | 메모리 O(1) | 전체 일괄 적재 (OOM 위험) |
| 수집 방법 | 수동+wget+스크래핑 혼합 | 소스별 특성 | Open API (행정규칙 XML 미보장, MVP 불필요) |
