#!/bin/bash
# ============================================================
# Financial RAG — 배치 수집 오케스트레이션 (run_collection.sh)
# ============================================================
# 전체 수집 파이프라인을 순차적으로 실행합니다.
#
# 사용법:
#   ./run_collection.sh                  # 전체 수집
#   ./run_collection.sh --phase 1        # Phase 1만 (법령 API)
#   ./run_collection.sh --phase 2        # Phase 2만 (금감원)
#   ./run_collection.sh --phase 3        # Phase 3만 (국제기준)
#   ./run_collection.sh --dry-run        # 테스트 실행
#   ./run_collection.sh --update-only    # 변경분만 수집 (주간 배치)
#
# crontab 등록 예시 (주간 배치):
#   0 2 * * 0 $PROJECT_ROOT/scripts/batch/run_collection.sh --update-only >> $PROJECT_ROOT/logs/batch/cron.log 2>&1
# ============================================================

set -euo pipefail

# ─── 경로 설정 ──────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${PROJECT_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
CONFIG="${PROJECT_ROOT}/config/collection_config.yaml"
COLLECTORS_DIR="${PROJECT_ROOT}/scripts/collectors"
LOG_DIR="${PROJECT_ROOT}/logs/batch"
VENV_DIR="${PROJECT_ROOT}/.venv"

# 환경변수 로드
ENV_FILE="${PROJECT_ROOT}/config/.env"
if [ -f "$ENV_FILE" ]; then
    set -a
    source "$ENV_FILE"
    set +a
fi

# ─── 로그 설정 ──────────────────────────────────────────────────
mkdir -p "$LOG_DIR"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BATCH_LOG="${LOG_DIR}/batch_${TIMESTAMP}.log"

log() {
    local level="$1"
    shift
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ${level} $*" | tee -a "$BATCH_LOG"
}

log_info()  { log "INFO " "$@"; }
log_warn()  { log "WARN " "$@"; }
log_error() { log "ERROR" "$@"; }

# ─── 인자 파싱 ──────────────────────────────────────────────────
PHASE="all"
DRY_RUN=""
UPDATE_ONLY=""

while [[ $# -gt 0 ]]; do
    case $1 in
        --phase)
            PHASE="$2"
            shift 2
            ;;
        --dry-run)
            DRY_RUN="--dry-run"
            shift
            ;;
        --update-only)
            UPDATE_ONLY="true"
            shift
            ;;
        --help|-h)
            head -20 "$0" | grep "^#" | sed 's/^# *//'
            exit 0
            ;;
        *)
            log_error "알 수 없는 옵션: $1"
            exit 1
            ;;
    esac
done

# ─── Python 환경 확인 ───────────────────────────────────────────
activate_venv() {
    if [ -f "${VENV_DIR}/bin/activate" ]; then
        source "${VENV_DIR}/bin/activate"
        log_info "가상환경 활성화: ${VENV_DIR}"
    else
        log_info "시스템 Python 사용: $(python3 --version 2>&1)"
    fi
}

check_dependencies() {
    log_info "의존성 확인 중..."
    python3 -c "import yaml, requests" 2>/dev/null || {
        log_error "필수 패키지 누락: pip install pyyaml requests"
        exit 1
    }

    # 설정 파일 확인
    if [ ! -f "$CONFIG" ]; then
        log_error "설정 파일 없음: $CONFIG"
        exit 1
    fi

    # OC 확인 (법령 API)
    if [ -z "${LAW_API_OC:-}" ]; then
        log_warn "LAW_API_OC 환경변수 미설정. 법령 API 수집이 실패할 수 있습니다."
        log_warn "  → export LAW_API_OC=your_email_id 또는 config/.env에 설정"
    fi

    log_info "의존성 확인 완료"
}

# ─── 수집 Phase 실행 ────────────────────────────────────────────
run_phase1() {
    log_info "=========================================="
    log_info "Phase 1: 국가법령정보센터 API 수집 (Tier 1~3)"
    log_info "=========================================="

    cd "$COLLECTORS_DIR"
    python3 law_api_collector.py \
        --config "$CONFIG" \
        ${DRY_RUN} \
        2>&1 | tee -a "$BATCH_LOG"

    local exit_code=${PIPESTATUS[0]}
    if [ $exit_code -eq 0 ]; then
        log_info "Phase 1 완료 (성공)"
    else
        log_error "Phase 1 실패 (exit code: $exit_code)"
    fi
    return $exit_code
}

run_phase2() {
    log_info "=========================================="
    log_info "Phase 2: 행정규칙 API 수집 (Tier 4~6)"
    log_info "=========================================="

    cd "$COLLECTORS_DIR"
    python3 fss_crawler.py \
        --config "$CONFIG" \
        ${DRY_RUN} \
        2>&1 | tee -a "$BATCH_LOG"

    local exit_code=${PIPESTATUS[0]}
    if [ $exit_code -eq 0 ]; then
        log_info "Phase 2 완료 (성공)"
    else
        log_error "Phase 2 실패 (exit code: $exit_code)"
    fi
    return $exit_code
}

run_phase3() {
    log_info "=========================================="
    log_info "Phase 3: 국제기준 문서 다운로드"
    log_info "=========================================="

    cd "$COLLECTORS_DIR"
    python3 intl_downloader.py \
        --config "$CONFIG" \
        --source all \
        ${DRY_RUN} \
        2>&1 | tee -a "$BATCH_LOG"

    local exit_code=${PIPESTATUS[0]}
    if [ $exit_code -eq 0 ]; then
        log_info "Phase 3 완료 (성공)"
    else
        log_error "Phase 3 실패 (exit code: $exit_code)"
    fi
    return $exit_code
}

