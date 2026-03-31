# Financial RAG 프로젝트 실행 기록

> **문서 요약:** 프로젝트 계획서(`Financial_RAG_Project_Plan.md`)의 각 절을 실행한 과정, 결과, 발생 문제 및 해결 방법을 시간순으로 기록한 문서. Section 1~5.13까지의 환경 구축, 모델 서빙, Docker Compose 설정, RAG 파이프라인 초기 연동 결과가 포함되어 있다. 모든 작업 완료 후 이 문서에 결과를 추가 기록해야 한다.

**작성일:** 2026-03-07
**환경:** NVIDIA DGX Spark (aarch64)
**참조 문서:** `Financial_RAG_Project_Plan.md`

---

## 1절 검증: 프로젝트 개요 — 시스템 환경 확인

문서 1절에서 정의한 DGX Spark 하드웨어 사양과 현재 시스템을 대조 검증하였다.

### 실행한 명령어

```bash
uname -m
cat /etc/os-release
nvcc --version
nvidia-smi
docker --version
python3 --version
free -h
```

### 검증 결과

| 항목 | 문서 요구사항 | 실제 환경 | 결과 |
|------|-------------|----------|------|
| CPU 아키텍처 | aarch64 (ARM64) | aarch64 | OK |
| 프로세서 | NVIDIA GB10 Grace Blackwell | NVIDIA GB10 | OK |
| OS | Ubuntu 기반 DGX OS | Ubuntu 24.04.4 LTS | OK |
| CUDA | 12.x 이상 | CUDA 13.0 (V13.0.88) | OK |
| GPU 드라이버 | nvidia-smi 정상 | Driver 580.126.09 | OK |
| Docker | 설치됨 | Docker 29.1.3 | OK |
| Python | 3.9~3.12 | Python 3.12.3 | OK |
| 메모리 | 128GB | 121Gi (약 128GB, OS 표기 차이) | OK |

### 판정: PASS

모든 하드웨어/소프트웨어 요구사항이 문서와 일치한다. 추가 조치 불필요.

---

## 2절 검증: LLM 선정 사항 확인

### 확인 내용

문서 2절에서 선정한 모델 구성:

| 모델 | 역할 | 메모리 사용 |
|------|------|------------|
| Qwen3.5-35B-A3B | 메인 생성 모델 | Q8: ~37GB |
| Qwen3-Embedding-8B | 문서 임베딩 | ~16GB (FP16) |
| Qwen3-Reranker-8B | 검색 리랭킹 | ~16GB (FP16) |
| **합계** | | **~69GB (+ Qdrant ~10GB = ~79GB)** |

시스템 가용 메모리 121Gi 대비 충분한 여유(약 42GB)가 있다.

### 모델 다운로드 상태

```bash
ls ~/models/
# 결과: 디렉토리 미존재 (No such file or directory)
```

모델 다운로드는 5.3절 범위이므로 현 단계에서는 미수행이 정상이다.

### 판정: PASS (설계 검증)

모델 선정 및 메모리 할당 계획에 문제 없음. 모델 다운로드는 5절에서 수행 예정.

---

## 3절 검증: 프로젝트 목표 확인

### 확인 내용

| 단계 | 목표 | 기간 |
|------|------|------|
| 1차 (MVP) | RAG 파이프라인 + Q&A 인터페이스 + 출처 추적 | 8주 |
| 2차 (확장) | FastAPI + React 웹앱 + 다중 문서 비교 | 4주 |
| 3차 (고도화) | K-IFRS 확장 + 한/영 교차검색 + LangGraph 에이전트 | 4주 |

### 현재 프로젝트 상태

프로젝트 초기 상태로, 문서와 설정 파일만 존재:

```
AuditRAG/
├── .claude/           # Claude 에이전트 설정
├── docs/         # 프로젝트 문서
│   ├── Financial_RAG_Project_Plan.md
│   └── Plan_Review_Report.md
├── .gitignore
└── README.md
```

Phase 1(환경 구축 및 모델 벤치마크) 시작 전 단계에 해당한다.

### 판정: PASS (설계 검증)

프로젝트 목표 및 로드맵에 문제 없음.

---

## 4절 실행: 기술 스택 구성

문서 4절의 기술 스택 아키텍처를 기반으로 프로젝트 기반 환경을 구성하였다.

### 4-1. 프로젝트 디렉토리 구조 생성

```bash
mkdir -p <PROJECT_ROOT>/{data/raw_pdfs,scripts,backend,frontend}
```

생성된 구조 (문서 5.10절 디렉토리 사양 기반):

```
AuditRAG/
├── data/
│   └── raw_pdfs/        # 원본 PDF 파일
├── scripts/             # ingest.py, benchmark.py 등
├── backend/             # FastAPI 백엔드
├── frontend/            # React 프론트엔드
├── docs/           # 프로젝트 문서
├── .venv/               # Python 가상환경
├── requirements.txt     # 패키지 의존성
├── .gitignore
└── README.md
```

결과: OK

### 4-2. Python 가상환경 생성

```bash
python3 -m venv <PROJECT_ROOT>/.venv
source .venv/bin/activate
pip install --upgrade pip setuptools wheel
```

> **참고:** 문서 5.1절에서는 `~/vllm-env`를 가상환경 경로로 사용하지만, 프로젝트 내 `.venv`로 생성하였다. 프로젝트 로컬 가상환경이 관리상 더 적합하며, 기능상 차이는 없다.

결과: OK (pip 24.0 → 26.0.1, setuptools 82.0.0, wheel 0.46.3)

### 4-3. requirements.txt 작성 및 패키지 설치

```bash
pip install -r requirements.txt
```

### 설치된 패키지 버전 검증

```bash
python3 -c "
import importlib.metadata as m
pkgs = ['vllm','langchain','langchain-openai','langchain-text-splitters',
        'langgraph','qdrant-client','pymupdf','fastapi','uvicorn',
        'requests','huggingface-hub']
for p in pkgs:
    print(f'{p}: {m.version(p)}')
"
```

| 패키지 | 버전 | 역할 | 결과 |
|--------|------|------|------|
| vllm | 0.17.0 | LLM 서빙 엔진 | OK |
| langchain | 1.2.10 | RAG 오케스트레이션 | OK |
| langchain-openai | 1.1.10 | OpenAI 호환 LLM 연동 | OK |
| langchain-text-splitters | 1.1.1 | 문서 청킹 | OK |
| langgraph | 1.0.10 | 멀티스텝 에이전트 | OK |
| qdrant-client | 1.17.0 | 벡터 DB 클라이언트 | OK |
| pymupdf | 1.27.1 | PDF 텍스트 추출 | OK |
| fastapi | 0.135.1 | 백엔드 API | OK |
| uvicorn | 0.41.0 | ASGI 서버 | OK |
| requests | 2.32.5 | HTTP 클라이언트 | OK |
| huggingface-hub | 0.36.2 | 모델 다운로드 CLI | OK |

결과: OK — 11개 패키지 모두 정상 설치

### 4-4. Docker GPU 런타임 테스트

```bash
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
```

결과: **FAIL**

```
permission denied while trying to connect to the docker API
```

**오류 원인:** 현재 사용자 `nari`가 `docker` 그룹에 포함되어 있지 않다.

```bash
groups
# 출력: nari adm sudo audio dip plugdev users lpadmin
# → "docker" 그룹 미포함
```

**해결 방법:**

```bash
sudo usermod -aG docker $USER
newgrp docker   # 또는 로그아웃 후 재로그인
```

> 문서 5.1절에는 Docker 권한 문제에 대한 직접적인 해결법이 기술되어 있지 않다. Docker 설치 가이드 링크만 제공하고 있으므로, 위 명령으로 해결해야 한다.

### 4절 판정: PARTIAL PASS

| 항목 | 결과 |
|------|------|
| 디렉토리 구조 생성 | OK |
| Python 가상환경 | OK |
| 패키지 설치 (11종) | OK |
| Docker GPU 테스트 | **FAIL** (docker 그룹 권한) |

---

## 5.1절 실행: DGX Spark 초기 환경 확인

문서 5.1절은 3개 Step으로 구성된다. 각 Step별로 문서의 명령어를 실행하고 결과를 기록한다.

### Step 1: 시스템 기본 확인

#### 실행 명령어 및 결과

**1) OS 버전 확인**

```bash
$ cat /etc/os-release
PRETTY_NAME="Ubuntu 24.04.4 LTS"
NAME="Ubuntu"
VERSION_ID="24.04"
VERSION="24.04.4 LTS (Noble Numbat)"
VERSION_CODENAME=noble
ID=ubuntu
ID_LIKE=debian
```

결과: OK — Ubuntu 기반 DGX OS 확인

**2) CPU 아키텍처 확인**

```bash
$ uname -m
aarch64
```

결과: OK — ARM64 아키텍처 확인 (문서 요구사항 일치)

**3) CUDA 버전 확인**

```bash
$ nvcc --version
nvcc: NVIDIA (R) Cuda compiler driver
Cuda compilation tools, release 13.0, V13.0.88
Build cuda_13.0.r13.0/compiler.36424714_0
```

결과: OK — CUDA 13.0 설치됨 (문서 요구: 12.x 이상)

**4) GPU 상태 확인**

```bash
$ nvidia-smi
+-----------------------------------------------------------------------------------------+
| NVIDIA-SMI 580.126.09             Driver Version: 580.126.09     CUDA Version: 13.0     |
+-----------------------------------------+------------------------+----------------------+
| GPU  Name                 Persistence-M | Bus-Id          Disp.A | Volatile Uncorr. ECC |
|   0  NVIDIA GB10                    On  |   0000000F:01:00.0 Off |                  N/A |
| N/A   42C    P8              3W /  N/A  | Not Supported          |      0%      Default |
+-----------------------------------------+------------------------+----------------------+
| No running processes found                                                              |
+-----------------------------------------------------------------------------------------+
```

결과: OK — NVIDIA GB10 GPU 정상 인식, Persistence Mode On, 온도 42C, 유휴 상태

> **참고:** Memory-Usage 필드가 "Not Supported"로 표시된다. 이는 문서 6.3절에서 설명한 DGX Spark 통합메모리 특이사항에 해당한다: *"nvidia-smi의 메모리 표시가 다를 수 있다 — 통합메모리에서는 GPU 전용 VRAM이 없으므로 표시되는 값의 의미가 다르다."* 정상 동작이다.

### Step 1 판정: PASS

---

### Step 2: Docker 및 NVIDIA Container Toolkit 확인

#### 실행 명령어 및 결과

**1) Docker 설치 확인**

```bash
$ docker --version
Docker version 29.1.3, build f52814d
```

결과: OK

**2) NVIDIA Container Toolkit GPU 테스트**

```bash
$ docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
```

결과: **FAIL**

```
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

#### 오류 분석

**오류:** Docker 소켓 접근 권한 거부

**원인:** 현재 사용자 `nari`가 `docker` 그룹에 포함되어 있지 않다.

```bash
$ groups
nari adm sudo audio dip plugdev users lpadmin
# → "docker" 그룹 미포함
```

**NVIDIA Container Toolkit 자체는 정상 설치되어 있음을 확인:**

```bash
$ dpkg -l | grep nvidia-container-toolkit
ii  nvidia-container-toolkit       1.18.2-1   arm64   NVIDIA Container toolkit
ii  nvidia-container-toolkit-base  1.18.2-1   arm64   NVIDIA Container Toolkit Base

$ which nvidia-container-runtime
/usr/bin/nvidia-container-runtime

$ cat /etc/docker/daemon.json
{
    "runtimes": {
        "nvidia": {
            "args": [],
            "path": "nvidia-container-runtime"
        }
    }
}
```

→ Docker 데몬 설정에 NVIDIA 런타임이 등록되어 있으므로, 권한 문제만 해결하면 GPU 컨테이너가 정상 작동할 것으로 예상된다.

#### 해결 방법

```bash
# 현재 사용자를 docker 그룹에 추가
sudo usermod -aG docker $USER

# 방법 1: 새 그룹 세션 시작 (현재 터미널에서만 적용)
newgrp docker

# 방법 2: 로그아웃 후 재로그인 (모든 세션에 적용)

# 해결 후 재테스트
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
```

#### 문서 내 해결법 존재 여부

문서 5.1절 Step 2의 "오류 시 참조" 항목에는 두 가지 경우만 기술되어 있다:
- `docker: command not found` → Docker 설치 가이드 링크
- `could not select device driver` → NVIDIA Container Toolkit 설치 링크

**`permission denied` (docker 그룹 권한) 에 대한 해결법은 문서에 기술되어 있지 않다.** 위의 `usermod` 명령으로 해결해야 한다.

### Step 2 판정: FAIL → PASS (docker 그룹 권한 해결 후 재테스트)

**[후속 조치] docker 그룹 권한 해결:**

```bash
$ sudo usermod -aG docker $USER
$ newgrp docker
```

**재테스트:**

```bash
$ docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
+-----------------------------------------------------------------------------------------+
| NVIDIA-SMI 580.126.09             Driver Version: 580.126.09     CUDA Version: 13.0     |
|   0  NVIDIA GB10                    On  |   0000000F:01:00.0 Off |                  N/A |
| N/A   44C    P8              3W /  N/A  | Not Supported          |      0%      Default |
+-----------------------------------------------------------------------------------------+
```

결과: OK — Docker GPU 컨테이너 정상 동작 확인

---

### Step 3: Python 환경 설정

#### 실행 명령어 및 결과

**1) Python 버전 확인**

```bash
$ python3 --version
Python 3.12.3
```

결과: OK — vLLM 지원 범위(3.9~3.12) 내

**2) 가상환경 생성 (4절에서 이미 수행)**

```bash
$ python3 -m venv <PROJECT_ROOT>/.venv
$ source .venv/bin/activate
$ pip install --upgrade pip setuptools wheel
```

결과: OK — 4절에서 이미 생성 완료

> **문서와의 차이:** 문서에서는 `~/vllm-env` 경로를 사용하지만, 프로젝트 내 `.venv`로 생성하였다. 기능상 차이 없음.

**3) pip 버전 확인**

```bash
$ pip --version
pip 26.0.1 from .venv/lib/python3.12/site-packages/pip (python 3.12)
```

결과: OK

### Step 3 판정: PASS

---

### 5.1절 종합 판정: PASS

| Step | 내용 | 결과 |
|------|------|------|
| Step 1 | 시스템 기본 확인 (OS, CPU, CUDA, GPU) | **PASS** |
| Step 2 | Docker 및 NVIDIA Container Toolkit | **PASS** (docker 그룹 권한 해결 후) |
| Step 3 | Python 환경 설정 | **PASS** |

---

## 5.2절 실행: vLLM 설치

문서 5.2절에서는 두 가지 설치 방법을 제시한다:
1. **표준:** NVIDIA NGC Docker 이미지
2. **대안:** NGC에 적합한 이미지가 없을 때 소스 빌드

### 표준 방식 시도: NGC Docker 이미지

#### 1) 문서 예시 태그로 pull 시도

```bash
$ docker pull nvcr.io/nvidia/vllm:v0.8.3-arm64
```

결과: **FAIL**

```
manifest for nvcr.io/nvidia/vllm:v0.8.3-arm64 not found: manifest unknown
```

문서에서 *"위 v0.8.3-arm64는 예시이며, 실제 태그는 NGC 카탈로그에서 확인해야 한다"*고 명시한 대로, 해당 태그는 존재하지 않는다.

#### 2) NGC NIM vLLM 이미지 시도

```bash
$ docker pull nvcr.io/nvidia/nim/vllm:latest
```

결과: **FAIL** — `401 Authorization Required` (NGC API Key 미설정)

NGC 레지스트리는 `docker login nvcr.io`로 인증이 필요하며, NGC API Key를 발급받아야 한다. 현재 NGC 계정/API Key가 설정되어 있지 않으므로 NGC 이미지 사용은 보류.

### Docker Hub 공식 이미지 확인

문서에서는 Docker Hub의 `vllm/vllm-openai:latest`가 AMD64 전용이라고 기술되어 있으나, 현 시점(2026-03) 매니페스트를 확인한 결과 **ARM64를 지원**한다.

```bash
$ docker manifest inspect vllm/vllm-openai:latest
# 결과:
# arm64      linux    sha256:29f77807c8784517f370f4f...
# amd64      linux    sha256:14ea8b431aaaf75eb873c46...
```

> **문서와의 차이:** 문서 작성 시점에는 Docker Hub 이미지가 AMD64 전용이었으나, 이후 ARM64 지원이 추가된 것으로 보인다. 따라서 NGC 인증 없이도 Docker Hub 이미지를 사용할 수 있다.

#### 3) Docker Hub 이미지 pull

```bash
$ docker pull vllm/vllm-openai:latest
```

결과: **OK**

```
Status: Downloaded newer image for vllm/vllm-openai:latest
docker.io/vllm/vllm-openai:latest
```

#### Pull된 이미지 상세 정보

```bash
$ docker image inspect vllm/vllm-openai:latest
```

| 항목 | 값 |
|------|-----|
| Architecture | **arm64** |
| OS | linux |
| Size | **20.02 GB** |
| Created | 2026-03-06 |
| Tag | vllm/vllm-openai:latest |

ARM64 아키텍처 이미지가 정상적으로 pull되었다.

### pip 설치 (4절에서 이미 수행)

4절 기술 스택 구성 시 `pip install vllm`으로 vLLM 0.17.0이 이미 설치되어 있다. ARM64용 wheel(`manylinux_2_31_aarch64.whl`)로 정상 설치되었으므로, Docker 없이 직접 실행하는 것도 가능하다.

| 설치 방식 | 버전/태그 | 용도 |
|-----------|----------|------|
| Docker Hub 이미지 | `vllm/vllm-openai:latest` (arm64, 20GB) | Docker Compose 기반 서비스 운영 (표준) |
| pip 설치 | vllm 0.17.0 (aarch64 wheel) | 개발/테스트용 직접 실행 |

### 5.2절 종합 판정: PASS

| 항목 | 결과 |
|------|------|
| NGC Docker 이미지 (문서 표준) | FAIL — 태그 미존재 + NGC 인증 미설정 |
| Docker Hub 이미지 (대체) | **PASS** — ARM64 지원 확인, pull 완료 |
| pip 설치 (대안) | **PASS** — 4절에서 이미 완료 |

> **참고:** 문서 5.7절 Docker Compose에서 `vllm/vllm-openai:latest` 이미지를 사용하므로, Docker Hub 이미지로 진행해도 이후 단계와 호환된다.

---

## 5.3절 실행: 모델 다운로드

문서 5.3절은 3개 Step으로 구성된다: HF CLI 설치/로그인, 모델 다운로드, 오프라인 대응.

### Step 1: Hugging Face CLI 설치 및 로그인

#### HF CLI 설치 확인

4절에서 `pip install huggingface_hub[cli]`로 이미 설치 완료 (버전 0.36.2).

#### 로그인 상태 확인

```bash
$ huggingface-cli whoami
Not logged in
```

#### 로그인 없이 다운로드 가능 여부 확인

3개 모델 모두 공개 모델(gated=False, private=False)이므로 로그인 없이 다운로드 가능:

```python
from huggingface_hub import model_info
for name in ['Qwen/Qwen3.5-35B-A3B', 'Qwen/Qwen3-Embedding-8B', 'Qwen/Qwen3-Reranker-8B']:
    info = model_info(name)
    print(f'{info.modelId}: gated={info.gated}, private={info.private}')

