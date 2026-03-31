# 금융규제 문서 수집 실행 결과 보고서 — 문서 구조 설계 (Outline)

> **설계 목적:** 이 파일은 `<PROJECT_ROOT>/docs/Collection_Execution_Report.md`를
> 작성하기 위한 목차 설계서다. 각 섹션의 목적, 포함 내용, 표/다이어그램 사용 방침을 기술한다.
>
> **작성일:** 2026-03-15
> **작성자:** Architect Agent

---

## 전체 목차

```
1. 문서 요약
2. 수집 환경 정보
3. 실행 결과 요약
4. Phase별 상세 결과
   4.1  Phase 1: 법령 API (target=law)
   4.2  Phase 2: 행정규칙 API (target=admrul)
   4.3  Phase 3: 국제기준 PDF
   4.4  사전 수동 수집분 현황
5. 리서치를 통해 발견된 오류 및 수정 사항
6. 미수집 건 해결 가이드 (우선순위별)
7. 메타데이터 현황 및 데이터 무결성
8. 후속 조치 체크리스트
부록 A. 디렉토리 구조
부록 B. 메타데이터 스키마
```

---

## 섹션별 설계 명세

### 1. 문서 요약

**목적:** 보고서 전체 내용을 3~5문장으로 압축. 독자가 본문을 읽기 전에 현황을 파악할 수 있어야 한다.

**포함 내용:**
- 수집 실행일 및 서버 환경 한 줄 요약
- 파이프라인 3개(법령 API / 행정규칙 API / 국제기준)의 전체 성공/실패 현황 — 숫자로 명시
- 사전 수동 수집분(Phase 2a, 2c) 현황 한 줄
- 가장 중요한 발견 사항 한 줄 (예: "BIS d272 문서번호 오류 확인, config 수정 필요")
- 즉각 조치 필요 사항 목록 (3~4개 불릿)

**표/다이어그램:** 없음. 산문 형식. 단, 수치(성공 N건 / 실패 N건)는 **굵게** 강조.

---

### 2. 수집 환경 정보

**목적:** 수집 결과의 재현성을 보장하기 위해 실행 시점의 환경을 완전히 기록한다.
이후 재실행 시 환경 차이로 인한 결과 편차를 식별할 수 있어야 한다.

**포함 내용:**

| 항목 | 기재 내용 |
|------|----------|
| 실행일시 | YYYY-MM-DD HH:MM KST |
| 서버 | NVIDIA DGX Spark (GB10 Grace Blackwell, aarch64) |
| 공인 IP | 실제 IP (또는 마스킹: `203.xxx.xxx.xxx`) |
| OS | Ubuntu 24.04 (DGX OS) |
| Python 버전 | 3.12.3 |
| 가상환경 경로 | `<PROJECT_ROOT>/.venv` |
| 주요 패키지 버전 | requests, pyyaml, python-dotenv — 각 버전 |
| 스크립트 버전 | Git commit hash (짧은 형식) |
| config 파일 경로 | `config/collection_config.yaml` |
| LAW_API_OC | `<YOUR_API_OC>` (플레이스홀더로 대체됨) |
| API 기본 URL | `http://www.law.go.kr/DRF` |
| 로그 저장 경로 | `logs/collection/`, `logs/batch/` |
| 네트워크 조건 | 직접 연결 / 프록시 없음 (해당 시 기재) |

**표/다이어그램:** 2열 표 1개. 항목-값 형식.

---

### 3. 실행 결과 요약

**목적:** 3개 파이프라인 + 사전 수동 수집분의 성공/실패를 한눈에 파악할 수 있는
통계 표를 제공한다. 관리자가 이 섹션만 읽어도 전체 현황을 이해할 수 있어야 한다.

**포함 내용:**

#### 3.1 파이프라인별 통계 표

| 파이프라인 | 대상 건수 | 성공 | 실패 | 스킵 | 성공률 | 주요 실패 원인 |
|-----------|:--------:|:----:|:----:|:----:|:-----:|--------------|
| Phase 1: 법령 API (target=law) | 11 | 0 | 11 | 0 | 0% | IP 미등록 |
| Phase 2: 행정규칙 API (target=admrul) | 14 | 0 | 14 | 0 | 0% | IP 미등록 |
| Phase 3: 국제기준 PDF (자동) | 5 | 4 | 1 | 0 | 80% | d272 문서번호 오류 |
| Phase 3: 국제기준 PDF (수동 필요) | 2 | 0 | 2 | 0 | 0% | WAF 차단 (FATF) |
| 사전 수동 수집분 (Phase 2a) | 4 | 4 | 0 | 0 | 100% | - |
| 사전 수동 수집분 (Phase 2c) | 8 | 8 | 0 | 0 | 100% | - |
| **합계** | **44** | **16** | **28** | **0** | **36%** | |

