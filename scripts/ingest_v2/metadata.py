"""MetadataExtractor: PDF 파일에서 문서 메타데이터를 추출한다."""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from pypdf import PdfReader

from .pdf_processor import PageContent

logger = logging.getLogger(__name__)

# 파일명에서 날짜 추출 패턴
DATE_PATTERNS = [
    r"\((\d{8})\)",  # (20260102)
    r"_(\d{8})\.",  # _20260102.pdf
    r"(\d{4})년\s*(\d{1,2})월",  # 2025년 12월
]

# 디렉토리명 → doc_type 매핑
DIR_TYPE_MAP = {
    "laws": "법령",
    "regulations": "감독규정",
    "reports": "보고서",
    "Phase3_Basel": "바젤III",
    "Phase 2a": "감독규정",
    "Phase 2c": "기타",
    "basel": "바젤III",
    "aml_fatf": "국제기준",
    "k_ifrs": "회계기준",
}

# pypdf InfoDict 키 → 정규화된 필드명 매핑
# pypdf는 PDF 사양의 원시 키(/Title, /CreationDate 등)를 그대로 노출한다.
# PyMuPDF는 슬래시 없는 소문자 키("title", "creationDate")를 사용했다.
_PYPDF_KEY_MAP = {
    "/Title": "title",
    "/CreationDate": "creationDate",
    "/Author": "author",
    "/Subject": "subject",
    "/Creator": "creator",
    "/Producer": "producer",
}


def _get_pdf_metadata(path: Path) -> dict[str, str]:
    """pypdf로 PDF 메타데이터를 추출하여 정규화된 dict를 반환한다.

    pypdf의 DocumentInformation 객체는 '/Title', '/CreationDate' 등
    PDF 사양 원시 키를 사용한다. 이 함수는 슬래시 없는 소문자 키로 변환하여
    반환하므로, 호출 측은 PyMuPDF 시절 코드와 동일한 인터페이스를 사용할 수 있다.

    예:
        pypdf  : reader.metadata['/Title']  → 'Basel III 감독지침'
        반환값 : {'title': 'Basel III 감독지침', 'creationDate': 'D:20260102...'}
    """
    try:
        reader = PdfReader(str(path))
        meta = reader.metadata
        if meta is None:
            return {}
        result: dict[str, str] = {}
        for raw_key, norm_key in _PYPDF_KEY_MAP.items():
            value = meta.get(raw_key)
            if value and isinstance(value, str):
                result[norm_key] = value
        return result
    except Exception:
        return {}


@dataclass
class DocumentMeta:
    doc_id: str
    doc_title: str | None
    doc_date: str | None  # ISO 8601 (YYYY-MM-DD)
    doc_type: str  # "법령" | "감독규정" | "바젤III" | "보고서" | "국제기준" | "기타"
    regulation_id: str | None  # 규정 번호 (예: "제2026-1호")
    source: str  # 파일명 (basename)
    file_hash: str

    def to_dict(self) -> dict:
        return asdict(self)


class MetadataExtractor:
    """PDF 파일 경로, doc_id, 추출된 페이지로부터 메타데이터를 구성한다."""

    def extract(
        self,
        file_path: Path,
        doc_id: str,
        file_hash: str,
        pages: list[PageContent] | None = None,
    ) -> DocumentMeta:
        doc_title = self._extract_title(file_path)
        doc_date = self._extract_date(file_path, pages)
        doc_type = self._infer_doc_type(file_path)
        regulation_id = self._extract_regulation_id(file_path.name)

        meta = DocumentMeta(
            doc_id=doc_id,
            doc_title=doc_title,
            doc_date=doc_date,
            doc_type=doc_type,
            regulation_id=regulation_id,
            source=file_path.name,
            file_hash=file_hash,
        )
        logger.debug(f"  메타데이터: type={doc_type}, date={doc_date}, title={doc_title}")
        return meta

    def _extract_title(self, path: Path) -> str | None:
        """파일명에서 문서 제목을 추출한다.

        예: '은행법(법률)(제19261호)(20230922).pdf' → '은행법'
            'basel_d424.pdf' → 'Basel d424'
        """
        name = path.stem
        # 괄호 이전의 텍스트를 제목으로 사용
        match = re.match(r"^([^(]+)", name)
        if match:
            title = match.group(1).strip().rstrip("_").strip()
            if title:
                return title

        # pypdf의 메타데이터에서 제목 시도
        # _get_pdf_metadata()는 정규화된 키("title")를 반환한다.
        pdf_meta = _get_pdf_metadata(path)
        pdf_title = pdf_meta.get("title", "")
        if pdf_title and len(pdf_title) > 2:
            return pdf_title

        return name

    def _extract_date(self, path: Path, pages: list[PageContent] | None) -> str | None:
        """날짜 추출. 우선순위: 파일명 → PDF creationDate → 본문."""
        name = path.name

        # 1. 파일명에서 YYYYMMDD
        for pattern in DATE_PATTERNS:
            match = re.search(pattern, name)
            if match:
                groups = match.groups()
                if len(groups) == 1 and len(groups[0]) == 8:
                    d = groups[0]
                    return f"{d[:4]}-{d[4:6]}-{d[6:8]}"
                elif len(groups) == 2:
                    year, month = groups
                    return f"{year}-{month.zfill(2)}-01"

        # 2. PDF creationDate (pypdf 경유)
        # pypdf는 '/CreationDate'를 "D:YYYYMMDDHHmmSSOHH'mm'" 형식으로 반환한다.
        # 이는 PyMuPDF의 doc.metadata["creationDate"] 와 동일한 형식이므로
        # 파싱 로직을 그대로 유지한다.
        pdf_meta = _get_pdf_metadata(path)
        creation = pdf_meta.get("creationDate", "")
        if creation and creation.startswith("D:"):
            # D:20260102... 형식
            d = creation[2:10]
            if len(d) == 8 and d.isdigit():
                return f"{d[:4]}-{d[4:6]}-{d[6:8]}"

        # 3. 본문 첫 3페이지에서 날짜 패턴
        if pages:
            for page in pages[:3]:
                match = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", page.text)
                if match:
                    y, m, d = match.groups()
                    return f"{y}-{m.zfill(2)}-{d.zfill(2)}"

        return None

    def _infer_doc_type(self, path: Path) -> str:
        """파일 경로의 부모 디렉토리명으로 doc_type을 추론한다."""
        for parent in path.parents:
            dir_name = parent.name
            if dir_name in DIR_TYPE_MAP:
                return DIR_TYPE_MAP[dir_name]
        return "기타"

    def _extract_regulation_id(self, filename: str) -> str | None:
        """파일명에서 규정 번호를 추출한다.

        예: '(제2026-1호)' → '제2026-1호'
            '(제35994호)' → '제35994호'
        """
        match = re.search(r"\((제[\d\-]+호)\)", filename)
        if match:
            return match.group(1)
        return None