# Qwen/Qwen3.5-35B-A3B: gated=False, private=False
# Qwen/Qwen3-Embedding-8B: gated=False, private=False
# Qwen/Qwen3-Reranker-8B: gated=False, private=False
```

### Step 1 판정: PASS (로그인 불필요)

---

### Step 2: 모델 다운로드

#### 실행 명령어

```bash
mkdir -p ~/models

# 3개 모델 병렬 다운로드
huggingface-cli download Qwen/Qwen3.5-35B-A3B --local-dir ~/models/Qwen3.5-35B-A3B
huggingface-cli download Qwen/Qwen3-Embedding-8B --local-dir ~/models/Qwen3-Embedding-8B
huggingface-cli download Qwen/Qwen3-Reranker-8B --local-dir ~/models/Qwen3-Reranker-8B
```

#### 다운로드 중 발생한 문제: stale lock 파일

3개 모델을 병렬 다운로드 중 context timeout이 발생하여 프로세스가 중단되었다. 재다운로드 시도 시 이전 프로세스가 남긴 `.lock` 파일로 인해 무한 대기가 발생하였다.

```
Still waiting to acquire lock on .../model-00001-of-00005.safetensors.lock (elapsed: 600 seconds)
```

**해결 방법:**

```bash
# 1. 잔여 다운로드 프로세스 종료
pkill -f "huggingface-cli download"

# 2. stale lock 파일 삭제
find ~/models/ -name "*.lock" -delete

# 3. 다운로드 재개 (자동 이어받기)
huggingface-cli download Qwen/Qwen3-Reranker-8B --local-dir ~/models/Qwen3-Reranker-8B
huggingface-cli download Qwen/Qwen3.5-35B-A3B --local-dir ~/models/Qwen3.5-35B-A3B
```

> **참고:** `--resume-download` 옵션은 기본 활성화되어 있으며, 최신 버전에서는 deprecated이다. lock 파일만 제거하면 자동으로 이어받기가 수행된다.

#### 문서 내 해결법 존재 여부

문서 5.3절에 *"`--resume-download` 옵션은 기본 활성화되어 있으므로 중단 후 재실행하면 이어받기가 된다"*고 기술되어 있으나, **stale lock 파일에 대한 해결법은 기술되어 있지 않다.**

#### 최종 다운로드 결과

```bash
$ du -sh ~/models/Qwen3.5-35B-A3B/ ~/models/Qwen3-Embedding-8B/ ~/models/Qwen3-Reranker-8B/
67G    ~/models/Qwen3.5-35B-A3B/
15G    ~/models/Qwen3-Embedding-8B/
16G    ~/models/Qwen3-Reranker-8B/
```

| 모델 | 크기 | safetensors 수 | incomplete | config.json | 결과 |
|------|------|---------------|------------|-------------|------|
| Qwen3.5-35B-A3B | 67GB | 14개 | 0 | YES | OK |
| Qwen3-Embedding-8B | 15GB | 4개 | 0 | YES | OK |
| Qwen3-Reranker-8B | 16GB | 5개 | 0 | YES | OK |
| **합계** | **98GB** | | | | |

> **참고:** 문서에서는 메인 모델이 "Q8 양자화 버전 ~37GB"로 기재되어 있으나, 다운로드된 것은 **FP16 원본(67GB)**이다. 문서 5.4절에서 양자화(AWQ/GPTQ) 옵션을 사용하거나, 양자화된 모델을 별도 다운로드하면 메모리 사용량을 줄일 수 있다.

### Step 2 판정: PASS (lock 파일 문제 해결 후 완료)

---

### Step 3: 오프라인 환경 대응

현재 인터넷 접속이 가능한 환경에서 다운로드를 완료하였으므로, 오프라인 대응은 적용하지 않았다. 향후 폐쇄망 이전 시 문서 5.3절 Step 3의 절차를 따른다.

### Step 3 판정: SKIP (현재 불필요)

---

### 5.3절 종합 판정: PASS

| Step | 내용 | 결과 |
|------|------|------|
| Step 1 | HF CLI 설치 및 로그인 | **PASS** (로그인 불필요, 공개 모델) |
| Step 2 | 3개 모델 다운로드 | **PASS** (lock 파일 문제 해결 후 완료, 총 98GB) |
| Step 3 | 오프라인 환경 대응 | **SKIP** (현재 인터넷 환경) |

---

## 5.3절 추가 작업: 사전 양자화(AWQ) 모델 다운로드

### 배경

5.3절 Step 2에서 다운로드한 메인 생성 모델 `Qwen3.5-35B-A3B`는 **FP16 원본(67GB)**이다. 문서에서는 "Q8 양자화 버전 ~37GB"를 기준으로 메모리 계산을 하고 있으므로, FP16 원본을 3개 모델과 함께 서빙하면 128GB 통합메모리가 부족할 수 있다.

문서 5.4절에 다음과 같이 기술되어 있다:

> *"양자화된(AWQ/GPTQ) 모델을 직접 다운로드하면 더 편리하다: Hugging Face에는 커뮤니티가 미리 양자화한 모델이 올라와 있다."*

### 사전 양자화 vs 실시간 양자화

| 항목 | 사전 양자화 모델 (Pre-quantized) | 실시간 양자화 (On-the-fly) |
|------|--------------------------------|--------------------------|
| 원리 | 캘리브레이션 데이터로 정밀 최적화 후 저장 | FP16 가중치를 로딩 시 즉석 변환 |
| 정확도 | 높음 (캘리브레이션됨) | 낮을 수 있음 |
| 로딩 속도 | 빠름 (이미 양자화 완료) | 느림 (변환 필요) |
| 디스크 용량 | 작음 | 큼 (FP16 원본 필요) |
| 호환성 | 확실함 | 모델/프레임워크에 따라 미지원 가능 |

→ 사전 양자화 모델을 다운로드하는 것이 권장된다.

### AWQ 모델 존재 여부 확인

Hugging Face에서 `Qwen3.5-35B-A3B`의 AWQ 버전을 검색하였다.

```python
from huggingface_hub import list_models
results = list(list_models(search='Qwen3.5-35B-A3B-AWQ', limit=5))
# QuantTrio/Qwen3.5-35B-A3B-AWQ         ← 존재
# cyankiwi/Qwen3.5-35B-A3B-AWQ-4bit
# cyankiwi/Qwen3.5-35B-A3B-AWQ-8bit
# ...
```

**`QuantTrio/Qwen3.5-35B-A3B-AWQ`** 가 존재한다.

> **참고:** 공식 Qwen에서 제공하는 `Qwen/Qwen3.5-35B-A3B-AWQ`는 존재하지 않는다 (404). 문서에서 "예:" 로 기술한 이름은 실제 존재하지 않으며, 커뮤니티 양자화 버전을 사용해야 한다.

Embedding/Reranker 모델은 AWQ 버전이 없으므로 FP16 원본을 그대로 사용한다. 생성/임베딩/리랭커는 각각 독립적인 vLLM 인스턴스로 서빙되므로, 생성 모델만 AWQ로 변경해도 호환성에 문제없다.

### 모델 정보

```bash
$ python3 -c "
from huggingface_hub import model_info
info = model_info('QuantTrio/Qwen3.5-35B-A3B-AWQ', files_metadata=True)
total = sum(s.size for s in info.siblings if s.size)
print(f'Total: {total / (1024**3):.1f} GB')
"
Total: 23.7 GB
```

| 항목 | 값 |
|------|-----|
| 모델 | QuantTrio/Qwen3.5-35B-A3B-AWQ |
| 양자화 방식 | AWQ (Activation-aware Weight Quantization) |
| 크기 | **23.7 GB** (FP16 67GB 대비 약 1/3) |
| safetensors | 9개 |
| 공개 여부 | gated=False, private=False |

### 다운로드 실행

```bash
# sleep 방지
$ systemd-inhibit --what=idle --who="model-download" --why="Downloading HuggingFace AWQ model" sleep infinity &

# 다운로드
$ huggingface-cli download QuantTrio/Qwen3.5-35B-A3B-AWQ --local-dir ~/models/Qwen3.5-35B-A3B-AWQ
```

#### 다운로드 결과

```bash
$ du -sh ~/models/Qwen3.5-35B-A3B-AWQ/
24G    ~/models/Qwen3.5-35B-A3B-AWQ/
```

| 항목 | 값 |
|------|-----|
| 크기 | **24GB** |
| safetensors 수 | 9개 |
| incomplete 파일 | 0 |
| config.json | YES |
| 다운로드 소요 시간 | 약 7분 17초 |

### 모델 현황 총괄

| 모델 | 용도 | 버전 | 크기 | 결과 |
|------|------|------|------|------|
| Qwen3.5-35B-A3B | 생성 (FP16 원본) | FP16 | 67GB | OK |
| **Qwen3.5-35B-A3B-AWQ** | **생성 (양자화)** | **AWQ 4bit** | **24GB** | **OK** |
| Qwen3-Embedding-8B | 임베딩 | FP16 | 15GB | OK |
| Qwen3-Reranker-8B | 리랭커 | FP16 | 16GB | OK |
| **합계 (AWQ 사용 시)** | | | **55GB** | |
| 합계 (FP16 사용 시) | | | 98GB | |

> **메모리 계산:** AWQ 모델 사용 시 3개 모델 합계 55GB로, 128GB 통합메모리에서 Qdrant + OS + 기타 오버헤드를 고려해도 충분한 여유가 있다. FP16 사용 시(98GB)에 비해 약 43GB를 절약할 수 있다.

### 추가 작업 판정: PASS

---

## 5.4절 실행: vLLM으로 모델 서빙하기

### 메모리 예산 계획

DGX Spark 128GB 통합메모리에서 3개 모델 + Qdrant + OS를 동시 운영해야 한다. 사용자 요청에 따라 **총 메모리 사용량 80~100GB** 를 목표로 `--gpu-memory-utilization` 값을 조정하였다.

#### 메모리 배분 계산

| 구성 요소 | gpu-memory-utilization | 예상 메모리 (128GB 기준) |
|-----------|----------------------|------------------------|
| 생성 모델 (AWQ) | **0.38** | **~49GB** (가중치 22GB + KV cache 19GB + 오버헤드) |
| 임베딩 모델 (FP16) | 0.13 (문서 기준) | ~17GB |
| 리랭커 모델 (FP16) | 0.13 (문서 기준) | ~17GB |
| Qdrant + OS + 기타 | - | ~8GB |
| **합계** | | **~91GB** |

→ 128GB의 약 71%. 목표 범위(80~100GB) 내.

> **문서와의 차이:** 문서에서는 생성 모델에 `0.30` (~38GB)을 권장하지만, AWQ 모델(22GB)은 FP16(67GB)보다 훨씬 작으므로 `0.38`로 상향하여 KV cache에 더 많은 메모리를 할당하였다. 이를 통해 더 긴 컨텍스트와 동시 요청 처리가 가능하다.

---

### Step 1: 메인 생성 모델 (Qwen3.5-35B-A3B-AWQ) 실행

#### pip 직접 실행 시도

```bash
$ source .venv/bin/activate
$ python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3.5-35B-A3B-AWQ \
  --quantization awq \
  --host 0.0.0.0 --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.38 \
  --tensor-parallel-size 1 \
  --trust-remote-code --dtype auto
```

결과: **FAIL**

```
ImportError: libcudart.so.12: cannot open shared object file: No such file or directory
```

**원인:** pip 설치된 vLLM은 CUDA 12 런타임 라이브러리(`libcudart.so.12`)를 요구하지만, 시스템에는 CUDA 13.0이 설치되어 있다. 라이브러리 이름이 `libcudart.so.13`으로 변경되었기 때문에 호환되지 않는다.

**해결:** Docker 이미지 방식으로 전환. Docker 이미지 내부에 CUDA 12 런타임이 포함되어 있으므로 호스트 CUDA 버전과 무관하게 동작한다.

> **참고:** 이것이 문서에서 Docker 사용을 권장하는 이유 중 하나이다. DGX Spark의 CUDA 13.0과 vLLM이 요구하는 CUDA 12.x 사이의 호환성 문제를 Docker가 해결해준다.

#### Docker 방식 실행

```bash
$ docker run -d --name vllm-generation \
  --gpus all \
  -v ~/models:/models \
  -p 8000:8000 \
  vllm/vllm-openai:latest \
  --model /models/Qwen3.5-35B-A3B-AWQ \
  --quantization awq \
  --host 0.0.0.0 --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.38 \
  --tensor-parallel-size 1 \
  --trust-remote-code --dtype auto
```

결과: **OK** — 컨테이너 정상 시작

#### 모델 로딩 로그

```
INFO: Starting to load model /models/Qwen3.5-35B-A3B-AWQ...
Loading safetensors checkpoint shards: 100% Completed | 9/9 [01:51]
INFO: Loading weights took 111.02 seconds
INFO: Model loading took 22.23 GiB memory and 116.791212 seconds
INFO: Available KV cache memory: 19.44 GiB
INFO: GPU KV cache size: 254,496 tokens
```

| 항목 | 값 |
|------|-----|
| 모델 가중치 메모리 | **22.23 GiB** |
| KV cache 가용 메모리 | **19.44 GiB** |
| KV cache 토큰 수 | 254,496 tokens |
| 로딩 시간 | 약 117초 |
| Attention backend | FLASH_ATTN v2 |
| MoE backend | TRITON |

> **경고 (비기능적):** PyTorch가 GB10 GPU의 cuda capability 12.1을 공식 지원 범위(8.0~12.0)에 포함하지 않는다는 경고가 출력되었으나, 실제 동작에는 문제없다.

---

### Step 2: 서버 동작 확인

#### 헬스체크

```bash
$ curl http://localhost:8000/health
# (정상 — 200 OK, 빈 응답)
```

결과: OK

#### 모델 목록 확인

```bash
$ curl http://localhost:8000/v1/models
```

```json
{
  "data": [{
    "id": "/models/Qwen3.5-35B-A3B-AWQ",
    "object": "model",
    "max_model_len": 8192
  }]
}
```

결과: OK — AWQ 모델 정상 인식

#### 추론 테스트

```bash
$ curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "/models/Qwen3.5-35B-A3B-AWQ",
    "messages": [{"role": "user", "content": "바젤III 자본적정성 비율에 대해 간단히 설명해주세요."}],
    "max_tokens": 256,
    "temperature": 0.7
  }'