> 참고: 위 수치는 실제 실행 결과로 채워야 한다. 위는 구조 예시.

#### 3.2 수집된 데이터 규모 표

| 분류 | 파일 수 | 예상 페이지 | 실제 용량 |
|------|:-------:|:---------:|:--------:|
| Basel PDF (자동 수집) | 4 | ~N p | ~N MB |
| 감독규정 PDF (Phase 2a) | 4 | ~370 p | ~15 MB |
| 기타 법령/보고서 (Phase 2c) | 8 | ~640 p | ~30 MB |
| **수집 완료 합계** | **16** | **~N p** | **~N MB** |

> 용량은 실행 후 `du -sh data/` 결과로 채운다.

#### 3.3 파이프라인 상태 다이어그램 (Mermaid)

```
flowchart LR
    subgraph P1["Phase 1: 법령 API (target=law)"]
        direction TB
        P1A[11건 시도] --> P1B[11건 실패\nIP 미등록]
    end
    subgraph P2["Phase 2: 행정규칙 API (target=admrul)"]
        direction TB
        P2A[14건 시도] --> P2B[14건 실패\nIP 미등록]
    end
    subgraph P3["Phase 3: 국제기준 PDF"]
        direction TB
        P3A[7건 시도] --> P3B[4건 성공\nBasel d424/d457/d328/d295]
        P3A --> P3C[1건 실패\nd272 오류 문서번호]
        P3A --> P3D[2건 수동 필요\nFATF WAF 차단]
    end
    subgraph PRE["사전 수동 수집"]
        direction TB
        M1[Phase 2a: 4건 완료]
        M2[Phase 2c: 8건 완료]
    end
```

**사용 이유:** 각 파이프라인의 성공/실패 흐름이 서로 다른 원인이므로, 텍스트보다
다이어그램이 관리자에게 현황을 빠르게 전달한다.

---

### 4. Phase별 상세 결과

**목적:** 파이프라인별로 실행 로그, 오류 메시지, 대상 문서 목록을 재현 가능한 수준으로 기록한다.
개발자가 재실행 또는 디버깅 시 이 섹션을 참조할 수 있어야 한다.

---

#### 4.1 Phase 1: 법령 API (target=law)

**포함 내용:**

1. **실행 명령어** — 코드 블록으로 기재
   ```bash
   python scripts/collectors/law_api_collector.py \
     --config config/collection_config.yaml
   ```

2. **대상 문서 목록 + 결과 표**

   | 도메인 | 문서명 | tier | 쿼리 | 결과 | 오류 코드 |
   |--------|--------|------|------|------|---------|
   | 은행건전성 | 은행법 | law | 은행법 | 실패 | HTTP 400 / "사용자 정보 검증 실패" |
   | 은행건전성 | 은행법 시행령 | enforcement_decree | ... | 실패 | ... |
   | ... (11건 전부) | | | | | |

3. **오류 메시지 원문** — 로그에서 발췌한 실제 응답 코드/메시지를 코드 블록으로 기재

4. **원인 분석** — IP 미등록 메커니즘 설명 (law.go.kr Open API는 OC별 IP 화이트리스트 필요)

5. **해결 방법 포인터** — "→ 6절 해결 가이드 참조"

**표/다이어그램:** 11행 결과 표 (도메인, 문서명, 결과, 오류코드 4열). 별도 다이어그램 불필요.

---

#### 4.2 Phase 2: 행정규칙 API (target=admrul)

**포함 내용:**

1. **실행 명령어** — 코드 블록
   ```bash
   python scripts/collectors/fss_crawler.py \
     --config config/collection_config.yaml
   ```

2. **대상 문서 목록 + 결과 표**

   | 도메인 | 문서명 | tier | 결과 | 오류 코드 |
   |--------|--------|------|------|---------|
   | 은행건전성 | 은행업감독규정 | supervisory_regulation | 실패 | Phase 1과 동일 |
   | ... (14건 전부) | | | | |

3. **오류 메시지 원문** — 코드 블록

4. **Phase 1과의 공통점/차이점** — 동일한 law.go.kr API를 사용하므로 IP 등록 문제가
   동일하게 적용됨을 명시. `target=admrul`과 `target=law`의 차이점 기술.

