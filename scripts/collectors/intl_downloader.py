#!/usr/bin/env python3
"""
국제기준 문서 다운로더 (intl_downloader.py)
==========================================
바젤III, K-IFRS, FATF 문서를 공식 사이트에서 다운로드합니다.

수집 대상:
  - BIS (bis.org): 바젤III 관련 PDF
  - KASB (kasb.or.kr): K-IFRS 기준서 PDF
  - FATF (fatf-gafi.org): 자금세탁방지 권고 PDF

사용법:
  python intl_downloader.py --config ../../config/collection_config.yaml
  python intl_downloader.py --config ../../config/collection_config.yaml --source basel
  python intl_downloader.py --config ../../config/collection_config.yaml --list
"""

import os
import sys
import time
import json
import hashlib
import logging
import argparse
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, asdict

import yaml
import requests

# ─── 상수 ───────────────────────────────────────────────────────
KST = timezone(timedelta(hours=9))

# BIS 바젤 문서 직접 다운로드 URL 매핑
BASEL_PDF_URLS = {
    "d424": {
        "name": "Basel III: Finalising post-crisis reforms (2017)",
        "url": "https://www.bis.org/bcbs/publ/d424.pdf",
        "priority": "core",
    },
    "d457": {
        "name": "Basel III Monitoring Report (latest)",
        "url": "https://www.bis.org/bcbs/publ/d457.pdf",
        "priority": "recommended",
    },
    "d328": {
        "name": "Minimum capital requirements for market risk (FRTB)",
        "url": "https://www.bis.org/bcbs/publ/d328.pdf",
        "priority": "recommended",
    },
    "d295": {
        "name": "Net Stable Funding Ratio (NSFR)",
        "url": "https://www.bis.org/bcbs/publ/d295.pdf",
        "priority": "recommended",
    },
    "bcbs238": {
        "name": "Basel III: The Liquidity Coverage Ratio and liquidity risk monitoring tools",
        "url": "https://www.bis.org/publ/bcbs238.pdf",
        "priority": "recommended",
    },
}

# FATF 문서 — fatf-gafi.org는 WAF(웹 방화벽)로 자동 다운로드 차단 (HTTP 403)
# 수동 다운로드 필요: https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html
FATF_PDF_URLS = {}  # 자동 다운로드 불가 → download_fatf_placeholder()에서 안내

FATF_MANUAL_DOCS = [
    {
        "doc_id": "fatf_40_recommendations",
        "name": "FATF 40 Recommendations (2025 Final)",
        "page_url": "https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Fatfrecommendations/Fatf-recommendations.html",
        "direct_pdf_url": "https://www.fatf-gafi.org/content/dam/fatf/documents/FATF%20Standards%20-%2040%20Recommendations%20rc.pdf",
        "version": "2025-02 (Final)",
    },
    {
        "doc_id": "fatf_methodology",
        "name": "FATF Methodology for Assessing Compliance",
        "page_url": "https://www.fatf-gafi.org/content/fatf-gafi/en/publications/Mutualevaluations/Fatf-methodology.html",
    },
]


# ─── 로깅 설정 ──────────────────────────────────────────────────
def setup_logging(log_dir: Path, level: str = "INFO") -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"intl_download_{datetime.now(KST).strftime('%Y%m%d_%H%M%S')}.log"

    logger = logging.getLogger("intl_downloader")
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
class IntlMetadata:
    doc_id: str
    domain: str
    title: str
    tier: str = "international_standard"
    source_type: str = "manual"
    source_url: str = ""
    collected_at: str = ""
    version_date: str = ""
    organization: str = ""
    file_hash: str = ""
    file_size_bytes: int = 0
    file_path: str = ""