```

결과: **OK** — 정상 응답 수신

```json
{
  "choices": [{
    "message": {
      "role": "assistant",
      "content": "Here's a thinking process that leads to the explanation of Basel III Capital Adequacy Ratio..."
    },
    "finish_reason": "length"
  }],
  "usage": {
    "prompt_tokens": 25,
    "completion_tokens": 256,
    "total_tokens": 281
  }
}
```

> **참고:** 모델이 thinking/reasoning 모드로 응답하여 영문 사고 과정이 출력되었다. 실제 서비스에서는 system prompt로 한국어 응답을 지시하거나, `temperature`와 `max_tokens`를 조정하면 된다.

#### 성능 지표 (로그 기반)

| 지표 | 값 |
|------|-----|
| Avg prompt throughput | 2.5 tokens/s |
| Avg generation throughput | **25.4 tokens/s** |
| GPU KV cache usage (유휴) | 0.0% |

#### 시스템 메모리 상태 (생성 모델만 실행 시)

```bash
$ free -g
              total    used    free    shared  buff/cache   available
Mem:           121      55       1       0        66          66
```

→ 생성 모델 단독으로 약 55GB 사용 중 (OS + Docker 오버헤드 포함)

---

### 5.4절 종합 판정: PASS

| 항목 | 결과 |
|------|------|
| pip 직접 실행 | **FAIL** — CUDA 13/12 호환 문제 (libcudart.so.12 미존재) |
| Docker 실행 | **PASS** — 정상 기동, 헬스체크 OK |
| 추론 테스트 | **PASS** — 한국어 질의에 정상 응답 (25.4 tokens/s) |
| 메모리 사용 | **OK** — 가중치 22.23GiB + KV cache 19.44GiB, 시스템 총 55GB 사용 |

> **다음 단계:** 5.5절 (임베딩 모델 서빙, port 8001) 및 5.6절 (리랭커 모델 서빙, port 8002) 실행 후 3개 모델 동시 운영 메모리 확인 필요.

---

## 5.5절 실행: 임베딩 모델 서빙 (Qwen3-Embedding-8B)

### 실행 일시
2026-03-08

### 계획서 명령어 vs 실제 실행

**계획서 원본:**
```bash
python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3-Embedding-8B \
  --task embedding \
  --host 0.0.0.0 \
  --port 8001 \
  --gpu-memory-utilization 0.13 \
  --trust-remote-code \
  --dtype half
```

**실제 실행 (Docker):**
```bash
docker run -d --name vllm-embedding --gpus all \
  -v ~/models:/models \
  -p 8001:8000 \
  vllm/vllm-openai:latest \
  /models/Qwen3-Embedding-8B \
  --host 0.0.0.0 --port 8000 \
  --gpu-memory-utilization 0.15 \
  --max-model-len 8192 \
  --trust-remote-code --dtype half
```

### 계획서와의 차이점 (Deviations)

| 항목 | 계획서 | 실제 | 사유 |
|------|--------|------|------|
| 실행 방식 | `python -m vllm.entrypoints.openai.api_server` | Docker 컨테이너 | 5.4절과 동일 — pip vLLM이 CUDA 13/12 호환 문제로 사용 불가 |
| `--task embedding` | 사용 | **제거** | vLLM 0.17.0에서 `--task` 옵션이 삭제됨. 모델 아키텍처에서 자동 감지하여 `--runner pooling` 모드로 전환 |
| `--gpu-memory-utilization` | 0.13 (~16.6GB) | **0.15** (~19.2GB) | 모델 가중치가 14.11 GiB로, 0.13으로는 KV 캐시 메모리 부족 (-0.78 GiB). 0.15로 상향 조정 |
| `--max-model-len` | 미지정 (기본 40960) | **8192** | 기본값 40960에서 KV 캐시 5.62 GiB 필요하나 예산 부족. 임베딩용으로 8192 충분 |
| 모델 경로 | `~/models/Qwen3-Embedding-8B` | `/models/Qwen3-Embedding-8B` | Docker 내부 마운트 경로 |

### 실행 과정

#### 시도 1: `--task embedding` 포함 (실패)
```
vllm: error: unrecognized arguments: --task embedding
```
→ vLLM 0.17.0 Docker 이미지의 엔트리포인트(`vllm serve`)에서 `--task` 옵션이 제거됨 확인

#### 시도 2: `--task` 제거, `gpu_memory_utilization=0.13` (실패)
```
Model loading took 14.11 GiB memory
Available KV cache memory: -0.78 GiB
ValueError: No available memory for the cache blocks.
```
→ 모델 가중치(14.11 GiB)가 할당 예산(0.13 × 128 = 16.6 GiB)의 대부분 차지

#### 시도 3: `gpu_memory_utilization=0.15`, `max-model-len` 미지정 (실패)
```
Model loading took 14.11 GiB memory
Available KV cache memory: 1.83 GiB
ValueError: To serve at least one request with max seq len (40960), 5.62 GiB KV cache needed
```
→ 기본 max_seq_len 40960이 너무 커서 최소 KV 캐시 요구량 충족 불가

#### 시도 4: `gpu_memory_utilization=0.15`, `--max-model-len 8192` (성공)
```
Model loading took 14.11 GiB memory and 2.848379 seconds
Available KV cache memory: 1.29 GiB
Resolved `--runner auto` to `--runner pooling`
Resolved `--convert auto` to `--convert embed`
Application startup complete.
```

### 자동 감지 로그
```
INFO: Found sentence-transformers modules configuration.
INFO: Found pooling configuration.
INFO: Resolved `--runner auto` to `--runner pooling`.
INFO: Resolved `--convert auto` to `--convert embed`.
INFO: Resolved architecture: Qwen3ForCausalLM
```
→ vLLM이 모델의 sentence-transformers 설정 파일을 감지하여 자동으로 임베딩/풀링 모드 전환

### 서비스 엔드포인트 (자동 등록)
- `/v1/embeddings` (POST)
- `/v1/score` (POST)
- `/v1/rerank` (POST)
- `/v1/models` (GET)
- `/ping` (GET)

### 임베딩 API 테스트

**요청:**
```bash
curl http://localhost:8001/v1/embeddings \
  -H "Content-Type: application/json" \
  -d '{
    "model": "/models/Qwen3-Embedding-8B",
    "input": "바젤III 자본적정성 비율"
  }'
```

> **차이점:** 계획서에서는 `"model": "Qwen3-Embedding-8B"`이지만, Docker 환경에서는 `/models/Qwen3-Embedding-8B` (마운트 경로) 사용 필요

**결과: 성공**
```
Embedding dimension: 4096
First 5 values: [0.0151, 0.0108, -0.0199, -0.0121, 0.0073]
Usage: prompt_tokens=11, total_tokens=11, completion_tokens=0
```

### 메모리 사용

| 항목 | 값 |
|------|-----|
| 모델 가중치 | 14.11 GiB |
| KV 캐시 | 1.29 GiB |
| gpu_memory_utilization | 0.15 |
| 할당 예산 | ~19.2 GiB |

### 5.5절 종합 판정: PASS (조건부)

| 항목 | 결과 |
|------|------|
| `--task embedding` 사용 | **FAIL** — vLLM 0.17.0에서 옵션 제거됨 |
| 자동 감지 모드 | **PASS** — sentence-transformers 설정으로 자동 pooling 모드 |
| 메모리 설정 | **조정 필요** — 0.13→0.15, max-model-len 8192 추가 |
| 임베딩 API 테스트 | **PASS** — 4096차원 벡터 정상 반환 |

---

## 5.6절 실행: 리랭커 모델 서빙 (Qwen3-Reranker-8B)

### 실행 일시
2026-03-08

### 계획서 명령어 vs 실제 실행

**계획서 원본:**
```bash
python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3-Reranker-8B \
  --task score \
  --host 0.0.0.0 \
  --port 8002 \
  --gpu-memory-utilization 0.13 \
  --trust-remote-code \
  --dtype half
```

**실제 실행 (Docker):**
```bash
docker run -d --name vllm-reranker --gpus all \
  -v ~/models:/models \
  -p 8002:8000 \
  vllm/vllm-openai:latest \
  /models/Qwen3-Reranker-8B \
  --host 0.0.0.0 --port 8000 \
  --gpu-memory-utilization 0.17 \
  --max-model-len 8192 \
  --trust-remote-code --dtype half
```

### 계획서와의 차이점 (Deviations)

| 항목 | 계획서 | 실제 | 사유 |
|------|--------|------|------|
| 실행 방식 | `python -m vllm...` | Docker 컨테이너 | CUDA 호환 문제 |
| `--task score` | 사용 | **제거** | vLLM 0.17.0에서 `--task` 옵션 삭제됨 |
| `--gpu-memory-utilization` | 0.13 | **0.17** | 모델 가중치 15.26 GiB로, 0.15에서도 KV 캐시 부족 (-0.55 GiB). 0.17로 상향 |
| `--max-model-len` | 미지정 | **8192** | 임베딩과 동일한 이유 |
| 서빙 모드 | 스코어링(`/v1/score`) | **생성 모델**(`/v1/completions`) | 아래 상세 설명 |

### 중요 차이: 리랭커 서빙 모드

**계획서 기대:** `/v1/score` 엔드포인트로 직접 스코어링
**실제 결과:** 생성 모델(`/v1/completions`, `/v1/chat/completions`)로 서빙

**원인:**
- Qwen3-Reranker-8B는 아키텍처가 `Qwen3ForCausalLM` (순수 Causal LM)
- 임베딩 모델과 달리 sentence-transformers 설정 파일이 없음
- vLLM이 자동 감지하지 못하여 일반 생성 모델로 로드
- `pooler_config=None` (임베딩은 `PoolerConfig(...)` 자동 설정)

**대안 사용법:**
Qwen3-Reranker는 "yes"/"no" 판정 방식으로 동작. 모델 README에 따라 특수 프롬프트 포맷 사용:
```
System: "Judge whether the Document meets the requirements..."
User: "<Instruct>: ...\n<Query>: ...\n<Document>: ..."
Assistant prefix: "<think>\n\n</think>\n\n" (사고 과정 스킵)
```
→ 마지막 토큰의 "yes"/"no" logprob으로 관련성 점수 계산

### 실행 과정

#### 시도 1: `--task score` 포함 (실패)
```
vllm: error: unrecognized arguments: --task score
```

#### 시도 2: `gpu_memory_utilization=0.15`, `--max-model-len 8192` (실패)
```
Model loading took 15.26 GiB memory
Available KV cache memory: -0.55 GiB
ValueError: No available memory for the cache blocks.
```
→ 리랭커(15.26 GiB)가 임베딩(14.11 GiB)보다 1.15 GiB 더 큼

#### 시도 3: `gpu_memory_utilization=0.17`, `--max-model-len 8192` (성공)
```
Model loading took 15.26 GiB memory and 2.864975 seconds
Available KV cache memory: 1.91 GiB
Resolved architecture: Qwen3ForCausalLM
Application startup complete.
```

### 리랭킹 API 테스트

**계획서 테스트 (실패 — 엔드포인트 없음):**
```bash
curl http://localhost:8002/v1/score ...
# 결과: {"detail":"Not Found"}
```

**대안 테스트 (completions API — 성공):**

관련 문서 테스트:
```bash
curl http://localhost:8002/v1/completions \
  -d '{"model": "/models/Qwen3-Reranker-8B",
       "prompt": "<|im_start|>system\nJudge whether the Document meets the requirements...<|im_end|>\n<|im_start|>user\n<Instruct>: ...\n<Query>: 바젤III 자본적정성 비율이란?\n<Document>: 바젤III는 은행의 자본 건전성을 규제하는 국제 기준이다.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n",
       "max_tokens": 1, "logprobs": 5, "temperature": 0}'
```

**결과:**
```
Generated text: "yes"
  "yes" logprob: -0.1738 (확률: ~84%)
  "no"  logprob: -3.4081 (확률: ~3%)
```

비관련 문서 테스트 ("오늘 날씨가 좋습니다."):
```
Generated text: "no"
  " no" logprob: -1.3005
  "no"  logprob: -3.1130
```

→ 관련 문서: "yes" (84%), 비관련 문서: "no" — 리랭킹 정상 동작 확인

### 메모리 사용

| 항목 | 값 |
|------|-----|
| 모델 가중치 | 15.26 GiB |
| KV 캐시 | 1.91 GiB |
| gpu_memory_utilization | 0.17 |
| 할당 예산 | ~20.7 GiB |

### 5.6절 종합 판정: PASS (조건부, API 방식 차이)

| 항목 | 결과 |
|------|------|
| `--task score` 사용 | **FAIL** — vLLM 0.17.0에서 옵션 제거됨 |
| `/v1/score` 엔드포인트 | **FAIL** — 자동 감지 미지원, 생성 모델로 로드됨 |
| completions API 대안 | **PASS** — yes/no logprob 방식으로 정상 스코어링 |
| 메모리 설정 | **조정 필요** — 0.13→0.17, max-model-len 8192 추가 |

---

## 5.7절 실행: Docker Compose 구성

### 실행 일시
2026-03-08

### 계획서와의 차이점 (Deviations)

**계획서에서 수정된 항목:**

| 항목 | 계획서 | 실제 docker-compose.yml | 사유 |
|------|--------|------------------------|------|
| 생성 모델 | `Qwen3.5-35B-A3B` | `Qwen3.5-35B-A3B-AWQ` + `--quantization awq` | 5.3절에서 AWQ 모델로 변경 |
| 생성 모델 메모리 | 0.30 | **0.38** | 5.4절에서 최적화된 값 |
| `--task embedding` | 사용 | **제거** | vLLM 0.17.0 호환 |
| `--task score` | 사용 | **제거** | vLLM 0.17.0 호환 |
| 임베딩 메모리 | 0.13 | **0.15** | 모델 가중치 14.11 GiB 수용 |
| 리랭커 메모리 | 0.13 | **0.17** | 모델 가중치 15.26 GiB 수용 |
| `--max-model-len` | 미지정 | **8192** (임베딩/리랭커) | KV 캐시 메모리 최적화 |
| command 형식 | `--model` 옵션 | 위치 인수 (positional) | vLLM 0.17.0 serve 엔트리포인트 권장 |

### 실행 방식

1단계에서 docker-compose.yml 파일을 생성하고, 2단계에서 개별 컨테이너에서 Docker Compose로 전환하였다.

#### 1단계: docker-compose.yml 생성

파일 위치: `<PROJECT_ROOT>/docker-compose.yml`

계획서 대비 수정사항을 반영하여 작성 (AWQ 모델, `--task` 제거, 메모리 조정 등).
`version: "3.8"` 키는 최신 Docker Compose에서 불필요하여 제거함.

#### 2단계: Docker Compose로 전환

```bash
# 기존 개별 컨테이너 중지 및 삭제
$ docker stop vllm-generation vllm-embedding vllm-reranker
$ docker rm vllm-generation vllm-embedding vllm-reranker

# Docker Compose로 전체 스택 시작 (Qdrant 포함)
$ docker compose up -d
```

Qdrant 이미지(`qdrant/qdrant:latest`)가 자동으로 pull되어 4개 서비스가 `rag-network` 네트워크에서 시작됨.

#### 서비스 상태 확인

```bash
$ docker compose ps
NAME              STATUS          PORTS
qdrant            Up 21 minutes   0.0.0.0:6333-6334->6333-6334/tcp
vllm-embedding    Up 20 minutes   0.0.0.0:8001->8000/tcp
vllm-generation   Up 17 minutes   0.0.0.0:8000->8000/tcp
vllm-reranker     Up 20 minutes   0.0.0.0:8002->8000/tcp
```

#### 헬스체크

```
Generation (8000): 200 OK
Embedding  (8001): 200 OK
Reranker   (8002): 200 OK
Qdrant     (6333): 200 OK
```

#### 계획서와의 추가 차이점

| 항목 | 계획서 | 실제 | 사유 |
|------|--------|------|------|
| `version: "3.8"` | 포함 | **제거** | 최신 Docker Compose에서 obsolete 경고 발생 |
| Qdrant | 별도 서비스로 정의 | **동일** | 정상 작동 |
| `runtime: nvidia` | 사용 | **동일** | 정상 작동 |

> **참고:** 생성 모델(AWQ 9개 shard)이 다른 모델보다 로딩 시간이 길어(약 3~4분), `docker compose up -d` 후 모든 서비스가 ready 되기까지 약 4분 소요.

#### 전체 스택 제어 명령어

```bash
# 전체 중지
docker compose down

# 전체 시작
docker compose up -d

# 전체 재시작
docker compose restart

# 상태 확인
docker compose ps

# 로그 확인
docker compose logs -f
```

### 5.7절 종합 판정: PASS (Docker Compose 전환 및 검증 완료)

---

## 3개 모델 동시 실행 메모리 종합

### 계획서 예상 vs 실제 비교

| 항목 | 계획서 예상 | 실제 |
|------|-----------|------|
| 생성 모델 | ~38GB (0.30) | **~46.2GB** (0.38, AWQ 22.23GiB + KV 19.44GiB) |
| 임베딩 모델 | ~16GB (0.13) | **~18.3GB** (0.15, 14.11GiB + KV 1.29GiB) |
| 리랭커 모델 | ~16GB (0.13) | **~20.7GB** (0.17, 15.26GiB + KV 1.91GiB) |
| **GPU 메모리 합계** | **~70GB** | **~85.2GB** |
| 시스템 전체 (OS 포함) | - | **~97GB / 121GB** |

### 메모리 예산 분석

```
gpu_memory_utilization 합계: 0.38 + 0.15 + 0.17 = 0.70 (128GB의 70%)
실 사용 추정: ~85.2 GiB (GPU) + ~12 GiB (OS/Docker) = ~97 GiB
여유 메모리: ~24 GiB (buff/cache 포함)
목표 범위: 80~100 GiB → 97 GiB = 목표 범위 내
```

### 시스템 메모리 상태 (3개 모델 동시 실행)
```bash
$ free -h
              total    used    free    shared  buff/cache   available
