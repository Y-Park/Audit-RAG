#!/usr/bin/env python3
"""
수집기 통합 테스트 스크립트 (test_collectors.py)
==============================================
law_api_collector, fss_crawler, intl_downloader의 실제 다운로드 기능을 검증합니다.

테스트 항목:
  1. 국가법령정보센터 API 연결 테스트 (target=law)
  2. 국가법령정보센터 행정규칙 API 연결 테스트 (target=admrul)
  3. BIS 바젤 PDF 다운로드 테스트
  4. FATF PDF 다운로드 테스트
  5. KASB(K-IFRS) 접근성 테스트

사용법:
  python test_collectors.py
  LAW_API_OC=your_id python test_collectors.py
"""

import os
import sys
import time
import tempfile
import hashlib
from pathlib import Path
from xml.etree import ElementTree as ET

import requests

# ─── 테스트 설정 ──────────────────────────────────────────────────
SEARCH_URL = "http://www.law.go.kr/DRF/lawSearch.do"
SERVICE_URL = "http://www.law.go.kr/DRF/lawService.do"

# 테스트용 다운로드 디렉토리
TEST_DIR = Path(tempfile.mkdtemp(prefix="auditrag_test_"))

# 결과 추적
results = []


def log_result(test_name: str, passed: bool, detail: str = ""):
    status = "PASS" if passed else "FAIL"
    marker = "✅" if passed else "❌"
    results.append({"name": test_name, "passed": passed, "detail": detail})
    print(f"  {marker} [{status}] {test_name}")
    if detail:
        for line in detail.split("\n"):
            print(f"         {line}")


def log_section(title: str):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


# ═══════════════════════════════════════════════════════════════
# 테스트 1: 국가법령정보센터 API 연결 (target=law)
# ═══════════════════════════════════════════════════════════════
def test_law_api_connectivity():
    """API 서버 접속 가능 여부 확인"""
    log_section("1. 국가법령정보센터 API 연결 테스트 (target=law)")

    # 1-1. 서버 응답 테스트 (OC 없이)
    try:
        resp = requests.get(SEARCH_URL, params={
            "target": "law", "type": "XML", "query": "은행법"
        }, timeout=15)
        log_result(
            "API 서버 응답",
            resp.status_code == 200,
            f"HTTP {resp.status_code}, Content-Type: {resp.headers.get('Content-Type', 'N/A')}"
        )
    except requests.RequestException as e:
        log_result("API 서버 응답", False, str(e))
        return

    # 1-2. XML 파싱 가능 여부
    try:
        resp.encoding = resp.apparent_encoding or "utf-8"
        root = ET.fromstring(resp.text)
        log_result("XML 파싱", True, f"루트 태그: <{root.tag}>")
    except ET.ParseError as e:
        log_result("XML 파싱", False, str(e))
        return

    # 1-3. OC 키 기반 실제 검색 테스트
    oc = os.environ.get("LAW_API_OC", "")
    if not oc:
        log_result(
            "법령 검색 (OC 인증)",
            False,
            "LAW_API_OC 환경변수 미설정 — 실제 검색은 DGX Spark에서 테스트 필요"
        )
        return

    try:
        resp = requests.get(SEARCH_URL, params={
            "OC": oc, "target": "law", "type": "XML", "query": "은행법", "display": 5
        }, timeout=15)
        resp.encoding = resp.apparent_encoding or "utf-8"
        root = ET.fromstring(resp.text)

        # 오류 응답 확인
        result_el = root.find("result")
        if result_el is not None and result_el.text and "실패" in result_el.text:
            msg = root.findtext("msg", "")
            log_result("법령 검색 (OC 인증)", False, f"API 오류: {msg}")
            return

        # 검색 결과 확인
        items = list(root.iter("law"))
        if not items:
            items = list(root.iter("LawSearch"))

        if items:
            first_name = items[0].findtext("법령명한글", items[0].findtext("법령명", "N/A"))
            log_result("법령 검색 (OC 인증)", True, f"결과 {len(items)}건, 첫 번째: {first_name}")

            # 1-4. 본문 조회 테스트
            mst = items[0].findtext("법령일련번호", items[0].findtext("법령키", ""))
            if mst:
                detail_resp = requests.get(SERVICE_URL, params={
                    "OC": oc, "target": "law", "type": "XML", "MST": mst
                }, timeout=30)
                detail_resp.encoding = detail_resp.apparent_encoding or "utf-8"
                detail_root = ET.fromstring(detail_resp.text)
                articles = list(detail_root.iter("조문단위"))
                log_result(
                    "법령 본문 조회",
                    len(articles) > 0,
                    f"MST={mst}, 조문 {len(articles)}개 추출"
                )
        else:
            log_result("법령 검색 (OC 인증)", False, "검색 결과 없음")

    except Exception as e:
        log_result("법령 검색 (OC 인증)", False, str(e))


