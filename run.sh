#!/usr/bin/env bash
# AuditRAG 실행 스크립트 — .venv 활성화 없이 파이프라인 실행
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$SCRIPT_DIR/.venv/bin/python3"

# 환경변수 로드 (config/.env)
ENV_FILE="$SCRIPT_DIR/config/.env"
if [ -f "$ENV_FILE" ]; then
    set -a
    source "$ENV_FILE"
    set +a
fi

# .venv 존재 확인
if [[ ! -x "$PYTHON" ]]; then
    echo "ERROR: .venv/bin/python3을 찾을 수 없습니다."
    echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"
    exit 1
fi

usage() {
    cat <<HELP
사용법: ./run.sh <명령> [옵션]

명령:
  start               Docker 서비스 상태 확인 후 미실행 시 순차 기동
  stop                Docker 서비스 상태 확인 후 실행 중이면 안전 종료
  health              Docker 서비스 헬스 체크
  ingest [옵션]       문서 인덱싱 파이프라인 실행
  ask [질문]          RAG 질의 (질문 생략 시 대화형 모드)

인덱싱 예시:
  ./run.sh ingest --pdf-dir data/raw_pdfs --force    전체 재인덱싱
  ./run.sh ingest --pdf-dir data/raw_pdfs            증분 인덱싱
  ./run.sh ingest --pdf-dir data/raw_pdfs --dry-run  저장 없이 확인

질의 예시:
  ./run.sh ask "바젤III 자본 적정성 비율은?"
  ./run.sh ask                                        대화형 모드
HELP
}

# Docker 명령 래퍼 (sg docker 권한 처리)
_docker() {
    sg docker -c "docker $*" 2>/dev/null || docker "$@"
}

_compose() {
    sg docker -c "docker compose $*" 2>/dev/null || docker compose "$@"
}

# 실행 중인 RAG 컨테이너 수 반환 (4개가 완전 기동 상태)
_running_count() {
    _docker "ps --filter name=vllm-generation --filter name=vllm-embedding --filter name=vllm-reranker --filter name=qdrant --filter status=running -q" 2>/dev/null | wc -l
}

cmd_start() {
    local count
    count=$(_running_count)

    if [[ "$count" -ge 4 ]]; then
        echo "이미 실행 중입니다 ($count/4 컨테이너). 'health' 명령으로 상태를 확인하세요."
        exit 0
    fi

    if [[ "$count" -gt 0 ]]; then
        echo "일부 컨테이너만 실행 중 ($count/4). 전체를 재기동합니다..."
        _compose "down" 2>&1
    fi

    echo "Docker 서비스 순차 기동 중 (generation → embedding → reranker, ~4분 소요)..."
    _compose "up -d" 2>&1
    echo ""
    echo "기동 완료. 헬스 확인 중..."
    echo "(모든 컨테이너가 healthy 상태가 되려면 수 분이 걸릴 수 있습니다)"
    echo ""
    _docker "ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'"
}

cmd_stop() {
    local count
    count=$(_running_count)

    if [[ "$count" -eq 0 ]]; then
        echo "실행 중인 컨테이너가 없습니다."
        exit 0
    fi

    echo "실행 중인 컨테이너 $count개를 안전하게 종료합니다..."
    _compose "down" 2>&1
    echo "종료 완료. 메모리가 해제되었습니다."
}

cmd_ingest() {
    exec "$PYTHON" -m scripts.ingest_v2 "$@"
}

cmd_ask() {
    exec "$PYTHON" "$SCRIPT_DIR/scripts/rag_pipeline.py" "$@"
}

cmd_health() {
    echo "=== Docker 컨테이너 ==="
    _docker "ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'"

    echo ""
    echo "=== 서비스 응답 ==="
    for svc in "Generation:8000" "Embedding:8001" "Reranker:8002"; do
        name="${svc%%:*}"
        port="${svc##*:}"
        if curl -sf "http://localhost:$port/health" > /dev/null 2>&1; then
            echo "  $name (:$port)  OK"
        else
            echo "  $name (:$port)  FAIL"
        fi
    done
    if curl -sf "http://localhost:6333/healthz" > /dev/null 2>&1; then
        echo "  Qdrant  (:6333)  OK"
    else
        echo "  Qdrant  (:6333)  FAIL"
    fi
}

# 명령 분기
case "${1:-}" in
    start)  cmd_start ;;
    stop)   cmd_stop ;;
    ingest) shift; cmd_ingest "$@" ;;
    ask)    shift; cmd_ask "$@" ;;
    health) cmd_health ;;
    -h|--help|"") usage ;;
    *) echo "ERROR: 알 수 없는 명령 '$1'"; usage; exit 1 ;;
esac