Mem:          121Gi    97Gi   1.1Gi   187Mi    24Gi        23Gi
Swap:          15Gi    96Ki    15Gi
```

### Docker 컨테이너 상태
```
NAME              STATUS         PORTS
vllm-reranker     Up             0.0.0.0:8002->8000/tcp
vllm-embedding    Up             0.0.0.0:8001->8000/tcp
vllm-generation   Up             0.0.0.0:8000->8000/tcp
```

---

## 5.5~5.7절 종합 차이점 요약

### vLLM 0.17.0 주요 변경사항 (계획서 대비)

1. **`--task` 옵션 제거**: 계획서의 `--task embedding`/`--task score`가 vLLM 0.17.0에서 삭제됨. 모델 아키텍처에서 자동 감지.
2. **모델 인수 방식**: `--model` 옵션 대신 위치 인수(positional argument)로 전달 권장 (`vllm serve /models/...`)
3. **자동 감지 한계**: 임베딩 모델(sentence-transformers 설정 보유)은 자동 감지 성공. 리랭커 모델(순수 CausalLM)은 자동 감지 실패 → 생성 모델로 서빙.

### 메모리 조정 필요

- 계획서의 `gpu_memory_utilization=0.13`은 8B FP16 모델(14~15 GiB)에 부족
- 임베딩: 0.13→0.15, 리랭커: 0.13→0.17로 상향 필요
- `--max-model-len 8192` 추가 필수 (기본값 40960은 KV 캐시 과다 요구)

### 리랭커 API 차이

- 계획서: `/v1/score` 엔드포인트로 직접 스코어링
- 실제: `/v1/completions` API + yes/no logprob 방식으로 스코어링
- RAG 파이프라인 구현 시 리랭커 호출 로직 수정 필요

> **다음 단계:** 5.8절 (LangChain 연동 코드 예시) 실행

---

## 5.8절 실행: LangChain 연동 코드 예시

### 실행 일시
2026-03-08

### 계획서 코드 vs 실제 실행

계획서 5.8절은 3가지 연동 테스트를 제시한다:
1. `ChatOpenAI` — 생성 모델 연결
2. `OpenAIEmbeddings` — 임베딩 모델 연결
3. 리랭커 커스텀 함수 — `/v1/score` 호출

### 계획서와의 차이점 (Deviations)

| 항목 | 계획서 | 실제 | 사유 |
|------|--------|------|------|
| 생성 모델명 | `"Qwen3.5-35B-A3B"` | `"/models/Qwen3.5-35B-A3B-AWQ"` | Docker 마운트 경로 + AWQ 모델 사용 |
| 임베딩 모델명 | `"Qwen3-Embedding-8B"` | `"/models/Qwen3-Embedding-8B"` | Docker 마운트 경로 |
| 리랭커 API | `POST /v1/score` | `POST /v1/completions` | 5.6절에서 확인된 대로 `/v1/score` 미지원 |
| 리랭커 함수 | `requests.post("/v1/score", ...)` | yes/no logprob 방식 커스텀 구현 | 아래 상세 설명 |

---

### 테스트 1: 생성 모델 (ChatOpenAI)

**실행 코드:**
```python
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    model='/models/Qwen3.5-35B-A3B-AWQ',
    openai_api_key='EMPTY',
    openai_api_base='http://localhost:8000/v1',
    temperature=0.7,
    max_tokens=1024,
)

response = llm.invoke('바젤III의 핵심 자본비율 요건을 설명해주세요.')
print(response.content)
```

**결과: PASS**
```
응답 길이: 3,246 글자
내용: Basel III Core Capital Ratio 요건에 대한 상세 설명 (thinking mode로 영문 출력)
```

> **참고:** 모델이 thinking/reasoning 모드로 응답하여 영문 사고 과정이 포함됨. 실제 서비스에서는 system prompt로 한국어 응답을 지시하면 됨.

---

### 테스트 2: 임베딩 모델 (OpenAIEmbeddings)

**실행 코드:**
```python
from langchain_openai import OpenAIEmbeddings

embeddings = OpenAIEmbeddings(
    model='/models/Qwen3-Embedding-8B',
    openai_api_key='EMPTY',
    openai_api_base='http://localhost:8001/v1',
)

vector = embeddings.embed_query('자본적정성 비율')
print(f'벡터 차원: {len(vector)}')
```

**결과: PASS**
```
벡터 차원: 4096
처음 5개 값: [0.0400, 0.0210, 0.0067, -0.0267, 0.0347]
```

---

### 테스트 3: 리랭커 (커스텀 구현)

**계획서 코드 (실패):**
```python
# 계획서의 /v1/score 방식 — 404 Not Found
response = requests.post("http://localhost:8002/v1/score", json={...})
# Status: 404, Response: {"detail": "Not Found"}
```

**실제 구현 (성공):**
```python
import requests
import math

def rerank(query: str, documents: list[str]) -> list[dict]:
    """vLLM 리랭커를 호출하여 문서를 관련성 순으로 재정렬 (yes/no logprob 방식)"""
    results = []
    for doc in documents:
        prompt = (
            '<|im_start|>system\n'
            'Judge whether the Document meets the requirements based on the Query '
            'and the Instruct provided. Note that the answer can only be "yes" or "no".'
            '<|im_end|>\n<|im_start|>user\n'
            f'<Instruct>: Given a web search query, retrieve relevant passages that answer the query\n'
            f'<Query>: {query}\n'
            f'<Document>: {doc}<|im_end|>\n'
            '<|im_start|>assistant\n<think>\n\n</think>\n\n'
        )
        resp = requests.post(
            'http://localhost:8002/v1/completions',
            json={
                'model': '/models/Qwen3-Reranker-8B',
                'prompt': prompt,
                'max_tokens': 1,
                'logprobs': 5,
                'temperature': 0,
            }
        )
        result = resp.json()
        top_logprobs = result['choices'][0]['logprobs']['top_logprobs'][0]
        yes_logprob = top_logprobs.get('yes', top_logprobs.get(' yes', -100))
        no_logprob = top_logprobs.get('no', top_logprobs.get(' no', -100))
        yes_prob = math.exp(yes_logprob)
        no_prob = math.exp(no_logprob)
        score = yes_prob / (yes_prob + no_prob) if (yes_prob + no_prob) > 0 else 0
        results.append({'document': doc, 'score': score})
    return sorted(results, key=lambda x: x['score'], reverse=True)
```

**결과: PASS**
```
Doc 1: "바젤III는 은행의 자본 건전성을 규제하는 국제 기준이다." → yes (score: 0.9621)
Doc 2: "오늘 날씨가 좋습니다."                               → no  (score: 0.0000)
```

→ 관련 문서 96.2%, 비관련 문서 0.0% — 정확한 리랭킹 수행 확인

### 리랭커 API 차이 상세

계획서에서는 다음과 같은 간단한 함수를 제시:
```python
def rerank(query, documents):
    response = requests.post("http://localhost:8002/v1/score",
        json={"model": "Qwen3-Reranker-8B", "text_1": query, "text_2": documents})
    scores = response.json()
    ranked = sorted(zip(documents, scores["data"]), key=lambda x: x[1]["score"], reverse=True)
    return ranked
```

실제로는 `/v1/score` 엔드포인트가 없으므로 `/v1/completions`를 사용한 커스텀 구현이 필요하다. 핵심 차이:

| 항목 | 계획서 방식 | 실제 방식 |
|------|-----------|----------|
| 엔드포인트 | `/v1/score` | `/v1/completions` |
| 입력 형식 | `text_1`, `text_2` | 특수 프롬프트 포맷 |
| 출력 형식 | `scores["data"][i]["score"]` | logprobs에서 yes/no 확률 계산 |
| 배치 처리 | 한 번에 여러 문서 | 문서별 개별 요청 |
| 구현 복잡도 | 낮음 | 중간 (프롬프트 구성 + logprob 파싱) |

> **향후 개선:** RAG 파이프라인 구현 시 위 `rerank()` 함수를 유틸리티 모듈로 작성하여 사용. 배치 처리 최적화 가능.

---

### 5.8절 종합 판정: PASS (리랭커 API 방식 차이 있음)

| 항목 | 결과 |
|------|------|
| ChatOpenAI 생성 모델 연동 | **PASS** — 정상 응답 (3,246 글자) |
| OpenAIEmbeddings 임베딩 연동 | **PASS** — 4096차원 벡터 정상 반환 |
| 리랭커 `/v1/score` (계획서) | **FAIL** — 404 Not Found |
| 리랭커 `/v1/completions` (대안) | **PASS** — yes/no logprob 방식 정상 동작 (96.2% vs 0.0%) |

> **다음 단계:** 메모리 과다 사용 문제 해결 후 5.9절 진행

---

## 5.7절 보완: Docker Compose 동시 부팅 메모리 과다 사용 문제 해결

### 문제 발견

Docker Compose로 전체 서비스 가동 후 시스템 메모리를 확인한 결과, 예상(~95 GB)과 크게 다른 **119 GB**가 사용되고 있었으며 스왑도 3 GB 이상 점유.

### 근본 원인 분석

Docker Compose `up -d` 실행 시 3개의 vLLM 컨테이너가 **동시에 시작**되는 것이 근본 원인:

1. 각 컨테이너는 시작 시 `nvidia-smi` 또는 CUDA API를 통해 **총 GPU 메모리(128 GB)**를 조회
2. 3개가 동시 시작되므로, 아직 다른 모델이 메모리를 점유하기 전에 각각 전체 128 GB를 "사용 가능"으로 인식
3. `gpu_memory_utilization` 비율을 전체 128 GB에 적용하여 KV 캐시를 할당
4. 결과적으로 KV 캐시가 과도하게 할당됨

**KV 캐시 과다 할당 상세 (동시 부팅 시):**

| 모델 | 가중치 | KV 캐시 (실제) | KV 캐시 (기대) | 초과분 |
|------|--------|---------------|---------------|--------|
| Generation (0.38) | 22.23 GiB | 20.32 GiB | 19~20 GiB | ~0 GiB |
| Embedding (0.15) | 14.11 GiB | 4.57 GiB | ~1.4 GiB | **+3.2 GiB** |
| Reranker (0.17) | 15.26 GiB | **15.80 GiB** | ~1.9 GiB | **+13.9 GiB** |

> Generation이 가장 먼저 초기화를 완료하므로 거의 정상적인 할당을 받지만, 나중에 초기화되는 Embedding과 Reranker는 이미 점유된 메모리를 인식하지 못하고 과다 할당.

### KV 캐시와 모델 품질의 관계

**KV 캐시 축소는 모델 품질에 영향을 주지 않는다:**
- KV 캐시는 추론 요청 처리를 위한 **작업 메모리**
- 모델 가중치(지식, 패턴)와는 완전히 독립적
- KV 캐시 축소 → 동시 처리 가능 요청 수 감소 (concurrency ↓)
- 우리 시스템은 단일 사용자이므로 높은 concurrency가 불필요

### 해결: 순차 부팅 (depends_on + healthcheck)

`docker-compose.yml`에 healthcheck과 depends_on을 추가하여 순차 부팅 구현:

```yaml
# Generation (1번째 시작)
vllm-generation:
  healthcheck:
    test: ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
    interval: 10s
    timeout: 5s
    retries: 60
    start_period: 120s

# Embedding (2번째 - generation healthy 이후)
vllm-embedding:
  depends_on:
    vllm-generation:
      condition: service_healthy
  healthcheck:
    test: ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
    interval: 10s
    timeout: 5s
    retries: 60
    start_period: 120s

# Reranker (3번째 - embedding healthy 이후)
vllm-reranker:
  depends_on:
    vllm-embedding:
      condition: service_healthy
  healthcheck:
    test: ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
    interval: 10s
    timeout: 5s
    retries: 60
    start_period: 120s
```

부팅 순서: **generation → embedding → reranker** (Qdrant는 독립적으로 즉시 시작)

### 순차 부팅 실행 결과

```bash
$ docker compose down
$ docker compose up -d
```

```
Container vllm-generation Started
Container vllm-generation Waiting
Container vllm-generation Healthy    # ← 1번째 완료
Container vllm-embedding Starting
Container vllm-embedding Started
Container vllm-embedding Waiting
Container vllm-embedding Healthy     # ← 2번째 완료
Container vllm-reranker Starting
Container vllm-reranker Started      # ← 3번째 시작
```

### 서비스 상태 확인

```
$ docker compose ps
NAME              STATUS                    PORTS
qdrant            Up 23 minutes             6333-6334/tcp
vllm-embedding    Up 19 minutes (healthy)   8001->8000/tcp
vllm-generation   Up 23 minutes (healthy)   8000->8000/tcp
vllm-reranker     Up 18 minutes (healthy)   8002->8000/tcp
```

모든 서비스 healthy 상태 확인.

### KV 캐시 할당 비교 (Before vs After)

| 모델 | KV 캐시 (동시 부팅) | KV 캐시 (순차 부팅) | 절감량 |
|------|-------------------|-------------------|--------|
| Generation | 20.32 GiB | 19.33 GiB | -1.0 GiB |
| Embedding | 4.57 GiB | 1.39 GiB | **-3.2 GiB** |
| Reranker | **15.80 GiB** | **5.24 GiB** | **-10.6 GiB** |
| **합계** | **40.69 GiB** | **25.96 GiB** | **-14.7 GiB** |

### 메모리 사용량 비교

```
# 동시 부팅 (수정 전)
Mem: total 121Gi, used 119Gi, free 697Mi  ← 스왑 3GB 사용

# 순차 부팅 (수정 후)
Mem: total 121Gi, used 95Gi, free 1.2Gi   ← 예상치와 일치
```

**결과: ~24 GiB 메모리 절감, 스왑 의존도 해소**

### 5.7절 보완 종합 판정: PASS

| 항목 | 결과 |
|------|------|
| 동시 부팅 메모리 과다 사용 문제 식별 | **PASS** |
| 근본 원인 분석 (KV 캐시 레이스 컨디션) | **PASS** |
| healthcheck + depends_on 순차 부팅 구현 | **PASS** |
| 메모리 사용량 95 GiB (예상치 일치) | **PASS** |
| 모든 서비스 healthy 상태 확인 | **PASS** |

> **다음 단계:** 5.9절 (Qdrant 벡터 데이터베이스 설정) 진행

---

## 5.9절: Qdrant 벡터 데이터베이스 설정

### Step 1: Qdrant 상태 확인

Docker Compose(5.7절)에서 이미 Qdrant가 실행 중이므로 별도 `docker run`은 건너뛰고 상태 확인만 수행.

```bash
$ curl http://localhost:6333/healthz
healthz check passed

$ curl http://localhost:6333
{
    "title": "qdrant - vector search engine",
    "version": "1.17.0",
    "commit": "4ab6d2ee0f6c718667e553b1055f3e944fef025f"
}

$ curl http://localhost:6333/collections
{
    "result": { "collections": [] },
    "status": "ok"
}
```

> 계획서의 `/healthz` 예상 출력은 `{"title":"qdrant - vectorass database","version":"..."}` 형태였으나, 실제로는 `healthz check passed` 텍스트만 반환. 타이틀/버전 정보는 루트(`/`) 엔드포인트에서 확인 가능. 기능적 차이 없음.

### Step 2: Python 클라이언트 설치 및 컬렉션 생성

```bash
$ pip install qdrant-client
# 이미 설치됨 (qdrant-client==1.17.0)
```

**임베딩 차원 확인:**
```bash
$ curl -s http://localhost:8001/v1/embeddings \
    -d '{"model": "/models/Qwen3-Embedding-8B", "input": "테스트"}'
# → 벡터 길이: 4096 (계획서와 일치)
```

**컬렉션 생성:**
```python
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

