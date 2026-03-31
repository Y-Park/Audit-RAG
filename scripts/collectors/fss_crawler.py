#!/usr/bin/env python3
"""
금융감독원 감독규정/세칙/고시 수집기 (fss_crawler.py)
====================================================
국가법령정보센터 Open API의 행정규칙(target=admrul) 엔드포인트를 사용하여
감독규정, 시행세칙, 고시/지침을 수집합니다.

배경:
  금감원 자체 법규정보 페이지(www.fss.or.kr/fss/job/lrgInfo/)는
  JavaScript 동적 렌더링 방식이라 requests 기반 크롤링이 불가합니다.
  대신, 감독규정/세칙/고시가 국가법령정보센터에 "행정규칙"으로 등재되어 있어
  동일한 Open API(target=admrul)로 수집할 수 있습니다.

API 엔드포인트:
  - 목록 검색: http://www.law.go.kr/DRF/lawSearch.do?OC={oc}&target=admrul&type=XML&query={query}
  - 본문 조회: http://www.law.go.kr/DRF/lawService.do?OC={oc}&target=admrul&type=XML&ID={id}

사용법:
  python fss_crawler.py --config ../../config/collection_config.yaml
  python fss_crawler.py --config ../../config/collection_config.yaml --domain electronic_finance
  python fss_crawler.py --config ../../config/collection_config.yaml --dry-run
"""

import os
import sys
import time
import json
import hashlib
import logging
import argparse
import re
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Optional
from dataclasses import dataclass, asdict

import yaml
import requests
from xml.etree import ElementTree as ET

# ─── 상수 ───────────────────────────────────────────────────────
KST = timezone(timedelta(hours=9))
SEARCH_URL = "http://www.law.go.kr/DRF/lawSearch.do"
SERVICE_URL = "http://www.law.go.kr/DRF/lawService.do"

# 행정규칙 API에서 사용하는 target 값
API_TARGET = "admrul"


# ─── 로깅 설정 ──────────────────────────────────────────────────
def setup_logging(log_dir: Path, level: str = "INFO") -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"fss_crawl_{datetime.now(KST).strftime('%Y%m%d_%H%M%S')}.log"

    logger = logging.getLogger("fss_crawler")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    fmt = logging.Formatter(
        "[%(asctime)s] %(levelname)-8s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    return logger


# ─── 메타데이터 ──────────────────────────────────────────────────
@dataclass
class FSSMetadata:
    doc_id: str
    domain: str
    title: str
    tier: str
    source_type: str = "fss_crawl"
    source_url: str = ""
    collected_at: str = ""
    version_date: str = ""
    ministry: str = "금융감독원"
    file_hash: str = ""
    admrul_seq: str = ""
    regulation_number: str = ""
    last_amended: str = ""


# ─── 설정 로드 ──────────────────────────────────────────────────
def load_config(config_path: str) -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # 환경변수 치환 (law_api.oc)
    oc = cfg["law_api"].get("oc", "")
    if oc.startswith("${") and oc.endswith("}"):
        env_key = oc[2:-1]
        cfg["law_api"]["oc"] = os.environ.get(env_key, "")

    return cfg


# ─── API 클라이언트 ─────────────────────────────────────────────
class AdminRuleAPIClient:
    """국가법령정보센터 행정규칙 Open API 클라이언트"""

    def __init__(self, oc: str, rate_cfg: dict, retry_cfg: dict, logger: logging.Logger):
        self.oc = oc
        self.delay = rate_cfg.get("delay_between_requests_sec", 2.0)
        self.max_retries = retry_cfg.get("max_retries", 3)
        self.backoff = retry_cfg.get("backoff_factor", 2.0)
        self.logger = logger
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "FinancialRAG-Collector/1.0"})
        self._last_request_time = 0.0

    def _rate_limit(self):
        elapsed = time.time() - self._last_request_time
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        self._last_request_time = time.time()

    def _request(self, url: str, params: dict) -> Optional[ET.Element]:
        """Rate-limited, retried GET → XML Element"""
        for attempt in range(1, self.max_retries + 1):
            self._rate_limit()
            try:
                resp = self.session.get(url, params=params, timeout=30)
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or "utf-8"
                root = ET.fromstring(resp.text)
                return root
            except requests.RequestException as e:
                wait = self.backoff**attempt
                self.logger.warning(
                    f"  요청 실패 (시도 {attempt}/{self.max_retries}): {e} → {wait}초 대기"
                )
                time.sleep(wait)
            except ET.ParseError as e:
                self.logger.error(f"  XML 파싱 실패: {e}")
                return None
        self.logger.error(f"  최대 재시도 횟수 초과: {url}")
        return None

    def search_admrul(self, query: str, display: int = 20, page: int = 1) -> Optional[ET.Element]:
        """행정규칙 목록 검색"""
        params = {
            "OC": self.oc,
            "target": API_TARGET,
            "type": "XML",
            "query": query,
            "display": display,
            "page": page,
        }
        self.logger.info(f"  행정규칙 검색: query='{query}', page={page}")
        return self._request(SEARCH_URL, params)

    def get_admrul_detail(self, admrul_seq: str) -> Optional[ET.Element]:
        """행정규칙 본문 조회 (일련번호 사용)"""
        params = {
            "OC": self.oc,
            "target": API_TARGET,
            "type": "XML",
            "ID": admrul_seq,
        }
        self.logger.info(f"  본문 조회: ID={admrul_seq}")
        return self._request(SERVICE_URL, params)