5. **원래 계획 대비 변경 이력** — fss.or.kr 직접 크롤링 → law.go.kr admrul API로 전환한
   이유 (JS 동적 렌더링 불가)를 한 문단으로 기재

**표/다이어그램:** 14행 결과 표. 다이어그램 불필요.

---

#### 4.3 Phase 3: 국제기준 PDF

**포함 내용:**

1. **실행 명령어** — 코드 블록
   ```bash
   python scripts/collectors/intl_downloader.py \
     --config config/collection_config.yaml
   ```

2. **BIS Basel 자동 다운로드 결과 표**

   | doc_id | 문서명 | URL | 결과 | 파일 크기 | SHA256 앞 16자 |
   |--------|--------|-----|------|:--------:|:-------------:|
   | basel_d424 | Basel III: Finalising post-crisis reforms | `https://www.bis.org/bcbs/publ/d424.pdf` | 성공 | 3,053,985 B | `32afd37cade34f84` |
   | basel_d457 | Basel III Monitoring Report | `https://www.bis.org/bcbs/publ/d457.pdf` | 성공 | N B | `...` |
   | basel_d328 | Minimum capital requirements for market risk | `https://www.bis.org/bcbs/publ/d328.pdf` | 성공 | N B | `...` |
   | basel_d295 | Net Stable Funding Ratio (NSFR) | `https://www.bis.org/bcbs/publ/d295.pdf` | 성공 | N B | `...` |
   | **basel_d272** | **Liquidity Coverage Ratio (LCR)** | `https://www.bis.org/bcbs/publ/d272.pdf` | **실패** | - | - |

   > d272 실패 원인: 잘못된 문서번호. 실제 LCR 문서는 `bcbs238`. → 5절 참조.

3. **FATF 수동 다운로드 현황 표**

   | doc_id | 문서명 | 수동 다운로드 URL | 현재 상태 | 저장 경로 |
   |--------|--------|----------------|---------|---------|
   | fatf_40_recommendations | FATF 40 Recommendations (2025) | `https://www.fatf-gafi.org/...` | 미완료 | `data/collection/international/aml_fatf/` |
   | fatf_methodology | FATF Methodology | `https://www.fatf-gafi.org/...` | 미완료 | 동일 |

4. **K-IFRS 현황** — Phase 2 Implementation Spec 상 KASB 저작권 미확인으로 수집 보류.
   현재 상태를 "보류(라이선스 검토 중)"로 명시.

5. **저장 위치 확인** — 성공 파일이 두 경로에 중복 존재함을 명시
   - `data/collection/international/basel/` (스크립트 자동 저장)
   - `data/raw_pdfs/Phase3_Basel/` (추가 사본)
   메타데이터는 `data/staging/metadata/`에 `.json`으로 저장됨 확인.

**표/다이어그램:** 2개 표 (Basel 자동, FATF 수동). 다이어그램 불필요.

---

#### 4.4 사전 수동 수집분 현황

**목적:** 스크립트 실행 이전에 수동으로 확보된 파일들의 현황을 기록한다.
이 파일들은 ingest 파이프라인의 입력 대상이나, 메타데이터가 미생성된 상태임을 명시한다.

**포함 내용:**

1. **Phase 2a 수집분 (감독규정 — `data/raw_pdfs/Phase 2a/`)**

   | 파일명 | 발행기관 | 발행일 | 파일 존재 | 메타데이터 |
   |--------|---------|--------|:--------:|:--------:|
   | 은행업감독규정 (금융위원회고시)(제2026-1호)(20260102).pdf | 금융위원회 | 2026-01-02 | 있음 | 미생성 |
   | 은행업감독업무시행세칙(금융감독원세칙)(20260309).pdf | 금융감독원 | 2026-03-09 | 있음 | 미생성 |
   | 금융지주회사감독규정(금융위원회고시)(제2025-26호)(20251001).pdf | 금융위원회 | 2025-10-01 | 있음 | 미생성 |
   | 금융지주회사감독규정시행세칙(금융감독원세칙)(20250516).pdf | 금융감독원 | 2025-05-16 | 있음 | 미생성 |

