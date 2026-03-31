# Local Financial RAG & Compliance Assistant

> **문서 요약:** 16주 전체 프로젝트 로드맵. DGX Spark 하드웨어 환경, 기술 스택(vLLM, Qdrant, LangChain, FastAPI, React), Phase 1~6 단계별 구현 계획, 설치 가이드를 포함한다. 모든 작업의 기준 문서이며, 실제 실행 결과는 `Execution_Log.md`에 기록한다.

**"금융권 규제문서를 이해하는 온프레미스 AI 시스템"**

---

## 1. 프로젝트 개요

금융권의 데이터 외부반출 금지 규제에 대응하여, 온프레미스 환경에서 금융규제 문서(바젤III, K-IFRS, 전자금융거래법 등)를 이해하고 질의응답할 수 있는 RAG 기반 AI 시스템을 구축한다. NVIDIA DGX Spark 1대를 기반으로 시작한다.

### 하드웨어 환경: NVIDIA DGX Spark

| 항목 | 사양 |
|------|------|
| 프로세서 | NVIDIA GB10 Grace Blackwell Superchip (20코어 ARM) |
| GPU 성능 | 1 PFLOP (FP4), 1,000 TOPS 추론 |
| 메모리 | 128GB LPDDR5x 통합 메모리 (273 GB/s) |
| 스토리지 | 4TB SSD |
| 네트워크 | 듀얼 QSFP 200Gb/s (2대 클러스터링 가능) |
| 소프트웨어 | DGX OS, NVIDIA NIM, CUDA toolkit 사전설치 |

> **통합 메모리(Unified Memory)란?**
> DGX Spark는 일반 서버와 달리 CPU와 GPU가 128GB 메모리를 **공유**한다. 별도의 GPU VRAM이 없으므로, 모델이 사용하는 메모리와 OS가 사용하는 메모리가 같은 풀에서 할당된다. 이 점은 메모리 설정 시 반드시 고려해야 한다.

---

## 2. LLM 선정: Qwen3.5 계열

### 원안(Llama 4 Scout)을 변경한 이유

Llama 4 Scout(109B 총 파라미터, 17B 활성)는 INT4 양자화 시 약 55GB로 DGX Spark에서 구동 가능하지만, **한국어가 공식 지원 언어 12개에 포함되지 않는다.** 금융규제 문서가 대부분 한국어인 본 프로젝트에서는 치명적 약점이다.

### 선정 모델: Qwen3.5 (2026년 2~3월 릴리즈)

Qwen3.5는 Alibaba Qwen 팀의 최신 모델 시리즈로, **201개 언어 지원(한국어 포함)**, Gated Delta Networks + MoE 아키텍처, Apache 2.0 라이선스를 갖추고 있다.

**Qwen3.5 모델 라인업:**

| 시리즈 | 모델 | 파라미터 | 출시일 | 비고 |
|--------|------|----------|--------|------|
| Flagship | Qwen3.5-397B-A17B | 397B 총 / 17B 활성 (MoE) | 2026.02.16 | DGX Spark 1대로는 불가 |
| Medium | **Qwen3.5-122B-A10B** | 122B 총 / 10B 활성 (MoE) | 2026.02.24 | 1M+ 컨텍스트, Q4시 ~60GB |
| Medium | **Qwen3.5-35B-A3B** | 35B 총 / 3B 활성 (MoE) | 2026.02.24 | Q8시 ~37GB, 추론 속도 우수 |
| Medium | **Qwen3.5-27B** | 27B (Dense) | 2026.02.24 | 800K+ 컨텍스트, ~20GB (Q4) |
| Small | Qwen3.5-9B | 9B | 2026.03.02 | 온디바이스, 경량 보조용 |

### 권장 구성: DGX Spark 최적 조합

| 모델 | 역할 | 메모리 사용 | 선정 이유 |
|------|------|------------|-----------|
| **Qwen3.5-35B-A3B** | 메인 생성 모델 | Q8: ~37GB | 3B 활성으로 빠른 추론, 한국어 우수, Sonnet 4.5급 성능 |
| **Qwen3-Embedding-8B** | 문서 임베딩 | ~16GB (FP16) | MTEB 다국어 1위 (70.58점) |
| **Qwen3-Reranker-8B** | 검색 리랭킹 | ~16GB (FP16) | 2단계 검색으로 정밀도 대폭 향상 |

> **대안:** 복잡한 금융 추론이 필요한 경우 Qwen3.5-122B-A10B (Q4, ~60GB)를 메인 모델로 교체 가능. 단, 임베딩/리랭커와 동시 구동 시 메모리 주의.

**DGX Spark 128GB 메모리 할당 예시 (기본 구성):**

```
Qwen3.5-35B-A3B (Q8)    : ~37GB
Qwen3-Embedding-8B      : ~16GB
Qwen3-Reranker-8B       : ~16GB
Vector DB (Qdrant)       : ~10GB
OS + 시스템 오버헤드      : ~8GB
FastAPI + 프론트엔드      : ~4GB
──────────────────────────────────
합계                     : ~91GB / 128GB (여유 37GB)
```

여유 메모리가 충분하므로 추후 모델 업그레이드(122B-A10B)나 동시 사용자 증가에 대응할 수 있다.

### 벤치마크 대상 (Phase 1에서 비교 평가)

- **Qwen3.5-35B-A3B** vs **Qwen3.5-27B**: MoE vs Dense, 속도 vs 정확도 트레이드오프
- **Qwen3.5-122B-A10B** (Q4): 복잡한 규제 해석 능력 평가
- **DeepSeek-R1-Distill-Qwen-32B**: 멀티홉 금융 추론 비교

---

## 3. 프로젝트 목표

### 1차 목표 (MVP, 8주)
- 금융감독원 공시문서 및 바젤III 한글 번역본 기반 RAG 파이프라인 구축
- 리스크 조항 요약 및 Q&A 인터페이스 (CLI/Web)
- 문서 출처 추적 기능 (Hallucination 방지)

### 2차 목표 (확장, 4주)
- FastAPI + React 풀스택 데모 웹앱
- 다중 문서 비교 분석 기능
- 사용자 피드백 기반 응답 품질 개선 루프

### 3차 목표 (고도화, 4주)
- K-IFRS, 전자금융거래법 등 도메인 확장
- 한/영 규제문서 교차 검색
- LangGraph 기반 멀티스텝 에이전트 (조항 비교, 변경사항 추적)

---

## 4. 기술 스택

```
┌─────────────────────────────────────────────────────┐
│                    Frontend                          │
│              React + TailwindCSS                     │
├─────────────────────────────────────────────────────┤
│                    Backend API                       │
│              FastAPI (Python 3.11+)                  │
├─────────────────────────────────────────────────────┤
│               RAG Orchestration                      │
│         LangChain / LangGraph                        │
│   ┌──────────┬──────────┬──────────────────┐        │
│   │ Retriever│ Reranker │ Generation Model │        │
│   │ Qwen3    │ Qwen3    │ Qwen3.5-35B-A3B │        │
│   │ Embed-8B │ Rank-8B  │ (vLLM serving)  │        │
│   └──────────┴──────────┴──────────────────┘        │
├─────────────────────────────────────────────────────┤
│               Vector Database                        │
│          Qdrant (self-hosted)                        │
├─────────────────────────────────────────────────────┤
│            Document Processing                       │
│   PDF Parser + Chunking + Metadata Extraction        │
│   (PyMuPDF, Unstructured, LangChain Splitters)      │
├─────────────────────────────────────────────────────┤
│               Infrastructure                         │
│   NVIDIA DGX Spark (DGX OS, CUDA, NIM)              │
│   Docker / Docker Compose                            │
└─────────────────────────────────────────────────────┘
```

---

