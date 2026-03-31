"""PDFProcessor: PDF에서 텍스트를 추출한다. OCR 폴백은 선택적."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

logger = logging.getLogger(__name__)


@dataclass
class PageContent:
    page_num: int  # 1-based
    text: str
    is_ocr: bool


class PDFProcessor:
    """pypdf 기반 PDF 텍스트 추출기.

    OCR은 기본적으로 비활성화(ocr_enabled=False)되어 있으며,
    아래 조건을 만족하면 ocr_enabled=True로 전환할 수 있다.

    OCR 활성화 조건:
        1. pip install pytesseract Pillow pdf2image
        2. sudo apt install tesseract-ocr tesseract-ocr-kor poppler-utils
        3. PDFProcessor(ocr_enabled=True)

    pdf2image는 poppler의 pdftoppm을 래핑하여 페이지를 PIL Image로 변환한다.
    poppler-utils 패키지가 시스템에 설치되어 있어야 한다.
    """

    OCR_THRESHOLD = 50  # 페이지당 최소 문자 수 (미만이면 OCR 대상)

    def __init__(self, ocr_enabled: bool = False, ocr_lang: str = "kor+eng") -> None:
        self.ocr_enabled = ocr_enabled
        self.ocr_lang = ocr_lang

        if self.ocr_enabled:
            self._check_ocr_dependencies()

    def _check_ocr_dependencies(self) -> None:
        """OCR 의존성(pytesseract, Pillow, pdf2image)을 확인한다."""
        try:
            import pytesseract  # noqa: F401
            from PIL import Image  # noqa: F401

            # tesseract 바이너리 존재 확인
            pytesseract.get_tesseract_version()
            logger.info(
                f"OCR 활성화: tesseract {pytesseract.get_tesseract_version()}, lang={self.ocr_lang}"
            )
        except ImportError as e:
            raise RuntimeError(
                f"OCR 의존성 누락: {e}\n설치: pip install pytesseract Pillow pdf2image"
            ) from e
        except Exception as e:
            raise RuntimeError(
                f"Tesseract 바이너리 미설치: {e}\n"
                "설치: sudo apt install tesseract-ocr tesseract-ocr-kor poppler-utils"
            ) from e

        try:
            from pdf2image import convert_from_path  # noqa: F401
        except ImportError as e:
            raise RuntimeError(
                f"pdf2image 누락: {e}\n설치: pip install pdf2image && sudo apt install poppler-utils"
            ) from e

    def extract(self, path: Path) -> list[PageContent]:
        """PDF에서 페이지별 텍스트를 추출한다.

        Returns:
            PageContent 리스트 (빈 페이지 제외)
        """
        reader = PdfReader(str(path))
        total_pages = len(reader.pages)
        pages: list[PageContent] = []
        ocr_page_count = 0

        for page_idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""

            if len(text.strip()) >= self.OCR_THRESHOLD:
                # 텍스트 직접 사용
                pages.append(
                    PageContent(
                        page_num=page_idx + 1,
                        text=text,
                        is_ocr=False,
                    )
                )
            elif self.ocr_enabled:
                # OCR 폴백
                ocr_text = self._ocr_page(path, page_idx)
                if ocr_text.strip():
                    pages.append(
                        PageContent(
                            page_num=page_idx + 1,
                            text=ocr_text,
                            is_ocr=True,
                        )
                    )
                    ocr_page_count += 1
            else:
                # OCR 비활성화 상태: 텍스트가 부족해도 있는 것만 사용
                if text.strip():
                    pages.append(
                        PageContent(
                            page_num=page_idx + 1,
                            text=text,
                            is_ocr=False,
                        )
                    )
                # else: 빈 페이지 스킵 (OCR 비활성화 시 무시)

        skipped = total_pages - len(pages)
        logger.info(
            f"  PDF 추출: {path.name} — {total_pages}p 중 {len(pages)}p 추출"
            + (f" (OCR: {ocr_page_count}p)" if ocr_page_count else "")
            + (f" (스킵: {skipped}p)" if skipped else "")
        )
        return pages

    def _ocr_page(self, path: Path, page_idx: int) -> str:
        """pdf2image + Tesseract OCR로 단일 페이지를 처리한다.

        Args:
            path: PDF 파일 경로
            page_idx: 0-based 페이지 인덱스
        """
        import pytesseract
        from pdf2image import convert_from_path

        # first_page/last_page는 1-based
        images = convert_from_path(
            str(path),
            dpi=300,
            first_page=page_idx + 1,
            last_page=page_idx + 1,
        )
        if not images:
            return ""
        return pytesseract.image_to_string(images[0], lang=self.ocr_lang)
