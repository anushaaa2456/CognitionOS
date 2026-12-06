from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import shutil

from app.engines.ml_nlp import TfidfTopicMapper
from app.engines.pyq_parser import (
    ExtractedPyqQuestion,
    extract_ordered_page_text,
    segment_nested_pyq_questions,
)


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str
    method: str


@dataclass(frozen=True)
class ExtractedDocumentResult:
    pages: list[ExtractedPage]
    processing_status: str
    extraction_quality_percent: int


@lru_cache(maxsize=1)
def _get_rapidocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR

        return RapidOCR()
    except Exception:
        return None


def _run_ocr_on_image_path_or_bytes(image_source: str | bytes) -> tuple[str, str]:
    """Run OCR via Tesseract (if binary present) or RapidOCR ONNXRuntime."""
    if shutil.which("tesseract"):
        try:
            import io
            from PIL import Image
            import pytesseract

            img = (
                Image.open(io.BytesIO(image_source))
                if isinstance(image_source, (bytes, bytearray))
                else Image.open(image_source)
            )
            txt = pytesseract.image_to_string(img).strip()
            if txt:
                return txt, "ocr_tesseract"
        except Exception:
            pass

    ocr = _get_rapidocr_engine()
    if ocr is not None:
        try:
            result, _ = ocr(image_source)
            if result:
                lines = [
                    str(row[1]).strip()
                    for row in result
                    if len(row) >= 2 and str(row[1]).strip()
                ]
                return "\n".join(lines), "ocr_rapidocr"
        except Exception:
            pass

    return "", "ocr_unavailable"


def extract_document_pages(file_path: Path, file_type: str) -> ExtractedDocumentResult:
    """
    Extract page-level text from PDF (with per-page OCR fallback for scanned pages),
    PPTX, image scans (.png/.jpg), or plain text while preserving provenance.
    """
    ext = file_path.suffix.lower()
    pages: list[ExtractedPage] = []

    if ext == ".pdf":
        try:
            import fitz  # PyMuPDF

            with fitz.open(file_path) as doc:
                for idx, page in enumerate(doc, start=1):
                    txt = extract_ordered_page_text(page)
                    if len(txt) < 25:
                        txt = (page.get_text("text") or "").strip()
                    if len(txt) >= 25:
                        pages.append(ExtractedPage(page_number=idx, text=txt, method="pymupdf"))
                    else:
                        pix = page.get_pixmap(dpi=200)
                        ocr_txt, ocr_method = _run_ocr_on_image_path_or_bytes(pix.tobytes("png"))
                        pages.append(
                            ExtractedPage(
                                page_number=idx,
                                text=ocr_txt or txt,
                                method=ocr_method if ocr_txt else "pymupdf_empty",
                            )
                        )
        except Exception:
            raw = file_path.read_bytes().decode("utf-8", errors="ignore")
            pages.append(ExtractedPage(page_number=1, text=raw.strip(), method="fallback_text"))
    elif ext == ".pptx":
        try:
            from pptx import Presentation

            prs = Presentation(str(file_path))
            for idx, slide in enumerate(prs.slides, start=1):
                chunks = [
                    shape.text.strip()
                    for shape in slide.shapes
                    if getattr(shape, "has_text_frame", False) and shape.text.strip()
                ]
                pages.append(
                    ExtractedPage(page_number=idx, text="\n".join(chunks), method="python_pptx")
                )
        except Exception:
            pages.append(ExtractedPage(page_number=1, text="", method="failed_pptx"))
    elif ext in IMAGE_EXTENSIONS:
        ocr_txt, ocr_method = _run_ocr_on_image_path_or_bytes(str(file_path))
        pages.append(ExtractedPage(page_number=1, text=ocr_txt, method=ocr_method))
    else:
        raw = file_path.read_bytes().decode("utf-8", errors="ignore").strip()
        pages.append(ExtractedPage(page_number=1, text=raw, method="plain_text"))

    non_empty = sum(1 for p in pages if len(p.text) >= 15)
    total = max(1, len(pages))
    quality = int(round((non_empty / total) * 100))

    uses_ocr = any(p.method.startswith("ocr_") for p in pages)
    if quality >= 80 and not uses_ocr:
        status = "clean_text"
    elif quality >= 40:
        status = "partial_ocr" if uses_ocr else "clean_text"
    else:
        status = "needs_manual_tagging"

    return ExtractedDocumentResult(
        pages=pages,
        processing_status=status,
        extraction_quality_percent=quality,
    )


def map_text_to_topics(text: str, topics: list) -> list[tuple[str, float]]:
    """Map extracted text to syllabus topics using TF-IDF + cosine similarity + phrase match."""
    mapper = TfidfTopicMapper(topics)
    return [(m.topic_id, m.confidence) for m in mapper.map_text(text, top_k=3)]


def map_pages_to_topics(
    pages: list[ExtractedPage], topics: list
) -> list[tuple[str, str, float]]:
    """Map individual pages to syllabus topics with accurate page-range provenance."""
    if not pages or not topics:
        return []
    mapper = TfidfTopicMapper(topics)
    topic_pages: dict[str, list[tuple[int, float]]] = {}

    for page in pages:
        for m in mapper.map_text(page.text, top_k=2):
            topic_pages.setdefault(m.topic_id, []).append((page.page_number, m.confidence))

    results: list[tuple[str, str, float]] = []
    for tid, hits in topic_pages.items():
        nums = sorted({p for p, _ in hits})
        avg_conf = round(max(c for _, c in hits), 2)
        ref = f"p. {nums[0]}" if len(nums) == 1 else f"pp. {nums[0]}–{nums[-1]}"
        results.append((tid, ref, avg_conf))

    results.sort(key=lambda r: r[2], reverse=True)
    return results[:4]


def segment_pyq_questions(full_text: str) -> list[ExtractedPyqQuestion]:
    """Segment extracted PYQ text into questions and nested subquestions."""
    return segment_nested_pyq_questions(full_text)