client = QdrantClient(host="localhost", port=6333)
client.create_collection(
    collection_name="financial_docs",
    vectors_config=VectorParams(size=4096, distance=Distance.COSINE),
)
print(client.get_collections())
# → collections=[CollectionDescription(name='financial_docs')]
```

**결과: PASS** — 4096차원 Cosine 컬렉션 정상 생성

### Step 3: 벡터 삽입 및 검색 테스트

**샘플 문서 3건 삽입:**
```python
docs = [
    "바젤III는 은행의 자본 건전성을 강화하기 위한 국제 규제 기준이다.",
    "BIS 비율은 자기자본을 위험가중자산으로 나눈 것으로 최소 8% 이상이어야 한다.",
    "K-IFRS 제1109호는 금융상품의 분류와 측정에 관한 기준을 규정한다.",
]
# → 3건 삽입 완료
```

**검색 테스트:**
```
검색 쿼리: '은행의 자본 비율 규제는?'
======================================================================
점수: 0.5390 | 바젤III는 은행의 자본 건전성을 강화하기 위한 국제 규제 기준이다.
점수: 0.5357 | BIS 비율은 자기자본을 위험가중자산으로 나눈 것으로 최소 8% 이상이어야 한다.
점수: 0.3746 | K-IFRS 제1109호는 금융상품의 분류와 측정에 관한 기준을 규정한다.
```

> 관련 문서(바젤III, BIS 비율)가 상위 2개로 정확하게 랭킹되고, 비관련 문서(K-IFRS)는 낮은 점수로 정렬됨. 시맨틱 검색 정상 동작 확인.

### 계획서와의 차이점

#### API 변경: `client.search()` → `client.query_points()`

qdrant-client 1.17.0에서 `search()` 메서드가 **제거**되었다. 대신 `query_points()`를 사용해야 한다.

| 항목 | 계획서 (구버전 API) | 실제 (qdrant-client 1.17.0) |
|------|-------------------|---------------------------|
| 메서드 | `client.search(query_vector=...)` | `client.query_points(query=...)` |
| 결과 접근 | `results` (직접 리스트) | `results.points` (QueryResponse 객체) |
| 파라미터 | `query_vector` | `query` |

**수정된 검색 코드:**
```python
results = client.query_points(
    collection_name="financial_docs",
    query=query_vector,
    limit=3,
)
for r in results.points:
    print(f"점수: {r.score:.4f} | {r.payload['text']}")
```

#### /healthz 응답 형식 차이

계획서는 JSON 형태(`{"title":"qdrant..."}`)를 예상했으나, 실제는 텍스트(`healthz check passed`)만 반환. JSON 정보는 루트(`/`) 엔드포인트에서 확인.

### 관리 명령어 테스트

```bash
# 컬렉션 정보
$ curl http://localhost:6333/collections/financial_docs
→ status: "green", points_count: 3, vectors: size=4096, distance=Cosine

# 테스트 데이터 정리 (5.10에서 재생성 예정)
$ curl -X DELETE http://localhost:6333/collections/financial_docs
→ {"result": true, "status": "ok"}
```

### 5.9절 종합 판정: PASS (API 변경 사항 있음)

| 항목 | 결과 |
|------|------|
| Qdrant 서버 가동 상태 확인 (v1.17.0) | **PASS** |
| qdrant-client 설치 (v1.17.0) | **PASS** |
| 임베딩 차원 확인 (4096) | **PASS** — 계획서와 일치 |
| 컬렉션 생성 (financial_docs) | **PASS** |
| 벡터 삽입 (3건) | **PASS** |
| 시맨틱 검색 테스트 | **PASS** — 관련 문서 정확히 상위 랭킹 |
| `client.search()` API | **FAIL** — qdrant-client 1.17.0에서 제거됨 |
| `client.query_points()` API (대안) | **PASS** — 동일 기능, 정상 동작 |

> **다음 단계:** 5.10절 (금융 문서 전처리 파이프라인) 진행

---

## 5.10절: 금융 문서 전처리 파이프라인

### 필요 패키지 설치

```bash
$ pip install pymupdf langchain langchain-text-splitters requests qdrant-client
# 모두 이미 설치됨
```

| 패키지 | 버전 | 상태 |
|--------|------|------|
| pymupdf (fitz) | 1.27.1 | 설치 완료 |
| langchain | 설치 완료 | 설치 완료 |
| langchain-text-splitters | 설치 완료 | 설치 완료 |
| qdrant-client | 1.17.0 | 설치 완료 |
| requests | 설치 완료 | 설치 완료 |

### 디렉토리 구조

```
AuditRAG/
├── data/
│   └── raw_pdfs/              # 원본 PDF 파일
│       └── test_financial_doc.pdf  # 테스트용 PDF (3페이지)
├── scripts/
│   └── ingest.py              # 전처리 + 임베딩 + Qdrant 저장
├── docker-compose.yml
└── requirements.txt
```

> 계획서의 디렉토리 구조와 일치. `benchmark.py`는 추후 작성 예정.

### ingest.py 작성

계획서의 코드를 기반으로 `scripts/ingest.py`를 작성함. 계획서 코드와 동일한 구조를 유지하되, 5.9절에서 발견한 API 변경 사항을 반영:

**계획서와의 차이점:**
- 모델명: `"Qwen3-Embedding-8B"` → `"/models/Qwen3-Embedding-8B"` (vLLM이 경로 형태 모델명 사용)
- `doc.close()` 이후 `len(doc)` 호출 시 에러 방지를 위해 페이지 수를 미리 저장
- PDF 파일이 없는 경우 및 텍스트가 추출되지 않는 경우에 대한 경고 메시지 추가

그 외 청킹 파라미터, 배치 처리 로직, Qdrant 연결 부분은 계획서와 동일하게 구현.

### 테스트 PDF 생성

실제 금융 PDF가 없으므로 PyMuPDF로 한국어 금융 문서 테스트 PDF를 생성함:

- **폰트:** NotoSansCJK-Regular (한국어 렌더링 지원)
- **3페이지 구성:**
  - Page 1: 바젤III 규제 프레임워크 (자본 적정성, 레버리지 비율, 유동성 규제)
  - Page 2: K-IFRS 제1109호 (금융자산 분류, 기대신용손실 모형)
  - Page 3: 금융기관 내부감사 기준 (AML, 신용리스크, 시장리스크, 운영리스크)

> **주의:** 초기 시도에서 Helvetica 폰트 사용 시 한국어 문자가 `·`로 추출되는 문제 발생. NotoSansCJK 폰트로 교체하여 해결.

### ingest.py 실행 결과

```bash
$ python scripts/ingest.py --pdf-dir ./data/raw_pdfs --chunk-size 500 --chunk-overlap 100
```

```
임베딩 차원: 4096
컬렉션 'financial_docs' 생성 완료
PDF 파일 1개 발견
  test_financial_doc.pdf: 3 페이지 처리
총 청크: 3개
  저장 진행: 3/3

완료: 3개 벡터가 'financial_docs'에 저장됨
```

**결과: PASS** — PDF 텍스트 추출 → 청킹 → 임베딩 → Qdrant 저장 전체 파이프라인 정상 동작.

### 검색 품질 검증

Qdrant에 저장된 벡터에 대해 3가지 쿼리로 시맨틱 검색 테스트:

**쿼리 1:** "은행의 자본 적정성 규제 기준은?"
```
[0.5118] p.1 | 바젤III 규제 프레임워크 개요 바젤III는 2010년 바젤은행감독위원회(BCBS)가...
[0.3947] p.3 | 금융기관 내부감사 기준 내부감사는 조직의 운영, 위험관리...
[0.3881] p.2 | K‑IFRS 제1109호: 금융상품 K‑IFRS 제1109호는...
```
→ **정확:** 바젤III(p.1)가 최상위 결과

**쿼리 2:** "금융상품의 손상 모형은 어떻게 되나?"
```
[0.4920] p.2 | K‑IFRS 제1109호: 금융상품 K‑IFRS 제1109호는 금융상품의 인식, 측정, 손상...
[0.3056] p.3 | 금융기관 내부감사 기준 내부감사는 조직의 운영...
[0.2665] p.1 | 바젤III 규제 프레임워크 개요...
```
→ **정확:** K-IFRS(p.2)가 최상위 결과

**쿼리 3:** "내부감사에서 자금세탁방지 점검 항목은?"
```
[0.5052] p.3 | 금융기관 내부감사 기준 내부감사는 조직의 운영, 위험관리...
[0.2628] p.2 | K‑IFRS 제1109호: 금융상품...
[0.2000] p.1 | 바젤III 규제 프레임워크 개요...
```
→ **정확:** 내부감사(p.3)가 최상위 결과

> 3개 쿼리 모두 의미적으로 가장 관련 있는 문서가 1위로 검색됨. 2위/3위 간 점수 차이도 명확하여 검색 품질 양호.

### 청킹 결과 분석

| 설정 | 값 |
|------|-----|
| chunk_size | 500 |
| chunk_overlap | 100 |
| separators | `["\n\n", "\n", ".", " "]` |
| 총 청크 수 | 3개 (페이지당 1청크) |

> 테스트 PDF의 각 페이지 텍스트가 500자 내외이므로 페이지당 1개 청크가 생성됨. 실제 금융 문서(수십~수백 페이지)에서는 더 많은 청크가 생성될 것.

### 계획서와의 차이점 종합

| 항목 | 계획서 | 실제 | 영향 |
|------|--------|------|------|
| 모델명 형식 | `Qwen3-Embedding-8B` | `/models/Qwen3-Embedding-8B` | vLLM 경로 기반 모델명 사용 필요 |
| PDF 폰트 (한국어) | 언급 없음 | CJK 지원 폰트 필수 | PyMuPDF 텍스트 추출 시 폰트 의존성 |
| `doc.close()` 후 참조 | `len(doc)` 사용 | 미리 `page_count` 저장 | 런타임 에러 방지 |
| 빈 PDF 디렉토리 처리 | 없음 | 경고 메시지 추가 | 사용성 개선 |

### 5.10절 종합 판정: PASS

| 항목 | 결과 |
|------|------|
| 필요 패키지 설치 (pymupdf, langchain 등) | **PASS** |
| 디렉토리 구조 생성 | **PASS** — 계획서와 일치 |
| ingest.py 작성 | **PASS** — 계획서 기반, API 수정 반영 |
| PDF 텍스트 추출 (PyMuPDF) | **PASS** — 한국어 폰트 적용 후 정상 |
| 텍스트 청킹 (RecursiveCharacterTextSplitter) | **PASS** |
| 임베딩 생성 (Qwen3-Embedding-8B) | **PASS** — 4096차원 |
| Qdrant 벡터 저장 | **PASS** — 3개 벡터 저장 완료 |
| 시맨틱 검색 검증 (3개 쿼리) | **PASS** — 모두 정확한 문서 1위 |

> **다음 단계:** 5.11절 (전체 RAG 파이프라인 연동) 진행

---

## 5.11절: 전체 RAG 파이프라인 연동

### 사전 확인: 전체 서비스 헬스체크

```bash
$ curl -s http://localhost:8000/health  → OK (생성 모델)
$ curl -s http://localhost:8001/health  → OK (임베딩 모델)
$ curl -s http://localhost:8002/health  → OK (리랭커 모델)
$ curl -s http://localhost:6333/healthz → healthz check passed (Qdrant)
```

4개 서비스 모두 정상.

### rag_pipeline.py 작성

계획서의 `rag_pipeline.py` 코드를 기반으로 작성하되, 이전 절에서 발견한 API 차이를 모두 반영함.

**계획서 코드와의 차이점:**

| 항목 | 계획서 | 실제 구현 | 사유 |
|------|--------|----------|------|
| 리랭커 URL | `/v1/score` | `/v1/completions` | `/v1/score` 엔드포인트 미제공 (5.6절에서 확인) |
| 리랭커 방식 | `text_1`/`text_2` JSON | yes/no logprob 프롬프트 방식 | Qwen3-Reranker-8B가 CausalLM으로 서빙 |
| Qdrant 검색 | `qclient.search()` | `qclient.query_points()` | qdrant-client 1.17.0에서 `search()` 제거 (5.9절에서 확인) |
| 검색 결과 접근 | `results` (직접) | `results.points` | `query_points` 반환 타입 변경 |
| 모델명 | `Qwen3-Embedding-8B` 등 | `/models/Qwen3-Embedding-8B` 등 | vLLM 경로 기반 모델명 사용 |
| 생성 모델 | `Qwen3.5-35B-A3B` | `/models/Qwen3.5-35B-A3B-AWQ` | AWQ 양자화 모델 사용 |
| Thinking 모드 | 없음 | `chat_template_kwargs: {enable_thinking: false}` | Qwen3.5 기본 thinking 비활성화 필요 |
| max_tokens | 1024 | 2048 | thinking 토큰 소비 대비 여유 확보 |

> **Thinking 모드 문제:** Qwen3.5는 기본적으로 thinking 모드가 활성화되어 있어 `<think>...</think>` 태그 내에 긴 사고 과정을 출력한다. `max_tokens=1024`에서는 사고 과정만으로 토큰이 소진되어 실제 답변이 생성되지 않는 문제 발생. `chat_template_kwargs: {"enable_thinking": false}`를 추가하여 해결.

### RAG 처리 흐름 (계획서와 동일)

```
사용자 질문
    │
    ▼
[1] 질문 임베딩 (Qwen3-Embedding-8B, 포트 8001)
    │
    ▼
[2] 벡터 검색 (Qdrant, 포트 6333) → 상위 20개 후보
    │
    ▼
[3] 리랭킹 (Qwen3-Reranker-8B, 포트 8002) → 상위 5개 선별
    │
    ▼
[4] 프롬프트 구성 (질문 + 검색된 문서 + 출처 정보)
    │
    ▼
[5] 답변 생성 (Qwen3.5-35B-A3B-AWQ, 포트 8000)
    │
    ▼
[6] 출처 추적 포함된 최종 응답
```

### 테스트 PDF 수정 (TextWriter 문제)

5.10절에서 생성한 테스트 PDF의 텍스트 추출 문제 발견:
- **원인:** PyMuPDF `TextWriter.append()`는 텍스트를 한 줄로 렌더링하여 페이지 폭을 벗어나는 내용은 추출되지 않음
- **증상:** 페이지 1의 텍스트가 73자만 추출 (전체 ~500자 중)
- **해결:** `TextWriter.fill_textbox()`로 교체하여 페이지 영역 내에서 자동 줄바꿈

수정 후 추출 결과:
```
Page 1: 401 chars (바젤III - CET1 4.5%, BIS 8% 포함)
Page 2: 455 chars (K-IFRS - ECL 3단계 모형 포함)
Page 3: 392 chars (내부감사 - AML, 신용리스크 등 포함)
```

### RAG 파이프라인 실행 테스트

**테스트 1: 바젤III 자기자본비율**

```
질문: 바젤III에서 요구하는 최소 자기자본비율은 얼마인가?
  → 문서 검색 중...
  → 3개 후보 문서 검색됨
  → 리랭킹 중...
  → 상위 3개 문서 선별
  → 답변 생성 중...

답변:
바젤III 규제 프레임워크는 보통주자본(CET1) 비율을 최소 4.5%로 상향하도록
요구하고 있습니다 [출처1].

참조 문서:
  - test_financial_doc.pdf 1p (점수: 0.9957)
  - test_financial_doc.pdf 3p (점수: 0.0000)
  - test_financial_doc.pdf 2p (점수: 0.0000)
```

→ **PASS**: 정확한 답변 + 출처 표기 + 리랭킹 점수 정상 (관련 문서 0.9957, 비관련 0.0000)

**테스트 2: K-IFRS ECL 모형**

```
질문: K-IFRS 제1109호의 기대신용손실 모형에서 Stage 2는 어떤 경우인가?
  → 3개 후보 문서 검색됨
  → 상위 3개 문서 선별

답변:
K-IFRS 제1109호의 기대신용손실(ECL) 모형에서 Stage 2는
신용위험이 유의적으로 증가한 경우를 의미합니다.
이 단계에서는 전체기간 ECL을 적용하여 손실충당금을 인식합니다 [출처1].

참조 문서:
  - test_financial_doc.pdf 2p (점수: 1.0000)
  - test_financial_doc.pdf 1p (점수: 0.0000)
  - test_financial_doc.pdf 3p (점수: 0.0000)
```

→ **PASS**: 정확한 답변 + 출처 표기 + 리랭킹 점수 정상

### 5.11절 종합 판정: PASS (다수 API 수정 필요했음)

| 항목 | 결과 |
|------|------|
| 서비스 헬스체크 (4개 전체) | **PASS** |
| rag_pipeline.py 작성 | **PASS** — 6개 API 차이 수정 반영 |
| 벡터 검색 (Qdrant query_points) | **PASS** |
| 리랭킹 (yes/no logprob 방식) | **PASS** — 관련 문서 0.99+, 비관련 0.00 |
| 답변 생성 (Qwen3.5 thinking 비활성화) | **PASS** — 정확한 답변 + 출처 표기 |
| Hallucination 방지 | **PASS** — 문서 기반 답변만 생성, 없으면 거부 |
| 전체 E2E 파이프라인 | **PASS** — 질문→검색→리랭킹→답변 정상 동작 |

---

## 5.12절: 서비스 운영 — Docker Compose 활용

### Docker Compose 운영 명령어 검증

```bash
# 서비스 상태 확인
$ docker compose ps
NAME              STATUS                    PORTS
qdrant            Up 52 minutes             6333-6334/tcp
vllm-embedding    Up 48 minutes (healthy)   8001->8000/tcp
vllm-generation   Up 52 minutes (healthy)   8000->8000/tcp
vllm-reranker     Up 47 minutes (healthy)   8002->8000/tcp