2. **Phase 2c 수집분 (`data/raw_pdfs/Phase 2c/`)**

   | 파일명 | 발행기관 | 발행일 | 파일 존재 | 메타데이터 |
   |--------|---------|--------|:--------:|:--------:|
   | 금융안정보고서(2023년 6월).pdf | 한국은행 | 2023-06 | 있음 | 미생성 |
   | 금융안정보고서(2023년 12월).pdf | 한국은행 | 2023-12 | 있음 | 미생성 |
   | 금융안정보고서(2024년 6월).pdf | 한국은행 | 2024-06 | 있음 | 미생성 |
   | 금융안정보고서(2024년 12월).pdf | 한국은행 | 2024-12 | 있음 | 미생성 |
   | 금융안정보고서(2025년 6월).pdf | 한국은행 | 2025-06 | 있음 | 미생성 |
   | 금융안정보고서(2025년 12월).pdf | 한국은행 | 2025-12 | 있음 | 미생성 |
   | 자본시장과 금융투자업에 관한 법률 시행령(...)(20260102).pdf | 법제처 | 2026-01-02 | 있음 | 미생성 |
   | 전자금융감독규정(금융위원회고시)(제2026-7호)(20260213).pdf | 금융위원회 | 2026-02-13 | 있음 | 미생성 |

3. **경로 정합성 주의사항**
   - 현재 `data/raw_pdfs/` 구조는 Phase 2 Implementation Spec의 계획 경로
     (`data/raw_pdfs/감독규정/`, `data/raw_pdfs/바젤III/` 등)와 불일치.
     ingest 파이프라인 연동 전 경로 정규화 또는 FileScanner 경로 설정 수정 필요.
   - `data/raw_pdfs/Phase3_Basel/`에 Basel PDF 사본이 존재하나
     `data/collection/international/basel/`이 메타데이터를 포함한 정본임.

**표/다이어그램:** 2개 표 (Phase 2a, Phase 2c). 다이어그램 불필요.

---

### 5. 리서치를 통해 발견된 오류 및 수정 사항

**목적:** 수집 실행 중 또는 사후 리서치를 통해 발견된 config/스크립트 오류를
추적하고, 필요한 수정 내용을 명확히 기록한다. 코드 수정 전 이 섹션을 체크리스트로 활용한다.

**포함 내용:**

각 항목을 다음 구조로 기술한다:
- **현상:** 무엇이 잘못되었는가
- **원인:** 왜 잘못되었는가
- **영향 범위:** 어느 파일/로직에 영향
- **수정 내용:** 구체적으로 무엇을 어떻게 고쳐야 하는가
- **상태:** 수정 완료 / 수정 필요 / 검토 중

---

#### 5.1 BIS LCR 문서번호 오류: d272 → bcbs238

**현상:** `collection_config.yaml`과 `intl_downloader.py`에 LCR 문서 URL이
`https://www.bis.org/bcbs/publ/d272.pdf`로 설정되어 있으며, 다운로드 시 404 또는
실제 LCR 문서가 아닌 다른 문서가 반환됨.

**원인:** BIS 문서 번호 체계에서 LCR(Liquidity Coverage Ratio) 최종 기준서의
공식 번호는 `bcbs238`이며, 올바른 URL은 `https://www.bis.org/publ/bcbs238.pdf`이다.
`d272`는 2013년 이전 초안 또는 존재하지 않는 번호일 가능성이 높다.

**영향 범위:**
- `config/collection_config.yaml` — `international_standards.basel.documents` 목록
- `scripts/collectors/intl_downloader.py` — `BASEL_PDF_URLS["d272"]` 항목

**수정 내용:**

```yaml
# config/collection_config.yaml 수정 전
- { id: "d272", name: "Liquidity Coverage Ratio" }

# 수정 후
- { id: "bcbs238", name: "Liquidity Coverage Ratio (LCR)" }
```

```python
# intl_downloader.py 수정 전
"d272": {
    "name": "Liquidity Coverage Ratio (LCR)",
    "url": "https://www.bis.org/bcbs/publ/d272.pdf",
    ...
},

# 수정 후
"bcbs238": {
    "name": "Liquidity Coverage Ratio (LCR)",
    "url": "https://www.bis.org/publ/bcbs238.pdf",
    ...
},
```

**상태:** 수정 필요 (미수정)

---

#### 5.2 FATF 40 Recommendations — 2025년 2월 최종 개정 및 직접 링크 확인

**현상:** `intl_downloader.py`의 FATF_MANUAL_DOCS에 기재된 페이지 URL이
최신 개정(2025년 2월) 문서를 가리키지 않거나, 실제 PDF 직접 링크가 누락되어 있음.

**원인:** FATF는 2025년 2월에 40 Recommendations를 최종 개정하였으며,
PDF 직접 링크의 경로 패턴이 `/content/fatf-gafi/` 세그먼트를 포함한 형태로 변경됨.