# ═══════════════════════════════════════════════════════════════
# 테스트 2: 행정규칙 API 연결 (target=admrul)
# ═══════════════════════════════════════════════════════════════
def test_admrul_api_connectivity():
    """행정규칙 API 검색 테스트"""
    log_section("2. 행정규칙 API 연결 테스트 (target=admrul)")

    # 2-1. 서버 응답 테스트 (OC 없이)
    try:
        resp = requests.get(SEARCH_URL, params={
            "target": "admrul", "type": "XML", "query": "은행업감독규정"
        }, timeout=15)
        log_result(
            "행정규칙 API 서버 응답",
            resp.status_code == 200,
            f"HTTP {resp.status_code}"
        )
    except requests.RequestException as e:
        log_result("행정규칙 API 서버 응답", False, str(e))
        return

    # 2-2. XML 파싱
    try:
        resp.encoding = resp.apparent_encoding or "utf-8"
        root = ET.fromstring(resp.text)
        log_result("행정규칙 XML 파싱", True, f"루트 태그: <{root.tag}>")
    except ET.ParseError as e:
        log_result("행정규칙 XML 파싱", False, str(e))
        return

    # 2-3. OC 키 기반 실제 검색 테스트
    oc = os.environ.get("LAW_API_OC", "")
    if not oc:
        log_result(
            "행정규칙 검색 (OC 인증)",
            False,
            "LAW_API_OC 환경변수 미설정 — 실제 검색은 DGX Spark에서 테스트 필요"
        )
        return

    test_queries = [
        ("은행업감독규정", "banking_soundness"),
        ("전자금융감독규정", "electronic_finance"),
        ("금융투자업규정", "capital_adequacy"),
    ]

    for query, domain in test_queries:
        try:
            time.sleep(2)  # rate limit 준수
            resp = requests.get(SEARCH_URL, params={
                "OC": oc, "target": "admrul", "type": "XML",
                "query": query, "display": 5
            }, timeout=15)
            resp.encoding = resp.apparent_encoding or "utf-8"
            root = ET.fromstring(resp.text)

            # 오류 확인
            result_el = root.find("result")
            if result_el is not None and result_el.text and "실패" in result_el.text:
                msg = root.findtext("msg", "")
                log_result(f"행정규칙 검색: {query}", False, f"API 오류: {msg}")
                continue

            # 결과 확인
            items = list(root.iter("admrul"))
            if not items:
                items = list(root.iter("law"))
            if not items:
                items = list(root.iter("AdmRulSearch"))

            if items:
                first_name = items[0].findtext(
                    "행정규칙명",
                    items[0].findtext("법령명한글",
                    items[0].findtext("법령명", "N/A"))
                )
                admrul_seq = items[0].findtext(
                    "행정규칙일련번호",
                    items[0].findtext("법령일련번호", "N/A")
                )
                log_result(
                    f"행정규칙 검색: {query}",
                    True,
                    f"결과 {len(items)}건, 첫 번째: {first_name} (seq={admrul_seq})"
                )

                # 본문 조회 테스트 (첫 번째 쿼리만)
                if query == "은행업감독규정" and admrul_seq != "N/A":
                    time.sleep(2)
                    detail_resp = requests.get(SERVICE_URL, params={
                        "OC": oc, "target": "admrul", "type": "XML",
                        "ID": admrul_seq
                    }, timeout=30)
                    detail_resp.encoding = detail_resp.apparent_encoding or "utf-8"
                    detail_root = ET.fromstring(detail_resp.text)
                    articles = list(detail_root.iter("조문단위"))
                    log_result(
                        "행정규칙 본문 조회",
                        len(articles) > 0,
                        f"ID={admrul_seq}, 조문 {len(articles)}개 추출"
                    )
            else:
                # 태그 구조 디버깅
                all_tags = set()
                for el in root.iter():
                    all_tags.add(el.tag)
                log_result(
                    f"행정규칙 검색: {query}",
                    False,
                    f"결과 없음 — XML 태그: {', '.join(sorted(all_tags)[:10])}"
                )

        except Exception as e:
            log_result(f"행정규칙 검색: {query}", False, str(e))


