# Phase 2 에이전트 회의록: 금융 규제 PDF 수집 전략

> **문서 요약:** [에이전트 검토 과정물] Phase 2 전략을 도출하기 위해 5명의 에이전트(Researcher, Architect, Coder, Writer, Reviewer)가 수행한 논의 기록. 수집 소스 조사, 파이프라인 설계, 구현 전략, 문서화 계획, 위험 검토를 포함하며, 2차 비판적 검토를 통해 청킹/중복 방지/UUID/XML API에 대한 최종 합의를 도출했다. 이 논의의 최종 확정본은 `../Phase2_Implementation_Spec.md`에 정리되어 있다.

**일시:** 2026-03-09 (초안) → 2026-03-09 (2차 비판적 검토 반영)
**참석:** Researcher, Architect, Coder, Writer, Reviewer (5명)
**안건:** Section 5 완료 후 다음 단계 — 금융 규제 문서 수집 및 인제스트 파이프라인 강화

> **2차 검토 요약:** 초안에 대한 4건의 지적사항(청킹, 중복 방지, UUID 고아 데이터, XML API)을 5명이 상호 비판적 시각으로 재검토하여 반영함. 주요 변경: `"."` 분리자 즉시 제거, doc_id 기반 중복 관리, UUID v4 + filter-delete 확정, XML API는 MVP에서 제외.

---

## 1. Researcher — 수집 대상 및 출처 조사

### 1.1 수집 대상 문서

| 카테고리 | 주요 문서 | 출처 | 우선순위 |
|----------|----------|------|---------|
| A. 건전성 규제 | 은행업감독규정, 시행세칙, 금융지주회사감독규정 | law.go.kr | 1순위 |
| B. BIS 원문 | Basel Framework 통합본, bcbs189, bcbs238, d424, d599 | bis.org | 2순위 |
| C. 검사 실무 | 금융감독원 검사업무 안내서 (~148건) | fss.or.kr | 3순위 |
| D. 정기 간행물 | 한국은행 금융안정보고서, 금융위 고시 | bok.or.kr, fsc.go.kr | 4순위 |
| E. IT·전자금융 | 전자금융거래법, 전자금융감독규정 | law.go.kr | 후순위 |
| F. 회계 기준 | K-IFRS 제1109호, 1032호, 1107호 | kasb.or.kr | 후순위 |

### 1.2 소스별 접근 경로 (검증 완료)

#### 국가법령정보센터 (law.go.kr) — 1순위

- **URL:** `https://www.law.go.kr/행정규칙/은행업감독규정`
- **접근 방식:** 웹 페이지에서 직접 PDF 다운로드 (수동, 10~15건으로 소량)
- **Open API 검토 결과:** `open.law.go.kr` API는 법률/시행령에 대해 `<조문>/<항>/<호>` 구조화 XML 제공. 단, 행정규칙(감독규정)에는 동일 수준의 구조화 보장 불확실. **MVP 대상 10~15건은 수동 PDF 다운로드로 충분하여 API 활용은 Phase 3+ 이후 확장 시 재검토.** (2차 검토: Coder/Reviewer 합의)
- **파일 형식:** 텍스트 레이어 있는 PDF (OCR 불필요)
- **수집 대상:**
  - 은행업감독규정 + 시행세칙
  - 금융지주회사감독규정 + 시행세칙
  - 전자금융감독규정 + 시행세칙
  - 자본시장법 시행령 (금융투자업 맥락)

#### BIS (bis.org) — 2순위

- **확인된 직접 다운로드 링크:**
  - `https://www.bis.org/baselframework/BaselFramework.pdf` — Basel Framework 통합본
  - `https://www.bis.org/bcbs/publ/d599.pdf` — Basel III Monitoring Report (최신)
  - `https://www.bis.org/bcbs/publ/d424.pdf` — Basel III: Finalising
  - `https://www.bis.org/bcbs/publ/d592.pdf` — Basel III Monitoring Report (2025.03)
  - `https://www.bis.org/fsi/fsisummaries/b3_rpcr.pdf` — Basel III Executive Summary
  - `https://www.bis.org/bcbs/qis/biiiimplmoninstr_5.5.pdf` — Basel III Monitoring Instructions
- **파일 형식:** 텍스트 레이어 있는 PDF (OCR 불필요)
- **저작권:** 비상업적 목적 자유 이용