# ─── 파서 유틸 ───────────────────────────────────────────────────
def extract_search_results(root: ET.Element) -> list[dict]:
    """행정규칙 검색 결과에서 메타 목록 추출

    행정규칙 검색 XML 태그 패턴:
      <admrul>
        <행정규칙명> / <행정규칙일련번호> / <시행일자> / <발령일자>
        <소관부처명> / <행정규칙종류> / <제개정구분명>
      </admrul>
    """
    results = []

    # 행정규칙 태그명 패턴 (한글)
    for item in root.iter("admrul"):
        entry = {}
        for child in item:
            entry[child.tag] = (child.text or "").strip()
        if entry:
            results.append(entry)

    # 대체 태그 패턴
    if not results:
        for item in root.iter("AdmRulSearch"):
            entry = {}
            for child in item:
                entry[child.tag] = (child.text or "").strip()
            if entry:
                results.append(entry)

    # 법령(law) 태그로도 시도 (API 버전에 따라 다를 수 있음)
    if not results:
        for item in root.iter("law"):
            entry = {}
            for child in item:
                entry[child.tag] = (child.text or "").strip()
            if entry:
                results.append(entry)

    return results


def extract_admrul_text(root: ET.Element) -> str:
    """행정규칙 본문 XML에서 조문 텍스트 추출

    행정규칙의 XML 구조는 법률과 유사하나 태그명이 다를 수 있음.
    공통 패턴: 조문단위 > 조문번호, 조문제목, 조문내용, 항 > 항내용 등
    """
    texts = []

    # 행정규칙도 법률과 동일한 조문 구조를 사용
    for article in root.iter("조문단위"):
        jo_num = ""
        jo_title = ""
        jo_content = ""

        num_el = article.find("조문번호")
        if num_el is not None and num_el.text:
            jo_num = num_el.text.strip()

        title_el = article.find("조문제목")
        if title_el is not None and title_el.text:
            jo_title = title_el.text.strip()

        content_el = article.find("조문내용")
        if content_el is not None and content_el.text:
            jo_content = content_el.text.strip()

        header = f"제{jo_num}조"
        if jo_title:
            header += f"({jo_title})"
        texts.append(header)

        if jo_content:
            texts.append(jo_content)

        # 항 처리
        for hang in article.iter("항"):
            hang_content = hang.find("항내용")
            if hang_content is not None and hang_content.text:
                texts.append(f"  {hang_content.text.strip()}")

            # 호 처리
            for ho in hang.iter("호"):
                ho_content = ho.find("호내용")
                if ho_content is not None and ho_content.text:
                    texts.append(f"    {ho_content.text.strip()}")

                # 목 처리
                for mok in ho.iter("목"):
                    mok_content = mok.find("목내용")
                    if mok_content is not None and mok_content.text:
                        texts.append(f"      {mok_content.text.strip()}")

        texts.append("")  # 조문 간 빈 줄

    return "\n".join(texts)