# ─── 다운로더 ───────────────────────────────────────────────────
class InternationalDownloader:
    """국제기준 PDF 다운로더"""

    def __init__(self, config: dict, logger: logging.Logger):
        self.config = config
        self.logger = logger
        self.project_root = Path(config["paths"]["project_root"])
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (compatible; FinancialRAG-Collector/1.0)",
            }
        )
        self.stats = {"attempted": 0, "downloaded": 0, "skipped": 0, "failed": 0}

    def _compute_hash(self, data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()[:16]

    def _check_existing(self, out_path: Path, new_hash: str) -> bool:
        """기존 파일과 해시 비교"""
        meta_path = out_path.with_suffix(".meta.json")
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if existing.get("file_hash") == new_hash:
                return True
        return False

    def _save_metadata(self, meta: IntlMetadata, out_dir: Path):
        """메타데이터 저장 (PDF 옆 + staging)"""
        # PDF 옆에 저장
        local_meta_path = out_dir / f"{meta.doc_id}.meta.json"
        with open(local_meta_path, "w", encoding="utf-8") as f:
            json.dump(asdict(meta), f, ensure_ascii=False, indent=2)

        # staging 메타데이터에도 저장
        staging_dir = self.project_root / self.config["paths"]["staging"]["metadata"]
        staging_dir.mkdir(parents=True, exist_ok=True)
        staging_path = staging_dir / f"{meta.doc_id}.json"
        with open(staging_path, "w", encoding="utf-8") as f:
            json.dump(asdict(meta), f, ensure_ascii=False, indent=2)

    def download_pdf(
        self,
        doc_id: str,
        name: str,
        url: str,
        out_dir: Path,
        organization: str,
        domain: str,
        dry_run: bool = False,
    ) -> bool:
        """단일 PDF 다운로드"""
        self.logger.info(f"▶ [{organization}] {name}")
        self.stats["attempted"] += 1

        if dry_run:
            self.logger.info(f"  [DRY-RUN] URL={url} → 스킵")
            return True

        try:
            # HEAD 요청으로 사이즈/존재 확인
            head_resp = self.session.head(url, timeout=15, allow_redirects=True)
            if head_resp.status_code != 200:
                self.logger.warning(f"  ⚠ HEAD 응답: {head_resp.status_code} → GET 시도")

            # 다운로드
            resp = self.session.get(url, timeout=120, stream=True)
            resp.raise_for_status()

            content = resp.content
            content_hash = self._compute_hash(content)

            # 출력 경로
            out_dir.mkdir(parents=True, exist_ok=True)
            pdf_filename = f"{doc_id}.pdf"
            pdf_path = out_dir / pdf_filename

            # 중복 체크
            if self._check_existing(pdf_path, content_hash):
                self.logger.info(f"  ⊘ 변경 없음 (스킵): {name}")
                self.stats["skipped"] += 1
                return True

            # 저장
            pdf_path.write_bytes(content)
            file_size = len(content)
            self.logger.info(f"  ✓ PDF 저장: {pdf_path} ({file_size:,} bytes)")

            # 메타데이터
            meta = IntlMetadata(
                doc_id=doc_id,
                domain=domain,
                title=name,
                source_url=url,
                collected_at=datetime.now(KST).isoformat(),
                organization=organization,
                file_hash=content_hash,
                file_size_bytes=file_size,
                file_path=str(pdf_path.relative_to(self.project_root)),
            )
            self._save_metadata(meta, out_dir)
            self.stats["downloaded"] += 1
            return True

        except requests.RequestException as e:
            self.logger.error(f"  ✗ 다운로드 실패: {e}")
            self.stats["failed"] += 1
            return False

    def download_basel(self, dry_run: bool = False):
        """바젤III 관련 문서 다운로드"""
        self.logger.info(f"{'=' * 60}")
        self.logger.info("바젤 기준 문서 다운로드")
        self.logger.info(f"{'=' * 60}")

        out_dir = self.project_root / self.config["paths"]["collection"]["international_basel"]

        for doc_id, info in BASEL_PDF_URLS.items():
            self.download_pdf(
                doc_id=f"basel_{doc_id}",
                name=info["name"],
                url=info["url"],
                out_dir=out_dir,
                organization="BIS",
                domain="capital_adequacy",
                dry_run=dry_run,
            )
            time.sleep(3)  # BIS 서버 부담 방지

    def download_fatf(self, dry_run: bool = False):
        """FATF 문서 — 수동 다운로드 안내 (WAF 차단으로 자동 다운로드 불가)"""
        self.logger.info(f"{'=' * 60}")
        self.logger.info("FATF 권고 문서 (수동 다운로드 필요 — WAF 차단)")
        self.logger.info(f"{'=' * 60}")

        out_dir = self.project_root / self.config["paths"]["collection"]["international_aml"]
        out_dir.mkdir(parents=True, exist_ok=True)

        for doc_info in FATF_MANUAL_DOCS:
            doc_id = doc_info["doc_id"]
            pdf_path = out_dir / f"{doc_id}.pdf"

            if pdf_path.exists():
                self.logger.info(f"  ✓ 이미 존재: {doc_info['name']}")
                self.stats["skipped"] += 1
            else:
                self.logger.info(f"  ⬜ 미확보: {doc_info['name']}")
                self.logger.info(f"     → {doc_info['page_url']}")
                self.logger.info(f"     → 브라우저에서 PDF 다운로드 후 {pdf_path} 로 저장")
                self.stats["failed"] += 1

        # 안내 파일 생성
        readme_path = out_dir / "README_FATF_DOWNLOAD.md"
        if not readme_path.exists():
            lines = [
                "# FATF 문서 다운로드 안내\n",
                "FATF 웹사이트(fatf-gafi.org)는 WAF(웹 방화벽)로 자동 다운로드를 차단합니다.",
                "브라우저에서 직접 다운로드해야 합니다.\n",
                "## 다운로드 절차\n",
            ]
            for doc in FATF_MANUAL_DOCS:
                lines.append(f"### {doc['name']}")
                lines.append(f"1. 브라우저에서 접속: {doc['page_url']}")
                lines.append("2. PDF 다운로드 버튼 클릭")
                lines.append(f"3. 이 디렉토리에 `{doc['doc_id']}.pdf`로 저장\n")

            readme_path.write_text("\n".join(lines), encoding="utf-8")
            self.logger.info(f"  ✓ 다운로드 가이드 생성: {readme_path}")

    def download_kifrs_placeholder(self, dry_run: bool = False):
        """K-IFRS 기준서 — 수동 다운로드 안내"""
        self.logger.info(f"{'=' * 60}")
        self.logger.info("K-IFRS 기준서 (수동 다운로드 필요)")
        self.logger.info(f"{'=' * 60}")

        out_dir = self.project_root / self.config["paths"]["collection"]["international_kifrs"]
        out_dir.mkdir(parents=True, exist_ok=True)

        # K-IFRS는 KASB에서 로그인 후 다운로드 필요한 경우가 많음
        kifrs_list = (
            self.config.get("domains", {})
            .get("accounting_standards", {})
            .get("k_ifrs_standards", [])
        )

        for std in kifrs_list:
            number = std["number"]
            name = std["name"]
            doc_id = f"kifrs_{number}"
            pdf_path = out_dir / f"{doc_id}.pdf"

            if pdf_path.exists():
                self.logger.info(f"  ✓ 이미 존재: K-IFRS {number} ({name})")
                self.stats["skipped"] += 1
            else:
                self.logger.info(f"  ⬜ 미확보: K-IFRS {number} ({name})")
                self.logger.info(
                    f"     → https://kasb.or.kr 에서 수동 다운로드 후 {out_dir}/{doc_id}.pdf 로 저장"
                )
                self.stats["failed"] += 1

        # 안내 파일 생성
        readme_path = out_dir / "README_DOWNLOAD_GUIDE.md"
        if not readme_path.exists():
            guide_lines = [
                "# K-IFRS 기준서 다운로드 안내\n",
                "K-IFRS 기준서는 한국회계기준원(KASB)에서 확보해야 합니다.\n",
                "## 다운로드 절차\n",
                "1. https://kasb.or.kr 접속",
                "2. 회원가입 및 로그인",
                "3. '회계기준' → '한국채택국제회계기준(K-IFRS)' 메뉴",
                "4. 해당 기준서 PDF 다운로드",
                f"5. 이 디렉토리({out_dir})에 아래 파일명으로 저장:\n",
            ]
            for std in kifrs_list:
                guide_lines.append(
                    f"   - kifrs_{std['number']}.pdf  ← K-IFRS {std['number']} {std['name']}"
                )
            guide_lines.append("\n## 다운로드 후 검증")
            guide_lines.append("```bash")
            guide_lines.append(
                "python intl_downloader.py --config ../../config/collection_config.yaml --source kifrs"
            )
            guide_lines.append("```")

            readme_path.write_text("\n".join(guide_lines), encoding="utf-8")
            self.logger.info(f"  ✓ 다운로드 가이드 생성: {readme_path}")

    def download_all(self, dry_run: bool = False):
        """전체 국제기준 문서 다운로드"""
        start = time.time()
        self.logger.info(f"{'#' * 60}")
        self.logger.info(
            f"국제기준 문서 다운로드 시작 — {datetime.now(KST).strftime('%Y-%m-%d %H:%M:%S KST')}"
        )
        self.logger.info(f"{'#' * 60}")

        self.download_basel(dry_run=dry_run)
        self.download_fatf(dry_run=dry_run)
        self.download_kifrs_placeholder(dry_run=dry_run)

        elapsed = time.time() - start
        self.logger.info(f"\n{'=' * 60}")
        self.logger.info(f"국제기준 다운로드 완료 — 소요시간: {elapsed:.1f}초")
        self.logger.info(f"  시도: {self.stats['attempted']}건")
        self.logger.info(f"  다운로드: {self.stats['downloaded']}건")
        self.logger.info(f"  스킵(미변경/기존): {self.stats['skipped']}건")
        self.logger.info(f"  미확보: {self.stats['failed']}건")
        self.logger.info(f"{'=' * 60}")

    def list_all(self):
        """전체 대상 문서 목록 출력"""
        print("\n=== 바젤 기준 (BIS) ===")
        for doc_id, info in BASEL_PDF_URLS.items():
            print(f"  [{info['priority']:>12}] {info['name']}")
            print(f"                {info['url']}")

        print("\n=== FATF 권고 (수동 다운로드 — WAF 차단) ===")
        for doc in FATF_MANUAL_DOCS:
            print(f"  [      manual] {doc['name']}")
            print(f"                {doc['page_url']}")

        print("\n=== K-IFRS 기준서 (KASB — 수동 다운로드) ===")
        kifrs_list = (
            self.config.get("domains", {})
            .get("accounting_standards", {})
            .get("k_ifrs_standards", [])
        )
        for std in kifrs_list:
            print(f"  K-IFRS {std['number']:>4}  {std['name']}")

        print(
            f"\n합계: BIS {len(BASEL_PDF_URLS)}건 + FATF {len(FATF_MANUAL_DOCS)}건 (수동) + K-IFRS {len(kifrs_list)}건 (수동)"
        )


# ─── CLI ─────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="국제기준 문서 다운로더 (바젤/K-IFRS/FATF)",
    )
    parser.add_argument("--config", "-c", default="../../config/collection_config.yaml")
    parser.add_argument(
        "--source",
        "-s",
        default=None,
        choices=["basel", "fatf", "kifrs", "all"],
        help="다운로드 대상 소스",
    )
    parser.add_argument("--list", action="store_true", help="대상 문서 목록만 출력")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--log-level", default=None)
    args = parser.parse_args()

    config = yaml.safe_load(open(args.config, encoding="utf-8"))
    log_level = args.log_level or os.environ.get("LOG_LEVEL", "INFO")
    project_root = Path(config["paths"]["project_root"])
    log_dir = project_root / config["paths"]["logs"] / "collection"
    logger = setup_logging(log_dir, log_level)

    downloader = InternationalDownloader(config, logger)

    if args.list:
        downloader.list_all()
        return

    source = args.source or "all"
    if source == "basel":
        downloader.download_basel(dry_run=args.dry_run)
    elif source == "fatf":
        downloader.download_fatf(dry_run=args.dry_run)
    elif source == "kifrs":
        downloader.download_kifrs_placeholder(dry_run=args.dry_run)
    else:
        downloader.download_all(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