#### 금융감독원 (fss.or.kr) — 3순위

- **검사업무 안내서:** `https://www.fss.or.kr/fss/bbs/B0000167/list.do?menuNo=200177`
- **확인:** 148건 이상 등록, 은행/보험/여신/IT 등 분야별
- **파일 형식:** PDF + HWP 혼재. PDF 우선 수집
- **주의:** 구형 문서(2015년 이전)는 스캔본 → OCR 필요

#### 한국은행 (bok.or.kr) — 4순위

- **금융안정보고서:** `https://www.bok.or.kr/portal/bbs/P0000593/list.do?menuNo=200068`
- **확인:** 2025년 12월호, 6월호 등 연 2회 발간. PDF 직접 다운로드
- **파일 형식:** 최근 호는 텍스트 PDF

### 1.3 문서 수량 및 용량 추정

| 카테고리 | 문서 수 | 페이지 수 | PDF 용량 |
|----------|--------|----------|---------|
| A. 감독규정 (law.go.kr) | 10~15건 | 300~600p | ~50MB |
| B. BIS Basel 원문 | 10~15건 | 500~1,000p | ~80MB |
| C. 검사 안내서 (fss.or.kr) | 50~100건 | 2,000~5,000p | ~300MB |
| D. 간행물 + 고시 | ~210건 | 2,000~3,500p | ~250MB |
| E/F. 후순위 | ~10건 | 400~800p | ~70MB |
| **합계** | **~400~500건** | **5,000~11,000p** | **~750MB** |

> 4TB SSD 대비 1% 미만. 저장 용량 문제 없음.

### 1.4 법적·라이선스

| 출처 | 이용 조건 | 근거 |
|------|----------|------|
| law.go.kr (법령, 행정규칙) | **자유 이용** | 저작권법 제24조의2, 공공누리 1유형 |
| fss.or.kr (금감원 업무자료) | **자유 이용** | 공공저작물 |
| fsc.go.kr (금융위 고시) | **자유 이용** | 공공저작물 |
| bok.or.kr (한국은행 보고서) | **자유 이용** | 공공저작물, 출처 표기 권장 |
| bis.org | **비상업적 자유 이용** | BIS 이용 약관 |
| kasb.or.kr (K-IFRS) | **라이선스 확인 필요** | IFRS Foundation 저작권. 후순위로 미룸 |

### 1.5 수집 방법

| 방법 | 적용 대상 | 설명 |
|------|----------|------|
| **수동 다운로드** | A. 감독규정 (10~15건) | law.go.kr 웹에서 PDF 직접 다운로드. 소량이라 자동화 불필요 |
| **직접 URL** | B. BIS 원문 (10~15건) | `wget`/`curl`로 확인된 PDF URL 직접 다운로드 |
| **웹 스크래핑** | C. 검사 안내서 (~100건) | fss.or.kr 게시판 목록 순회 + 첨부 PDF 다운로드 |
| **수동 + 스크립트** | D. 간행물 (~210건) | bok.or.kr, fsc.go.kr 게시판에서 연도별 수집 |
| ~~**Open API**~~ | ~~A. 감독규정 (대안)~~ | ~~open.law.go.kr API로 XML → 텍스트 변환~~ → **MVP 제외** (2차 검토: 행정규칙 XML 구조화 불확실, 10~15건 수동 다운로드로 충분) |

---

## 2. Architect — 인제스트 파이프라인 확장 설계

### 2.1 현 ingest.py 문제점

| 문제 | 500문서 시 영향 | 심각도 |
|------|----------------|--------|
| 중복 방지 없음 | 재실행 시 문서 N배 증가 | Critical |
| OCR 미지원 | 금감원 스캔 PDF 전체 누락 | Critical |
| point_id 0부터 시작 | 재실행 시 기존 벡터 덮어쓰기 | Critical |
| 메타데이터 부족 (source/page만) | 규정번호, 발행일 검색 불가 | Major |
| 전체 청크 메모리 적재 | 50,000개 동시 메모리 점유 | Major |
| 에러 핸들링 없음 | 1파일 오류로 전체 중단 | Major |
| 진행 상태 없음 | 장애 시 처음부터 재처리 | Minor |

### 2.2 확장 파이프라인 설계