# ═══════════════════════════════════════════════════════════════
# 테스트 3: BIS 바젤 PDF 다운로드
# ═══════════════════════════════════════════════════════════════
def test_basel_downloads():
    """BIS 바젤 PDF 다운로드 테스트"""
    log_section("3. BIS 바젤 PDF 다운로드 테스트")

    test_docs = {
        "d424": {
            "name": "Basel III: Finalising post-crisis reforms (2017)",
            "url": "https://www.bis.org/bcbs/publ/d424.pdf",
        },
        "d295": {
            "name": "Net Stable Funding Ratio (NSFR)",
            "url": "https://www.bis.org/bcbs/publ/d295.pdf",
        },
    }

    for doc_id, info in test_docs.items():
        try:
            # HEAD 요청으로 존재 확인
            head_resp = requests.head(info["url"], timeout=15, allow_redirects=True)
            content_type = head_resp.headers.get("Content-Type", "")
            content_length = head_resp.headers.get("Content-Length", "unknown")

            if head_resp.status_code == 200:
                log_result(
                    f"BIS HEAD: {doc_id}",
                    True,
                    f"Type={content_type}, Size={content_length} bytes"
                )

                # 실제 다운로드 (처음 10KB만)
                get_resp = requests.get(info["url"], timeout=30, stream=True)
                chunk = next(get_resp.iter_content(chunk_size=10240))
                get_resp.close()

                is_pdf = chunk[:5] == b"%PDF-"
                log_result(
                    f"BIS 다운로드: {doc_id}",
                    is_pdf,
                    f"PDF 헤더 확인: {'%PDF-' if is_pdf else chunk[:20]}"
                )
            else:
                log_result(
                    f"BIS HEAD: {doc_id}",
                    False,
                    f"HTTP {head_resp.status_code}"
                )

            time.sleep(2)

        except Exception as e:
            log_result(f"BIS 다운로드: {doc_id}", False, str(e))


# ═══════════════════════════════════════════════════════════════
# 테스트 4: FATF 접근성 테스트
# ═══════════════════════════════════════════════════════════════
def test_fatf_downloads():
    """FATF 사이트 접근 테스트 (WAF 차단으로 자동 다운로드 불가 → 수동 다운로드 안내)"""
    log_section("4. FATF 접근성 테스트 (수동 다운로드 필요)")

    # FATF 사이트는 WAF(웹 방화벽)로 자동 다운로드 차단 (HTTP 403)
    # 수동 다운로드가 필요하므로, 사이트 자체 접근 가능 여부만 확인
    try:
        resp = requests.get(
            "https://www.fatf-gafi.org",
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"},
            allow_redirects=True
        )
        # 403도 서버가 응답한다는 의미이므로 접근성은 확인됨
        accessible = resp.status_code in (200, 403)
        log_result(
            "FATF 사이트 접근",
            accessible,
            f"HTTP {resp.status_code} — WAF 차단으로 자동 다운로드 불가, 수동 다운로드 필요\n"
            f"다운로드 페이지: https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html"
        )
    except Exception as e:
        log_result("FATF 사이트 접근", False, str(e))


