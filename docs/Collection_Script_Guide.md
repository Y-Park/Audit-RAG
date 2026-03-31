# 금융규제 문서 수집 스크립트 실행 가이드

## 사전 준비 (최초 1회)

### 1. 환경변수 설정

```bash
cd <PROJECT_ROOT>

# .env 파일 생성 (이미 있으면 확인만)
cat config/.env
# 내용:
#   LAW_API_OC=<YOUR_API_OC>
#   PROJECT_ROOT=<PROJECT_ROOT>
#   LOG_LEVEL=INFO
#   MAX_CONCURRENT_REQUESTS=3
```

### 2. 가상환경 + 패키지 설치

```bash
cd <PROJECT_ROOT>

# 가상환경 생성 (최초 1회)
python3 -m venv .venv
source .venv/bin/activate

# 의존성 설치
pip install pyyaml requests python-dotenv
```

### 3. 국가법령정보센터 Open API IP 등록 ⚠️ 중요

법령 API는 **서버 IP를 등록해야** 호출 가능합니다.

```bash
# DGX Spark 서버의 공인 IP 확인
curl -s ifconfig.me
```

확인된 IP를 **https://open.law.go.kr** → 로그인 → **마이페이지** → **서버 IP 등록**에 추가하세요.

---

## 스크립트별 실행 방법

### Phase 1: 법령 API 수집 (법률/시행령/시행규칙)

```bash
cd <PROJECT_ROOT>
source .venv/bin/activate

# 테스트 실행 (실제 다운로드 없이 대상 확인)
python scripts/collectors/law_api_collector.py \
  --config config/collection_config.yaml \
  --dry-run

# 전체 도메인 수집
python scripts/collectors/law_api_collector.py \
  --config config/collection_config.yaml

# 특정 도메인만 수집
python scripts/collectors/law_api_collector.py \
  --config config/collection_config.yaml \
  --domain banking_soundness

# 사용 가능한 도메인:
#   banking_soundness    — 은행건전성 (은행법, 금융산업구조법 등)
#   capital_adequacy     — 자본적정성 (금융회사지배구조법 등)
#   electronic_finance   — 전자금융 (전자금융거래법 등)
#   accounting_kifrs     — 회계/K-IFRS (외감법, 공인회계사법 등)
#   aml_cft              — 자금세탁방지 (특정금융정보법 등)
```

수집 결과:
- XML: `data/collection/law_api/raw_xml/`
- 텍스트: `data/collection/law_api/parsed/`
- 메타데이터: `data/staging/metadata/`

---

### Phase 2: 행정규칙 API 수집 (감독규정/세칙/고시)

```bash
cd <PROJECT_ROOT>
source .venv/bin/activate

# 테스트 실행
python scripts/collectors/fss_crawler.py \
  --config config/collection_config.yaml \
  --dry-run

# 전체 수집
python scripts/collectors/fss_crawler.py \
  --config config/collection_config.yaml

# 특정 도메인만
python scripts/collectors/fss_crawler.py \
  --config config/collection_config.yaml \
  --domain electronic_finance
```

수집 결과:
- XML: `data/collection/fss_crawl/raw_xml/`
- 텍스트: `data/collection/fss_crawl/parsed/`
- 메타데이터: `data/staging/metadata/`

> 행정규칙은 국가법령정보센터 Open API (`target=admrul`)를 통해 수집합니다. 법령 API와 동일한 OC 키를 사용합니다.

---

### Phase 3: 국제기준 PDF 다운로드 (Basel III / FATF)

```bash
cd <PROJECT_ROOT>
source .venv/bin/activate

# 다운로드 대상 목록 확인
python scripts/collectors/intl_downloader.py \
  --config config/collection_config.yaml \
  --list

# 전체 다운로드
python scripts/collectors/intl_downloader.py \
  --config config/collection_config.yaml

# 소스별 다운로드
python scripts/collectors/intl_downloader.py \
  --config config/collection_config.yaml \
  --source basel    # 바젤III PDF만

python scripts/collectors/intl_downloader.py \
  --config config/collection_config.yaml \
  --source fatf     # FATF PDF만
```

수집 결과:
- Basel PDF: `data/collection/international/basel/` (자동 다운로드)
- FATF PDF: `data/collection/international/aml_fatf/` (수동 다운로드 필요)
- K-IFRS: `data/collection/international/k_ifrs/` (수동 다운로드 필요)

> **FATF**: fatf-gafi.org는 WAF(웹 방화벽)로 자동 다운로드가 차단(HTTP 403)됩니다. 스크립트 실행 시 `data/collection/international/aml_fatf/README_FATF_DOWNLOAD.md`에 수동 다운로드 안내가 생성됩니다.
>
> **K-IFRS**: KASB 사이트가 로그인 필요하여 수동 다운로드합니다. 스크립트 실행 시 `data/collection/international/k_ifrs/README_DOWNLOAD_GUIDE.md`에 다운로드 안내가 생성됩니다.

---

## 배치 오케스트레이션 (전체 파이프라인)

### 전체 수집 한 번에 실행

```bash
cd <PROJECT_ROOT>

# 실행 권한 부여 (최초 1회)
chmod +x scripts/batch/run_collection.sh

# 전체 수집 (Phase 1→2→3 순차 실행)
./scripts/batch/run_collection.sh

# Phase별 개별 실행
./scripts/batch/run_collection.sh --phase 1    # 법령 API만
./scripts/batch/run_collection.sh --phase 2    # 금감원만
./scripts/batch/run_collection.sh --phase 3    # 국제기준만

# 테스트 실행
./scripts/batch/run_collection.sh --dry-run

# 변경분만 수집 (주간 배치용)
./scripts/batch/run_collection.sh --update-only
```

### crontab 등록 (주간 자동 수집)

```bash
crontab -e
# 아래 라인 추가 (매주 일요일 새벽 2시):
0 2 * * 0 <PROJECT_ROOT>/scripts/batch/run_collection.sh --update-only >> <PROJECT_ROOT>/logs/batch/cron.log 2>&1
```

---

## 실행 순서 권장

| 순서 | 작업 | 비고 |
|------|------|------|
| 1 | open.law.go.kr에 서버 IP 등록 | API 호출 전 필수 |
| 2 | `--dry-run`으로 전체 테스트 | 네트워크/설정 확인 |
| 3 | Phase 3 (국제기준) 먼저 실행 | IP 등록 불필요, 바로 가능 |
| 4 | Phase 1 (법령 API) 실행 | IP 등록 후 |
| 5 | Phase 2 (행정규칙) 실행 | API 기반, IP 등록 필요 |
| 6 | K-IFRS 수동 다운로드 | kasb.or.kr에서 직접 |

---

## 로그 확인

```bash
# 배치 로그
ls -lt logs/batch/

# 최근 로그 확인
tail -100 logs/batch/batch_*.log

# 수집 리포트 (JSON)
cat logs/batch/collection_report_*.json | python3 -m json.tool
```

---

## 트러블슈팅

**"사용자 정보 검증에 실패" 에러**
→ open.law.go.kr에 DGX Spark의 공인 IP가 등록되어 있는지 확인

**행정규칙 API 응답 없음**
→ 법령 API와 동일하게 open.law.go.kr에 서버 IP가 등록되어 있는지 확인하세요.

**BIS PDF 다운로드 실패**
→ DGX에서 `curl -I https://www.bis.org` 으로 접속 가능 여부 확인. 방화벽 이슈일 수 있습니다.

**패키지 import 에러**
→ `source .venv/bin/activate` 후 `pip install -r requirements.txt` 재실행