```
PDF 디렉토리 스캔
    │
    ▼
[FileScanner] 신규 파일 감지 (SHA-256 해시 기반)
    │
    ├─ 이미 처리됨 (해시 일치) → SKIP
    ├─ 해시 변경 (문서 업데이트) → 기존 청크 삭제 후 재처리 ★
    │
    ▼
[StaleDeleter] doc_id 기반 기존 포인트 일괄 삭제 ★ (2차 검토 추가)
    │   └─ Qdrant FilterSelector: {"must": [{"key": "doc_id", "match": {"value": doc_id}}]}
    │   └─ qdrant-client 1.17.0: client.delete(filter=FilterSelector(...)) 확인됨
    │
    ▼
[PDFProcessor] PyMuPDF 텍스트 추출
    │
    ├─ 페이지당 50자 이상 → 텍스트 사용
    ├─ 페이지당 50자 미만 → OCR 폴백 (Tesseract + kor)
    │
    ▼
[MetadataExtractor] 제목/날짜/규정번호 추출
    │
    ▼
[HybridChunker] 조항 단위(제N조, §N.N) + 길이 기반 분할
    │   └─ 메타데이터 상속: parent_article, article_title ★ (2차 검토 추가)
    │
    ▼
[Embedder] 배치 임베딩 (32개씩, vLLM:8001)
    │
    ▼
[QdrantStore] Upsert (UUID v4 point_id) + 처리 이력 기록
```

> **2차 검토 변경 (★):** 초안은 SHA-256으로 SKIP/처리만 구분했으나, 문서 업데이트 시 기존 청크가 잔존하는 "고아 데이터" 문제가 지적됨. `doc_id` 기반 filter-delete → 재인제스트 플로우 추가. `StaleDeleter`는 재처리 직전에 기존 포인트를 `doc_id` 필터로 일괄 삭제 후 새 청크를 upsert.

### 2.3 메타데이터 스키마 (Qdrant payload)

```python
{
    # === 식별 및 중복 관리 ===
    "doc_id":         str,          # 문서 고유 식별자 (파일 경로 기반, filter-delete 키) ★
    "text":           str,          # 청크 본문
    "source":         str,          # 파일명
    "file_hash":      str,          # SHA-256 (변경 감지)
    "page":           int,          # 페이지 번호
    "chunk_index":    int,          # 문서 내 청크 순번

    # === 문서 분류 ===
    "doc_type":       str,          # "감독규정" | "바젤III" | "검사안내서" | "보고서" | "기타"
    "regulation_id":  str | None,   # 규정 번호 (예: "금감원공시2024-001")
    "doc_date":       str | None,   # 문서 발행일 (ISO 8601)
    "doc_title":      str | None,   # 문서 제목

    # === 조항 추적 (2차 검토 추가) ===
    "article_ref":    str | None,   # 조항 참조 (예: "제12조 제3항")
    "parent_article": str | None,   # 상위 조항 번호 (하위 청크가 분할된 경우 원래 조항) ★
    "article_title":  str | None,   # 조항 제목 (예: "자기자본비율의 산출") ★

    # === 처리 정보 ===
    "is_ocr":         bool,         # OCR 처리 여부
    "ingest_ts":      str,          # 인제스트 타임스탬프
}
```

> **2차 검토 변경 (★):**
> - `doc_id` 추가: 문서 업데이트 시 filter-delete의 키로 사용. `source` 파일명과 별개로, 경로 정규화된 안정적 식별자.
> - `parent_article`, `article_title` 추가: HybridChunker에서 조항을 크기 초과로 재분할할 때, 원래 조항 정보가 하위 청크에도 상속되도록 함. 출처 추적 정밀도 향상.

### 2.4 OCR 처리

| 도구 | ARM64 지원 | 한국어 | 설치 | 선택 |
|------|-----------|--------|------|------|
| Tesseract + tesseract-ocr-kor | apt 패키지 | 언어팩 | 간단 | **1차** |
| PaddleOCR | pip 불안정 | 지원 | 복잡 | 대안 |
| EasyOCR | 미확인 | 지원 | 중간 | 보류 |

**OCR 처리 시간 추정** (ARM64 CPU 20코어):
- 텍스트 PDF 100p: ~30초
- 스캔 PDF 100p (OCR): ~5~10분
- 500문서 (스캔 30% 가정): ~3~6시간 → 야간 배치 권장

### 2.5 청킹 전략: HybridChunker