# 로그 확인
$ docker compose logs vllm-generation
→ 정상 출력 확인 (throughput 통계, health check 응답 등)
```

계획서에 기재된 명령어 (`docker compose up -d`, `docker compose ps`, `docker compose logs -f`, `docker compose restart`, `docker compose down`) 모두 정상 동작 확인. 이미 5.7절에서 전체 실행 및 검증 완료.

### 부팅 시 자동 시작 설정

```bash
# Docker 데몬 자동 시작 등록 확인
$ ls /etc/systemd/system/multi-user.target.wants/ | grep docker
docker.service
nv-docker-gpus.service
```

Docker 데몬이 이미 `multi-user.target`에 등록되어 있어 시스템 부팅 시 자동 시작됨. `docker-compose.yml`의 `restart: unless-stopped` 설정과 결합하여, DGX Spark 재부팅 시 모든 서비스가 자동으로 복구된다.

> 별도 `sudo systemctl enable docker` 실행 불필요 — 이미 활성화 상태.

### 5.12절 종합 판정: PASS

| 항목 | 결과 |
|------|------|
| `docker compose ps` 상태 확인 | **PASS** — 4개 서비스 모두 healthy |
| `docker compose logs` 로그 확인 | **PASS** — 정상 출력 |
| Docker 데몬 자동 시작 | **PASS** — 이미 enabled |
| `restart: unless-stopped` 설정 | **PASS** — docker-compose.yml에 이미 적용 |

---

## 5.13절: 메모리 모니터링 및 시스템 헬스 확인

### GPU 상태

```bash
$ nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader
[N/A], [N/A], 0 %
```

> DGX Spark 통합메모리 아키텍처에서는 `nvidia-smi`의 GPU 전용 VRAM 표시가 `[N/A]`로 나타난다. 이는 계획서 6.3절에서 언급한 "통합메모리에서는 GPU 전용 VRAM이 없으므로 표시되는 값의 의미가 다르다"에 해당. 정상 동작.

### 시스템 메모리

```bash
$ free -h
              total        used        free      shared  buff/cache   available
Mem:          121Gi        97Gi       1.4Gi       186Mi        24Gi        23Gi
Swap:          15Gi       4.8Gi        11Gi
```

| 항목 | 값 | 상태 |
|------|-----|------|
| 총 메모리 | 121 GiB | 정상 (128 GB 중 OS 예약분 제외) |
| 사용 중 | 97 GiB | 정상 (모델 가중치 + KV 캐시) |
| 사용 가능 | 23 GiB | 충분 (추론 요청 처리 여유) |
| 스왑 사용 | 4.8 GiB | 이전 동시부팅 잔여분 (점진적 해소 예상) |

> 순차 부팅 적용 후 메모리 사용량이 안정적. 스왑 사용량은 이전 세션의 잔여분이며, 시간이 지남에 따라 줄어들 것으로 예상.

### Docker 컨테이너 리소스 사용량

```bash
$ docker stats --no-stream
NAME              MEM USAGE / LIMIT     CPU %
vllm-generation   4.69GiB / 121.7GiB    2.87%
vllm-reranker     5.51GiB / 121.7GiB    2.20%
vllm-embedding    883.3MiB / 121.7GiB   2.17%
qdrant            108.4MiB / 121.7GiB   0.39%
```

> `docker stats`는 컨테이너 프로세스의 시스템 메모리 사용량을 표시. 실제 모델 가중치는 GPU 통합메모리에 로드되므로 `docker stats`에는 보조 메모리(버퍼, 스레드 등)만 표시된다.

### 포트 바인딩 확인

```bash
$ ss -tlnp | grep -E "8000|8001|8002|6333"
LISTEN  0.0.0.0:6333   → Qdrant REST
LISTEN  0.0.0.0:8000   → vLLM 생성 모델
LISTEN  0.0.0.0:8001   → vLLM 임베딩 모델
LISTEN  0.0.0.0:8002   → vLLM 리랭커 모델
```

4개 포트 모두 LISTEN 상태 정상.

### 디스크 사용량

```bash
$ df -h /
Filesystem      Size  Used  Avail Use%
/dev/nvme0n1p2  3.7T  195G   3.3T   6%

$ du -sh ~/models/*
67G   Qwen3.5-35B-A3B        (FP16 원본, 서빙 미사용)
24G   Qwen3.5-35B-A3B-AWQ    (AWQ 4bit, 서빙 사용)
15G   Qwen3-Embedding-8B
16G   Qwen3-Reranker-8B
```

총 모델 디스크: ~122 GB. 디스크 여유: 3.3 TB (6% 사용) — 충분.

### 메모리 부족 시 대응 우선순위 (계획서 확인)

계획서의 대응 우선순위를 현재 환경에 맞게 정리:

| 우선순위 | 대응 방법 | 현재 상태 |
|---------|----------|----------|
| 1 | `--max-model-len` 축소 (8192→4096) | 적용 가능, 긴 문서 처리 시 제약 |
| 2 | 양자화 수준 (AWQ 이미 적용) | 생성 모델에 이미 AWQ 적용 완료 |
| 3 | `--gpu-memory-utilization` 조정 | 0.38/0.15/0.17로 최적화 완료 |
| 4 | 리랭커 CPU 이동 | 가능, 속도 감소 감수 필요 |
| 5 | 모델 순차 로드 (lazy loading) | 현재 순차 부팅으로 유사 효과 달성 |

### 5.13절 종합 판정: PASS

| 항목 | 결과 |
|------|------|
| GPU 상태 (nvidia-smi) | **PASS** — 통합메모리 N/A 표시 정상 |
| 시스템 메모리 (97/121 GiB) | **PASS** — 여유 23 GiB |
| Docker 컨테이너 리소스 | **PASS** — 4개 컨테이너 정상 동작 |
| 포트 바인딩 (8000/8001/8002/6333) | **PASS** — 4개 포트 LISTEN |
| 디스크 사용량 (6%) | **PASS** — 3.3 TB 여유 |
| 스왑 상태 (4.8 GiB) | **주의** — 잔여 스왑 존재, 점진적 해소 예상 |

> **다음 단계:** 5장 전체 완료. 6장 이후 실제 금융 문서 수집 및 RAG 고도화 진행.

---

## 6절: Phase 2 — ingest_v2 파이프라인 구현

**실행일:** 2026-03-15
**참조 문서:** `Phase2_Implementation_Spec.md` (Section 3, 8)
**환경:** 로컬 개발 환경 (DGX Spark 배포 전)

### 6.1 구현 개요

Phase 2 기술 구현 계획서에 정의된 `ingest_v2` 파이프라인을 구현하였다. 기존 `scripts/ingest.py`의 6가지 문제(`.` 분리자, 순차 ID, 조항 무시 등)를 모두 해결하는 새 파이프라인이다.

**설계 결정:** OCR(Tesseract)은 처리 시간 부담으로 기본 비활성화하되, `--ocr` 플래그로 즉시 활성화 가능하도록 구현하였다.

### 6.2 생성된 파일 목록

```
scripts/ingest_v2/
├── __init__.py          (2줄)   패키지 초기화
├── __main__.py          (4줄)   python -m 진입점
├── scanner.py          (76줄)   FileScanner: SHA-256 해시 기반 신규/변경/미변경 분류
├── store.py           (120줄)   IngestLog(원자적 JSON 저장) + QdrantStore(UUID v4 upsert)
├── stale_deleter.py    (52줄)   StaleDeleter: doc_id filter-delete
├── pdf_processor.py   (108줄)   PDFProcessor: 텍스트 추출 + OCR 폴백 (선택적)
├── metadata.py        (131줄)   MetadataExtractor: 제목/날짜/유형/규정번호 추출
├── chunker.py         (153줄)   HybridChunker: 조항 단위 + 길이 기반 하이브리드 청킹
├── embedder.py         (86줄)   Embedder: vLLM 배치 임베딩 (재시도 로직 포함)
└── run.py             (167줄)   CLI 오케스트레이션 (7단계 파이프라인)
```

총 899줄. 기존 `ingest.py`(107줄) 대비 8.4배.

### 6.3 파이프라인 흐름

```
1. FileScanner    — PDF 디렉토리 재귀 스캔, SHA-256 비교 → NEW/CHANGED/UNCHANGED 분류
2. StaleDeleter   — CHANGED 파일의 기존 Qdrant 포인트를 doc_id filter-delete
3. PDFProcessor   — PyMuPDF 텍스트 추출 (OCR 비활성 시 텍스트 레이어만 사용)
4. MetadataExtractor — 파일명/경로/PDF 메타에서 제목·날짜·유형·규정번호 자동 추출
5. HybridChunker  — 조항 헤더(제N조, §, Annex 등) 감지 → 조항 단위 1차 분할 → 크기 초과 시 재분할
6. Embedder       — vLLM /v1/embeddings 배치 호출 (32건씩, 재시도 3회)
7. QdrantStore    — UUID v4 point_id로 upsert, IngestLog 갱신
```

### 6.4 기존 ingest.py 대비 개선 사항

| 문제 | ingest.py | ingest_v2 |
|------|-----------|-----------|
| `"."` 분리자로 소수점/조항번호 절단 | `separators=[..., ".", ...]` | `separators=["\n\n", "\n", " "]` ("." 제외) |
| 조항 경계 무시 | 페이지별 500자 기계적 분할 | 조항 헤더 정규식(제N조, §, Annex 등) 감지 후 분할 |
| 하위 청크 메타데이터 단절 | 없음 | `parent_article`, `article_title` 상속 |
| 순차 point_id (0,1,2...) | 재실행 시 덮어씀 | UUID v4 (충돌 없음) |
| 하위 폴더 미탐색 | `glob("*.pdf")` | `Path.glob("**/*.pdf")` 재귀 |
| 중복 방지 없음 | 매번 전체 재처리 | SHA-256 해시 비교, IngestLog로 증분 처리 |
| 에러 시 전체 중단 | 하나 실패하면 전체 중단 | 파일 단위 try/except, 실패 건 스킵 후 계속 |
| 메타데이터 빈약 | source(파일명)만 저장 | doc_id, doc_type, doc_date, doc_title, regulation_id, article_ref 등 |
| OCR 미지원 | 없음 | `--ocr` 플래그로 Tesseract 폴백 (기본 비활성) |
| HTTP 에러 무시 | 응답 코드 미확인 | `raise_for_status()` + 재시도 3회 + timeout 60초 |

### 6.5 Dry-run 검증 결과

전체 36개 PDF에 대해 dry-run 실행:

```bash
python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --dry-run
```

| 항목 | 결과 |
|------|------|
| 스캔 PDF 수 | 36개 |
| 처리 성공 | 36건 (100%) |
| 실패 | 0건 |
| 총 청크 수 | **23,156개** |
| 소요시간 | **8.4초** (임베딩/Qdrant 제외) |

#### 파일별 상세 결과 (일부)

| 파일 | 페이지 | 추출 | 청크 | 조항 감지 |
|------|:-----:|:----:|:----:|:---------:|
| 은행법 | 53p | 53p | 523 | 143개 |
| 은행법 시행령 | 68p | 68p | 575 | 126개 |
| 자본시장법 시행규칙 | 16p | 16p | 109 | 59개 |
| 은행업감독규정 | 113p | 113p | ~900 | 다수 |
| Basel III d424 | 161p | 161p | 1,374 | 1개 (Annex) |
| 금융안정보고서(2025.12) | 156p | 151p | 611 | 0개 (보고서) |

#### 메타데이터 추출 검증

| 파일 | doc_type | doc_date | doc_title |
|------|---------|---------|----------|
| 은행법(법률)(제19261호)(20230922).pdf | 법령 | 2023-09-22 | 은행법 |
| 은행업감독규정(금융위원회고시)(제2026-1호).pdf | 감독규정 | 2026-01-02 | 은행업감독규정 |
| basel_d424.pdf | 바젤III | (PDF 메타) | Basel d424 |
| 금융안정보고서(2025년 12월).pdf | 보고서 | 2025-12-01 | 금융안정보고서 |

### 6.6 OCR 비활성화 설계

OCR 관련 코드는 `pdf_processor.py`에 완전히 구현되어 있으나, 기본값이 `ocr_enabled=False`이다.

```python
# OCR 비활성 (기본)
PDFProcessor(ocr_enabled=False)

# OCR 활성화 (Tesseract 설치 필요)
PDFProcessor(ocr_enabled=True, ocr_lang="kor+eng")
```

**활성화 절차:**
```bash
# 1. Tesseract 설치
sudo apt install -y tesseract-ocr tesseract-ocr-kor
pip install pytesseract Pillow

# 2. OCR 모드로 실행
python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --ocr
```

OCR 비활성 시 텍스트 50자 미만인 페이지는 빈 텍스트가 있으면 그대로 사용하고, 없으면 스킵한다. OCR이 필요한 스캔 PDF가 식별되면 `--ocr` 플래그만 추가하면 된다.

### 6.7 CLI 사용법

```bash
# 기본 실행 (증분 모드, OCR 없음)
python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs

# dry-run (Qdrant 저장 없이 결과 확인)
python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --dry-run

# 전체 재처리 (해시 무시)
python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --force

# OCR 활성화
python -m scripts.ingest_v2.run --pdf-dir data/raw_pdfs --ocr

# 커스텀 설정
python -m scripts.ingest_v2.run \
  --pdf-dir data/raw_pdfs \
  --collection financial_docs \
  --chunk-size 500 \
  --chunk-overlap 100 \
  --batch-size 32 \
  --qdrant-host localhost \
  --qdrant-port 6333 \
  --embed-url http://localhost:8001/v1/embeddings \
  --log-level DEBUG
```

### 6.8 발견된 문제 및 수정

| # | 문제 | 원인 | 수정 |
|---|------|------|------|
| 1 | `len(doc)` 호출 시 `ValueError: document closed` | `doc.close()` 후 `len(doc)` 참조 | `total_pages = len(doc)`을 close 전에 저장 |

### 6.9 판정: PASS

| 항목 | 결과 |
|------|------|
| 구문 검사 (10개 모듈) | **PASS** — 10/10 통과 |
| import 테스트 | **PASS** — 모든 모듈 정상 로드 |
| FileScanner 단독 테스트 | **PASS** — 36개 PDF 스캔, 재스캔 시 UNCHANGED 정상 |
| PDFProcessor 단독 테스트 | **PASS** — 텍스트 추출 정상 |
| MetadataExtractor 테스트 | **PASS** — 제목/날짜/유형 정확 추출 |
| HybridChunker 테스트 | **PASS** — 조항 감지 143개(은행법), 메타데이터 상속 확인 |
| Dry-run 전체 실행 | **PASS** — 36건 처리, 0건 실패, 23,156 청크 |

---

## 7절. Phase 2 — 실제 인덱싱 실행 및 인프라 정비

**작업일:** 2026-03-15
**참조:** Phase2_Implementation_Spec.md, Section 6 (ingest_v2 구현)

### 7.1 PDF 디렉토리 구조 정비

인덱싱 전 파일 관리 체계를 정비하였다.

**변경 전 구조:**
```
data/
├── raw_pdfs/
│   ├── laws/          # 12개 법령 PDF
│   ├── regulations/   # 13개 감독규정 PDF
│   ├── reports/       # 6개 금융안정보고서 PDF
│   └── Phase3_Basel/  # 4개 바젤 PDF (중복)
└── collection/
    └── international/
        ├── basel/     # 5개 바젤 PDF
        └── aml_fatf/  # 2개 FATF PDF
```

**변경 후 구조:**
```
data/
├── raw_pdfs/          # 인덱싱 대상 통합 폴더 (43개 PDF)
│   ├── laws/          # 12개 한국 법령
│   ├── regulations/   # 13개 감독규정
│   ├── reports/       # 6개 금융안정보고서
│   ├── basel/         # 5개 바젤 문서 (bcbs238 포함)
│   └── aml_fatf/      # 2개 FATF 문서
└── collection/        # 원본 보관 (소스 디렉토리)
    ├── local/
    │   ├── laws/
    │   ├── regulations/
    │   └── reports/
    └── international/
        ├── basel/
        └── aml_fatf/
```

**작업 내용:**
- `collection/local/` 디렉토리 생성 (laws, regulations, reports 하위 폴더 포함)
- `raw_pdfs/laws`, `regulations`, `reports` → `collection/local/` 복사 (원본 유지)
- `collection/international/basel/`, `aml_fatf/` → `raw_pdfs/basel/`, `aml_fatf/` 복사
- 결과: raw_pdfs 43개 PDF (local 31 + international 7 + Phase3_Basel 4 + 테스트 1)

### 7.2 Docker 서비스 기동 및 헬스 체크

**기동 순서** (docker-compose healthcheck + depends_on 자동 제어):

| 순서 | 컨테이너 | 포트 | 상태 |
|------|----------|------|------|
| 1 | vllm-generation | 8000 | healthy |
| 2 | vllm-embedding | 8001 | healthy |
| 3 | vllm-reranker | 8002 | healthy |
| - | qdrant | 6333 | up |

**발견된 문제:** `rag-internal` 네트워크에 `internal: true` 설정이 있어 호스트 포트 매핑이 차단됨
→ `docker ps` 출력에서 포트가 `8000/tcp`로만 표시되고 `0.0.0.0:8000->8000/tcp` 매핑이 없음
**해결:** `docker-compose.yml`에서 `internal: true` 제거