# ─── 수집 핵심 로직 ──────────────────────────────────────────────
class FSSCollector:
    """금감원 감독규정/세칙/고시 수집 오케스트레이터

    국가법령정보센터 행정규칙 API(target=admrul)를 통해 수집합니다.
    """

    def __init__(self, config: dict, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self.project_root = Path(config["paths"]["project_root"])
        self.client = AdminRuleAPIClient(
            oc=config["law_api"]["oc"],
            rate_cfg=config["law_api"]["rate_limit"],
            retry_cfg=config["law_api"]["retry"],
            logger=logger,
        )
        self.stats = {"searched": 0, "downloaded": 0, "skipped": 0, "failed": 0}

    def _save_raw_xml(self, filename: str, root: ET.Element) -> Path:
        out_dir = self.project_root / self.config["paths"]["collection"]["fss_raw"]
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / filename
        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ")
        tree.write(str(path), encoding="unicode", xml_declaration=True)
        return path

    def _save_parsed_text(self, filename: str, text: str) -> Path:
        out_dir = self.project_root / self.config["paths"]["collection"]["fss_parsed"]
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / filename
        path.write_text(text, encoding="utf-8")
        return path

    def _save_metadata(self, meta: FSSMetadata) -> Path:
        out_dir = self.project_root / self.config["paths"]["staging"]["metadata"]
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{meta.doc_id}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(meta), f, ensure_ascii=False, indent=2)
        return path

    def _compute_hash(self, content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]

    def _check_duplicate(self, doc_id: str, content_hash: str) -> bool:
        meta_dir = self.project_root / self.config["paths"]["staging"]["metadata"]
        meta_path = meta_dir / f"{doc_id}.json"
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if existing.get("file_hash") == content_hash:
                return True
        return False

    def collect_single_regulation(
        self, domain_key: str, name: str, query: str, tier: str, dry_run: bool = False
    ) -> bool:
        """단일 행정규칙 수집 (검색 → 본문 다운로드 → 파싱 → 저장)"""
        self.logger.info(f"▶ [{domain_key}] {name} 수집 시작")
        self.stats["searched"] += 1

        # 1) 검색으로 행정규칙 일련번호 획득
        search_root = self.client.search_admrul(query)
        if search_root is None:
            self.logger.error(f"  ✗ 검색 실패: {name}")
            self.stats["failed"] += 1
            return False

        # API 오류 응답 확인
        result_el = search_root.find("result")
        if result_el is not None and result_el.text and "실패" in result_el.text:
            msg_el = search_root.find("msg")
            msg = msg_el.text if msg_el is not None else "알 수 없는 오류"
            self.logger.error(f"  ✗ API 오류: {msg}")
            self.stats["failed"] += 1
            return False

        results = extract_search_results(search_root)
        if not results:
            self.logger.warning(f"  ✗ 검색 결과 없음: '{query}'")
            self.stats["failed"] += 1
            return False

        # 가장 관련도 높은 결과 선택
        best = results[0]
        rule_name = best.get("행정규칙명", best.get("admRulNm", best.get("법령명한글", name)))
        self.logger.info(f"  검색 결과: {len(results)}건, 선택: {rule_name}")

        # 행정규칙 일련번호 추출
        admrul_seq = best.get(
            "행정규칙일련번호", best.get("admRulSeq", best.get("법령일련번호", best.get("MST", "")))
        )

        if dry_run:
            self.logger.info(f"  [DRY-RUN] admRulSeq={admrul_seq} → 스킵")
            return True

        if not admrul_seq:
            self.logger.error(f"  ✗ 행정규칙 일련번호를 찾을 수 없음: {name}")
            self.stats["failed"] += 1
            return False

        # 2) 본문 조회
        detail_root = self.client.get_admrul_detail(admrul_seq)
        if detail_root is None:
            self.logger.error(f"  ✗ 본문 조회 실패: {name}")
            self.stats["failed"] += 1
            return False

        # 3) 조문 텍스트 추출
        text_content = extract_admrul_text(detail_root)
        if not text_content.strip():
            self.logger.warning(f"  ⚠ 본문 텍스트 추출 실패 (XML 태그 구조가 다를 수 있음): {name}")

        # 4) 중복 체크 (조문 텍스트 기반 해시로 동적 요소 영향 방지)
        hash_source = (
            text_content if text_content.strip() else ET.tostring(detail_root, encoding="unicode")
        )
        content_hash = self._compute_hash(hash_source)
        safe_name = re.sub(r"[^\w가-힣]", "_", query)
        doc_id = f"fss_{domain_key}_{safe_name}"

        if self._check_duplicate(doc_id, content_hash):
            self.logger.info(f"  ⊘ 변경 없음 (스킵): {name}")
            self.stats["skipped"] += 1
            return True

        # 5) 저장
        xml_path = self._save_raw_xml(f"{doc_id}.xml", detail_root)
        self.logger.info(f"  ✓ XML 저장: {xml_path}")

        if text_content.strip():
            txt_path = self._save_parsed_text(f"{doc_id}.txt", text_content)
            self.logger.info(f"  ✓ 텍스트 저장: {txt_path}")

        # 6) 메타데이터
        now = datetime.now(KST).isoformat()
        meta = FSSMetadata(
            doc_id=doc_id,
            domain=domain_key,
            title=rule_name,
            tier=tier,
            source_url=f"https://www.law.go.kr/행정규칙/{query}",
            collected_at=now,
            version_date=best.get("시행일자", best.get("발령일자", "")),
            ministry=best.get("소관부처명", best.get("소관부처", "금융감독원")),
            file_hash=content_hash,
            admrul_seq=admrul_seq,
            regulation_number=best.get("발령번호", best.get("공포번호", "")),
            last_amended=best.get("제개정구분명", best.get("제개정구분", "")),
        )
        self._save_metadata(meta)
        self.logger.info("  ✓ 메타데이터 저장 완료")

        self.stats["downloaded"] += 1
        return True

    def collect_domain(self, domain_key: str, dry_run: bool = False):
        """도메인의 금감원 대상 규정 수집"""
        domain_cfg = self.config["domains"].get(domain_key)
        if not domain_cfg:
            self.logger.error(f"도메인 '{domain_key}' 설정 없음")
            return

        display_name = domain_cfg.get("display_name", domain_key)
        self.logger.info(f"{'=' * 60}")
        self.logger.info(f"금감원 행정규칙 수집 시작: {display_name}")
        self.logger.info(f"{'=' * 60}")

        # fss_crawl 대상 법령
        laws = domain_cfg.get("laws", [])
        fss_targets = [law for law in laws if law.get("source_type") == "fss_crawl"]

        # 고시/지침
        notices = domain_cfg.get("notices", [])

        self.logger.info(f"  감독규정/세칙: {len(fss_targets)}건, 고시/지침: {len(notices)}건")

        for law_entry in fss_targets:
            try:
                self.collect_single_regulation(
                    domain_key,
                    law_entry["name"],
                    law_entry["query"],
                    law_entry["tier"],
                    dry_run=dry_run,
                )
            except Exception as e:
                self.logger.error(f"  ✗ 예외 [{law_entry['name']}]: {e}", exc_info=True)
                self.stats["failed"] += 1

        for notice_name in notices:
            try:
                self.collect_single_regulation(
                    domain_key,
                    notice_name,
                    notice_name,
                    "notice",
                    dry_run=dry_run,
                )
            except Exception as e:
                self.logger.error(f"  ✗ 예외 [{notice_name}]: {e}", exc_info=True)
                self.stats["failed"] += 1

    def collect_all(self, dry_run: bool = False):
        """전체 도메인 금감원 규정 수집"""
        start = time.time()
        self.logger.info(f"{'#' * 60}")
        self.logger.info(
            f"금감원 행정규칙 전체 수집 시작 — {datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST')}"
        )
        self.logger.info("  수집 방법: 국가법령정보센터 Open API (target=admrul)")
        self.logger.info(f"{'#' * 60}")

        for domain_key in self.config["domains"]:
            self.collect_domain(domain_key, dry_run=dry_run)

        elapsed = time.time() - start
        self.logger.info(f"\n{'=' * 60}")
        self.logger.info(f"금감원 행정규칙 수집 완료 — 소요시간: {elapsed:.1f}초")
        self.logger.info(f"  검색: {self.stats['searched']}건")
        self.logger.info(f"  다운로드: {self.stats['downloaded']}건")
        self.logger.info(f"  스킵(미변경): {self.stats['skipped']}건")
        self.logger.info(f"  실패: {self.stats['failed']}건")
        self.logger.info(f"{'=' * 60}")

        # 통계 저장
        stats_path = (
            self.project_root
            / self.config["paths"]["logs"]
            / "collection"
            / "fss_last_run_stats.json"
        )
        stats_path.parent.mkdir(parents=True, exist_ok=True)
        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "run_at": datetime.now(KST).isoformat(),
                    "elapsed_sec": round(elapsed, 1),
                    **self.stats,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )


# ─── CLI ─────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="금융감독원 감독규정/세칙/고시 수집기 (국가법령정보센터 행정규칙 API 기반)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--config", "-c", default="../../config/collection_config.yaml")
    parser.add_argument("--domain", "-d", default=None, help="특정 도메인만 수집")
    parser.add_argument("--dry-run", action="store_true", help="실제 다운로드 없이 검색만")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args()

    config = load_config(args.config)
    log_level = args.log_level or os.environ.get("LOG_LEVEL", "INFO")
    project_root = Path(config["paths"]["project_root"])
    log_dir = project_root / config["paths"]["logs"] / "collection"
    logger = setup_logging(log_dir, log_level)

    if not config["law_api"]["oc"]:
        logger.error("LAW_API_OC 환경변수가 설정되지 않았습니다.")
        logger.error("  export LAW_API_OC=your_email_id")
        sys.exit(1)

    collector = FSSCollector(config, logger)

    if args.domain:
        collector.collect_domain(args.domain, dry_run=args.dry_run)
    else:
        collector.collect_all(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