#### 현재 `RecursiveCharacterTextSplitter`의 문제 (심각도 재평가)

| 문제 | 심각도 | 설명 |
|------|--------|------|
| `"."` 분할자 | **Major** (2차 검토: Critical→Major 하향) | `3.5%`, `제12.3조` 중간 절단. 즉시 수정 가능 (분리자에서 `"."` 제거) |
| 조항 경계 무시 | **Major** | 조항 중간에서 분할하여 맥락 파괴 |
| 하위 청크 메타데이터 단절 | **Major** (2차 검토 신규) | 크기 초과 조항을 재분할할 때 원래 조항 정보 소실 |

> **2차 검토 합의:** `"."` 분리자 문제는 `separators` 목록에서 `"."`을 제거하는 1줄 수정으로 즉시 해결 가능. 초안에서 Critical로 분류된 것은 과대평가. 단, 조항 인식 청킹(`HybridChunker`)은 여전히 필요하므로 Major 유지.

#### 개선안

1. **즉시 조치** — 기존 `ingest.py`에서 `separators` 목록의 `"."` 제거
   ```python
   # Before (문제)
   separators=["\n\n", "\n", ".", " "]
   # After (수정)
   separators=["\n\n", "\n", " "]
   ```
2. **조항 헤더 감지** (정규식: `제N조`, `§N.N`, `별표 N`) → 조항 단위 분할
3. **크기 초과 시** → `RecursiveCharacterTextSplitter(size=500, overlap=100)` 재분할
4. **메타데이터 상속** (2차 검토 추가) — 조항이 크기 초과로 재분할될 때:
   - `parent_article`: 원래 조항 번호 (예: `"제12조"`)
   - `article_title`: 원래 조항 제목 (예: `"자기자본비율의 산출"`)
   - 하위 청크 전체에 동일 값 상속 → 출처 추적 시 원래 조항으로 역추적 가능
5. **조항 번호를 메타데이터 `article_ref`에 저장** → 출처 추적 정밀도 향상

### 2.6 증분 인제스트 (2차 검토 대폭 보강)

#### 중복 방지 메커니즘

| 방법 | 역할 | 설명 |
|------|------|------|
| SHA-256 파일 해시 | **변경 감지** | 파일 내용 해시. 동일 해시면 SKIP |
| `doc_id` (payload) | **고아 데이터 방지** | 문서 업데이트 시 기존 청크 filter-delete 키 |
| UUID v4 (point_id) | **청크 식별** | 매 인제스트마다 새 UUID 생성. 충돌 없음 |

#### 인제스트 플로우

```
1. 파일 스캔 → SHA-256 계산
2. ingest_log에서 해시 조회
   ├─ 해시 일치 → SKIP (변경 없음)
   ├─ 해시 불일치 (업데이트) →
   │   └─ StaleDeleter: client.delete(filter=doc_id 매치) → 기존 청크 전체 삭제
   │   └─ 새로 청킹 → 새 UUID v4로 upsert
   └─ 해시 없음 (신규) →
       └─ 청킹 → UUID v4로 upsert
3. ingest_log 갱신 (doc_id, file_hash, chunk_count, timestamp)
```

> **UUID v5 vs UUID v4 논쟁 결론 (2차 검토):**
> - UUID v5 (`uuid5(doc_id, f"{chunk_index}")`)는 결정론적이라 재인제스트 시 동일 point_id 생성 가능하나, **청킹 파라미터 변경 시 chunk_index가 달라져 고아 데이터 발생** (Reviewer 지적).
> - UUID v4 + `doc_id` filter-delete는 비결정론적이나, **재인제스트 전 기존 청크를 확실히 삭제하므로 고아 데이터 원천 차단** (Architect/Coder 합의).
> - **결정: UUID v4 + filter-delete 채택.** 단순하고 안전하며, 청킹 파라미터 변경에도 강건함.

- **재처리:** `--force` 플래그 시 해시 무관하게 기존 포인트 삭제 후 재처리
- **파일명 규칙:** `{문서명}_{발행일}.pdf` (예: `은행업감독규정_20240101.pdf`)

### 2.7 파일 명명 규칙