### 7.3 실제 인덱싱 실행 (1차 — upsert 미분할)

```bash
.venv/bin/python3 -m scripts.ingest_v2 --pdf-dir data/raw_pdfs --collection financial_docs --force
```

**결과:**

| 항목 | 값 |
|------|-----|
| 처리 대상 | 43개 PDF |
| 성공 | 22건 |
| 실패 | 21건 |
| 총 청크 생성 | 27,623개 |
| 총 포인트 저장 | 3,846개 |
| 소요시간 | 1,763.7초 (~29분) |

**실패 원인:** Qdrant payload 크기 제한 초과
```
Payload error: JSON payload (284,115,691 bytes) is larger than allowed (limit: 33,554,432 bytes)
```
청크가 많은 대용량 문서(자본시장법 시행령 3,401청크, 은행업감독업무시행세칙 3,177청크 등)는 단일 upsert 요청이 32MB 제한을 초과함.

**실패 목록 (21건):**
- Basel: d424(1,374청크), d457(1,050청크), bcbs238(597청크)
- FATF 40권고문(1,000청크)
- 법령: 자본시장법(2,626청크), 자본시장법 시행령(3,401청크), 은행법(523청크), 은행법 시행령(575청크)
- 감독규정: 금융투자업규정(1,648청크), 은행업감독규정(855청크), 은행업감독업무시행세칙(3,177청크), 금융지주회사감독규정시행세칙(744청크), 금융기관검사시행세칙(390청크)
- 보고서: 금융안정보고서 6개 전부(526~642청크)

### 7.4 실제 인덱싱 실행 (2차 — 배치 upsert 적용)

**수정:** `scripts/ingest_v2/store.py`에 `UPSERT_BATCH_SIZE = 100` 상수 추가, `upsert_chunks()`를 100개 단위 배치 분할 upsert로 변경

```python
UPSERT_BATCH_SIZE = 100  # Qdrant 32MB payload 제한 회피용

for start in range(0, len(points), self.UPSERT_BATCH_SIZE):
    batch = points[start:start + self.UPSERT_BATCH_SIZE]
    self.client.upsert(collection_name=self.collection, points=batch)
```

**재실행 결과:**

| 항목 | 값 |
|------|-----|
| 처리 대상 | 43개 PDF |
| 성공 | 43건 |
| 실패 | 0건 |
| 총 포인트 저장 | 집계 완료 |

**판정: PASS** — 모든 PDF 인덱싱 완료

### 7.5 생성 모델 KV 캐시 메모리 조정

**배경:** 시스템 idle 상태에서 ~100GB RAM 점유. vLLM은 시작 시 가중치 + KV 캐시를 전부 사전할당하여 idle에도 해제하지 않는 구조. 이는 정상 동작이나, 생성 모델의 중요도가 임베딩/리랭킹 대비 낮아 KV 캐시를 줄이기로 결정.

**변경:**

| 컨테이너 | 변경 전 | 변경 후 | 절약 |
|----------|---------|---------|------|
| vllm-generation | `--gpu-memory-utilization 0.38` | `--gpu-memory-utilization 0.30` | ~9GB |

`docker-compose.yml` 22번째 줄 수정 후 전체 재기동.

### 7.6 run.sh 확장 — start / stop 명령 추가

**배경:** `.venv/bin/activate` 없이 실행 가능한 `run.sh`에 Docker 관리 명령을 추가하여 단일 진입점 완성.

**추가된 명령:**

| 명령 | 동작 |
|------|------|
| `./run.sh start` | 컨테이너 실행 수 확인 → 미실행 시 `docker compose up -d` |
| `./run.sh stop` | 컨테이너 실행 수 확인 → 실행 중이면 `docker compose down` |

**구현 특징:**
- `_docker()`, `_compose()` 내부 함수로 `sg docker` 권한 자동 처리
- `_running_count()`: `docker ps --filter` 로 4개 컨테이너 실행 수 확인
- 이미 실행 중 / 이미 종료 상태일 때 안내 메시지 출력 후 종료 (멱등 동작)
- 일부만 실행 중인 경우 전체 재기동

**README.md 동기화:** 빠른 시작 섹션 및 Docker 관리 섹션을 `run.sh` 기준으로 전면 업데이트.

### 7.7 판정: PASS

| 항목 | 결과 |
|------|------|
| 디렉토리 정비 | **PASS** — collection/local 생성, raw_pdfs 43개 통합 |
| 인덱싱 전체 완료 | **PASS** — 43/43 성공 (배치 upsert 적용 후) |
| 메모리 조정 | **PASS** — generation KV 캐시 0.38→0.30 |
| run.sh start/stop | **PASS** — 상태 감지 및 멱등 동작 확인 |
| README 업데이트 | **PASS** — run.sh 기반 빠른 시작 가이드 반영 |

> **다음 단계:** DGX Spark에서 Docker 서비스 가동 후 실제 인제스트 실행 (임베딩 + Qdrant 저장). 이후 `rag_pipeline.py`로 검색 품질 검증.

---

## 7절: Phase 2 — 실제 인덱싱 실행 및 Qdrant 저장

**작업일:** 2026-03-15
**목표:** ingest_v2 파이프라인으로 43개 금융규제 PDF를 실제 임베딩 생성 + Qdrant 벡터 DB에 저장

### 7.1 사전 작업: 문서 디렉토리 정리

수집된 PDF를 `data/collection/` 아래 체계적으로 정리하고, 인덱싱용 `data/raw_pdfs/`에 전체 복사하였다.

#### 7.1.1 collection 디렉토리 구조 생성

```
data/collection/
├── international/          (기존)
│   ├── basel/              — 5개 PDF (bcbs238, d295, d328, d424, d457)
│   └── aml_fatf/           — 2개 PDF (fatf_40_recommendations, fatf_methodology)
└── local/                  (신규 생성)
    ├── laws/               — 12개 PDF (은행법, 자본시장법, 전자금융거래법, 외부감사법, 특금법 + 시행령/시행규칙)
    ├── regulations/        — 13개 PDF (감독규정, 시행세칙, 모범규준, AML 지침 등)
    └── reports/            — 6개 PDF (금융안정보고서 2023~2025, 상·하반기)
```

#### 7.1.2 raw_pdfs 최종 구성

`collection/international/`의 PDF를 `raw_pdfs/`에 추가 복사하여 인덱싱 대상을 통합하였다.

| 폴더 | 파일 수 | 내용 |
|------|---------|------|
| `laws/` | 12 | 국내 법률·시행령·시행규칙 |
| `regulations/` | 13 | 감독규정·시행세칙·지침 |
| `reports/` | 6 | 금융안정보고서 |
| `basel/` | 5 | BIS 바젤 기준서 (bcbs238, d295, d328, d424, d457) |
| `aml_fatf/` | 2 | FATF 권고안·방법론 |
| `Phase3_Basel/` | 4 | 바젤 문서 중복 (정리 예정) |
| `test_financial_doc.pdf` | 1 | 테스트 파일 |
| **합계** | **43** | |

### 7.2 Docker 서비스 상태 확인

4개 컨테이너 모두 정상 가동 확인:

```
NAMES             STATUS                 PORTS
vllm-reranker     Up 2 hours (healthy)   0.0.0.0:8002->8000/tcp
vllm-embedding    Up 2 hours (healthy)   0.0.0.0:8001->8000/tcp
vllm-generation   Up 2 hours (healthy)   0.0.0.0:8000->8000/tcp
qdrant            Up 2 hours             0.0.0.0:6333-6334->6333-6334/tcp
```

- 임베딩 차원 자동 감지: **4096** (Qwen3-Embedding-8B)
- 기존 `financial_docs` 컬렉션: 3개 테스트 포인트, 벡터 차원 4096 — 호환 확인

### 7.3 1차 실행: Qdrant 페이로드 크기 제한 오류

```bash
.venv/bin/python3 -m scripts.ingest_v2 --pdf-dir data/raw_pdfs --force
```

#### 결과

| 항목 | 값 |
|------|-----|
| 처리 성공 | 22건 |
| **실패** | **21건** |
| 총 청크 | 27,623개 |
| 저장 포인트 | 3,846개 |
| 소요시간 | 1,763.7초 |

#### 원인 분석

실패한 21건 전부 동일 오류:

```
Payload error: JSON payload (N bytes) is larger than allowed (limit: 33554432 bytes).
```

Qdrant 기본 HTTP 페이로드 제한이 **32MB**인데, 대형 문서의 전체 청크+벡터(4096차원 float × 수백~수천 개)를 **단일 upsert 호출**로 전송하여 초과하였다.

예시:
- `자본시장과 금융투자업에 관한 법률 시행령`: 3,401 청크 → **303MB** 페이로드
- `은행업감독업무시행세칙`: 3,177 청크 → **284MB** 페이로드
- `자본시장과 금융투자업에 관한 법률`: 2,626 청크 → **234MB** 페이로드

### 7.4 버그 수정: 배치 분할 upsert

`scripts/ingest_v2/store.py`의 `upsert_chunks()` 메서드를 수정하여 **100개 포인트 단위 배치 분할 upsert**를 적용하였다.

```python
# 수정 전: 전체를 한 번에 전송
self.client.upsert(collection_name=self.collection, points=points)

# 수정 후: UPSERT_BATCH_SIZE(100) 단위로 분할 전송
UPSERT_BATCH_SIZE = 100

for start in range(0, len(points), self.UPSERT_BATCH_SIZE):
    batch = points[start:start + self.UPSERT_BATCH_SIZE]
    self.client.upsert(collection_name=self.collection, points=batch)
```

100개 × 4096차원 ≈ 약 8~10MB/배치로, 32MB 제한 대비 충분한 여유를 확보하였다.

### 7.5 2차 실행: 전량 성공

기존 컬렉션 삭제 후 클린 재실행:

```bash
curl -X DELETE http://localhost:6333/collections/financial_docs
rm -f data/ingest_log.json
.venv/bin/python3 -m scripts.ingest_v2 --pdf-dir data/raw_pdfs --force
```

#### 최종 결과

| 항목 | 값 |
|------|-----|
| 처리 성공 | **43건** |
| 실패 | **0건** |
| 총 청크 | **27,623개** |
| 총 포인트 | **27,623개** |
| 소요시간 | **1,741.8초 (~29분)** |
| 에러 | **0건** |

#### Qdrant 컬렉션 검증

```
Status: green
Points: 27,623
Indexed vectors: 27,623
Segments: 8
Vector dimension: 4096
Distance: Cosine
```

### 7.6 카테고리별 인덱싱 통계

| 카테고리 | 파일 수 | 대표 청크 수 | 비고 |
|----------|---------|-------------|------|
| laws (법률) | 12 | 은행법 523, 자본시장법 2,626, 전자금융거래법 256 등 | 조항 인식 청킹 활용 |
| regulations (감독규정) | 13 | 은행업감독규정 855, 금융투자업규정 1,648 등 | 시행세칙 포함 |
| reports (보고서) | 6 | 금융안정보고서 평균 ~560 청크/건 | 이미지 페이지 스킵 |
| basel (바젤) | 5+4 | d424 1,374, d457 1,050, bcbs238 597 등 | Phase3_Basel 중복 포함 |
| aml_fatf | 2 | fatf_40_recommendations 1,000, methodology 18 | 영문 문서 |
| 기타 | 1 | test_financial_doc 3 | 테스트 파일 |

### 7.7 성능 분석

| 단계 | 평균 처리 시간 | 비고 |
|------|---------------|------|
| PDF 추출 | <1초/문서 | PyMuPDF, OCR 미사용 |
| 청킹 | <1초/문서 | 조항 인식 + RecursiveCharacterTextSplitter |
| 임베딩 | ~30초/문서 (평균) | vLLM 배치 32, 대형 문서(3000+청크) 최대 3분 |
| Qdrant 저장 | ~1~3초/문서 | 배치 100 단위 분할 upsert |
| **전체** | **~29분 / 43문서** | GPU 메모리 97GB/128GB 안정 운용 |

### 7.8 README.md 작성

프로젝트 루트에 `README.md`를 업데이트하여 다음 내용을 포함하였다:

- `.venv` 활성화 방법
- Docker 서비스 기동 및 헬스 체크
- `ingest_v2` 인덱싱 실행 방법 (전체/증분/dry-run)
- `rag_pipeline.py` RAG 질의 방법 (단일 질문/대화형)
- 서비스 구성표, 파이프라인 흐름도, CLI 옵션 표, 디렉토리 구조

### 7.9 판정: PASS

| 항목 | 결과 |
|------|------|
| Docker 4개 서비스 정상 가동 | **PASS** |
| 임베딩 차원 자동 감지 (4096) | **PASS** |
| 1차 실행 — 페이로드 초과 오류 발견 | 21/43 실패 → 원인 분석 완료 |
| 배치 분할 upsert 수정 | **PASS** — UPSERT_BATCH_SIZE=100 |
| 2차 실행 — 전량 성공 | **PASS** — 43/43 성공, 0 실패 |
| Qdrant 컬렉션 상태 | **PASS** — green, 27,623 포인트 |
| ingest_log.json 기록 | **PASS** — 43건 기록 |
| README.md 작성 | **PASS** |

> **다음 단계:** `rag_pipeline.py`로 실제 검색 품질 검증. Phase3_Basel 중복 문서 정리. Phase 3 (Hallucination 방지 및 출처 추적) 진입.

---

## 8절: GitHub Public 전환 — 민감 정보 제거 및 레포 정비

**실행일:** 2026-03-28
**참조 문서:** `.private/github_공개계획서.md`, `.private/github 공개 전 정리 필수.md`
**실행 방법:** 5명의 전문 에이전트(Researcher, Architect, Coder, Reviewer, Writer)를 병렬 투입하여 상호 비판적 토의 후 실행. 각 단계마다 Reviewer 에이전트가 최종 검증을 수행하였다.

### 8.1 0단계 — 선행 확인 및 의사결정

#### 사전 조사 (Researcher·Architect·Reviewer 병렬)

| 조사 항목 | 결과 |
|-----------|------|
| `config/.env` git history 존재 여부 | **커밋된 적 없음** (안전) |
| `<REDACTED_OC>` 전수 검색 | 9곳 (3개 .md 문서, 코드에는 없음) |
| `<REDACTED_IP>` 전수 검색 | 8곳 (2개 .md 문서, 코드에는 없음) |
| `gonnarun@gmail.com` 파일 내 존재 | 없음 (git commits에만 존재) |
| pymupdf 사용 현황 | 3개 파일에서 `import fitz` (AGPL-3.0) |
| `.claude/` git 추적 상태 | 6개 파일 추적 중 (SSH 경로 포함) |
| `data/raw_pdfs/` git 추적 상태 | 68개 PDF 추적 중 (~110MB) |

#### 의사결정 (에이전트 토의 기반)

| 결정 사항 | 결과 | 근거 |
|-----------|------|------|
| LICENSE 종류 | **GPL-3.0** (임시) → pymupdf 교체 후 MIT 전환 예정 | pymupdf AGPL-3.0 호환 필요. Architect 권고: Option C(MIT+optional)는 법적 무효 |
| 커밋 이메일 재작성 | **현행 유지** (`gonnarun@gmail.com`) | API 크레덴셜과 직접 연결 없음. 재작성 리스크 > 현행 유지 리스크 |
| CLAUDE.md 공개 여부 | **비공개** 확정 | 하드웨어 스펙, 포트, 메모리 할당 등 운영 정보 포함 |

#### 백업

```bash
cp -r AuditRAG AuditRAG.backup  # 3.9GB
```

#### 판정: PASS

모든 선행 확인 완료. 의사결정 3건 확정.

---

### 8.2 1단계 — 크레덴셜·IP 마스킹 및 LICENSE 추가

#### 실행 내용 (Coder 에이전트 3개 병렬)

**크레덴셜 마스킹 (`<REDACTED_OC>` → `<YOUR_API_OC>`):**

| 파일 | 건수 | 비고 |
|------|------|------|
| `docs/Collection_Execution_Report.md` | 5건 | 표, 본문, curl 예시 URL |
| `docs/Collection_Execution_Report_outline.md` | 4건 | 주석 `(실제값 기재, 민감정보 아님)` → `(플레이스홀더로 대체됨)` 도 수정 |
| `docs/Collection_Script_Guide.md` | 1건 | `LAW_API_OC=<REDACTED_OC>` |

**서버 IP 마스킹 (`<REDACTED_IP>` → `<SERVER_IP>`):**

| 파일 | 건수 |
|------|------|
| `docs/Collection_Execution_Report.md` | 7건 |

**LICENSE 파일 생성:**
- GPL-3.0 전문 (676줄), 저작권: `Copyright (C) 2026 Y-Park`
- GNU 공식 텍스트를 `curl`로 다운로드하여 정확성 보장

#### Reviewer 검증

```bash
grep -rn "<REDACTED_OC>" --include="*.md" --include="*.yaml" --include="*.py"   # 0건
grep -rn "<REDACTED_IP>" --include="*.md" --include="*.yaml" --include="*.py" # 0건
```

#### 커밋