## 5. vLLM 설치 및 모델 배포 상세 가이드

> 이 섹션은 LLM·인프라 경험이 적은 엔지니어도 따라할 수 있도록 **단계별 명령어와 설명**을 포함한다.

### 5.1 사전 준비: DGX Spark 초기 환경 확인

DGX Spark를 처음 켜면 DGX OS가 설치되어 있고, CUDA toolkit과 Docker가 사전 구성되어 있다. 먼저 이것들이 정상인지 확인한다.

#### Step 1: 시스템 기본 확인

```bash
# OS 버전 확인 (DGX OS는 Ubuntu 기반)
cat /etc/os-release

# CPU 아키텍처 확인 — "aarch64"가 출력되어야 함 (ARM64)
uname -m

# CUDA 버전 확인 — DGX Spark에는 CUDA 12.x가 사전설치됨
nvcc --version

# GPU 상태 확인 — GPU 이름과 메모리가 표시되면 정상
nvidia-smi
```

> **왜 확인하나?** vLLM은 CUDA 버전에 따라 설치 방법이 달라진다. `nvidia-smi`가 실패하면 드라이버 문제이므로 이후 단계를 진행할 수 없다.

**오류 시 참조:**
- `nvcc: command not found` → CUDA toolkit PATH 설정: [NVIDIA CUDA Installation Guide](https://docs.nvidia.com/cuda/cuda-installation-guide-linux/)
- `nvidia-smi` 실패 → 드라이버 재설치: [NVIDIA Driver Installation](https://docs.nvidia.com/datacenter/tesla/tesla-installation-notes/)

#### Step 2: Docker 및 NVIDIA Container Toolkit 확인

```bash
# Docker 설치 확인
docker --version

# NVIDIA Container Toolkit 확인 — GPU가 Docker 안에서 작동하는지 테스트
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
```

위 명령에서 GPU 정보가 표시되면 Docker GPU 환경이 정상이다.

**오류 시 참조:**
- `docker: command not found` → [Docker 공식 설치 가이드](https://docs.docker.com/engine/install/ubuntu/)
- `could not select device driver` → NVIDIA Container Toolkit 설치 필요: [NVIDIA Container Toolkit 설치](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)

#### Step 3: Python 환경 설정

vLLM은 Python 3.9~3.12를 지원한다. 시스템 Python을 직접 쓰지 말고 **가상환경을 만들어 사용**한다.

```bash
# Python 버전 확인
python3 --version

# 가상환경 생성 (venv 방식 — 가장 간단)
python3 -m venv ~/vllm-env

# 가상환경 활성화
source ~/vllm-env/bin/activate

# pip 최신화
pip install --upgrade pip setuptools wheel
```

> **conda vs venv?** DGX Spark에는 conda가 기본 설치되어 있지 않다. venv로 충분하며, 추가 설치 없이 바로 사용 가능하다. conda를 선호하면 [Miniforge](https://github.com/conda-forge/miniforge)를 설치하면 된다 (ARM64 지원).

---

### 5.2 vLLM 설치

> **DGX Spark는 ARM64(Grace CPU) 아키텍처다.** Docker Hub의 `vllm/vllm-openai:latest`는 AMD64 전용이므로, 그대로 사용하면 `exec format error`가 발생한다. **반드시 NVIDIA NGC의 ARM64 호환 이미지를 사용**해야 한다.

#### 표준 배포: NVIDIA NGC Docker 이미지

DGX 환경에서는 NVIDIA NGC(NVIDIA GPU Cloud)가 제공하는 컨테이너를 사용하는 것이 표준이다. CUDA, PyTorch, vLLM 등 모든 의존성이 ARM64용으로 패키징되어 있어 환경 충돌 위험이 없다.

```bash
# NGC 인증 (NGC API Key 필요: https://org.ngc.nvidia.com/setup)
docker login nvcr.io
# Username: $oauthtoken
# Password: <NGC API Key>

# NGC에서 DGX Spark(ARM64) 호환 vLLM 이미지 실행
# 3개 모델 동시 구동을 위해 gpu-memory-utilization을 0.30으로 설정
docker run -d \
  --name vllm-server \
  --gpus all \
  --shm-size=16g \
  -v ~/models:/models \
  -p 8000:8000 \
  nvcr.io/nvidia/vllm:v0.8.3-arm64 \
  --model /models/Qwen3.5-35B-A3B \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.30 \
  --trust-remote-code
```

> **이미지 태그 확인:** NGC 카탈로그에서 최신 ARM64 태그를 확인한다. 위 `v0.8.3-arm64`는 예시이며, 실제 태그는 [NGC vLLM 카탈로그](https://catalog.ngc.nvidia.com/orgs/nvidia/containers/vllm)에서 확인해야 한다.

| 옵션 | 설명 |
|------|------|
| `--gpus all` | 컨테이너에서 모든 GPU를 사용 |
| `--shm-size=16g` | 공유 메모리. **생략하면 `Bus error` 발생** (기본 64MB로는 부족) |
| `-v ~/models:/models` | 호스트의 모델 파일을 컨테이너에서 `/models`로 접근 |
| `--max-model-len 8192` | 최대 시퀀스 길이. 클수록 메모리 사용 증가 |
| `--gpu-memory-utilization 0.30` | **통합메모리의 30%만 할당** — 임베딩·리랭커·Qdrant와 메모리를 나눠야 하므로 |
| `--trust-remote-code` | Qwen 모델의 커스텀 코드 실행 허용 |

> **`--gpu-memory-utilization` 값 기준:**
> - `0.30` (약 38GB): 3개 모델 동시 실행 시 메인 모델 할당량 — **본 문서의 모든 예시에서 이 값을 사용**
> - `0.50` (약 64GB): 메인 모델만 단독 실행하는 경우
> - `0.70` 초과는 통합메모리 환경에서 OS 불안정을 유발할 수 있으므로 사용하지 않는다

**오류 시 참조:**
- `exec format error` → AMD64 이미지를 ARM64에서 실행한 것. NGC ARM64 이미지로 교체
- `docker: Error response from daemon: could not select device driver` → [NVIDIA Container Toolkit 설치](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- `shm_open failed: No space left on device` → `--shm-size` 값 증가

#### 대안: NGC에 적합한 이미지가 없을 때

NGC에서 ARM64 호환 vLLM 이미지를 찾을 수 없는 경우, 소스에서 직접 빌드한다. 빌드 시간은 30분~1시간 소요된다.

```bash
# 빌드 도구 설치
sudo apt-get update && sudo apt-get install -y build-essential cmake git

# 가상환경 활성화
source ~/vllm-env/bin/activate

# PyTorch 설치 (CUDA 12.x 호환)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124

# vLLM 소스 빌드
git clone https://github.com/vllm-project/vllm.git && cd vllm
MAX_JOBS=4 pip install -e .     # MAX_JOBS로 병렬 빌드 수 제한 (메모리 부족 방지)
```

> **빌드 실패 시:** `CUDA_HOME=/usr/local/cuda`를 환경변수로 설정한 뒤 재시도한다. ARM64 관련 이슈는 [vLLM GitHub Issues (aarch64)](https://github.com/vllm-project/vllm/issues?q=aarch64)에서 확인한다.

---

### 5.3 모델 다운로드

#### Step 1: Hugging Face CLI 설치 및 로그인

```bash
pip install huggingface_hub[cli]

# Hugging Face 계정 토큰으로 로그인
# 토큰 발급: https://huggingface.co/settings/tokens
huggingface-cli login
```

#### Step 2: 모델 다운로드

```bash
# 모델 저장 디렉토리 생성
mkdir -p ~/models

# Qwen3.5-35B-A3B 메인 생성 모델 다운로드 (~37GB, Q8 양자화 버전)
huggingface-cli download Qwen/Qwen3.5-35B-A3B \
  --local-dir ~/models/Qwen3.5-35B-A3B

# Qwen3-Embedding-8B 임베딩 모델 다운로드 (~16GB)
huggingface-cli download Qwen/Qwen3-Embedding-8B \
  --local-dir ~/models/Qwen3-Embedding-8B

# Qwen3-Reranker-8B 리랭커 모델 다운로드 (~16GB)
huggingface-cli download Qwen/Qwen3-Reranker-8B \
  --local-dir ~/models/Qwen3-Reranker-8B
```

> **다운로드 시간:** 각 모델은 수십 GB이므로 네트워크 속도에 따라 수십 분~수 시간 소요된다. `--resume-download` 옵션은 기본 활성화되어 있으므로 중단 후 재실행하면 이어받기가 된다.

#### Step 3: 오프라인 환경 (폐쇄망) 대응

금융권은 인터넷 접속이 제한될 수 있다. 이 경우:

```bash
# === 인터넷이 되는 PC에서 ===

# 1. 모델 파일 다운로드
huggingface-cli download Qwen/Qwen3.5-35B-A3B \
  --local-dir ./Qwen3.5-35B-A3B

# 2. USB/외장 SSD 등으로 파일 복사

# === DGX Spark (폐쇄망)에서 ===

# 3. 모델 파일을 지정 디렉토리로 복사
cp -r /media/usb/Qwen3.5-35B-A3B ~/models/

# 4. vLLM 실행 시 로컬 경로 지정 (Hugging Face 접속 차단)
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
```

> **양자화된(AWQ/GPTQ) 모델을 직접 다운로드하면 더 편리하다:**
> Hugging Face에는 커뮤니티가 미리 양자화한 모델이 올라와 있다. 예: `Qwen/Qwen3.5-35B-A3B-AWQ`, `Qwen/Qwen3.5-35B-A3B-GPTQ-Int4` 등. 이 경우 별도 양자화 작업 없이 바로 사용 가능하다.

**오류 시 참조:**
- Hugging Face CLI 사용법: [Hugging Face CLI Guide](https://huggingface.co/docs/huggingface_hub/guides/cli)
- 오프라인 모드 설정: [Hugging Face Offline Mode](https://huggingface.co/docs/transformers/installation#offline-mode)

---

### 5.4 vLLM으로 모델 서빙하기

#### Step 1: 메인 생성 모델 (Qwen3.5-35B-A3B) 실행

```bash
# vLLM OpenAI 호환 API 서버 시작
python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3.5-35B-A3B \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.30 \
  --tensor-parallel-size 1 \
  --trust-remote-code \
  --dtype auto
```

**각 옵션 설명:**

| 옵션 | 값 | 설명 |
|------|-----|------|
| `--model` | 모델 경로 | Hugging Face 모델 ID 또는 로컬 경로 |
| `--host` | `0.0.0.0` | 모든 네트워크 인터페이스에서 접근 허용 |
| `--port` | `8000` | API 서버 포트 |
| `--max-model-len` | `8192` | 최대 입출력 토큰 수. 클수록 메모리 사용 증가 |
| `--gpu-memory-utilization` | `0.30` | **통합메모리의 30%만 사용** (다른 모델도 함께 서빙하므로) |
| `--tensor-parallel-size` | `1` | GPU 1개 사용 (DGX Spark는 GPU 1개) |
| `--trust-remote-code` | - | Qwen 모델의 커스텀 코드 실행 허용 |
| `--dtype` | `auto` | 모델에 맞는 데이터 타입 자동 선택 |

> **`--gpu-memory-utilization` 값이 중요!**
> - DGX Spark는 128GB 통합메모리이므로 `0.9`로 설정하면 약 115GB를 사용하여 다른 모델/서비스가 메모리 부족에 빠진다.
> - 메인 모델만 단독 실행 시: `0.50` (약 64GB)
> - 3개 모델 동시 실행 시: `0.30` (약 38GB) — 권장
> - 정확한 값은 모델 크기와 시퀀스 길이에 따라 조정한다.

#### Step 2: 양자화 모델 사용 (메모리 절약)

양자화란 모델의 가중치를 더 작은 비트로 표현하여 메모리를 절약하는 기법이다.

```bash
# AWQ 양자화 모델 사용 (미리 양자화된 모델 다운로드 필요)
python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3.5-35B-A3B-AWQ \
  --quantization awq \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.30
```

**양자화 옵션 비교:**

| 방식 | 메모리 절감 | 품질 손실 | 속도 | 사용법 |
|------|------------|----------|------|--------|
| FP16 (기본) | 없음 | 없음 | 기준 | `--dtype half` |
| AWQ (4bit) | ~75% | 매우 적음 | 빠름 | `--quantization awq` |
| GPTQ (4bit) | ~75% | 적음 | 보통 | `--quantization gptq` |
| INT8 | ~50% | 거의 없음 | 약간 느림 | `--quantization int8` (일부 지원) |

> **팁:** 금융 문서 QA에서는 AWQ 4bit를 권장한다. 품질 손실이 미미하면서도 메모리를 크게 절약할 수 있다.

#### Step 3: 서버 동작 확인

```bash
# API 헬스체크
curl http://localhost:8000/health

# 사용 가능한 모델 목록 확인
curl http://localhost:8000/v1/models

# 실제 추론 테스트
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3.5-35B-A3B",
    "messages": [
      {"role": "user", "content": "바젤III 자본적정성 비율에 대해 간단히 설명해주세요."}
    ],
    "max_tokens": 256,
    "temperature": 0.7
  }'
```

정상이라면 JSON 형태의 응답이 반환된다.

**오류 시 참조:**
- `CUDA out of memory` → `--gpu-memory-utilization` 값 낮추거나 `--max-model-len` 줄이기
- `Model not found` → 모델 경로 확인, `--trust-remote-code` 추가
- vLLM 서빙 문서: [vLLM OpenAI Compatible Server](https://docs.vllm.ai/en/latest/serving/openai_compatible_server.html)

---

### 5.5 임베딩 모델 서빙 (Qwen3-Embedding-8B)

vLLM은 생성 모델뿐 아니라 임베딩 모델도 서빙할 수 있다.

```bash
# 별도 터미널에서 임베딩 모델 서버 실행
python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3-Embedding-8B \
  --task embedding \
  --host 0.0.0.0 \
  --port 8001 \
  --gpu-memory-utilization 0.13 \
  --trust-remote-code \
  --dtype half
```

| 옵션 | 설명 |
|------|------|
| `--task embedding` | 임베딩 모드로 실행 (생성이 아닌 벡터 출력) |
| `--port 8001` | 메인 모델(8000)과 포트 분리 |
| `--gpu-memory-utilization 0.13` | 약 16GB 할당 |

**임베딩 API 테스트:**

```bash
curl http://localhost:8001/v1/embeddings \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-Embedding-8B",
    "input": "바젤III 자본적정성 비율"
  }'
```

**오류 시 참조:**
- vLLM 임베딩 모델 가이드: [vLLM Embedding Models](https://docs.vllm.ai/en/latest/models/pooling_models.html)

---

### 5.6 리랭커 모델 서빙 (Qwen3-Reranker-8B)

리랭커는 검색된 문서들의 관련성을 재평가하여 순위를 매긴다.

```bash
# 별도 터미널에서 리랭커 모델 서버 실행
python -m vllm.entrypoints.openai.api_server \
  --model ~/models/Qwen3-Reranker-8B \
  --task score \
  --host 0.0.0.0 \
  --port 8002 \
  --gpu-memory-utilization 0.13 \
  --trust-remote-code \
  --dtype half
```

| 옵션 | 설명 |
|------|------|
| `--task score` | 스코어링/리랭킹 모드로 실행 |
| `--port 8002` | 다른 모델과 포트 분리 |

**리랭킹 API 테스트:**

```bash
curl http://localhost:8002/v1/score \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3-Reranker-8B",
    "text_1": "바젤III 자본적정성 비율이란?",
    "text_2": ["바젤III는 은행의 자본 건전성을 규제하는 국제 기준이다.", "오늘 날씨가 좋습니다."]
  }'
```

> **3개 모델 동시 실행 요약:**
>
> | 서비스 | 포트 | 모델 | 메모리 |
> |--------|------|------|--------|
> | 생성 모델 | 8000 | Qwen3.5-35B-A3B | ~38GB |
> | 임베딩 모델 | 8001 | Qwen3-Embedding-8B | ~16GB |
> | 리랭커 모델 | 8002 | Qwen3-Reranker-8B | ~16GB |
> | **합계** | | | **~70GB / 128GB** |

---

### 5.7 Docker Compose로 전체 스택 구성

모든 서비스를 개별 실행하는 대신, Docker Compose로 한 번에 관리할 수 있다.

**`docker-compose.yml` 작성:**

```yaml
version: "3.8"

services:
  # === 메인 생성 모델 ===
  vllm-generation:
    image: vllm/vllm-openai:latest
    container_name: vllm-generation
    runtime: nvidia          # NVIDIA GPU 런타임 사용
    environment:
      - NVIDIA_VISIBLE_DEVICES=all
    volumes:
      - ~/models:/models     # 모델 파일 마운트
    ports:
      - "8000:8000"
    command: >
      --model /models/Qwen3.5-35B-A3B
      --host 0.0.0.0
      --port 8000
      --max-model-len 8192
      --gpu-memory-utilization 0.30
      --trust-remote-code
      --dtype auto
    shm_size: "16g"          # 공유 메모리 (필수!)
    restart: unless-stopped

  # === 임베딩 모델 ===
  vllm-embedding:
    image: vllm/vllm-openai:latest
    container_name: vllm-embedding
    runtime: nvidia
    environment:
      - NVIDIA_VISIBLE_DEVICES=all
    volumes:
      - ~/models:/models
    ports:
      - "8001:8000"
    command: >
      --model /models/Qwen3-Embedding-8B
      --task embedding
      --host 0.0.0.0
      --port 8000
      --gpu-memory-utilization 0.13
      --trust-remote-code
      --dtype half
    shm_size: "8g"
    restart: unless-stopped

  # === 리랭커 모델 ===
  vllm-reranker:
    image: vllm/vllm-openai:latest
    container_name: vllm-reranker
    runtime: nvidia
    environment:
      - NVIDIA_VISIBLE_DEVICES=all
    volumes:
      - ~/models:/models
    ports:
      - "8002:8000"
    command: >
      --model /models/Qwen3-Reranker-8B
      --task score
      --host 0.0.0.0
      --port 8000
      --gpu-memory-utilization 0.13
      --trust-remote-code
      --dtype half
    shm_size: "8g"
    restart: unless-stopped

  # === 벡터 데이터베이스 ===
  qdrant:
    image: qdrant/qdrant:latest
    container_name: qdrant
    ports:
      - "6333:6333"          # REST API
      - "6334:6334"          # gRPC
    volumes:
      - ~/qdrant-data:/qdrant/storage   # 벡터 데이터 영속화
    restart: unless-stopped

networks:
  default:
    name: rag-network
```

**Docker Compose 명령어:**

```bash
# 전체 서비스 시작 (백그라운드)
docker compose up -d

# 로그 확인 (모델 로딩 진행상황 확인)
docker compose logs -f vllm-generation

# 특정 서비스만 재시작
docker compose restart vllm-generation

# 전체 서비스 중지
docker compose down

# 서비스 상태 확인
docker compose ps
```

> **Docker Compose vs 직접 실행 비교:**
>
> | 항목 | Docker Compose | 직접 실행 |
> |------|---------------|-----------|
> | 설정 관리 | YAML 파일 하나로 관리 | 각 서비스별 스크립트 필요 |
> | 재시작 | `docker compose restart` | 수동 프로세스 관리 |
> | 환경 격리 | 컨테이너 단위 격리 | Python 환경 충돌 가능 |
> | 디버깅 | 로그 통합 조회 가능 | 별도 터미널 필요 |
> | ARM64 이슈 | 이미지 호환성 확인 필요 | 소스 빌드 가능 |

**Docker 관련 팁:**
- Docker 데몬에 NVIDIA 런타임 기본 설정:
  ```bash
  # /etc/docker/daemon.json 에 추가
  {
    "default-runtime": "nvidia",
    "runtimes": {
      "nvidia": {
        "path": "nvidia-container-runtime",
        "runtimeArgs": []
      }
    }
  }
  # Docker 데몬 재시작
  sudo systemctl restart docker
  ```

**오류 시 참조:**
- Docker Compose 공식 문서: [Docker Compose Docs](https://docs.docker.com/compose/)
- vLLM Docker 배포: [vLLM Docker Guide](https://docs.vllm.ai/en/latest/serving/deploying_with_docker.html)

---

### 5.8 LangChain 연동 코드 예시

vLLM 서버가 실행되면 OpenAI 호환 API를 통해 LangChain에서 바로 연동할 수 있다.

```python
# pip install langchain langchain-openai qdrant-client

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

# === 생성 모델 연결 ===
llm = ChatOpenAI(
    model="Qwen3.5-35B-A3B",
    openai_api_key="EMPTY",           # vLLM은 API key 불필요
    openai_api_base="http://localhost:8000/v1",
    temperature=0.7,
    max_tokens=1024,
)

# === 임베딩 모델 연결 ===
embeddings = OpenAIEmbeddings(
    model="Qwen3-Embedding-8B",
    openai_api_key="EMPTY",
    openai_api_base="http://localhost:8001/v1",
)

# === 테스트 ===
response = llm.invoke("바젤III의 핵심 자본비율 요건을 설명해주세요.")
print(response.content)

vector = embeddings.embed_query("자본적정성 비율")
print(f"벡터 차원: {len(vector)}")
```

**리랭커 연동 (커스텀 구현):**

```python
import requests

def rerank(query: str, documents: list[str]) -> list[dict]:
    """vLLM 리랭커를 호출하여 문서를 관련성 순으로 재정렬"""
    response = requests.post(
        "http://localhost:8002/v1/score",
        json={
            "model": "Qwen3-Reranker-8B",
            "text_1": query,
            "text_2": documents,
        }
    )
    scores = response.json()
    # 점수 기준 내림차순 정렬
    ranked = sorted(
        zip(documents, scores["data"]),
        key=lambda x: x[1]["score"],
        reverse=True
    )
    return ranked
```

---

### 5.9 Qdrant 벡터 데이터베이스 설정

Qdrant는 벡터(임베딩)를 저장하고 유사도 검색을 수행하는 데이터베이스다. RAG에서 "질문과 비슷한 문서 조각을 찾아오는" 역할을 한다.

#### Step 1: Qdrant 단독 실행

> **5.7절의 Docker Compose를 이미 실행한 경우**, Qdrant가 포함되어 있으므로 이 `docker run`은 건너뛰고 바로 Step 2로 넘어간다. 두 방법을 동시에 실행하면 포트 충돌(`Port already in use`)이 발생한다.

Docker Compose 없이 Qdrant만 먼저 테스트하려면 아래 명령을 사용한다.

```bash
# Qdrant 데이터 저장 디렉토리 생성
mkdir -p ~/qdrant-data

# Qdrant 서버 실행
docker run -d \
  --name qdrant \
  -p 6333:6333 \
  -p 6334:6334 \
  -v ~/qdrant-data:/qdrant/storage \
  qdrant/qdrant:latest

# 정상 실행 확인
curl http://localhost:6333/healthz
# 출력: {"title":"qdrant - vectorass database","version":"..."}
```

> **포트 설명:** 6333은 REST API, 6334는 gRPC. Python 클라이언트는 기본적으로 6333을 사용한다.

#### Step 2: Python 클라이언트 설치 및 컬렉션 생성

```bash
pip install qdrant-client
```

```python
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

client = QdrantClient(host="localhost", port=6333)

# 컬렉션 생성
# - "financial_docs": 컬렉션 이름 (자유롭게 지정)
# - size: 임베딩 벡터의 차원 수 (Qwen3-Embedding-8B의 출력 차원에 맞춤)
# - distance: 유사도 측정 방식 (Cosine이 일반적)
client.create_collection(
    collection_name="financial_docs",
    vectors_config=VectorParams(
        size=4096,       # Qwen3-Embedding-8B 출력 차원 (모델에 따라 다름, 확인 필요)
        distance=Distance.COSINE,
    ),
)

# 컬렉션 목록 확인
print(client.get_collections())
```

> **벡터 차원(size) 확인 방법:** 모델마다 임베딩 출력 차원이 다르다. 정확한 값은 모델의 `config.json`에서 `hidden_size` 필드를 확인하거나, 임베딩 API를 한 번 호출해서 벡터 길이를 확인한다:
> ```python
> import requests
> resp = requests.post("http://localhost:8001/v1/embeddings", json={
>     "model": "Qwen3-Embedding-8B", "input": "테스트"
> })
> print(len(resp.json()["data"][0]["embedding"]))  # 차원 수 출력
> ```

#### Step 3: 벡터 삽입 및 검색 테스트

```python
from qdrant_client.models import PointStruct
import requests

def get_embedding(text: str) -> list[float]:
    """vLLM 임베딩 서버에서 벡터를 가져온다"""
    resp = requests.post("http://localhost:8001/v1/embeddings", json={
        "model": "Qwen3-Embedding-8B",
        "input": text,
    })
    return resp.json()["data"][0]["embedding"]

# 샘플 문서 삽입
docs = [
    "바젤III는 은행의 자본 건전성을 강화하기 위한 국제 규제 기준이다.",
    "BIS 비율은 자기자본을 위험가중자산으로 나눈 것으로 최소 8% 이상이어야 한다.",
    "K-IFRS 제1109호는 금융상품의 분류와 측정에 관한 기준을 규정한다.",
]

points = []
for i, doc in enumerate(docs):
    vector = get_embedding(doc)
    points.append(PointStruct(
        id=i,
        vector=vector,
        payload={"text": doc, "source": "test_data"},  # payload에 원문과 메타데이터 저장
    ))

client.upsert(collection_name="financial_docs", points=points)
print(f"{len(points)}건 삽입 완료")

# 검색 테스트
query = "은행의 자본 비율 규제는?"
query_vector = get_embedding(query)

results = client.search(
    collection_name="financial_docs",
    query_vector=query_vector,
    limit=3,  # 상위 3개 결과
)

for r in results:
    print(f"점수: {r.score:.4f} | {r.payload['text']}")
```

**Qdrant 관리 명령어:**

```bash
# 컬렉션 정보 (저장된 벡터 수 등)
curl http://localhost:6333/collections/financial_docs

# 컬렉션 삭제 (주의: 데이터 전체 삭제)
curl -X DELETE http://localhost:6333/collections/financial_docs

# 전체 컬렉션 목록
curl http://localhost:6333/collections
```

**오류 시 참조:**
- Qdrant 공식 문서: [Qdrant Documentation](https://qdrant.tech/documentation/)
- Qdrant Python 클라이언트: [qdrant-client PyPI](https://pypi.org/project/qdrant-client/)

---

### 5.10 금융 문서 전처리 파이프라인

금융감독원 공시문서, 바젤III 문서 등은 대부분 PDF 형태다. 이를 RAG에 사용하려면 **텍스트 추출 → 청킹 → 임베딩 → 벡터 DB 저장** 과정을 거친다. 아래 통합 스크립트(`ingest.py`)로 전체 과정을 한 번에 실행할 수 있다.

#### 필요 패키지 설치

```bash
pip install pymupdf langchain langchain-text-splitters requests qdrant-client
```

| 패키지 | 역할 |
|--------|------|
| `pymupdf` (=`fitz`) | PDF에서 텍스트 추출 (빠르고 정확) |
| `langchain-text-splitters` | 텍스트를 적절한 크기로 분할 (청킹) |
| `qdrant-client` | Qdrant 벡터 DB Python 클라이언트 |

#### 프로젝트 디렉토리 구조

```
project/
├── data/
│   └── raw_pdfs/           # 원본 PDF 파일
├── scripts/
│   ├── ingest.py           # 전처리 + 임베딩 + Qdrant 저장
│   └── benchmark.py        # 벤치마크 평가
├── docker-compose.yml
└── requirements.txt
```

#### 통합 스크립트: `ingest.py`

```python
# scripts/ingest.py
"""
PDF 문서를 읽어서 청킹 → 임베딩 → Qdrant 저장까지 한 번에 수행한다.
사용법: python scripts/ingest.py --pdf-dir ./data/raw_pdfs
"""
import argparse
import glob
import fitz          # PyMuPDF: PDF 텍스트 추출
import requests
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, Distance, VectorParams
from langchain_text_splitters import RecursiveCharacterTextSplitter

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-dir", required=True, help="PDF 파일이 있는 디렉토리")
    parser.add_argument("--collection", default="financial_docs", help="Qdrant 컬렉션 이름")
    parser.add_argument("--chunk-size", type=int, default=500)
    parser.add_argument("--chunk-overlap", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    # ── 1단계: Qdrant 연결 및 컬렉션 생성 ──
    qclient = QdrantClient(host="localhost", port=6333)

    # 임베딩 차원 수를 자동 감지 (모델마다 다르므로 직접 확인)
    resp = requests.post("http://localhost:8001/v1/embeddings", json={
        "model": "Qwen3-Embedding-8B", "input": "test"
    })
    dim = len(resp.json()["data"][0]["embedding"])
    print(f"임베딩 차원: {dim}")

    collections = [c.name for c in qclient.get_collections().collections]
    if args.collection not in collections:
        qclient.create_collection(
            collection_name=args.collection,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
        )
        print(f"컬렉션 '{args.collection}' 생성 완료")

    # ── 2단계: PDF 텍스트 추출 ──
    # fitz.open()으로 PDF를 열고, page.get_text("text")로 페이지별 텍스트를 추출한다.
    # 스캔 PDF(이미지 PDF)는 텍스트가 추출되지 않으므로 OCR이 필요하다 (아래 주의사항 참고).
    pdf_files = sorted(glob.glob(f"{args.pdf_dir}/*.pdf"))
    print(f"PDF 파일 {len(pdf_files)}개 발견")

    # ── 3단계: 청킹 (텍스트 분할) ──
    # chunk_size: 한 청크의 최대 글자 수 (300~800, 금융 문서는 500 권장)
    # chunk_overlap: 인접 청크 간 겹침 (chunk_size의 15~25%, 문맥 유지용)
    # separators: 분할 우선 기준 (한국어는 마침표 포함 필수)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        separators=["\n\n", "\n", ".", " "],
    )

    all_chunks = []
    for pdf_path in pdf_files:
        doc = fitz.open(pdf_path)
        for page_num, page in enumerate(doc):
            text = page.get_text("text")
            if not text.strip():
                continue
            chunks = splitter.split_text(text)
            for chunk in chunks:
                all_chunks.append({
                    "text": chunk,
                    "page": page_num + 1,
                    "source": pdf_path.split("/")[-1],
                })
        doc.close()
        print(f"  {pdf_path.split('/')[-1]}: {len(doc)} 페이지 처리")

    print(f"총 청크: {len(all_chunks)}개")

    # ── 4단계: 임베딩 생성 + Qdrant 저장 ──
    # 배치 단위로 임베딩 API를 호출한다. 한 번에 너무 많이 보내면 메모리 부족 발생.
    # batch_size 32가 기본 권장값. 메모리 부족 시 16으로 줄인다.
    point_id = 0
    for start in range(0, len(all_chunks), args.batch_size):
        batch = all_chunks[start:start + args.batch_size]
        texts = [c["text"] for c in batch]

        resp = requests.post("http://localhost:8001/v1/embeddings", json={
            "model": "Qwen3-Embedding-8B", "input": texts,
        })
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
```

```bash
# 실행 (모든 서비스가 떠 있어야 함: 임베딩 모델 8001, Qdrant 6333)
python scripts/ingest.py --pdf-dir ./data/raw_pdfs --chunk-size 500
```

#### 청킹 파라미터 튜닝 가이드

| 파라미터 | 권장값 | 설명 |
|----------|--------|------|
| `chunk_size` | 300~800 | 작을수록 검색 정밀, 클수록 문맥 풍부. 금융 문서는 500 권장 |
| `chunk_overlap` | chunk_size의 15~25% | 너무 작으면 문장이 잘림, 너무 크면 중복 |
| `separators` | `["\n\n", "\n", ".", " "]` | 한국어 문서에서는 마침표(`.`)를 포함해야 문장 단위 분할됨 |
| `batch_size` | 16~64 | 임베딩 API 호출 시 한 번에 보내는 텍스트 수. 메모리 부족 시 줄인다 |

> **금융감독원 PDF 주의사항:**
> - 스캔된 PDF(이미지 PDF)는 `get_text()`로 텍스트가 추출되지 않는다. OCR이 필요하다:
>   ```bash
>   pip install pytesseract
>   sudo apt-get install tesseract-ocr tesseract-ocr-kor
>   ```
> - 표(table)가 많은 문서는 `pymupdf`의 `page.find_tables()` 또는 `unstructured` 패키지를 사용한다.

> **의미 기반 청킹(고급):** 고정 크기 대신 의미 단위로 나누면 검색 품질이 올라갈 수 있다. LangChain의 `SemanticChunker`를 사용하면 임베딩 유사도 기반으로 분할한다. MVP 이후 개선 단계에서 도입을 검토한다.

---

### 5.11 전체 RAG 파이프라인 연동

5.4~5.10에서 구축한 모든 구성요소를 연결하여 "질문 → 검색 → 리랭킹 → 답변 생성" 파이프라인을 완성한다.

#### RAG 처리 흐름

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
[5] 답변 생성 (Qwen3.5-35B-A3B, 포트 8000)
    │
    ▼
[6] 출처 추적 포함된 최종 응답
```

#### 전체 연동 코드

```python
# rag_pipeline.py
"""
전체 RAG 파이프라인. 모든 서비스가 실행 중이어야 한다.
필요 서비스: vLLM 생성(8000), 임베딩(8001), 리랭커(8002), Qdrant(6333)
"""
import requests
from qdrant_client import QdrantClient

# === 서비스 연결 설정 ===
GENERATION_URL = "http://localhost:8000/v1/chat/completions"
EMBEDDING_URL  = "http://localhost:8001/v1/embeddings"
RERANKER_URL   = "http://localhost:8002/v1/score"
QDRANT_HOST    = "localhost"
QDRANT_PORT    = 6333
COLLECTION     = "financial_docs"

qclient = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT)


def embed(text: str) -> list[float]:
    """텍스트를 벡터로 변환"""
    resp = requests.post(EMBEDDING_URL, json={
        "model": "Qwen3-Embedding-8B", "input": text,
    })
    return resp.json()["data"][0]["embedding"]


def search_documents(query: str, top_k: int = 20) -> list[dict]:
    """Qdrant에서 유사 문서 검색"""
    query_vector = embed(query)
    results = qclient.search(
        collection_name=COLLECTION,
        query_vector=query_vector,
        limit=top_k,
    )
    return [
        {"text": r.payload["text"], "source": r.payload["source"],
         "page": r.payload["page"], "score": r.score}
        for r in results
    ]


def rerank(query: str, documents: list[dict], top_k: int = 5) -> list[dict]:
    """리랭커로 문서 관련성 재평가 후 상위 K개 선별"""
    texts = [d["text"] for d in documents]
    resp = requests.post(RERANKER_URL, json={
        "model": "Qwen3-Reranker-8B",
        "text_1": query,
        "text_2": texts,
    })
    scores = resp.json()["data"]

    # 리랭킹 점수를 문서에 추가하고 정렬
    for doc, score_data in zip(documents, scores):
        doc["rerank_score"] = score_data["score"]

    ranked = sorted(documents, key=lambda x: x["rerank_score"], reverse=True)
    return ranked[:top_k]


def generate_answer(query: str, context_docs: list[dict]) -> str:
    """검색된 문서를 바탕으로 답변 생성"""
    # 컨텍스트 구성: 각 문서에 출처 태그 부여
    context_parts = []
    for i, doc in enumerate(context_docs, 1):
        context_parts.append(
            f"[출처{i}] (문서: {doc['source']}, {doc['page']}페이지)\n{doc['text']}"
        )
    context = "\n\n".join(context_parts)

    # 시스템 프롬프트: Hallucination 방지를 위한 지침
    system_prompt = """당신은 금융 규제 전문가입니다. 아래 규칙을 반드시 따르세요:
1. 제공된 참고 문서에 있는 내용만 사용하여 답변하세요.
2. 답변에 사용한 출처를 [출처N] 형태로 반드시 표기하세요.
3. 참고 문서에 답변할 수 있는 내용이 없으면 "제공된 문서에서 해당 내용을 찾을 수 없습니다."라고 답하세요.
4. 추측하거나 학습된 지식으로 보충하지 마세요."""

    user_prompt = f"""참고 문서:
{context}

질문: {query}

위 참고 문서를 바탕으로 답변해주세요. 출처를 반드시 표기하세요."""

    resp = requests.post(GENERATION_URL, json={
        "model": "Qwen3.5-35B-A3B",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 1024,
        "temperature": 0.3,  # 낮은 temperature = 더 사실적인 답변
    })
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
            {"source": d["source"], "page": d["page"], "score": d["rerank_score"]}
            for d in top_docs
        ],
    }


# === 실행 예시 ===
if __name__ == "__main__":
    result = ask("바젤III에서 요구하는 최소 자기자본비율은 얼마인가?")
    print("\n" + "=" * 60)
    print(f"답변:\n{result['answer']}")
    print(f"\n참조 문서:")
    for s in result["sources"]:
        print(f"  - {s['source']} {s['page']}p (점수: {s['score']:.4f})")
```

```bash
# 실행 전 확인: 모든 서비스가 떠 있어야 함
curl -s http://localhost:8000/health && echo " ✓ 생성 모델"
curl -s http://localhost:8001/health && echo " ✓ 임베딩 모델"
curl -s http://localhost:8002/health && echo " ✓ 리랭커 모델"
curl -s http://localhost:6333/healthz && echo " ✓ Qdrant"

# RAG 파이프라인 실행
python rag_pipeline.py
```

> **temperature 설정 팁:**
> - `0.1~0.3`: 규제 문서 Q&A처럼 **사실 기반 정확한 답변**이 필요한 경우
> - `0.5~0.7`: 요약, 설명 등 **자연스러운 문장**이 필요한 경우
> - `0.8~1.0`: 창의적 생성 (본 프로젝트에서는 사용하지 않음)

---

### 5.12 서비스 운영: Docker Compose 활용

5.7에서 작성한 `docker-compose.yml`로 전체 서비스를 관리한다. 본 프로젝트에서는 Docker Compose가 서비스 운영의 **유일한 표준**이다.

```bash
# 전체 서비스 시작 (백그라운드)
docker compose up -d

# 서비스 상태 확인
docker compose ps

# 모델 로딩 진행상황 확인 (대형 모델은 수 분 소요)
docker compose logs -f vllm-generation

# 특정 서비스만 재시작
docker compose restart vllm-generation

# 전체 서비스 중지
docker compose down
```

**부팅 시 자동 시작:** Docker 데몬이 자동 시작되도록 설정하고, `docker-compose.yml`에 `restart: unless-stopped`가 있으므로 DGX Spark 재부팅 시 모든 서비스가 자동으로 올라온다.

```bash
sudo systemctl enable docker   # Docker 데몬 자동 시작 등록
```

---

### 5.13 메모리 모니터링 및 최적화

DGX Spark의 128GB 통합 메모리를 효율적으로 사용하기 위한 모니터링 방법이다.

#### 실시간 모니터링 스크립트

```bash
# 1초마다 GPU + 시스템 메모리 상태 출력
watch -n 1 'echo "=== GPU ===" && nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader && echo "=== System ===" && free -h | head -2 && echo "=== Docker ===" && docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}" 2>/dev/null'
```

#### 메모리 부족 시 대응 우선순위

1. **`--max-model-len` 줄이기** (8192 → 4096): 시퀀스당 KV 캐시 메모리가 줄어든다
2. **양자화 수준 올리기** (Q8 → Q4/AWQ): 모델 가중치 메모리가 절반으로 줄어든다
3. **`--gpu-memory-utilization` 조정**: 다른 서비스가 필요한 메모리 확보
4. **리랭커 모델을 CPU로 이동**: 리랭커는 배치 처리이므로 CPU에서도 충분히 동작한다
5. **모델을 순차 로드 (lazy loading)**: 3개 모델을 동시에 올리지 않고, 임베딩은 요청 시만 로드

---

## 6. 트러블슈팅 가이드

### 6.1 자주 발생하는 오류와 해결법

| # | 오류 메시지 | 원인 | 해결법 |
|---|------------|------|--------|
| 1 | `CUDA out of memory` | 모델이 사용 가능한 메모리를 초과 | `--gpu-memory-utilization` 값 낮추기, `--max-model-len` 줄이기 |
| 2 | `No matching distribution found for vllm` | ARM64용 pip wheel 미제공 | 소스에서 빌드 (섹션 5.2 방법 C) |
| 3 | `Bus error` / `Segmentation fault` | Docker 공유 메모리 부족 | `--shm-size=16g` 추가 |
| 4 | `Model architecture not supported` | vLLM이 해당 모델 아키텍처 미지원 | vLLM 버전 업그레이드, 또는 [지원 모델 목록](https://docs.vllm.ai/en/latest/models/supported_models.html) 확인 |
| 5 | `torch.cuda.is_available() returns False` | CUDA/PyTorch 호환 문제 | PyTorch 재설치: `pip install torch --index-url https://download.pytorch.org/whl/cu124` |
| 6 | `Connection refused (port 8000)` | 서버 미시작 또는 아직 로딩 중 | `docker compose logs -f`로 로딩 상태 확인 (대형 모델은 수 분 소요) |
| 7 | `ValueError: max_model_len is too large` | 요청한 시퀀스 길이가 모델 한계 초과 | `--max-model-len` 값을 모델의 `max_position_embeddings` 이하로 설정 |
| 8 | `RuntimeError: Cannot re-initialize CUDA` | 같은 프로세스에서 CUDA 중복 초기화 | 프로세스 재시작, 다른 프로세스가 GPU를 점유 중인지 확인 |
| 9 | `FileNotFoundError: model config.json` | 모델 다운로드 불완전 | 모델 디렉토리에 `config.json`, `*.safetensors` 파일 존재 확인 |
| 10 | `KeyError: 'qwen3'` | vLLM 버전이 Qwen3.5를 미지원 | `pip install -U vllm`으로 최신 버전 업그레이드 |

### 6.2 시스템 진단 명령어 모음

```bash
# GPU 상태 실시간 모니터링
watch -n 1 nvidia-smi

# 시스템 메모리 사용량 확인
free -h

# vLLM 프로세스 확인
ps aux | grep vllm

# 포트 사용 확인
ss -tlnp | grep -E "8000|8001|8002|6333"

# Docker 컨테이너 리소스 사용량
docker stats

# 디스크 사용량 (모델 파일이 큰 경우)
df -h
du -sh ~/models/*

# vLLM 서버 로그 확인 (Docker)
docker logs -f vllm-generation --tail 100
```

### 6.3 DGX Spark 통합메모리 특이사항

DGX Spark는 일반 GPU 서버와 다른 통합메모리 아키텍처이므로 다음에 유의한다:

1. **`nvidia-smi`의 메모리 표시가 다를 수 있다** — 통합메모리에서는 GPU 전용 VRAM이 없으므로 표시되는 값의 의미가 다르다.
2. **OS와 GPU가 메모리를 공유한다** — `--gpu-memory-utilization 0.9`로 설정하면 OS가 사용할 메모리가 부족해져 시스템이 불안정해질 수 있다. **0.7 이하를 권장**한다.
3. **swap 사용에 주의** — 메모리가 부족하면 swap이 발생하여 추론 속도가 급격히 저하된다. `free -h`로 swap 사용량을 확인한다.

### 6.4 커뮤니티 및 지원 채널

| 채널 | URL | 용도 |
|------|-----|------|
| vLLM GitHub Issues | https://github.com/vllm-project/vllm/issues | 버그 리포트, 기능 요청 |
| vLLM Documentation | https://docs.vllm.ai/ | 공식 문서 |
| Qwen GitHub | https://github.com/QwenLM/Qwen3.5 | 모델 관련 이슈 |
| Hugging Face Qwen | https://huggingface.co/Qwen | 모델 다운로드 |
| NVIDIA DGX Forums | https://forums.developer.nvidia.com/c/accelerated-computing/dgx/ | DGX 하드웨어 이슈 |
| vLLM Discord | https://discord.gg/vllm (초대 링크 확인 필요) | 실시간 커뮤니티 지원 |
| Stack Overflow | https://stackoverflow.com/questions/tagged/vllm | Q&A |

---

## 7. 수행 과정 (16주 로드맵)

### Phase 1: 환경 구축 및 모델 벤치마크 (1~2주)

| 작업 | 담당 | 산출물 |
|------|------|--------|
| DGX Spark 초기 설정 (DGX OS, CUDA 확인) | 공동 | 환경 설정 문서 |
| Docker / Docker Compose 구성 | A | docker-compose.yml |
| 후보 모델 로컬 배포 (Qwen3.5-35B, 27B, 122B 등) | B | 모델 배포 스크립트 |
| 한국어 금융 QA 벤치마크 세트 구축 (50문항) | A | benchmark_qa.json |
| 모델 비교 평가 (정확도, 속도, 메모리) | 공동 | 벤치마크 리포트 |

**핵심 결정:** 메인 생성 모델 최종 확정

### Phase 2: RAG 파이프라인 구축 (3~5주)

| 작업 | 담당 | 산출물 |
|------|------|--------|
| 금융감독원 공시문서 수집 및 전처리 | A | 문서 코퍼스 (~500건) |
| PDF 파싱 + 청킹 전략 설계 | B | chunking_pipeline.py |
| Qwen3-Embedding-8B 기반 임베딩 생성 | B | 벡터 인덱스 |
| Qdrant 벡터 DB 구축 및 인덱싱 | A | Qdrant 컬렉션 |
| 검색 + 리랭킹 파이프라인 구현 | 공동 | retrieval_chain.py |
| 기본 Q&A 체인 구현 (LangChain) | 공동 | qa_chain.py |

**핵심 결정:** 청킹 전략 (고정 vs 의미 기반 vs 하이브리드)

### Phase 3: Hallucination 방지 및 출처 추적 (6~7주)

| 작업 | 담당 | 산출물 |
|------|------|--------|
| 인라인 출처 표시 로직 구현 | A | citation_module.py |
| 응답 근거 문서 하이라이팅 | B | source_highlighter.py |
| 답변 불가 판단 로직 (confidence threshold) | A | confidence_filter.py |
| 검색 결과 vs 생성 응답 정합성 검증 | B | faithfulness_checker.py |
| 엣지 케이스 테스트 (잘못된 질문, 범위 외 질문) | 공동 | test_edge_cases.py |

### Phase 4: 풀스택 데모 개발 (8~11주)

| 작업 | 담당 | 산출물 |
|------|------|--------|
| FastAPI 백엔드 API 설계 및 구현 | A | backend/ |
| React 프론트엔드 (채팅 UI, 문서 뷰어) | B | frontend/ |
| 문서 업로드 및 자동 인덱싱 기능 | A | upload_pipeline.py |
| 출처 문서 미리보기 / 원문 링크 | B | document_viewer.jsx |
| API 문서화 (Swagger/OpenAPI) | 공동 | API docs |

### Phase 5: 도메인 확장 및 고도화 (12~14주)

| 작업 | 담당 | 산출물 |
|------|------|--------|
| K-IFRS, 전자금융거래법 문서 추가 | A | 확장 코퍼스 |
| LangGraph 멀티스텝 에이전트 설계 | B | agent_graph.py |
| 조항 비교 / 변경사항 추적 기능 | 공동 | comparison_tool.py |
| 한/영 교차 검색 (바젤III 원문 포함) | A | cross_lingual_search.py |

### Phase 6: 최적화 및 포트폴리오 정리 (15~16주)

| 작업 | 담당 | 산출물 |
|------|------|--------|
| 성능 최적화 (캐싱, 배치 처리) | 공동 | 성능 벤치마크 |
| 사용자 테스트 및 피드백 반영 | 공동 | 사용성 리포트 |
| 프로젝트 문서화 (README, 아키텍처 다이어그램) | A | 프로젝트 문서 |
| 데모 영상 제작 | B | 데모 영상 |
| GitHub 포트폴리오 정리 | 공동 | GitHub repo |

---

## 8. 핵심 리스크 및 대응 방안

| 리스크 | 영향 | 대응 |
|--------|------|------|
| DGX Spark 메모리 부족 (복수 모델 동시 구동) | 높음 | Q4 양자화 적용, 모델 lazy loading, `--gpu-memory-utilization` 조정 |
| 한국어 금융 용어 이해도 부족 | 중간 | 금융 용어 사전 구축, few-shot 프롬프트 |
| 금융감독원 문서 PDF 파싱 품질 | 중간 | OCR + 규칙 기반 후처리, 수동 검수 |
| Hallucination 발생 | 높음 | 출처 추적 + 신뢰도 임계값 + 답변 거부 로직 |
| vLLM ARM64 호환성 이슈 | 중간 | 소스 빌드, NGC 컨테이너 활용, 커뮤니티 이슈 모니터링 |
| 폐쇄망에서 모델/패키지 설치 불가 | 중간 | 사전 다운로드 + USB 전송, 오프라인 pip mirror 구성 |
| 2대 클러스터링 필요 시 | 낮음 | DGX Spark 추가 구매, ConnectX 네트워킹 활용 |

---

## 9. 빠른 시작 체크리스트

DGX Spark를 받은 첫 날, 아래 순서로 진행한다:

- [ ] **시스템 확인**: `nvidia-smi`, `nvcc --version`, `docker --version` 실행
- [ ] **Docker GPU 테스트**: `docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi`
- [ ] **Python 가상환경 생성**: `python3 -m venv ~/vllm-env && source ~/vllm-env/bin/activate`
- [ ] **vLLM 설치**: Docker 이미지 pull 또는 pip 설치 또는 소스 빌드
- [ ] **모델 다운로드**: `huggingface-cli download Qwen/Qwen3.5-35B-A3B --local-dir ~/models/Qwen3.5-35B-A3B`
- [ ] **생성 모델 서빙**: `python -m vllm.entrypoints.openai.api_server --model ~/models/Qwen3.5-35B-A3B ...`
- [ ] **API 테스트**: `curl http://localhost:8000/v1/chat/completions ...`
- [ ] **임베딩 모델 서빙**: 포트 8001에서 Qwen3-Embedding-8B 실행
- [ ] **리랭커 모델 서빙**: 포트 8002에서 Qwen3-Reranker-8B 실행
- [ ] **Docker Compose 구성**: `docker-compose.yml` 작성 후 `docker compose up -d`
- [ ] **Qdrant 벡터 DB 실행**: Docker Compose에 포함하여 자동 시작
- [ ] **LangChain 연동 테스트**: Python 코드로 생성/임베딩/리랭킹 확인

---

## 10. 참고 자료

### 공식 문서
- [NVIDIA DGX Spark 공식 사양](https://www.nvidia.com/en-us/products/workstations/dgx-spark/)
- [vLLM 공식 문서](https://docs.vllm.ai/)
- [vLLM 설치 가이드](https://docs.vllm.ai/en/latest/getting_started/installation.html)
- [vLLM OpenAI 호환 서버](https://docs.vllm.ai/en/latest/serving/openai_compatible_server.html)
- [vLLM 지원 모델 목록](https://docs.vllm.ai/en/latest/models/supported_models.html)
- [vLLM Docker 배포 가이드](https://docs.vllm.ai/en/latest/serving/deploying_with_docker.html)

### 모델 관련
- [Qwen3.5 GitHub](https://github.com/QwenLM/Qwen3.5)
- [Qwen3.5-35B-A3B (Hugging Face)](https://huggingface.co/Qwen/Qwen3.5-35B-A3B)
- [Qwen3.5-27B (Hugging Face)](https://huggingface.co/Qwen/Qwen3.5-27B)
- [Qwen3.5 로컬 구동 가이드 (Unsloth)](https://unsloth.ai/docs/models/qwen3.5)
- [Qwen3.5 벤치마크 및 가이드](https://techie007.substack.com/p/qwen-35-the-complete-guide-benchmarks)

### 인프라 관련
- [Docker 공식 설치 가이드](https://docs.docker.com/engine/install/ubuntu/)
- [NVIDIA Container Toolkit 설치](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [Docker Compose 문서](https://docs.docker.com/compose/)
- [PyTorch 설치 (CUDA 호환)](https://pytorch.org/get-started/locally/)
- [Hugging Face CLI 가이드](https://huggingface.co/docs/huggingface_hub/guides/cli)
- [Hugging Face 오프라인 모드](https://huggingface.co/docs/transformers/installation#offline-mode)

### 커뮤니티
- [vLLM GitHub Issues](https://github.com/vllm-project/vllm/issues)
- [vLLM GitHub Issues (ARM64)](https://github.com/vllm-project/vllm/issues?q=aarch64)
- [2026 RAG용 오픈소스 LLM 랭킹](https://blog.premai.io/best-open-source-llms-for-rag-in-2026-10-models-ranked-by-retrieval-accuracy/)
- [한국어 최적 오픈소스 LLM 가이드](https://www.siliconflow.com/articles/en/best-open-source-llm-for-korean)
- [NVIDIA DGX 개발자 포럼](https://forums.developer.nvidia.com/c/accelerated-computing/dgx/)