# ─── 수집 결과 리포트 ───────────────────────────────────────────
generate_report() {
    log_info "=========================================="
    log_info "수집 결과 리포트"
    log_info "=========================================="

    local collection_dir="${PROJECT_ROOT}/data/collection"
    local staging_dir="${PROJECT_ROOT}/data/staging"

    # 수집된 파일 수 카운트
    local law_xml=$(find "${collection_dir}/law_api/raw_xml" -name "*.xml" 2>/dev/null | wc -l)
    local law_txt=$(find "${collection_dir}/law_api/parsed" -name "*.txt" 2>/dev/null | wc -l)
    local fss_xml=$(find "${collection_dir}/fss_crawl/raw_xml" -name "*.xml" 2>/dev/null | wc -l)
    local fss_txt=$(find "${collection_dir}/fss_crawl/parsed" -name "*.txt" 2>/dev/null | wc -l)
    local basel_pdf=$(find "${collection_dir}/international/basel" -name "*.pdf" 2>/dev/null | wc -l)
    local kifrs_pdf=$(find "${collection_dir}/international/k_ifrs" -name "*.pdf" 2>/dev/null | wc -l)
    local fatf_pdf=$(find "${collection_dir}/international/aml_fatf" -name "*.pdf" 2>/dev/null | wc -l)
    local metadata=$(find "${staging_dir}/metadata" -name "*.json" 2>/dev/null | wc -l)

    log_info "  법령 API XML:     ${law_xml}건"
    log_info "  법령 API 텍스트:  ${law_txt}건"
    log_info "  행정규칙 XML:     ${fss_xml}건"
    log_info "  행정규칙 텍스트:  ${fss_txt}건"
    log_info "  바젤 PDF:         ${basel_pdf}건"
    log_info "  K-IFRS PDF:       ${kifrs_pdf}건"
    log_info "  FATF PDF:         ${fatf_pdf}건"
    log_info "  메타데이터 JSON:  ${metadata}건"
    log_info "  ─────────────────────────────"
    log_info "  전체 수집 파일:   $((law_xml + fss_xml + basel_pdf + kifrs_pdf + fatf_pdf))건"

    # 디스크 사용량
    local disk_usage=$(du -sh "${PROJECT_ROOT}/data" 2>/dev/null | cut -f1)
    log_info "  디스크 사용량:    ${disk_usage}"

    # 리포트 JSON 저장
    local report_path="${LOG_DIR}/collection_report_${TIMESTAMP}.json"
    cat > "$report_path" << EOF
{
  "timestamp": "$(date -Iseconds)",
  "law_api_xml": ${law_xml},
  "law_api_text": ${law_txt},
  "fss_xml": ${fss_xml},
  "fss_text": ${fss_txt},
  "basel_pdf": ${basel_pdf},
  "kifrs_pdf": ${kifrs_pdf},
  "fatf_pdf": ${fatf_pdf},
  "metadata_json": ${metadata},
  "total_files": $((law_xml + fss_xml + basel_pdf + kifrs_pdf + fatf_pdf)),
  "disk_usage": "${disk_usage}"
}
EOF
    log_info "  리포트 저장: ${report_path}"
}

# ─── 로그 정리 (90일 이상) ──────────────────────────────────────
cleanup_old_logs() {
    log_info "90일 이상 로그 정리 중..."
    local deleted=$(find "${PROJECT_ROOT}/logs" -name "*.log" -mtime +90 -delete -print 2>/dev/null | wc -l)
    log_info "  삭제된 로그 파일: ${deleted}건"
}

# ─── 메인 실행 ──────────────────────────────────────────────────
main() {
    log_info "######################################################"
    log_info "Financial RAG 배치 수집 시작"
    log_info "  Phase: ${PHASE}"
    log_info "  Dry-run: ${DRY_RUN:-OFF}"
    log_info "  Update-only: ${UPDATE_ONLY:-OFF}"
    log_info "  Config: ${CONFIG}"
    log_info "  Log: ${BATCH_LOG}"
    log_info "######################################################"

    local start_time=$(date +%s)

    activate_venv
    check_dependencies

    local has_error=0

    case "$PHASE" in
        1)
            run_phase1 || has_error=1
            ;;
        2)
            run_phase2 || has_error=1
            ;;
        3)
            run_phase3 || has_error=1
            ;;
        all)
            run_phase1 || has_error=1
            run_phase2 || has_error=1
            run_phase3 || has_error=1
            ;;
        *)
            log_error "알 수 없는 Phase: $PHASE (1, 2, 3, all 중 선택)"
            exit 1
            ;;
    esac

    generate_report

    # 월초에만 로그 정리
    if [ "$(date +%d)" = "01" ]; then
        cleanup_old_logs
    fi

    local end_time=$(date +%s)
    local elapsed=$((end_time - start_time))

    log_info "######################################################"
    if [ $has_error -eq 0 ]; then
        log_info "배치 수집 완료 (성공) — 소요시간: ${elapsed}초"
    else
        log_warn "배치 수집 완료 (일부 실패) — 소요시간: ${elapsed}초"
    fi
    log_info "######################################################"

    exit $has_error
}

main "$@"
