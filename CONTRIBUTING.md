# 기여 가이드

## 1. 환경 요구사항

이 프로젝트는 아래 환경을 전제로 한다.

- **하드웨어**: NVIDIA DGX Spark (GB10 Grace Blackwell, ARM64/aarch64, 128GB 통합 메모리)
- **OS**: DGX OS (Ubuntu 24.04 기반)
- **Python**: 3.12 이상
- **런타임**: Docker / Docker Compose (GPU 서비스 격리)
- **아키텍처**: ARM64(aarch64) — x86_64 전용 패키지 사용 금지

개발 의존성 설치:

```bash
pip install -r requirements-dev.txt
pre-commit install
```

## 2. 린터 실행 방법

코드 품질 도구로 [Ruff](https://docs.astral.sh/ruff/)를 사용한다.

```bash
# 린트 검사 (오류 목록 출력)
uvx ruff check .

# 린트 검사 + 자동 수정
uvx ruff check --fix .

# 코드 포맷
uvx ruff format .
```

PR 제출 전 위 명령이 모두 통과해야 한다. `pre-commit install` 후에는 커밋 시 자동으로 실행된다.

## 3. 문서 인덱싱 방법

PDF 파일은 저작권 문제로 저장소에 포함되지 않는다. 직접 준비 후 아래 절차를 따른다.

```bash
# 1. PDF를 지정 디렉토리에 배치
cp /path/to/pdfs/*.pdf data/raw_pdfs/

# 2. Docker 서비스 기동 (최초 인덱싱 전 필수)
./run.sh start

# 3. 전체 인덱싱 실행
./run.sh ingest --pdf-dir data/raw_pdfs --force

# 4. 증분 인덱싱 (변경/추가 파일만 처리)
./run.sh ingest --pdf-dir data/raw_pdfs
```

한국 법령은 [국가법령정보센터](https://www.law.go.kr/), 바젤 기준서는 [BIS](https://www.bis.org/)에서 다운로드할 수 있다.