```
data/raw_pdfs/
├── 감독규정/
│   ├── 은행업감독규정_20260101.pdf
│   ├── 은행업감독업무시행세칙_20260101.pdf
│   └── 금융지주회사감독규정_20250701.pdf
├── 바젤III/
│   ├── BaselFramework.pdf
│   ├── bcbs_d424_finalising.pdf
│   └── bcbs_d599_monitoring.pdf
├── 검사안내서/
│   ├── 은행검사매뉴얼_20240501.pdf
│   └── ...
└── 보고서/
    ├── 금융안정보고서_202512.pdf
    └── ...
```

---

## 3. Coder — ingest_v2 구현 전략

### 3.1 모듈 구조

```
scripts/
├── ingest.py               # 기존 유지 (하위 호환, 즉시 조치 버그 수정 적용)
├── ingest_v2/
│   ├── __init__.py
│   ├── scanner.py          # FileScanner: 신규 파일 감지, SHA-256 해시
│   ├── stale_deleter.py    # StaleDeleter: doc_id 기반 기존 포인트 삭제 ★
│   ├── pdf_processor.py    # PDFProcessor: 텍스트 추출 + OCR 폴백
│   ├── metadata.py         # MetadataExtractor: 제목/날짜/규정번호
│   ├── chunker.py          # HybridChunker: 조항 + 길이 기반 + 메타데이터 상속 ★
│   ├── embedder.py         # Embedder: 배치 임베딩 (vLLM:8001)
│   ├── store.py            # QdrantStore: upsert + ingest_log 관리
│   └── run.py              # CLI 진입점
└── rag_pipeline.py         # 기존 유지
```

> **★ 2차 검토 추가 모듈:** `stale_deleter.py` — 문서 업데이트/재인제스트 시 `doc_id` 기반으로 Qdrant에서 기존 포인트를 filter-delete. `chunker.py`에 메타데이터 상속 로직 포함.

### 3.2 CLI 인터페이스

```bash
# 기본 실행: data/raw_pdfs/ 전체 처리 (신규만)
python -m scripts.ingest_v2.run --pdf-dir ./data/raw_pdfs

# 강제 재처리
python -m scripts.ingest_v2.run --pdf-dir ./data/raw_pdfs --force

# 특정 하위 디렉토리만
python -m scripts.ingest_v2.run --pdf-dir ./data/raw_pdfs/감독규정

# 드라이런 (실제 저장 없이 추출 결과 확인)
python -m scripts.ingest_v2.run --pdf-dir ./data/raw_pdfs --dry-run

# 청킹 파라미터 조정
python -m scripts.ingest_v2.run --pdf-dir ./data/raw_pdfs --chunk-size 500 --chunk-overlap 100
```

### 3.3 BIS PDF 다운로드 스크립트

```bash
# scripts/download_bis.sh — 확인된 URL 직접 다운로드
mkdir -p data/raw_pdfs/바젤III
cd data/raw_pdfs/바젤III

wget https://www.bis.org/baselframework/BaselFramework.pdf
wget https://www.bis.org/bcbs/publ/d424.pdf -O bcbs_d424_finalising.pdf
wget https://www.bis.org/bcbs/publ/d599.pdf -O bcbs_d599_monitoring.pdf
wget https://www.bis.org/bcbs/publ/d592.pdf -O bcbs_d592_monitoring_2025.pdf
wget https://www.bis.org/fsi/fsisummaries/b3_rpcr.pdf -O basel3_executive_summary.pdf
```

### 3.4 필요 추가 패키지

| 패키지 | 용도 | ARM64 | 설치 방법 |
|--------|------|-------|----------|
| `pytesseract` | OCR Python 래퍼 | 순수 Python | `pip install pytesseract` |
| `tesseract-ocr` | OCR 엔진 | apt 공식 | `sudo apt install tesseract-ocr` |
| `tesseract-ocr-kor` | 한국어 언어팩 | apt 공식 | `sudo apt install tesseract-ocr-kor` |
| `Pillow` | 이미지 처리 (OCR용) | aarch64 wheel | `pip install Pillow` |

기존 패키지 (`pymupdf`, `qdrant-client`, `langchain-text-splitters`, `requests`)는 이미 설치됨.

### 3.5 구현 순서

1. **즉시 조치** — 기존 ingest.py 버그 수정 (에러 핸들링, UUID point_id, timeout)
2. **1단계** — `scanner.py` + `store.py` (중복 방지 + UUID 기반 upsert)
3. **2단계** — `pdf_processor.py` (OCR 폴백) + `metadata.py`
4. **3단계** — `chunker.py` (HybridChunker: 조항 인식)
5. **4단계** — `run.py` (CLI + 진행 상태 출력)
6. **5단계** — 실제 금융 PDF로 통합 테스트