**영향 범위:**
- `scripts/collectors/intl_downloader.py` — `FATF_MANUAL_DOCS` 리스트
- `data/collection/international/aml_fatf/README_FATF_DOWNLOAD.md` — 수동 안내 파일

**수정 내용:**

```python
# intl_downloader.py — FATF_MANUAL_DOCS 수정
FATF_MANUAL_DOCS = [
    {
        "doc_id": "fatf_40_recommendations",
        "name": "FATF 40 Recommendations (2025 Final)",
        # 수정 전: "https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html"
        # 수정 후 (직접 PDF 링크 — WAF 우회 여부 확인 필요):
        "page_url": "https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Fatfrecommendations/Fatf-recommendations.html",
        "direct_pdf_url": "확인된 직접 링크로 업데이트",
        "version": "2025-02 (Final)",
    },
    {
        "doc_id": "fatf_methodology",
        "name": "FATF Methodology for Assessing Compliance",
        "page_url": "https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Mutualevaluations/Fatf-methodology.html",
        "direct_pdf_url": "확인된 직접 링크로 업데이트",
    },
]
```

`README_FATF_DOWNLOAD.md`도 동일하게 URL 업데이트 필요.

**상태:** 수정 필요 (미수정)

---

#### 5.3 law.go.kr API — OC 및 IP 등록 절차 확인

**현상:** Phase 1, 2 전체 실패. 에러 메시지는 "사용자 정보 검증 실패" 계열.

**원인:** law.go.kr Open API는 OC(이메일 ID `@` 앞 부분)와 함께
**요청 서버의 공인 IP를 open.law.go.kr 마이페이지에 사전 등록**해야 한다.
DGX Spark의 공인 IP가 아직 등록되지 않은 상태이다.

**영향 범위:** Phase 1, Phase 2 전체 (25건)

**확인 사항 (리서치 결과):**
- OC 형식: 이메일 ID(`@` 앞 부분). 현재 설정: `<YOUR_API_OC>` — 정상
- IP 등록 경로: `https://open.law.go.kr` → 로그인 → 마이페이지 → 서버 IP 등록
- 절차 변경 없음 — 기존 가이드 그대로 유효

**수정 내용:** 코드/config 수정 불필요. IP 등록 절차 수행 필요. → 6절 참조.

**상태:** 인프라 조치 필요

---

#### 5.4 BIS d457 문서번호 유효성 검토

**현상:** d457 다운로드는 성공했으나, 해당 번호가 "Basel III Monitoring Report (latest)"의
최신 번호인지 확인이 필요하다. BIS는 Monitoring Report를 주기적으로 갱신하며
새 번호가 발행될 수 있다.

**영향 범위:** `config/collection_config.yaml`, `intl_downloader.py`

**수정 내용:** 다운로드된 PDF의 표지/내용 확인 후 최신 번호로 업데이트 여부 판단.

**상태:** 검토 필요

---

### 6. 미수집 건 해결 가이드 (우선순위별)

**목적:** 미수집 건을 해결하기 위한 구체적인 조치 순서를 제시한다.
개발자/운영자가 이 섹션을 따라 순서대로 실행하면 수집을 완료할 수 있어야 한다.

**포함 내용:**

#### 6.1 우선순위 매트릭스

| 우선순위 | 항목 | 영향 문서 수 | 예상 소요 시간 | 담당 |
|:-------:|------|:----------:|:----------:|------|
| P0 (즉시) | law.go.kr 서버 IP 등록 | 25건 | 10분 | 운영자 |
| P1 (이번 주) | BIS d272 → bcbs238 수정 후 재수집 | 1건 | 30분 | 개발자 |
| P1 (이번 주) | FATF URL 수정 + 수동 다운로드 | 2건 | 1시간 | 개발자 |
| P2 (다음 주) | Phase 1, 2 재실행 (IP 등록 후) | 25건 | 1시간 | 개발자 |
| P3 (추후) | K-IFRS 라이선스 검토 후 수집 결정 | 13건 | 별도 검토 | 법무 |

#### 6.2 P0: law.go.kr 서버 IP 등록 (25건 선행 조건)

단계별 실행 절차를 번호 목록으로 기술:

1. DGX Spark 공인 IP 확인
   ```bash
   curl -s ifconfig.me
   ```
