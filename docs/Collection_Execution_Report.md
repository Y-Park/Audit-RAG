# 금융규제 문서 수집 실행 결과 보고서

> **문서 유형:** 실행 결과 보고서 (Execution Result Report)
> **작성일:** 2026-03-15
> **작성자:** Writer Agent
> **참조 문서:** `docs/Collection_Execution_Report_outline.md`

---

## 목차

1. [문서 요약](#1-문서-요약)
2. [수집 환경 정보](#2-수집-환경-정보)
3. [실행 결과 요약](#3-실행-결과-요약)
   - 3.1 파이프라인별 통계 표
   - 3.2 수집된 데이터 규모 표
   - 3.3 파이프라인 상태 다이어그램
4. [Phase별 상세 결과](#4-phase별-상세-결과)
   - 4.1 Phase 1: 법령 API (target=law)
   - 4.2 Phase 2: 행정규칙 API (target=admrul)
   - 4.3 Phase 3: 국제기준 PDF
   - 4.4 사전 수동 수집분 현황
5. [리서치를 통해 발견된 오류 및 수정 사항](#5-리서치를-통해-발견된-오류-및-수정-사항)
6. [미수집 건 해결 가이드 (우선순위별)](#6-미수집-건-해결-가이드-우선순위별)
7. [메타데이터 현황 및 데이터 무결성](#7-메타데이터-현황-및-데이터-무결성)
8. [후속 조치 체크리스트](#8-후속-조치-체크리스트)
- [부록 A. 디렉토리 구조](#부록-a-디렉토리-구조)
- [부록 B. 메타데이터 스키마](#부록-b-메타데이터-스키마)

---

## 1. 문서 요약

2026-03-15 10:26 KST, 로컬 개발 환경(DGX Spark 배포 전)에서 금융규제 문서 수집 파이프라인 3종을 실행하였다. 법령 API(Phase 1, 11건)와 행정규칙 API(Phase 2, 14건)는 **전건 실패**하였으며, 공통 원인은 law.go.kr Open API의 서버 IP 미등록이다. 국제기준 PDF 자동 수집(Phase 3)은 5건 시도 중 **4건 성공**, 1건은 잘못된 문서번호(d272)로 HTTP 404 실패하였다. 사전 수동 수집분(Phase 2a 4건, Phase 2c 8건)은 파일이 정상 존재하나 메타데이터가 미생성 상태이다. 가장 중요한 발견 사항은 **BIS LCR 문서번호 오류(d272 → bcbs238) 확인으로 config 및 스크립트 수정이 필요**하며, FATF 40 Recommendations의 최신 개정(2025년 2월)에 맞춰 직접 PDF 링크도 업데이트해야 한다.

**즉각 조치 필요:**

- law.go.kr에 공인 IP `<SERVER_IP>` 등록 (25건 수집의 선행 조건)
- ~~`config/collection_config.yaml` 및 `intl_downloader.py`에서 d272 → bcbs238 수정~~ (완료)
- FATF URL 업데이트 후 브라우저 수동 다운로드 2건 수행
- Phase 2a, 2c PDF 메타데이터 일괄 생성 스크립트 작성 및 실행

---

## 2. 수집 환경 정보

| 항목 | 값 |
|------|---|
| 실행일시 | 2026-03-15 10:26 KST |
| 서버 | 로컬 개발 환경 (DGX Spark 배포 전) |
| 공인 IP | <SERVER_IP> |
| OS | Ubuntu 24.04 (DGX OS) |
| Python 버전 | 3.12 |
| 가상환경 경로 | `<PROJECT_ROOT>/.venv` |
| 주요 패키지 | requests, pyyaml, python-dotenv |
| 스크립트 버전 | Git commit `6ea2b5b` (HEAD) |
| config 파일 경로 | `config/collection_config.yaml` |
| LAW_API_OC | `<YOUR_API_OC>` |
| API 기본 URL | `http://www.law.go.kr/DRF` |
| 로그 저장 경로 | `logs/collection/`, `logs/batch/` |
| 네트워크 조건 | 직접 연결 / 프록시 없음 |

---

## 3. 실행 결과 요약

### 3.1 파이프라인별 통계 표

| 파이프라인 | 대상 건수 | 성공 | 실패 | 스킵 | 성공률 | 주요 실패 원인 |
|-----------|:--------:|:----:|:----:|:----:|:-----:|--------------|
| Phase 1: 법령 API (target=law) | 11 | 0 | 11 | 0 | 0% | IP 미등록 |
| Phase 2: 행정규칙 API (target=admrul) | 14 | 0 | 14 | 0 | 0% | IP 미등록 |
| Phase 3: 국제기준 PDF (자동) | 5 | 4 | 1 | 0 | 80% | d272 문서번호 오류 |
| Phase 3: 국제기준 PDF (수동 필요) | 2 | 0 | 2 | 0 | 0% | WAF 차단 (FATF) |
| 사전 수동 수집분 (Phase 2a) | 4 | 4 | 0 | 0 | 100% | - |
| 사전 수동 수집분 (Phase 2c) | 8 | 8 | 0 | 0 | 100% | - |
| **합계** | **44** | **16** | **28** | **0** | **36%** | |

### 3.2 수집된 데이터 규모 표

| 분류 | 파일 수 | 주요 문서 | 실제 용량 |
|------|:-------:|---------|:--------:|
| Basel PDF (자동 수집) | 4 | d424, d457, d328, d295 | 약 4.9 MB |
| 감독규정 PDF (Phase 2a) | 4 | 은행업감독규정, 시행세칙, 금융지주회사감독규정, 시행세칙 | 약 25 MB |
| 기타 법령/보고서 (Phase 2c) | 8 | 전자금융감독규정, 자본시장법 시행령, 금융안정보고서 6건 | 약 35 MB |
| **수집 완료 합계** | **16** | | **약 65 MB** |

> Basel PDF 용량 상세: d424 2.9 MB, d457 1.3 MB, d328 0.4 MB, d295 0.4 MB.

### 3.3 파이프라인 상태 다이어그램

```mermaid
flowchart LR
    subgraph P1["Phase 1: 법령 API (target=law)"]
        direction TB
        P1A[11건 시도] --> P1B["11건 실패\nIP 미등록"]
    end
    subgraph P2["Phase 2: 행정규칙 API (target=admrul)"]
        direction TB
        P2A[14건 시도] --> P2B["14건 실패\nIP 미등록"]
    end
    subgraph P3["Phase 3: 국제기준 PDF"]
        direction TB
        P3A[7건 시도] --> P3B["4건 성공\nBasel d424/d457/d328/d295"]
        P3A --> P3C["1건 실패\nd272 오류 문서번호"]
        P3A --> P3D["2건 수동 필요\nFATF WAF 차단"]
    end
    subgraph PRE["사전 수동 수집"]
        direction TB
        M1[Phase 2a: 4건 완료]
        M2[Phase 2c: 8건 완료]
    end
```

---

## 4. Phase별 상세 결과

### 4.1 Phase 1: 법령 API (target=law)

#### 실행 명령어

```bash
python scripts/collectors/law_api_collector.py \
  --config config/collection_config.yaml
```

#### 대상 문서 목록 및 결과

| 도메인 | 문서명 | tier | 쿼리 키워드 | 결과 | 오류 |
|--------|--------|------|------------|------|------|
| 은행건전성 | 은행법 | law | 은행법 | 실패 | 검색 결과 없음 |
| 은행건전성 | 은행법 시행령 | enforcement_decree | 은행법시행령 | 실패 | 검색 결과 없음 |
| 은행건전성 | 은행법 시행규칙 | enforcement_rule | 은행법시행규칙 | 실패 | 검색 결과 없음 |
| 자본적정성 | 자본시장과 금융투자업에 관한 법률 | law | 자본시장과금융투자업에관한법률 | 실패 | 검색 결과 없음 |
| 자본적정성 | 자본시장법 시행령 | enforcement_decree | 자본시장과금융투자업에관한법률시행령 | 실패 | 검색 결과 없음 |
| 전자금융 | 전자금융거래법 | law | 전자금융거래법 | 실패 | 검색 결과 없음 |
| 전자금융 | 전자금융거래법 시행령 | enforcement_decree | 전자금융거래법시행령 | 실패 | 검색 결과 없음 |
| 회계기준 | 주식회사 등의 외부감사에 관한 법률 | law | 주식회사등의외부감사에관한법률 | 실패 | 검색 결과 없음 |
| 회계기준 | 외부감사법 시행령 | enforcement_decree | 주식회사등의외부감사에관한법률시행령 | 실패 | 검색 결과 없음 |
| AML/CFT | 특정 금융거래정보의 보고 및 이용 등에 관한 법률 | law | 특정금융거래정보의보고및이용등에관한법률 | 실패 | 검색 결과 없음 |
| AML/CFT | 특정금융거래정보법 시행령 | enforcement_decree | 특정금융거래정보의보고및이용등에관한법률시행령 | 실패 | 검색 결과 없음 |

**합계: 11건 시도 / 0건 성공 / 11건 실패**

#### 오류 메시지 원문

```
[수집 결과] 검색 결과 없음
```

API 응답 자체는 HTTP 200으로 수신되었으나, 파서(parser)가 결과 0건을 반환하였다. 이는 API가 IP 미등록 상태에서 빈 결과 XML을 반환하는 방식으로 인증 실패를 처리하기 때문이다.

#### 원인 분석

law.go.kr Open API는 OC(Open API 계정 이메일 ID, `@` 앞 부분)와 함께 **요청 서버의 공인 IP를 open.law.go.kr 마이페이지에 사전 등록**해야 정상 결과를 반환한다. IP 미등록 상태에서는 HTTP 오류 코드가 아닌 빈 결과셋(`<totalCnt>0</totalCnt>`)을 반환하므로 파서는 "검색 결과 없음"으로 처리한다. 본 실행 시점에 공인 IP `<SERVER_IP>`이 등록되지 않은 상태였다.

**해결 방법: 6.2절 P0 조치 참조.**

---

### 4.2 Phase 2: 행정규칙 API (target=admrul)

#### 실행 명령어

```bash
python scripts/collectors/fss_crawler.py \
  --config config/collection_config.yaml
```

#### 대상 문서 목록 및 결과

| 도메인 | 문서명 | tier | 결과 | 오류 |
|--------|--------|------|------|------|
| 은행건전성 | 은행업감독규정 | supervisory_regulation | 실패 | IP 미등록 |
| 은행건전성 | 은행업감독업무시행세칙 | detailed_rule | 실패 | IP 미등록 |
| 은행건전성 | 금융기관 검사 및 제재에 관한 규정 | notice | 실패 | IP 미등록 |
| 자본적정성 | 금융투자업규정 | supervisory_regulation | 실패 | IP 미등록 |
| 자본적정성 | 금융투자업규정시행세칙 | detailed_rule | 실패 | IP 미등록 |
| 자본적정성 | 금융회사의 경영건전성 감독에 관한 규정 | notice | 실패 | IP 미등록 |
| 자본적정성 | 자기자본비율 산출기준 | notice | 실패 | IP 미등록 |
| 전자금융 | 전자금융감독규정 | supervisory_regulation | 실패 | IP 미등록 |
| 전자금융 | 전자금융감독규정시행세칙 | detailed_rule | 실패 | IP 미등록 |
| 전자금융 | 전자금융거래 기본약관 | notice | 실패 | IP 미등록 |
| 전자금융 | 정보기술부문 보호업무 모범규준 | notice | 실패 | IP 미등록 |
| AML/CFT | 자금세탁방지 업무규정 | supervisory_regulation | 실패 | IP 미등록 |
| AML/CFT | 고객확인제도 운영에 관한 지침 | notice | 실패 | IP 미등록 |
| AML/CFT | 의심거래 보고 기준 | notice | 실패 | IP 미등록 |

**합계: 14건 시도 / 0건 성공 / 14건 실패**

#### 오류 메시지 원문

```
OPEN API 호출 시 사용자 검증을 위하여 정확한 서버장비의 IP주소 및 도메인주소를 등록해 주세요.
```

Phase 1과 달리 Phase 2에서는 API가 명시적인 IP 미등록 안내 메시지를 반환하였다. `target=admrul`(행정규칙) 엔드포인트가 `target=law`(법률) 엔드포인트보다 더 명시적인 인증 오류 메시지를 반환하는 차이가 있다.

#### Phase 1과의 공통점 및 차이점

Phase 1(`target=law`)과 Phase 2(`target=admrul`)는 동일한 `http://www.law.go.kr/DRF` 기반 API를 사용하므로 IP 등록 문제가 동일하게 적용된다. 차이점은 수집 대상 문서 계층이다. `target=law`는 법률·시행령·시행규칙(Tier 1~3)을, `target=admrul`은 감독규정·세칙·고시·지침·모범규준(Tier 4~6)을 대상으로 하며, 응답 포맷도 행정규칙 전용 XML 스키마를 사용한다.

#### 원래 계획 대비 변경 이력

초기 설계에서는 금융감독원 사이트(fss.or.kr)를 직접 크롤링하는 방식을 검토하였다. 그러나 금감원 사이트는 JavaScript 동적 렌더링을 사용하여 단순 HTTP 요청으로는 감독규정 원문을 수집할 수 없었다. 이에 따라 국가법령정보센터 Open API의 행정규칙 수집 기능(`target=admrul`)으로 전환하였으며, 이 경우 동일한 IP 등록 절차가 요구된다.

**해결 방법: 6.2절 P0 조치 후 6.5절 P2 재실행 참조.**

---

### 4.3 Phase 3: 국제기준 PDF

#### 실행 명령어

```bash
python scripts/collectors/intl_downloader.py \
  --config config/collection_config.yaml
```

#### BIS Basel 자동 다운로드 결과

| doc_id | 문서명 | URL | 결과 | 파일 크기 | SHA256 앞 16자 |
|--------|--------|-----|------|:--------:|:-------------:|
| basel_d424 | Basel III: Finalising post-crisis reforms (2017) | `https://www.bis.org/bcbs/publ/d424.pdf` | 성공 | 3,053,985 B | `32afd37cade34f84` |
| basel_d457 | Basel III Monitoring Report (latest) | `https://www.bis.org/bcbs/publ/d457.pdf` | 성공 | 1,345,132 B | `4b8050428e00a093` |
| basel_d328 | Minimum capital requirements for market risk (FRTB) | `https://www.bis.org/bcbs/publ/d328.pdf` | 성공 | 448,262 B | `436ea488fcf9de2b` |
| basel_d295 | Net Stable Funding Ratio (NSFR) | `https://www.bis.org/bcbs/publ/d295.pdf` | 성공 | 413,992 B | `b0b4108cf49fdafb` |
| **basel_d272** | **Liquidity Coverage Ratio (LCR)** | `https://www.bis.org/bcbs/publ/d272.pdf` | **실패** | - | - |

> d272 실패 원인: 잘못된 문서번호. 실제 LCR 최종 기준서는 `bcbs238`이며 URL은 `https://www.bis.org/publ/bcbs238.pdf`이다. 상세 내용은 5.1절 참조.

#### FATF 수동 다운로드 현황

| doc_id | 문서명 | 수동 다운로드 URL | 현재 상태 | 저장 경로 |
|--------|--------|----------------|---------|---------|
| fatf_40_recommendations | FATF 40 Recommendations (2025 Final) | `https://www.fatf-gafi.org/content/dam/fatf/documents/FATF%20Standards%20-%2040%20Recommendations%20rc.pdf` | 미완료 (수동 필요) | `data/collection/international/aml_fatf/` |
| fatf_methodology | FATF Methodology for Assessing Compliance | `https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Mutualevaluations/Fatf-methodology.html` | 미완료 (수동 필요) | `data/collection/international/aml_fatf/` |

FATF 웹사이트는 WAF(Web Application Firewall)로 자동 다운로드를 차단한다. `intl_downloader.py`는 수동 다운로드 가이드 파일(`README_FATF_DOWNLOAD.md`)을 `data/collection/international/aml_fatf/`에 생성하였다.

#### K-IFRS 현황

K-IFRS 기준서 13건은 한국회계기준원(KASB) 저작권 검토가 완료되지 않아 **수집 보류(라이선스 검토 중)** 상태이다. KASB 로그인 후 다운로드가 가능하나, 상업적 이용 및 재배포 가능 여부를 법무 검토 후 수집 여부를 결정해야 한다. 현재 `data/collection/international/k_ifrs/README_DOWNLOAD_GUIDE.md`에 수동 다운로드 절차가 기록되어 있다.

#### 저장 위치 확인

성공 수집된 Basel PDF 4건은 두 경로에 사본이 존재한다.

- `data/collection/international/basel/` — 스크립트 자동 저장 경로. 메타데이터(`.meta.json`) 포함. **정본**
- `data/raw_pdfs/Phase3_Basel/` — 추가 사본. 메타데이터 없음

메타데이터 JSON은 `data/staging/metadata/`에 `basel_d424.json` 형식으로 별도 저장되어 있다. 중복 사본(`data/raw_pdfs/Phase3_Basel/`) 정리가 필요하다.

---

### 4.4 사전 수동 수집분 현황

스크립트 실행 이전에 수동으로 확보된 파일들의 현황을 기록한다. 이 파일들은 ingest 파이프라인의 입력 대상이나, **메타데이터가 미생성된 상태**임을 유의해야 한다.

#### Phase 2a 수집분 (`data/raw_pdfs/Phase 2a/`)

| 파일명 | 발행기관 | 시행일 | 파일 크기 | 파일 존재 | 메타데이터 |
|--------|---------|--------|:--------:|:--------:|:--------:|
| 은행업감독규정 (금융위원회고시)(제2026-1호)(20260102).pdf | 금융위원회 | 2026-01-02 | 2.8 MB | 있음 | 미생성 |
| 은행업감독업무시행세칙(금융감독원세칙)(20260309).pdf | 금융감독원 | 2026-03-09 | 9.9 MB | 있음 | 미생성 |
| 금융지주회사감독규정(금융위원회고시)(제2025-26호)(20251001).pdf | 금융위원회 | 2025-10-01 | 739 KB | 있음 | 미생성 |
| 금융지주회사감독규정시행세칙(금융감독원세칙)(20250516).pdf | 금융감독원 | 2025-05-16 | 11 MB | 있음 | 미생성 |

#### Phase 2c 수집분 (`data/raw_pdfs/Phase 2c/`)

| 파일명 | 발행기관 | 발행 시기 | 파일 크기 | 파일 존재 | 메타데이터 |
|--------|---------|----------|:--------:|:--------:|:--------:|
| 전자금융감독규정(금융위원회고시)(제2026-7호)(20260213).pdf | 금융위원회 | 2026-02-13 | 1.7 MB | 있음 | 미생성 |
| 자본시장과 금융투자업에 관한 법률 시행령(대통령령)(제35994호)(20260102).pdf | 법제처 | 2026-01-02 | 3.1 MB | 있음 | 미생성 |
| 금융안정보고서(2023년 6월).pdf | 한국은행 | 2023-06 | 3.2 MB | 있음 | 미생성 |
| 금융안정보고서(2023년 12월).pdf | 한국은행 | 2023-12 | 약 4 MB | 있음 | 미생성 |
| 금융안정보고서(2024년 6월).pdf | 한국은행 | 2024-06 | 약 5 MB | 있음 | 미생성 |
| 금융안정보고서(2024년 12월).pdf | 한국은행 | 2024-12 | 약 5 MB | 있음 | 미생성 |
| 금융안정보고서(2025년 6월).pdf | 한국은행 | 2025-06 | 약 6 MB | 있음 | 미생성 |
| 금융안정보고서(2025년 12월).pdf | 한국은행 | 2025-12 | 7.0 MB | 있음 | 미생성 |

#### 경로 정합성 주의사항

현재 `data/raw_pdfs/` 구조는 Phase 2 Implementation Spec의 계획 경로(`data/raw_pdfs/감독규정/`, `data/raw_pdfs/바젤III/` 등)와 불일치한다. ingest 파이프라인(FileScanner) 연동 전에 경로를 정규화하거나 FileScanner의 경로 설정을 수정해야 한다.

또한 `data/raw_pdfs/Phase3_Basel/`에 Basel PDF 사본이 존재하나, 메타데이터를 포함한 **정본은 `data/collection/international/basel/`**이다. 중복 사본을 삭제하거나 심볼릭 링크로 대체하는 정리 작업이 필요하다.

---

## 5. 리서치를 통해 발견된 오류 및 수정 사항

### 5.1 BIS LCR 문서번호 오류: d272 → bcbs238

**현상:** `collection_config.yaml`과 `intl_downloader.py`에 LCR 문서 URL이 `https://www.bis.org/bcbs/publ/d272.pdf`로 설정되어 있으며, 다운로드 시 HTTP 404로 실패하였다.

**원인:** BIS 문서 번호 체계에서 LCR(Liquidity Coverage Ratio) 최종 기준서의 공식 번호는 `bcbs238`이며, 올바른 URL은 `https://www.bis.org/publ/bcbs238.pdf`(2013년 1월 발간)이다. `d272` 또는 `bcbs272`는 "LCR Disclosure Standards"로 LCR 본 기준서와 별개의 문서이다.

**영향 범위:**
- `config/collection_config.yaml` — `international_standards.basel.documents` 목록
- `scripts/collectors/intl_downloader.py` — `BASEL_PDF_URLS["d272"]` 항목

**수정 내용:**

```yaml
# config/collection_config.yaml — 수정 전
- { id: "d272", name: "Liquidity Coverage Ratio" }

# 수정 후
- { id: "bcbs238", name: "Basel III: The Liquidity Coverage Ratio and liquidity risk monitoring tools" }
```

```python
# scripts/collectors/intl_downloader.py — 수정 전
"d272": {
    "name": "Liquidity Coverage Ratio (LCR)",
    "url": "https://www.bis.org/bcbs/publ/d272.pdf",
},

# 수정 후
"bcbs238": {
    "name": "Basel III: The Liquidity Coverage Ratio and liquidity risk monitoring tools",
    "url": "https://www.bis.org/publ/bcbs238.pdf",
},
```

**상태:** 수정 완료 (2026-03-15)

> `config/collection_config.yaml`(167행)과 `intl_downloader.py`(57~61행) 모두 `bcbs238`로 수정 완료됨. 재수집 실행 시 `basel_bcbs238.pdf`로 저장된다.

---

### 5.2 FATF 40 Recommendations — 2025년 2월 최종 개정 및 직접 링크 확인

**현상:** `intl_downloader.py`에서 생성한 `README_FATF_DOWNLOAD.md`의 URL이 2025년 2월 최종 개정본을 직접 가리키지 않으며, 직접 PDF 링크가 누락되어 있다.

**원인:** FATF는 2025년 2월에 40 Recommendations를 최종 개정하였다. 직접 PDF 링크의 경로 패턴이 `/content/dam/fatf/documents/` 및 `/content/fatf-gafi/` 세그먼트를 포함한 형태로 변경되었다.

**영향 범위:**
- `scripts/collectors/intl_downloader.py` — `FATF_MANUAL_DOCS` 리스트
- `data/collection/international/aml_fatf/README_FATF_DOWNLOAD.md` — 수동 안내 파일

**수정 내용:**

```python
# scripts/collectors/intl_downloader.py — FATF_MANUAL_DOCS 수정
FATF_MANUAL_DOCS = [
    {
        "doc_id": "fatf_40_recommendations",
        "name": "FATF 40 Recommendations (2025 Final)",
        # 수정 전 페이지 URL:
        # "https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html"
        # 수정 후 — 직접 PDF 링크 (2025년 2월 최종 개정):
        "page_url": "https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Fatfrecommendations/Fatf-recommendations.html",
        "direct_pdf_url": "https://www.fatf-gafi.org/content/dam/fatf/documents/FATF%20Standards%20-%2040%20Recommendations%20rc.pdf",
        "version": "2025-02 (Final)",
    },
    {
        "doc_id": "fatf_methodology",
        "name": "FATF Methodology for Assessing Compliance",
        "page_url": "https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Mutualevaluations/Fatf-methodology.html",
        "direct_pdf_url": "확인 후 업데이트 필요",
    },
]
```

`README_FATF_DOWNLOAD.md`는 스크립트 재실행 시 자동 재생성된다.

**상태:** 코드 수정 완료 (2026-03-15). README 재생성은 재실행 시 자동 처리.

---

### 5.3 law.go.kr API — OC 및 IP 등록 절차 확인

**현상:** Phase 1, 2 전체 25건 실패. Phase 1은 "검색 결과 없음"(빈 결과셋 반환), Phase 2는 명시적 IP 미등록 안내 메시지.

**원인:** law.go.kr Open API는 OC(이메일 ID `@` 앞 부분)와 함께 **요청 서버의 공인 IP를 open.law.go.kr 마이페이지에 사전 등록**해야 한다. 현재 공인 IP `<SERVER_IP>`이 등록되지 않은 상태이다.

**영향 범위:** Phase 1 (11건), Phase 2 (14건) — 총 25건

**확인 사항 (리서치 결과):**
- OC 형식: 이메일 ID(`@` 앞 부분). 현재 설정값 `<YOUR_API_OC>` — 형식 정상
- IP 등록 경로: `https://open.law.go.kr` → 로그인 → 마이페이지 → 서버 IP 등록
- 절차 변경 없음 — 기존 가이드 그대로 유효

**수정 내용:** 코드 및 config 수정 불필요. IP 등록 절차 수행이 필요하다.

**상태:** 인프라 조치 필요 (→ 6.2절 참조)

---

### 5.4 BIS d457 문서번호 유효성 검토

**현상:** d457 다운로드는 성공하였으나, 해당 번호가 "Basel III Monitoring Report"의 최신 번호인지 확인이 필요하다. BIS는 Monitoring Report를 주기적으로 갱신하며 새 번호가 발행될 수 있다.

**영향 범위:** `config/collection_config.yaml`, `scripts/collectors/intl_downloader.py`

**수정 내용:** 다운로드된 PDF(SHA256: `4b8050428e00a093`)의 표지와 발행일을 확인한 후, 최신 번호로 업데이트 여부를 판단한다.

**상태:** 검토 필요

---

## 6. 미수집 건 해결 가이드 (우선순위별)

### 6.1 우선순위 매트릭스

| 우선순위 | 항목 | 영향 문서 수 | 예상 소요 시간 | 담당 |
|:-------:|------|:----------:|:----------:|------|
| P0 (즉시) | law.go.kr 서버 IP 등록 | 25건 선행조건 | 10분 | 운영자 |
| P1 (이번 주) | BIS d272 → bcbs238 수정 후 재수집 | 1건 | 30분 | 개발자 |
| P1 (이번 주) | FATF URL 수정 + 수동 다운로드 | 2건 | 1시간 | 개발자 |
| P2 (다음 주) | Phase 1, 2 재실행 (IP 등록 후) | 25건 | 1시간 | 개발자 |
| P3 (추후) | K-IFRS 라이선스 검토 후 수집 결정 | 13건 | 별도 검토 | 법무 |

### 6.2 P0: law.go.kr 서버 IP 등록 (25건 선행 조건)

1. 공인 IP 확인

   ```bash
   curl -s ifconfig.me
   # 현재 공인 IP: <SERVER_IP>
   ```

2. `https://open.law.go.kr` 접속 후 로그인 (계정: `<YOUR_API_OC>` 이메일)

3. 마이페이지 → 서버 IP 등록 → `<SERVER_IP>` 입력 → 저장

4. 등록 후 약 1~5분 대기 (서버 측 적용 지연)

5. 연결 테스트

   ```bash
   curl "http://www.law.go.kr/DRF/lawSearch.do?OC=<YOUR_API_OC>&target=law&type=XML&query=은행법"
   # 정상: <법령> 태그 포함 XML 반환, <totalCnt> 값이 0보다 큰 숫자
   # 오류 (아직 미등록): <totalCnt>0</totalCnt> 또는 IP 등록 요청 메시지
   ```

### 6.3 P1: BIS LCR 문서 재수집 (bcbs238)

1. `config/collection_config.yaml`에서 `d272` → `bcbs238` 수정 (이미 최신 config에 반영되어 있을 수 있으므로 확인 필요)

2. `scripts/collectors/intl_downloader.py` 내부의 URL 딕셔너리 수정:
   - 키: `"d272"` → `"bcbs238"`
   - URL: `"https://www.bis.org/bcbs/publ/d272.pdf"` → `"https://www.bis.org/publ/bcbs238.pdf"`

3. 재실행

   ```bash
   python scripts/collectors/intl_downloader.py \
     --config config/collection_config.yaml \
     --source basel
   ```

4. 결과 확인

   ```bash
   ls -lh data/collection/international/basel/
   # 기대: basel_bcbs238.pdf 및 basel_bcbs238.meta.json 생성
   ls data/staging/metadata/
   # 기대: basel_bcbs238.json 생성
   ```

### 6.4 P1: FATF 수동 다운로드

1. `intl_downloader.py`의 `FATF_MANUAL_DOCS`를 5.2절 수정 내용으로 업데이트

2. `data/collection/international/aml_fatf/README_FATF_DOWNLOAD.md` URL 업데이트

3. 브라우저에서 직접 접속하여 PDF 다운로드:
   - FATF 40 Recommendations (2025 Final): `https://www.fatf-gafi.org/content/dam/fatf/documents/FATF%20Standards%20-%2040%20Recommendations%20rc.pdf`
   - FATF Methodology: `https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Mutualevaluations/Fatf-methodology.html` 접속 후 PDF 링크 확인

4. 저장 위치:
   - `data/collection/international/aml_fatf/fatf_40_recommendations.pdf`
   - `data/collection/international/aml_fatf/fatf_methodology.pdf`

5. 메타데이터 수동 생성 (부록 B 스키마 참조)

### 6.5 P2: Phase 1, 2 재실행 (IP 등록 완료 후)

P0(IP 등록) 완료 후 순서대로 실행한다.

```bash
# Phase 1: 법령 API (11건)
python scripts/collectors/law_api_collector.py \
  --config config/collection_config.yaml

# Phase 2: 행정규칙 API (14건)
python scripts/collectors/fss_crawler.py \
  --config config/collection_config.yaml
```

기대 결과:
- 11건 법령 XML: `data/collection/law_api/raw_xml/` 및 `data/collection/law_api/parsed/`
- 14건 행정규칙 XML: `data/collection/fss_crawl/raw_xml/` 및 `data/collection/fss_crawl/parsed/`
- 각 문서별 메타데이터 JSON: `data/staging/metadata/`

---

## 7. 메타데이터 현황 및 데이터 무결성

### 7.1 메타데이터 생성 현황

| 파일 그룹 | 파일 수 | 메타데이터 생성 | 저장 위치 |
|----------|:-------:|:------------:|---------|
| Basel PDF (자동 수집) | 4 | 완료 | `data/staging/metadata/basel_*.json`, `data/collection/international/basel/basel_*.meta.json` |
| FATF PDF | 0 | 해당없음 (미수집) | - |
| Phase 2a 감독규정 | 4 | 미생성 | - |
| Phase 2c 법령/보고서 | 8 | 미생성 | - |

### 7.2 Basel 메타데이터 실제 값

실제 생성된 `data/staging/metadata/` 파일 기반 수치이다.

| doc_id | collected_at | file_hash (앞 16자) | file_size_bytes |
|--------|-------------|:-------------------:|:--------------:|
| basel_d424 | 2026-03-15T10:26:17.906917+09:00 | `32afd37cade34f84` | 3,053,985 |
| basel_d457 | 2026-03-15T10:26:22.892623+09:00 | `4b8050428e00a093` | 1,345,132 |
| basel_d328 | 2026-03-15T10:26:27.665774+09:00 | `436ea488fcf9de2b` | 448,262 |
| basel_d295 | 2026-03-15T10:26:32.090434+09:00 | `b0b4108cf49fdafb` | 413,992 |

### 7.3 무결성 점검 항목

ingest 파이프라인(FileScanner → PDFProcessor → HybridChunker → Embedder → QdrantStore) 투입 전 아래 항목을 반드시 확인해야 한다.

| 점검 항목 | 확인 방법 | 현재 상태 |
|---------|---------|---------|
| PDF 파일 손상 여부 | `python -c "import fitz; fitz.open('파일경로.pdf')"` | 미확인 |
| 메타데이터 필수 필드 완전성 | `required_fields` 체크 (부록 B 스키마) | Basel 4건 완료, 나머지 미생성 |
| 파일명-메타데이터 일치 여부 | doc_id와 실제 파일명 매핑 확인 | 미확인 |
| 중복 파일 (raw_pdfs vs collection) | Basel PDF 2개 경로 존재 — 정본 확인 필요 | 주의 필요 |
| 인코딩 (한글 파일명) | `pathlib.Path` 처리 또는 `os.fsencode()` 검증 | 미확인 |
| 파일 최소 크기 | 1 MB 미만은 파싱 실패 가능성 점검 (`du -sh`) | 미확인 (d328 448 KB — 확인 필요) |

> d328(FRTB, 448 KB)은 1 MB 미만이므로 파싱 전 파일 내용의 실질적 완전성을 별도 확인해야 한다.

---

## 8. 후속 조치 체크리스트

### 즉시 조치 (이번 주 내)

- [ ] law.go.kr에 공인 IP `<SERVER_IP>` 등록 (P0)
- [x] `config/collection_config.yaml` — d272 → bcbs238 수정 완료 (2026-03-15)
- [x] `scripts/collectors/intl_downloader.py` — d272 URL 수정 완료 (2026-03-15)
- [ ] BIS bcbs238 (LCR) 재수집 실행 및 메타데이터 생성 확인
- [x] FATF URL 업데이트 — `/content/fatf-gafi/` 경로 및 직접 PDF 링크 반영 완료 (2026-03-15)
- [ ] FATF 40 Recommendations (2025 Final) 브라우저 수동 다운로드
- [ ] FATF Methodology 브라우저 수동 다운로드
- [ ] FATF 파일 2건 메타데이터 수동 생성 (부록 B 스키마 사용)

### 단기 조치 (2주 이내)

- [ ] Phase 1 법령 API 재실행 (IP 등록 후) — 11건
- [ ] Phase 2 행정규칙 API 재실행 — 14건
- [ ] Phase 2a, 2c PDF 메타데이터 일괄 생성 스크립트 작성 및 실행 (12건)
- [ ] `data/raw_pdfs/Phase3_Basel/` 중복 파일 정리 (정본: `data/collection/international/basel/`)
- [ ] 디렉토리 구조 정규화 (`data/raw_pdfs/Phase 2a/`, `Phase 2c/` → 계획 경로로 이동)
- [ ] 수집된 전체 PDF 무결성 검증 — 손상 파일 스크리닝
- [ ] BIS d457 최신 번호 유효성 재확인 (표지 날짜 확인)
- [ ] d328 (448 KB) 파일 파싱 실패 여부 사전 검증

### 중기 조치 (Phase 2b — 별도 계획)

- [ ] 금감원 검사업무 안내서 스크래핑 (`scripts/scrape_fss.py`) 개발 및 실행
- [ ] K-IFRS 라이선스 법무 검토 완료 후 수집 여부 결정 (13건)
- [ ] 주간 배치 cron 설정 (`0 2 * * 0`)
- [ ] 전체 수집 완료 검증 및 통계 리포트 생성

---

## 부록 A. 디렉토리 구조

### A.1 현재 실제 구조

```
data/
├── collection/
│   └── international/
│       ├── aml_fatf/
│       │   └── README_FATF_DOWNLOAD.md         [수동 다운로드 안내]
│       ├── basel/
│       │   ├── basel_d295.meta.json
│       │   ├── basel_d295.pdf                  [413,992 B]
│       │   ├── basel_d328.meta.json
│       │   ├── basel_d328.pdf                  [448,262 B]
│       │   ├── basel_d424.meta.json
│       │   ├── basel_d424.pdf                  [3,053,985 B]
│       │   ├── basel_d457.meta.json
│       │   └── basel_d457.pdf                  [1,345,132 B]
│       └── k_ifrs/
│           └── README_DOWNLOAD_GUIDE.md        [K-IFRS 다운로드 안내]
├── raw_pdfs/
│   ├── Phase 2a/
│   │   ├── 금융지주회사감독규정(금융위원회고시)(제2025-26호)(20251001).pdf    [739 KB]
│   │   ├── 금융지주회사감독규정시행세칙(금융감독원세칙)(20250516).pdf         [11 MB]
│   │   ├── 은행업감독규정 (금융위원회고시)(제2026-1호)(20260102).pdf          [2.8 MB]
│   │   └── 은행업감독업무시행세칙(금융감독원세칙)(20260309).pdf               [9.9 MB]
│   ├── Phase 2c/
│   │   ├── 금융안정보고서(2023년 12월).pdf
│   │   ├── 금융안정보고서(2023년 6월).pdf
│   │   ├── 금융안정보고서(2024년 12월).pdf
│   │   ├── 금융안정보고서(2024년 6월).pdf
│   │   ├── 금융안정보고서(2025년 12월).pdf                                   [7.0 MB]
│   │   ├── 금융안정보고서(2025년 6월).pdf
│   │   ├── 자본시장과 금융투자업에 관한 법률 시행령(대통령령)(제35994호)(20260102).pdf  [3.1 MB]
│   │   └── 전자금융감독규정(금융위원회고시)(제2026-7호)(20260213).pdf          [1.7 MB]
│   ├── Phase3_Basel/                           [중복 사본, 정리 예정]
│   │   ├── basel_d295.pdf
│   │   ├── basel_d328.pdf
│   │   ├── basel_d424.pdf
│   │   └── basel_d457.pdf
│   └── test_financial_doc.pdf
└── staging/
    └── metadata/
        ├── basel_d295.json
        ├── basel_d328.json
        ├── basel_d424.json
        └── basel_d457.json
```

### A.2 목표 정규화 구조 (수집 완료 후 기대 상태)

```
data/
├── collection/
│   ├── law_api/
│   │   ├── raw_xml/                [예정: 11건 XML — Phase 1 재실행 후]
│   │   └── parsed/                 [예정]
│   ├── fss_crawl/
│   │   ├── raw_xml/                [예정: 14건 XML — Phase 2 재실행 후]
│   │   └── parsed/                 [예정]
│   └── international/
│       ├── aml_fatf/
│       │   ├── fatf_40_recommendations.pdf    [수동 다운로드 필요]
│       │   └── fatf_methodology.pdf           [수동 다운로드 필요]
│       ├── basel/
│       │   ├── basel_d295.pdf      [완료]
│       │   ├── basel_d295.meta.json
│       │   ├── basel_d328.pdf      [완료]
│       │   ├── basel_d328.meta.json
│       │   ├── basel_d424.pdf      [완료]
│       │   ├── basel_d424.meta.json
│       │   ├── basel_d457.pdf      [완료]
│       │   ├── basel_d457.meta.json
│       │   ├── basel_bcbs238.pdf   [예정: d272 수정 후 재수집]
│       │   └── basel_bcbs238.meta.json
│       └── k_ifrs/                 [보류: 라이선스 검토 중, 13건]
├── raw_pdfs/
│   ├── 감독규정/                   [이동 예정: Phase 2a 4건]
│   ├── 법령_보고서/                [이동 예정: Phase 2c 8건]
│   └── (Phase3_Basel/ 삭제 예정)
├── staging/
│   └── metadata/                   [Basel 4건 완료, 나머지 생성 예정]
└── processed/                      [미시작 — ingest 파이프라인 투입 후 생성]
    ├── chunks/
    └── embeddings/
```

---

## 부록 B. 메타데이터 스키마

### B.1 필수 필드 정의

`config/collection_config.yaml`의 `metadata_schema.required_fields` 기반.

| 필드명 | 타입 | 설명 | 예시 값 |
|--------|------|------|---------|
| `doc_id` | string | 고유 식별자 (파일명 기반 생성 권장) | `banking_supervisory_reg_20260102` |
| `domain` | string | 5개 도메인 중 하나 | `banking_soundness` |
| `title` | string | 법령/규정 공식 명칭 | `은행업감독규정` |
| `tier` | string | 법령 계층 (B.3 허용값 참조) | `supervisory_regulation` |
| `source_type` | string | 수집 방법 | `manual` |
| `source_url` | string | 원본 URL 또는 출처 | `https://law.go.kr/...` |
| `collected_at` | string | 수집 일시 (ISO 8601 + KST) | `2026-03-15T10:26:17+09:00` |
| `version_date` | string | 법령 시행일 또는 공포일 | `2026-01-02` |

### B.2 선택 필드 정의

| 필드명 | 타입 | 설명 | 예시 값 |
|--------|------|------|---------|
| `ministry` | string | 소관 부처 | `금융위원회` |
| `file_hash` | string | SHA256 앞 16자 | `32afd37cade34f84` |
| `file_size_bytes` | integer | 파일 크기 (바이트) | `3053985` |
| `file_path` | string | 프로젝트 루트 기준 상대 경로 | `data/collection/international/basel/basel_d424.pdf` |
| `organization` | string | 발행 기관 | `BIS` |
| `license` | string | 이용 라이선스 코드 | `PUBLIC-KR` / `BIS` / `RESTRICTED` |

### B.3 tier 허용값 목록

| 값 | 의미 | 해당 법령 계층 |
|----|------|-------------|
| `law` | 법률 | Tier 1 |
| `enforcement_decree` | 시행령 | Tier 2 |
| `enforcement_rule` | 시행규칙 | Tier 3 |
| `supervisory_regulation` | 감독규정 | Tier 4 |
| `detailed_rule` | 세칙 | Tier 5 |
| `notice` | 고시 / 지침 / 모범규준 | Tier 6 |
| `international_standard` | 국제기준 (BIS, FATF 등) | - |
| `report` | 보고서 (한국은행 금융안정보고서 등) | - |

### B.4 Phase 2a 메타데이터 생성 예시 (JSON)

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
  "file_size_bytes": 2936832,
  "file_path": "data/raw_pdfs/Phase 2a/은행업감독규정 (금융위원회고시)(제2026-1호)(20260102).pdf",
  "license": "PUBLIC-KR"
}
```

### B.5 domain 허용값 목록

| 값 | 표시명 |
|----|-------|
| `banking_soundness` | 은행 건전성 |
| `capital_adequacy` | 자본적정성 |
| `electronic_finance` | 전자금융 |
| `accounting_standards` | 회계기준 (K-IFRS) |
| `aml_cft` | 자금세탁방지 (AML/CFT) |