---

## 4. Writer — 문서화 전략

### 4.1 수집 문서 관리

| 파일 | 내용 |
|------|------|
| `docs/corpus/Document_Inventory.md` | 수집 문서 목록 (doc_id, 문서명, 기관, 버전, 상태, 색인일) |
| `docs/corpus/Source_License.md` | 출처별 이용 조건 (공공저작물/BIS/K-IFRS 구분) |
| `docs/corpus/Quality_Checklist.md` | 색인 전 5단계 품질 검증 체크리스트 |

### 4.2 품질 검증 기준

| 등급 | 기준 |
|------|------|
| `high` | 텍스트 추출 완전, 한글 비율 80%+, 구조화된 조항 |
| `medium` | 텍스트 추출 가능, 일부 표/이미지 손실 |
| `low` | OCR 처리, 한글 비율 50~80%, 수동 검수 필요 |
| `reject` | 텍스트 추출 불가, 한글 비율 50% 미만, 파일 손상 |

**자동 판단 기준:**
- 1페이지당 평균 100자 미만 → 스캔본 의심 → OCR 전환
- 한글 문자 비율 50% 미만 → 인코딩 문제 의심 → reject 후보

### 4.3 실행 로그 기록 항목 (Phase 2)

- 수집 문서 수 / 총 페이지 수 / 총 청크 수
- 청킹 파라미터 (chunk_size, overlap, separators)
- OCR 처리된 문서 수 / 비율
- 검증 쿼리 결과 (골든셋 Q&A 정확도)
- 계획서와의 차이점

---

## 5. Reviewer — 위험 및 품질 검토

### 5.1 Critical (Phase 2 진입 전 필수 수정)

| # | 이슈 | 대상 | 소요 | 2차 검토 |
|---|------|------|------|---------|
| 1 | **HTTP 에러 핸들링 전무** — `raise_for_status()` + timeout 없음 | rag_pipeline.py, ingest.py | 1시간 | 유지 |
| 2 | **point_id 충돌** — 재실행 시 기존 벡터 덮어쓰기 (0부터 시작) | ingest.py | 30분 | 유지 (UUID v4로 변경) |
| 3 | **손상/암호화 PDF 예외 없음** — 1파일 오류로 전체 중단 | ingest.py | 1시간 | 유지 |
| 4 | **data/ gitignore 미설정** — 규제 문서 실수 커밋 위험 | .gitignore | 5분 | 유지 |
| 5 | **requirements.txt 버전 미고정** — 재현 불가능한 빌드 | requirements.txt | 10분 | 유지 |
| 6 | **`"."` 분리자 즉시 제거** — `3.5%`, `제12.3조` 중간 절단 | ingest.py | 5분 | **신규** (2차: Major→즉시 조치) |

### 5.2 Major (Phase 2 구현 시 반영)

| # | 이슈 | 설명 | 2차 검토 |
|---|------|------|---------|
| 1 | **스캔본 PDF OCR 미지원** | `get_text()` 빈 문자열 → 조용히 건너뜀, 손실 미고지 | 유지 |
| 2 | ~~**청킹 경계 문제**~~ | ~~`"."`로 분할 시 `3.5%`, `제12.3조` 중간 절단~~ | **5.1 #6으로 이동** (즉시 조치) |
| 3 | **표 데이터 손실** | `get_text("text")`는 표 구조를 무시 → 열 구분 소실 | 유지 |
| 4 | **문서 버전 관리 부재** | 동일 규정 구/신 버전 혼재 시 법적 정확성 문제 | 유지 |
| 5 | **URL/경로 하드코딩** | 환경변수 기반으로 전환 필요 | 유지 |
| 6 | **리랭커 순차 호출** | 20문서 × 200~500ms = 4~10초 지연 → 병렬화 필요 | 유지 |
| 7 | **고아 데이터 (재인제스트 시)** | 문서 업데이트 시 기존 청크 잔존 → doc_id filter-delete로 해결 | **신규** (2차) |
| 8 | **하위 청크 메타데이터 단절** | 조항 재분할 시 원래 조항 정보 소실 → parent_article 상속으로 해결 | **신규** (2차) |

### 5.3 인제스트 성능 리스크