2. `https://open.law.go.kr` 접속 → 로그인 (계정: `<YOUR_API_OC>` 이메일)
3. 마이페이지 → 서버 IP 등록 → 확인된 IP 입력 → 저장
4. 등록 후 약 1~5분 대기 (적용 지연)
5. 연결 테스트
   ```bash
   curl "http://www.law.go.kr/DRF/lawSearch.do?OC=<YOUR_API_OC>&target=law&type=XML&query=은행법"
   # 정상: <법령> 태그 포함 XML 반환
   # 오류: "사용자 정보 검증에 실패" 메시지
   ```

#### 6.3 P1: BIS LCR 문서 재수집 (bcbs238)

1. `config/collection_config.yaml` — d272 → bcbs238 수정
2. `scripts/collectors/intl_downloader.py` — `BASEL_PDF_URLS["d272"]` 키 및 URL 수정
3. 재실행
   ```bash
   python scripts/collectors/intl_downloader.py \
     --config config/collection_config.yaml \
     --source basel
   ```
4. `data/collection/international/basel/` 및 `data/staging/metadata/`에
   `basel_bcbs238.pdf` 및 `.json` 생성 확인

#### 6.4 P1: FATF 수동 다운로드

1. `intl_downloader.py`의 FATF URL을 5.2절 수정 내용으로 업데이트
2. 브라우저에서 접속하여 PDF 직접 다운로드
3. 저장 위치:
   - `data/collection/international/aml_fatf/fatf_40_recommendations.pdf`
   - `data/collection/international/aml_fatf/fatf_methodology.pdf`
4. 메타데이터 수동 생성 (아래 스키마 참조, 부록 B)

#### 6.5 P2: Phase 1, 2 재실행

IP 등록(P0) 완료 후:

```bash
# Phase 1: 법령 API
python scripts/collectors/law_api_collector.py \
  --config config/collection_config.yaml

# Phase 2: 행정규칙 API
python scripts/collectors/fss_crawler.py \
  --config config/collection_config.yaml
```

기대 결과: 11건 + 14건 XML 수집, `data/collection/law_api/`와 `data/collection/fss_crawl/` 채워짐.

---

### 7. 메타데이터 현황 및 데이터 무결성

**목적:** 수집된 파일 중 메타데이터가 정상 생성된 것과 누락된 것을 구분하고,
RAG ingest 파이프라인 투입 전 요구되는 무결성 조건을 점검한다.

**포함 내용:**

#### 7.1 메타데이터 생성 현황 표

| 파일 그룹 | 파일 수 | 메타데이터 생성 | 저장 위치 |
|----------|:-------:|:------------:|---------|
| Basel PDF (자동 수집) | 4 | 완료 | `data/staging/metadata/basel_*.json` |
| FATF PDF | 0 | 해당없음 (미수집) | - |
| Phase 2a 감독규정 | 4 | 미생성 | - |
| Phase 2c 법령/보고서 | 8 | 미생성 | - |

#### 7.2 Basel 메타데이터 실제 값 표

실제 생성된 `data/staging/metadata/` 파일 내용 기반으로 기재:

| doc_id | collected_at | file_hash (16자) | file_size_bytes |
|--------|-------------|:----------------:|:--------------:|
| basel_d424 | 2026-03-15T10:26:17+09:00 | `32afd37cade34f84` | 3,053,985 |
| basel_d457 | (실측값) | (실측값) | (실측값) |
| basel_d328 | (실측값) | (실측값) | (실측값) |
| basel_d295 | (실측값) | (실측값) | (실측값) |

#### 7.3 무결성 점검 항목

ingest 파이프라인(FileScanner → PDFProcessor → HybridChunker → Embedder → QdrantStore)
투입 전 아래 항목을 확인해야 한다:

| 점검 항목 | 확인 방법 | 현재 상태 |
|---------|---------|---------|
| PDF 파일 손상 여부 | `python -c "import fitz; fitz.open('파일.pdf')"` | 미확인 |
| 메타데이터 필수 필드 완전성 | `required_fields` 체크 (부록 B 스키마) | 부분 완료 |
| 파일명-메타데이터 일치 여부 | doc_id와 실제 파일명 매핑 확인 | 미확인 |
| 중복 파일 (raw_pdfs vs collection) | Basel PDF 2개 경로 존재 — 정본 확인 필요 | 주의 필요 |
| 인코딩 (한글 파일명) | `os.fsencode()` 또는 `pathlib.Path` 처리 | 미확인 |
| 파일 최소 크기 | 1MB 미만은 파싱 실패 가능성 점검 | 미확인 |

**표/다이어그램:** 3개 표. 다이어그램 불필요.

---

### 8. 후속 조치 체크리스트

