import re
from pathlib import Path
from typing import Any

import fitz
import pdfplumber

from app.config import get_settings


AMOUNT_KEYWORDS = ("total", "subtotal", "tax", "vat", "gst", "discount", "amount", "price")
IMAGE_ATTACHMENT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif"}


def _file_error(file_path: str) -> str | None:
    path = Path(file_path)
    if not path.exists():
        return f"PDF file not found: {file_path}"
    if not path.is_file():
        return f"PDF path is not a file: {file_path}"
    if path.stat().st_size == 0:
        return f"PDF file is empty: {file_path}"
    return None


def _clean_cell(value: Any) -> str | None:
    if value is None:
        return None
    cleaned = str(value).replace("\u00a0", " ").strip()
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned or None


def _normalize_text(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _text_stats(text: str) -> dict[str, int | bool]:
    normalized = _normalize_text(text or "")
    words = re.findall(r"[A-Za-z0-9]+", normalized)
    lower_text = normalized.lower()
    return {
        "char_count": len(normalized),
        "word_count": len(words),
        "digit_count": sum(1 for char in normalized if char.isdigit()),
        "line_count": len([line for line in normalized.splitlines() if line.strip()]),
        "has_amount_keywords": any(keyword in lower_text for keyword in AMOUNT_KEYWORDS),
        "has_currency_or_amount": bool(
            re.search(r"([$]|USD|EUR|GBP|LKR|INR|AED|Rs\.?)?\s*\d[\d,]*(?:\.\d{2})?", normalized, re.I)
        ),
    }


def calculate_text_quality_score(text: str) -> int:
    stats = _text_stats(text)
    score = 0
    score += min(int(stats["char_count"]) // 20, 30)
    score += min(int(stats["word_count"]) * 2, 30)
    score += 15 if stats["has_amount_keywords"] else 0
    score += 15 if stats["has_currency_or_amount"] else 0
    score += min(int(stats["line_count"]) * 2, 10)
    return min(score, 100)


def _embedded_file_count(document: fitz.Document) -> int:
    try:
        return int(document.embfile_count())
    except Exception:
        return 0


def _embedded_file_names(info: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for key in ("filename", "ufilename", "name", "desc"):
        value = info.get(key)
        if value:
            names.append(str(value))
    return names


def _looks_like_embedded_image(info: dict[str, Any]) -> bool:
    names = _embedded_file_names(info)
    if any(Path(name).suffix.lower() in IMAGE_ATTACHMENT_EXTENSIONS for name in names):
        return True

    content_type = str(
        info.get("type") or info.get("mime") or info.get("content_type") or ""
    ).lower()
    return content_type.startswith("image/")


def _embedded_image_attachment_count(document: fitz.Document) -> int:
    image_count = 0
    for index in range(_embedded_file_count(document)):
        try:
            info = document.embfile_info(index) or {}
        except Exception:
            continue
        if _looks_like_embedded_image(info):
            image_count += 1
    return image_count


def _page_image_size(image_info: tuple[Any, ...]) -> tuple[int, int]:
    try:
        return int(image_info[2]), int(image_info[3])
    except (IndexError, TypeError, ValueError):
        return 0, 0


def _quality_issue(text: str, page_count: int) -> str | None:
    settings = get_settings()
    stats = _text_stats(text)
    min_chars = max(
        settings.pdf_min_selectable_text_chars,
        page_count * settings.pdf_min_text_chars_per_page,
    )
    if int(stats["char_count"]) < min_chars:
        return (
            f"Selectable PDF text is too short: {stats['char_count']} characters, "
            f"minimum is {min_chars}."
        )
    if not stats["has_currency_or_amount"]:
        return "Selectable PDF text does not contain recognizable amounts."
    score = calculate_text_quality_score(text)
    if score < settings.pdf_min_text_quality_score:
        return (
            f"Selectable PDF text quality score is low: {score}, "
            f"minimum is {settings.pdf_min_text_quality_score}."
        )
    return None


def validate_pdf_file(file_path: str) -> None:
    if error := _file_error(file_path):
        raise FileNotFoundError(error)
    try:
        with fitz.open(file_path) as document:
            if document.page_count <= 0:
                raise ValueError("PDF has no pages.")
            if document.is_encrypted:
                raise ValueError("PDF is encrypted and cannot be processed.")
    except Exception as exc:
        raise ValueError(f"PDF could not be opened by PyMuPDF: {exc}") from exc


def get_pdf_page_count(file_path: str) -> int:
    validate_pdf_file(file_path)
    with fitz.open(file_path) as document:
        return document.page_count


def get_pdf_metadata(file_path: str) -> dict[str, Any]:
    validate_pdf_file(file_path)
    path = Path(file_path)
    with fitz.open(file_path) as document:
        metadata = document.metadata or {}
        return {
            "page_count": document.page_count,
            "file_size_mb": round(path.stat().st_size / (1024 * 1024), 3),
            "is_encrypted": document.is_encrypted,
            "title": metadata.get("title") or None,
            "author": metadata.get("author") or None,
            "producer": metadata.get("producer") or None,
            "creator": metadata.get("creator") or None,
        }


def extract_text_with_pymupdf(file_path: str, max_pages: int | None = None) -> str:
    validate_pdf_file(file_path)
    text_parts: list[str] = []
    with fitz.open(file_path) as document:
        page_limit = document.page_count if max_pages is None else min(max_pages, document.page_count)
        for page_index in range(page_limit):
            page = document.load_page(page_index)
            page_text = page.get_text("text", sort=True) or ""
            cleaned = _normalize_text(page_text)
            if cleaned:
                text_parts.append(cleaned)
    return "\n\n".join(text_parts).strip()


def analyze_pdf(file_path: str) -> dict[str, Any]:
    validate_pdf_file(file_path)
    settings = get_settings()
    metadata = get_pdf_metadata(file_path)
    page_count = int(metadata["page_count"])
    sample_pages = max(1, min(settings.pdf_text_sample_pages, page_count))
    sampled_text = extract_text_with_pymupdf(file_path, max_pages=sample_pages)
    stats = _text_stats(sampled_text)
    quality_score = calculate_text_quality_score(sampled_text)
    quality_issue = _quality_issue(sampled_text, page_count)

    page_image_count = 0
    ocr_candidate_image_count = 0
    max_page_image_coverage = 0.0
    embedded_file_count = 0
    embedded_image_count = 0
    with fitz.open(file_path) as document:
        embedded_file_count = _embedded_file_count(document)
        embedded_image_count = _embedded_image_attachment_count(document)
        for page_index in range(page_count):
            page = document.load_page(page_index)
            page_area = max(float(page.rect.get_area()), 1.0)
            page_image_area = 0.0
            page_images = page.get_images(full=True)
            page_image_count += len(page_images)
            for image_info in page_images:
                xref = image_info[0]
                try:
                    rects = page.get_image_rects(xref) or []
                except Exception:
                    rects = []

                visible_area = sum(float(rect.get_area()) for rect in rects)
                page_image_area += visible_area
                coverage = visible_area / page_area if visible_area else 0.0
                width, height = _page_image_size(image_info)
                large_by_dimensions = (
                    width >= settings.pdf_image_ocr_min_dimension_px
                    and height >= settings.pdf_image_ocr_min_dimension_px
                )
                large_by_coverage = coverage >= settings.pdf_image_ocr_min_coverage
                if large_by_dimensions or large_by_coverage:
                    ocr_candidate_image_count += 1

            if page_image_area:
                max_page_image_coverage = max(
                    max_page_image_coverage,
                    min(page_image_area / page_area, 1.0),
                )

    image_count = page_image_count + embedded_image_count

    return {
        **metadata,
        "sample_pages": sample_pages,
        "sample_text_chars": stats["char_count"],
        "sample_word_count": stats["word_count"],
        "sample_digit_count": stats["digit_count"],
        "text_quality_score": quality_score,
        "text_quality_issue": quality_issue,
        "has_selectable_text": quality_issue is None,
        "image_count": image_count,
        "page_image_count": page_image_count,
        "embedded_file_count": embedded_file_count,
        "embedded_image_count": embedded_image_count,
        "ocr_candidate_image_count": ocr_candidate_image_count + embedded_image_count,
        "max_page_image_coverage": round(max_page_image_coverage, 4),
        "looks_scanned": not stats["char_count"] and page_image_count > 0,
        "has_image_content": image_count > 0,
    }


def is_pdf_text_based(file_path: str) -> bool:
    return bool(analyze_pdf(file_path)["has_selectable_text"])


def should_use_text_extraction(file_path: str) -> bool:
    return is_pdf_text_based(file_path)


def _clean_table(table: list[list[Any]]) -> list[list[str | None]]:
    cleaned_table: list[list[str | None]] = []
    for row in table:
        if not row:
            continue
        cleaned_row = [_clean_cell(cell) for cell in row]
        if any(cell for cell in cleaned_row):
            cleaned_table.append(cleaned_row)
    return cleaned_table


def extract_tables_with_pdfplumber(file_path: str) -> list[list[list[Any]]]:
    validate_pdf_file(file_path)
    settings = get_settings()
    tables: list[list[list[Any]]] = []
    max_pages = settings.pdf_table_extraction_max_pages

    table_settings = {
        "vertical_strategy": "lines",
        "horizontal_strategy": "lines",
        "intersection_tolerance": 5,
        "snap_tolerance": 3,
        "join_tolerance": 3,
    }
    fallback_settings = {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
        "intersection_tolerance": 5,
        "snap_tolerance": 3,
        "join_tolerance": 3,
    }

    with pdfplumber.open(file_path) as pdf:
        pages = pdf.pages[:max_pages] if max_pages and max_pages > 0 else pdf.pages
        for page in pages:
            page_tables: list[list[list[Any]]] = []
            try:
                page_tables = page.extract_tables(table_settings=table_settings) or []
                if not page_tables:
                    page_tables = page.extract_tables(table_settings=fallback_settings) or []
            except Exception:
                # A malformed page should not block text extraction or OCR fallback.
                page_tables = []

            for table in page_tables:
                cleaned_table = _clean_table(table)
                if cleaned_table:
                    tables.append(cleaned_table)
    return tables