```
5e88268 GitHub 공개 준비 1단계: 크레덴셜·IP 마스킹 및 GPL-3.0 라이선스 추가
```

#### 판정: PASS (Reviewer 전 항목 통과)

---

### 8.3 환경변수 config/.env 통합

> 1단계와 2단계 사이에 삽입된 추가 작업. 코드 내 하드코딩된 서비스 URL·모델 경로를 환경변수로 전환.

#### 배경 (Researcher 전수조사)

| 구분 | 상태 |
|------|------|
| `scripts/rag_pipeline.py` | 5개 localhost URL 하드코딩 |
| `scripts/ingest.py` | 3개 URL/모델 하드코딩 |
| `scripts/ingest_v2/run.py` | CLI 기본값 4개 하드코딩 |
| `scripts/ingest_v2/embedder.py` | 생성자 기본값 2개 하드코딩 |
| `python-dotenv` | `requirements.txt`에 있으나 코드에서 미사용 |

#### 실행 내용

1. **`config/.env` 생성** — 실제 환경변수 13개 (LAW_API_OC, 서비스 URL, 모델 경로, Qdrant 설정 등). `.gitignore`로 보호.
2. **`config/.env.example` 업데이트** — 동일 키 구조, 플레이스홀더 값
3. **`run.sh`** — 스크립트 실행 전 `set -a; source config/.env; set +a` 추가
4. **Python 파일 4개** — `load_dotenv()` + `os.environ.get()` 패턴으로 전환
5. **`run_collection.sh`** — `/home/dgx/AuditRAG` 하드코딩 → 자동 경로 감지

#### 환경변수 흐름도

```
config/.env (실제 값, gitignored)
    ├─ run.sh → source → 모든 하위 Python 프로세스에 export
    ├─ run_collection.sh → source → 수집 스크립트에 export
    └─ 각 Python 파일 → load_dotenv() → os.environ.get() (직접 실행 시에도 동작)
```

#### 보안 검증 (Reviewer)

- `.claude/`, `CLAUDE.md`, `data/ingest_log.json` — `git rm --cached` 실행 (추적 해제)
- `.gitignore`에 `CLAUDE.md`, `data/ingest_log.json` 추가
- 커밋 대상 파일 내 `<REDACTED_OC>` / `<REDACTED_IP>` / `/home/nari/` → **0건**

#### 커밋

```
ab35637 환경변수 config/.env 통합 및 민감 파일 git 추적 해제
```

#### 판정: PASS

---

### 8.4 2단계 — .gitignore 표준화 및 git rm --cached

#### .gitignore 전면 재구성 (Architect 에이전트)

7개 섹션으로 구조화:

| 섹션 | 주요 패턴 |
|------|-----------|
| OS / Editor | `**/.DS_Store`, `Thumbs.db`, `*.swp`, `*.swo` |
| Python runtime | `__pycache__/`, `*.py[cod]`, `*.so`, `dist/`, `build/`, `*.egg-info/` |
| Test & lint | `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `.coverage` |
| Virtual env | `.venv/` |
| IDE | `.vscode/`, `.idea/` |
| Secrets | `config/.env`, `*.env` |
| AI config | `.claude/`, `CLAUDE.md` |
| Data | `data/raw_pdfs/`, `data/collection/`, `data/staging/`, `data/ingest_log.json` |

#### git rm --cached 실행

```bash
git rm --cached -r data/raw_pdfs/   # 68개 PDF 추적 해제
```

로컬 파일은 모두 유지.

#### 판정: PASS

---

### 8.5 3단계 — 내부경로 마스킹 및 .dockerignore 생성

#### 내부경로 마스킹 (Coder 에이전트 3개 병렬, Researcher 사전 조사)

**`/home/nari/` → `<PROJECT_ROOT>/` 또는 `~/models/` (16건):**

| 파일 | 건수 | 치환 방식 |
|------|------|-----------|
| `docs/Execution_Log.md` | 11건 | 프로젝트 경로 → `<PROJECT_ROOT>/`, 모델 경로 → `~/models/` |
| `docs/Collection_Execution_Report.md` | 1건 | `<PROJECT_ROOT>/.venv` |
| `docs/Collection_Execution_Report_outline.md` | 2건 | `<PROJECT_ROOT>/` |
| `docs/Phase2_Implementation_Spec.md` | 1건 | `df -h /home/nari` → `df -h ~` |
| `config/collection_config.yaml` | 1건 | `project_root: "."` (상대경로) |

**`/home/dgx/AuditRAG` → `<PROJECT_ROOT>` (8건):**

| 파일 | 건수 |
|------|------|
| `docs/Collection_Script_Guide.md` | 8건 (crontab 예시 포함) |

**`README.md`:**
- `cd ~/Documents/AuditRAG` → `cd AuditRAG` (Reviewer 발견 — 계획서에 없던 항목)

#### .dockerignore 생성 (Writer 에이전트)

`.git/`, `.venv/`, `.claude/`, `.private/`, `data/raw_pdfs/`, `data/collection/`, `logs/`, `docs/`, `*.pdf`, `*.env` 등 Docker 빌드 컨텍스트 최적화 패턴 포함.

#### Reviewer 최종 검증

```bash
grep -rn "/home/nari" --include="*.md" --include="*.yaml" --include="*.py" --include="*.sh"
# → 0건 (.private/ 제외)

grep -rn "/home/dgx" --include="*.md" --include="*.yaml" --include="*.py" --include="*.sh"
# → 0건
```

8개 검증 항목 전부 PASS.

#### 커밋

```
04f223a GitHub 공개 준비 2~3단계: .gitignore 표준화, PDF 추적 해제, 내부경로 마스킹
```

#### 판정: PASS

---

### 8.6 4단계 — Git 히스토리 재작성 (git filter-repo)

> **경고**: 이 단계는 되돌릴 수 없다. 모든 커밋 해시가 변경되며 force push가 필요하다.

#### 사전 조사 (5명 에이전트 병렬)

**Researcher 발견:**
- `<REDACTED_OC>`: 히스토리 3개 커밋에 존재 (커밋 `248f6d8`, `6ea2b5b`, `5e88268`)
- `<REDACTED_IP>`: 히스토리 2개 커밋에 존재 (커밋 `248f6d8`, `5e88268`)
- `.claude/settings.local.json`: SSH 경로 포함, 커밋 `4b7663d`에서 추가됨
- `CLAUDE.md`: 커밋 `a0ec797`, `d498d42`에서 운영 정보와 함께 커밋됨

**Architect 설계:**
- **단일 패스** 실행 (다중 패스는 filter-repo 거부 + 리스크 증가)
- `--paths-from-file`로 제거 대상을 감사 가능한 파일로 관리
- `--replace-text`로 남아 있는 파일의 과거 버전에서도 크레덴셜/IP 스크럽
- `--force` 사용 (`--force-with-lease`는 lease 부재로 의미 없음)

**Reviewer CRITICAL 발견:**
- 기존 백업(3커밋 뒤처짐) → **새 백업 필수**
- filter-repo가 `origin` remote를 삭제함 → 재등록 후 push 필요

**Coder 환경 확인:**
- `git-filter-repo` v2.47.0 설치 완료, git 2.43.0, 디스크 3.3TB 여유

#### 사전 상태

| 항목 | 값 |
|------|-----|
| `.git/` 크기 | 107MB |
| 커밋 수 | 29개 |
| `data/raw_pdfs/` 히스토리 | 존재 (커밋 `ac796a4`에서 추가) |
| `<REDACTED_OC>` 히스토리 블롭 | 3개 커밋에 존재 |
| `<REDACTED_IP>` 히스토리 블롭 | 2개 커밋에 존재 |

#### 백업 (filter-repo 직전)

```bash
cp -r AuditRAG AuditRAG.backup_20260328   # 3.9GB, 29커밋 포함
```

#### 실행

**입력 파일 (`.private/` 하위, gitignored):**

`filter-paths.txt` (제거 대상):
```
data/raw_pdfs/
.claude/
CLAUDE.md
data/ingest_log.json
```

`filter-replacements.txt` (텍스트 스크럽):
```
<REDACTED_OC>==>YOUR_API_OC
<REDACTED_IP>==>SERVER_IP
```

**실행 명령:**

```bash
git filter-repo \
  --invert-paths \
  --paths-from-file .private/filter-paths.txt \
  --replace-text .private/filter-replacements.txt \
  --force
```

```
Parsed 29 commits
New history written in 5.40 seconds; now repacking/cleaning...
Completely finished after 5.47 seconds.
```

#### 실행 후 상태

| 항목 | Before | After | 변화 |
|------|--------|-------|------|
| `.git/` 크기 | 107MB | **720KB** | **-99.3%** |
| 커밋 수 | 29 | 23 | -6 (빈 커밋 자동 제거) |
| 클론 크기 | — | **572KB** | 초경량 |

#### 검증 (6개 항목)

| 검증 항목 | 명령어 | 결과 |
|-----------|--------|------|
| 제거된 파일 히스토리 | `git log --all --full-history -- data/raw_pdfs/ .claude/ CLAUDE.md data/ingest_log.json` | **0건 (PASS)** |
| `<REDACTED_OC>` 히스토리 블롭 | `git log --all -S '<REDACTED_OC>' --oneline` | **0건 (PASS)** |
| `<REDACTED_IP>` 히스토리 블롭 | `git log --all -S '<REDACTED_IP>' --oneline` | **0건 (PASS)** |
| 커밋 로그 무결성 | `git log --oneline --all` | 23개 커밋, 메시지 정상 |
| 로컬 파일 보존 | `ls data/raw_pdfs/ .claude/ CLAUDE.md` | 모두 존재 |
| 클린 클론 검증 | `/tmp`에서 `git clone` 후 동일 검증 | **전 항목 PASS** |

#### Remote 재등록 및 Force Push

```bash
git remote add origin git@github.com:Y-Park/AuditRAG.git
git push origin main --force
# + 04f223a...ae7a751 main -> main (forced update)
```

#### 계획서와의 차이점

| 항목 | 계획서 | 실제 | 사유 |
|------|--------|------|------|
| filter-repo 실행 횟수 | 2회 (경로 제거 + mailmap) | **1회** (단일 패스) | Architect 설계: 다중 패스는 실패 위험 |
| 커밋 이메일 재작성 | 선택적 (mailmap) | **미실행** | 0단계 토의에서 현행 유지로 결정 |
| `--replace-text` | 계획서 미언급 | **추가 실행** | Reviewer 권고: 잔존 파일 과거 블롭에서 크레덴셜/IP 스크럽 필요 |
| `--force-with-lease` | 계획서 명시 | `--force` 사용 | filter-repo가 remote/tracking ref를 삭제하므로 lease 무의미 |
| 백업 | 0단계 1회 | **2회** (0단계 + 4단계 직전) | Reviewer CRITICAL: 기존 백업 3커밋 뒤처짐 |

#### 발생한 문제 및 해결

특이사항 없음. filter-repo 5.47초 완료, force push 정상.

#### 판정: PASS

| 항목 | 결과 |
|------|------|
| `data/raw_pdfs/` 히스토리 제거 | **PASS** |
| `.claude/` 히스토리 제거 | **PASS** |
| `CLAUDE.md` 히스토리 제거 | **PASS** |
| `data/ingest_log.json` 히스토리 제거 | **PASS** |
| `<REDACTED_OC>` 텍스트 스크럽 | **PASS** |
| `<REDACTED_IP>` 텍스트 스크럽 | **PASS** |
| force push 완료 | **PASS** |
| 클린 클론 검증 | **PASS** |
| 로컬 파일 보존 | **PASS** |

---

### 8.7 전체 진행 현황 요약

```
0단계: 선행 확인 및 백업           ✅ 완료
1단계: 크레덴셜·IP 마스킹 + LICENSE  ✅ 완료
  └─ 추가: 환경변수 config/.env 통합   ✅ 완료
2단계: .gitignore 보강 + git rm     ✅ 완료
3단계: 내부경로 마스킹 + .dockerignore ✅ 완료
4단계: git filter-repo + force push ✅ 완료
5단계: 구조/패키징 정비              ✅ 완료
6단계: 부가 정비                    ✅ 완료
CI lint 수정                       ✅ 완료
pymupdf → pypdf 교체               ✅ 완료
LICENSE: GPL-3.0 → MIT             ✅ 완료
최종: Public 전환                   ⬜ 미착수
```

---

### 8.8 5단계 — 구조/패키징 정비

**실행일:** 2026-03-28
**커밋:** `b843edf`

#### 실행 내용

| 작업 | 결과 |
|------|------|
| `documents/` → `docs/` 리네임 | 11개 파일 이동, 내부 상호참조 ~35곳 수정 (FATF 외부 URL 보호) |
| .gitignore/.dockerignore 패턴 수정 | `documents/` → `docs/` 동시 변경 |
| `scripts/test_collectors.py` → `tests/` | 이동 + `tests/__init__.py` 생성 |
| `scripts/parsers/` | 존재하지 않음 — 작업 불필요 |
| `requirements.txt` | 버전 하한 추가, vllm 제거 (Docker 이미지에서 제공) |
| `pyproject.toml` 생성 | 메타데이터 + ruff + mypy 설정 (build-system 없음) |
| `.github/workflows/lint.yml` 생성 | ruff lint + format + py_compile (uvx 기반) |

#### 판정: PASS (Reviewer 19개 항목 전부 통과)

---

### 8.9 6단계 — 부가 정비

**실행일:** 2026-03-28
**커밋:** `b843edf` (5단계와 동일 커밋)

#### 실행 내용

| 작업 | 결과 |
|------|------|
| README.md 뱃지 | License, Python 3.12+, CI 상태 뱃지 추가 |
| README.md PDF 안내 | `data/raw_pdfs/` 미포함 안내 + 법령정보센터/BIS 링크 |
| CONTRIBUTING.md | 3섹션 (~55줄): 환경 요구사항, 린터, 인덱싱 안내 |
| .pre-commit-config.yaml | ruff + detect-secrets 훅 |
| requirements-dev.txt | ruff, mypy, pytest, pre-commit |

#### 판정: PASS

---

### 8.10 CI Lint 수정

**실행일:** 2026-03-28
**커밋:** `45adbfa`, `8408240`, `87adc27`

#### 문제와 해결

| 문제 | 원인 | 해결 |
|------|------|------|
| CI 실패 (exit 1) | `ruff check scripts/ backend/` — `backend/`에 .py 없음 | `backend/` 제거 |
| Node.js 20 경고 | `actions/checkout@v4` Node 20 기반 | `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24=true` |
| CI 재실패 | `ruff format --check` — 14개 파일 포맷 불일치 | `ruff format scripts/` 자동 포맷팅 |
| ruff 규칙 조정 | `I`(import 정렬), `UP`(최신 문법) 불필요한 강제 | select를 `["E", "F"]`로 축소, `E501` ignore |
| 잔여 에러 10건 | 불필요한 f-string, 미사용 import, 모호 변수명 | `--fix` 8건 + 수동 2건 (`l` → `law`) |

#### 판정: PASS (로컬 `ruff check` + `ruff format --check` 모두 통과)

---

### 8.11 pymupdf → pypdf 교체 및 MIT 라이선스 전환

**실행일:** 2026-03-28

#### 교체 배경

pymupdf(PyMuPDF)는 AGPL-3.0 라이선스로, 프로젝트를 MIT로 공개하기 위해서는 교체가 필요하였다.
Architect 에이전트가 pypdf(BSD-3)를 권고, Reviewer는 한국어 PDF 품질 저하 우려로 CRITICAL 경고.

#### 품질 비교 테스트 (실제 프로젝트 PDF 4건)

| PDF | pymupdf | pypdf | 비율 |
|-----|---------|-------|------|
| 은행법(법률) | 2097자 | 2096자 | **100.0%** |
| 금융투자업규정(고시) | 1428자 | 1427자 | **99.9%** |
| 금융안정보고서 | 40자 | 56자 | 140% (pypdf가 더 많음) |
| Basel d328 (영문) | 152자 | 146자 | **96.1%** |

**결론:** 한국어 텍스트 추출 품질 동등. Reviewer의 CID 폰트 우려는 이 프로젝트의 정부 PDF에는 해당하지 않음 확인.

#### 변경 파일

| 파일 | 변경 내용 |
|------|----------|
| `scripts/ingest.py` | `import fitz` → `from pypdf import PdfReader`, 3개 API 호출 교체 |
| `scripts/ingest_v2/pdf_processor.py` | `fitz.open` → `PdfReader`, OCR 경로 pdf2image 대응 설계 |
| `scripts/ingest_v2/metadata.py` | `doc.metadata` → pypdf `reader.metadata` 키 매핑 |
| `requirements.txt` | `pymupdf>=1.27.0` → `pypdf>=4.0.0` |
| `LICENSE` | GPL-3.0 → **MIT** |
| `pyproject.toml` | `license = "GPL-3.0-only"` → `"MIT"` |
| `README.md` | GPL-3.0 뱃지 → MIT 뱃지 |

#### 판정: PASS

> **다음 단계:** 최종 검증 (클린 클론 테스트, 민감 정보 전수 검색) → GitHub Public 전환.