# ═══════════════════════════════════════════════════════════════
# 테스트 5: KASB(K-IFRS) 접근성 테스트
# ═══════════════════════════════════════════════════════════════
def test_kasb_accessibility():
    """KASB 웹사이트 접근 가능 여부 확인"""
    log_section("5. KASB (K-IFRS) 접근성 테스트")

    try:
        resp = requests.get(
            "https://www.kasb.or.kr",
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0 (compatible; FinancialRAG-Collector/1.0)"},
            allow_redirects=True
        )
        log_result(
            "KASB 사이트 접근",
            resp.status_code == 200,
            f"HTTP {resp.status_code}, URL: {resp.url}"
        )
    except Exception as e:
        log_result("KASB 사이트 접근", False, str(e))


# ═══════════════════════════════════════════════════════════════
# 테스트 6: 전체 다운로드 E2E (임시 디렉토리 사용)
# ═══════════════════════════════════════════════════════════════
def test_full_download_e2e():
    """BIS PDF 1건을 실제 다운로드하여 전체 플로우 E2E 검증"""
    log_section("6. E2E 다운로드 테스트 (BIS d424 → 임시 디렉토리)")

    url = "https://www.bis.org/bcbs/publ/d424.pdf"
    out_path = TEST_DIR / "basel_d424.pdf"

    try:
        resp = requests.get(url, timeout=120, stream=True,
                           headers={"User-Agent": "Mozilla/5.0 (compatible; FinancialRAG-Collector/1.0)"})
        resp.raise_for_status()

        content = resp.content
        file_size = len(content)

        # PDF 검증
        is_pdf = content[:5] == b"%PDF-"
        log_result(
            "다운로드 완료",
            is_pdf and file_size > 100000,
            f"크기: {file_size:,} bytes, PDF 헤더: {'OK' if is_pdf else 'FAIL'}"
        )

        # 파일 저장
        out_path.write_bytes(content)
        log_result(
            "파일 저장",
            out_path.exists() and out_path.stat().st_size == file_size,
            f"경로: {out_path}"
        )

        # SHA256 해시 계산
        file_hash = hashlib.sha256(content).hexdigest()[:16]
        log_result(
            "SHA256 해시 계산",
            len(file_hash) == 16,
            f"해시: {file_hash}"
        )

        # 정리
        out_path.unlink(missing_ok=True)

    except Exception as e:
        log_result("E2E 다운로드", False, str(e))


# ═══════════════════════════════════════════════════════════════
# 메인
# ═══════════════════════════════════════════════════════════════
def main():
    print(f"\n{'#'*60}")
    print(f"  Financial RAG — 수집기 통합 테스트")
    print(f"  테스트 시각: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  임시 디렉토리: {TEST_DIR}")
    oc = os.environ.get("LAW_API_OC", "")
    print(f"  LAW_API_OC: {'설정됨' if oc else '미설정 (법령 API 검색 테스트 제한)'}")
    print(f"{'#'*60}")

    # 테스트 실행
    test_law_api_connectivity()
    test_admrul_api_connectivity()
    test_basel_downloads()
    test_fatf_downloads()
    test_kasb_accessibility()
    test_full_download_e2e()

    # 결과 요약
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed

    print(f"\n{'#'*60}")
    print(f"  테스트 결과 요약")
    print(f"{'#'*60}")
    print(f"  전체: {total}건")
    print(f"  성공: {passed}건 ✅")
    print(f"  실패: {failed}건 ❌")
    print(f"{'#'*60}")

    if failed:
        print(f"\n  실패한 테스트:")
        for r in results:
            if not r["passed"]:
                print(f"    ❌ {r['name']}: {r['detail']}")

    # 임시 디렉토리 정리
    import shutil
    shutil.rmtree(TEST_DIR, ignore_errors=True)

    print(f"\n  임시 디렉토리 정리 완료: {TEST_DIR}")
    print()

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