**목적:** 이 보고서 작성 시점 이후 완료해야 할 모든 작업을 체크리스트 형태로 제공한다.
작업 완료 시 담당자와 날짜를 기입한다.

**포함 내용:**

체크박스 형식으로 기재. 긴급도에 따라 그룹화.

#### 즉시 조치 (이번 주 내)

- [ ] law.go.kr에 DGX Spark 공인 IP 등록
- [ ] `config/collection_config.yaml` — d272 → bcbs238 수정
- [ ] `scripts/collectors/intl_downloader.py` — d272 URL 수정
- [ ] BIS bcbs238(LCR) 재수집 실행 및 확인
- [ ] FATF URL 업데이트 (`/content/fatf-gafi/` 경로 포함)
- [ ] FATF 40 Recommendations (2025) 브라우저 수동 다운로드
- [ ] FATF Methodology 브라우저 수동 다운로드
- [ ] FATF 파일 메타데이터 수동 생성

#### 단기 조치 (2주 이내)

- [ ] Phase 1 법령 API 재실행 (IP 등록 후) — 11건
- [ ] Phase 2 행정규칙 API 재실행 — 14건
- [ ] Phase 2a, 2c PDF 메타데이터 일괄 생성 스크립트 작성 및 실행
- [ ] `data/raw_pdfs/Phase3_Basel/` 중복 파일 정리 (정본: `data/collection/international/basel/`)
- [ ] 디렉토리 구조 정규화 (`data/raw_pdfs/Phase 2a/` → 계획 경로로 이동)
- [ ] 수집된 전체 PDF 무결성 검증 (손상 파일 스크리닝)
- [ ] BIS d457 최신 번호 유효성 재확인

#### 중기 조치 (Phase 2b — 별도 계획)

- [ ] 금감원 검사업무 안내서 스크래핑 (`scripts/scrape_fss.py`) 개발 및 실행
- [ ] K-IFRS 라이선스 법무 검토 완료 후 수집 여부 결정
- [ ] 주간 배치 cron 설정 (`0 2 * * 0`)
- [ ] 전체 41건 수집 완료 검증 및 통계 리포트 생성

**표/다이어그램:** 체크박스 목록. 표 불필요.

---

### 부록 A. 디렉토리 구조

**목적:** 수집 완료 후 최종 기대 디렉토리 구조와 현재 실제 상태를 병기한다.
개발자가 파일 위치를 즉시 파악할 수 있어야 한다.

**포함 내용:**

두 개의 코드 블록으로 구성:

1. **현재 실제 구조** — `find data/ -type f | sort` 실행 결과를 트리 형태로 정리
   - 현존하는 파일만 표시
   - 파일 수, 총 용량 기재 (`du -sh`)

2. **목표 정규화 구조** — Roadmap 문서 및 Phase2 Spec의 계획 경로 기준
   ```
   data/
   ├── collection/
   │   ├── law_api/
   │   │   ├── raw_xml/          [예정: 11건 XML]
   │   │   └── parsed/           [예정]
   │   ├── fss_crawl/
   │   │   ├── raw_xml/          [예정: 14건 XML]
   │   │   └── parsed/           [예정]
   │   └── international/
   │       ├── basel/            [완료: d424, d457, d328, d295, bcbs238(예정)]
   │       ├── k_ifrs/           [보류: 라이선스 검토 중]
   │       └── aml_fatf/         [부분: FATF 2건 수동 다운로드 필요]
   ├── raw_pdfs/
   │   ├── Phase 2a/             [완료: 4건, 이동 예정]
   │   ├── Phase 2c/             [완료: 8건, 이동 예정]
   │   └── Phase3_Basel/         [중복, 정리 예정]
   ├── staging/
   │   └── metadata/             [완료: Basel 4건 JSON]
   └── processed/                [미시작]
   ```

**표/다이어그램:** 코드 블록 2개. 별도 표 불필요.

---

### 부록 B. 메타데이터 스키마

**목적:** Phase 2a, 2c 수동 수집분의 메타데이터를 수동 생성할 때 참조할
스키마를 정의한다. ingest 파이프라인이 요구하는 필드와의 정합성을 보장한다.

**포함 내용:**

#### B.1 필수 필드 정의

`config/collection_config.yaml`의 `metadata_schema.required_fields` 기반:

| 필드명 | 타입 | 설명 | 예시 값 |
|--------|------|------|---------|
| `doc_id` | string | 고유 식별자 (파일명 기반 생성 권장) | `banking_supervisory_reg_20260102` |
| `domain` | string | 5개 도메인 중 하나 | `banking_soundness` |
| `title` | string | 법령/규정 공식 명칭 | `은행업감독규정` |
| `tier` | string | 법령 계층 | `supervisory_regulation` |
| `source_type` | string | 수집 방법 | `manual` |
| `source_url` | string | 원본 URL 또는 출처 | `https://law.go.kr/...` |
| `collected_at` | string | 수집 일시 (ISO 8601 + KST) | `2026-03-15T10:26:17+09:00` |
| `version_date` | string | 법령 시행일 또는 공포일 | `2026-01-02` |

#### B.2 선택 필드 정의

| 필드명 | 타입 | 설명 | 예시 값 |
|--------|------|------|---------|
| `ministry` | string | 소관 부처 | `금융위원회` |
| `file_hash` | string | SHA256 앞 16자 | `32afd37cade34f84` |
| `file_size_bytes` | integer | 파일 크기 | `3053985` |
| `file_path` | string | 프로젝트 루트 기준 상대 경로 | `data/collection/international/basel/basel_d424.pdf` |
| `organization` | string | 발행 기관 | `BIS` |
| `license` | string | 이용 라이선스 코드 | `PUBLIC-KR` / `BIS` / `RESTRICTED` |

#### B.3 tier 허용값 목록

| 값 | 의미 |
|----|------|
| `law` | 법률 (Tier 1) |
| `enforcement_decree` | 시행령 (Tier 2) |
| `enforcement_rule` | 시행규칙 (Tier 3) |
| `supervisory_regulation` | 감독규정 (Tier 4) |
| `detailed_rule` | 세칙 (Tier 5) |
| `notice` | 고시/지침/모범규준 (Tier 6) |
| `international_standard` | 국제기준 (BIS, FATF 등) |
| `report` | 보고서 (한국은행 금융안정보고서 등) |

#### B.4 Phase 2a 메타데이터 생성 예시 (JSON)

```json
{
  "doc_id": "banking_supervisory_reg_20260102",
  "domain": "banking_soundness",
  "title": "은행업감독규정",
  "tier": "supervisory_regulation",
  "source_type": "manual",
  "source_url": "https://law.go.kr",
  "collected_at": "2026-03-15T00:00:00+09:00",
  "version_date": "2026-01-02",
  "ministry": "금융위원회",
  "file_hash": "",
  "file_size_bytes": 0,
  "file_path": "data/raw_pdfs/Phase 2a/은행업감독규정 (금융위원회고시)(제2026-1호)(20260102).pdf",
  "license": "PUBLIC-KR"
}
```

**표/다이어그램:** 3개 표 (필수 필드, 선택 필드, tier 허용값) + JSON 예시 블록 1개.

---

## 설계 판단 근거 (Architect Notes)

### 섹션 순서에 대하여

1절(요약) → 2절(환경) → 3절(통계) → 4절(상세) → 5절(오류) → 6절(해결) → 7절(무결성) → 8절(체크리스트)의 순서는
**두 종류의 독자**를 동시에 지원하기 위해 설계되었다.

- **관리자**: 1절 → 3절 → 8절만 읽어도 현황 파악 완료
- **개발자**: 4절 → 5절 → 6절 → 부록 B를 순서대로 따라 실행 가능

### 표 vs 다이어그램 선택 기준

- **표**: 개별 문서별 결과(성공/실패), 메타데이터 값 등 정형 데이터에 사용
- **Mermaid 다이어그램**: 파이프라인 전체 흐름처럼 관계와 경로가 중요한 경우에만 사용
- **코드 블록**: 실행 명령어, 수정 전/후 코드, JSON 예시에 필수 — 복사-붙여넣기 가능해야 함

### 오류 섹션(5절)을 별도로 분리한 이유

Phase 4절에서 오류를 언급하면 결과 기록과 수정 가이드가 뒤섞인다.
5절을 독립시킴으로써 "무엇이 잘못됐나"와 "어떻게 고치나"를 분리하여
추후 코드 리뷰나 버그 추적 시 단독으로 참조할 수 있다.

### 메타데이터 섹션(7절)을 별도로 둔 이유

Phase 2a, 2c 파일은 수집은 완료되었으나 메타데이터가 없다.
이 상태에서 ingest 파이프라인을 실행하면 FileScanner가 메타데이터 없이
청크를 생성하게 되어 검색 품질이 저하된다.
7절은 이 상태를 명시적으로 드러내어 파이프라인 투입 전 반드시 해결하도록 강제한다.