- **인제스트 중 쿼리 경합:** vLLM embedding KV 캐시 소모 → **인제스트는 서비스 시간 외 배치 권장**
- **메모리:** 500문서 × 100청크 = 50,000개. 스트림 처리 필수 (문서 단위로 처리 후 즉시 저장)
- **OCR CPU 부하:** Tesseract는 CPU 집약. GPU 메모리(97GB 사용 중)에는 영향 없으나 CPU 20코어 공유

### 5.4 테스트 전략

| 단계 | 테스트 | 기준 |
|------|--------|------|
| 수집 직후 | 파일 무결성 (크기 > 0, PDF 매직 바이트) | 전수 검사 |
| 인제스트 후 | 텍스트 추출 확인 (빈 청크 비율 < 5%) | 전수 검사 |
| 검색 품질 | 골든셋 10~20개 Q&A → 올바른 출처 반환 | 정확도 80%+ |
| 스캔본 | 금감원 스캔 PDF 1~2개 직접 OCR → 한글 판독률 | 90%+ |

---

## 6. 종합 — 합의된 실행 계획 (2차 검토 반영)

### 즉시 조치 (Phase 2 진입 전)

1. `ingest.py`, `rag_pipeline.py`에 `raise_for_status()` + `timeout=60` 추가
2. `ingest.py` point_id를 UUID v4 기반으로 변경
3. `ingest.py` `separators`에서 `"."` 제거 (2차 검토 추가)
4. `.gitignore`에 `data/raw_pdfs/` 추가
5. `requirements.txt` 버전 고정 (`pip freeze`)
6. 손상 PDF `try/except` 처리 (파일 단위 스킵, 로그 출력)

### Phase 2 주차별 계획

| 주차 | 작업 | 산출물 |
|------|------|--------|
| 1주차 | 즉시 조치 수행 + law.go.kr 감독규정 수동 수집 (10~15건) + BIS PDF wget 수집 | `data/raw_pdfs/감독규정/`, `data/raw_pdfs/바젤III/` |
| 1주차 | ingest_v2 `scanner.py` + `stale_deleter.py` + `store.py` (중복 방지 + doc_id delete + UUID v4) | `scripts/ingest_v2/` |
| 2주차 | `pdf_processor.py` (OCR 폴백) + `metadata.py` + Tesseract 설치 | OCR 파이프라인 |
| 2주차 | fss.or.kr 검사안내서 수집 (~100건) | `data/raw_pdfs/검사안내서/` |
| 3주차 | `chunker.py` (HybridChunker + 메타데이터 상속) + `run.py` (CLI) | 완성된 ingest_v2 |
| 3주차 | 전체 문서 인제스트 + 골든셋 Q&A 검증 | 검색 품질 리포트 |

### 핵심 기술 결정 (2차 검토 최종)

| 항목 | 결정 | 근거 | 2차 검토 |
|------|------|------|---------|
| OCR | Tesseract + kor | ARM64 apt 지원, 간단 설치 | 유지 |
| 변경 감지 | SHA-256 파일 해시 | 파일명 변경에도 내용 기반 감지 | 유지 |
| 고아 방지 | `doc_id` + filter-delete | 문서 업데이트 시 기존 청크 확실 삭제 | **신규** |
| point_id | UUID v4 | 재실행 시 충돌 방지, 청킹 파라미터 변경에 강건 | 보강 (v5 대비 근거 추가) |
| 청킹 | HybridChunker (조항 + 길이 + 메타데이터 상속) | 금융 규정 구조 보존 + 출처 추적 | 보강 (parent_article) |
| 인제스트 | 문서 단위 스트림 처리 | 메모리 O(1) 유지 | 유지 |
| 수집 방법 | 수동 + wget + 스크래핑 혼합 (Open API 제외) | 소스별 특성, MVP는 PDF-only | 수정 (API 제외) |

### 2차 검토에서 기각된 안건

| 안건 | 제안자 | 기각 사유 |
|------|--------|----------|
| Open API (law.go.kr) XML 수집 | Researcher | 행정규칙 XML 구조화 불확실, 10~15건은 수동 PDF로 충분. Phase 3+ 재검토 |
| UUID v5 (결정론적 point_id) | Architect | chunk_index가 청킹 파라미터에 종속적이라 고아 데이터 발생 위험. filter-delete가 더 안전 |
