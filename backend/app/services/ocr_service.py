from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from io import BytesIO
import mimetypes
import os
from pathlib import Path
import shutil
from statistics import mean, median
import tempfile
from time import perf_counter
from typing import Any
from uuid import uuid4

import fitz
from PIL import Image, ImageFilter, ImageOps

from app.config import get_settings


PDF_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif"}
PDF_IMAGE_CONTENT_TYPE_SUFFIXES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/tiff": ".tif",
    "image/bmp": ".bmp",
    "image/gif": ".gif",
}
SUPPORTED_OCR_PROVIDERS = {"auto", "google_vision", "ocr_space", "tesseract"}


def _normalize_ocr_provider(provider: str | None = None) -> str:
    normalized = (provider or get_settings().ocr_provider).lower().strip()
    aliases = {
        "google": "google_vision",
        "google_cloud": "google_vision",
        "google_cloud_vision": "google_vision",
        "cloud_vision": "google_vision",
        "vision": "google_vision",
        "ocr.space": "ocr_space",
        "ocrspace": "ocr_space",
        "ocr-space": "ocr_space",
    }
    return aliases.get(normalized, normalized)


def _configure_tesseract() -> None:
    settings = get_settings()
    if settings.resolved_tesseract_cmd:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = str(settings.resolved_tesseract_cmd)


def _configure_google_vision_credentials() -> None:
    credentials_file = get_settings().resolved_google_vision_credentials_file
    if credentials_file:
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials_file)


def get_ocr_status() -> dict:
    return get_settings().ocr_status()


def _preprocess_image(image: Image.Image) -> Image.Image:
    settings = get_settings()
    grayscale = ImageOps.grayscale(image)
    contrasted = ImageOps.autocontrast(grayscale)
    sharpened = contrasted.filter(ImageFilter.SHARPEN)
    if not settings.ocr_preprocess_threshold:
        return sharpened
    return sharpened.point(lambda pixel: 255 if pixel > 180 else 0)


def _average_confidence(ocr_data: dict) -> float | None:
    confidences: list[float] = []
    for confidence in ocr_data.get("conf", []):
        try:
            parsed = float(confidence)
        except (TypeError, ValueError):
            continue
        if parsed >= 0:
            confidences.append(parsed)
    return round(mean(confidences), 2) if confidences else None


def _extract_text_from_tesseract_data(ocr_data: dict) -> str:
    rows: dict[tuple[int, int, int], list[tuple[int, str]]] = {}
    for index, text in enumerate(ocr_data.get("text", [])):
        word = str(text or "").strip()
        if not word:
            continue
        key = (
            int(ocr_data.get("block_num", [0])[index] or 0),
            int(ocr_data.get("par_num", [0])[index] or 0),
            int(ocr_data.get("line_num", [0])[index] or 0),
        )
        left = int(ocr_data.get("left", [0])[index] or 0)
        rows.setdefault(key, []).append((left, word))

    lines = []
    for key in sorted(rows):
        words = [word for _, word in sorted(rows[key], key=lambda value: value[0])]
        lines.append(" ".join(words))
    return "\n".join(lines).strip()


def _tesseract_config() -> str:
    settings = get_settings()
    return f"--oem {settings.ocr_tesseract_oem} --psm {settings.ocr_tesseract_psm}"


def _pdf_page_count(file_path: str) -> int:
    with fitz.open(file_path) as document:
        return document.page_count


def _file_size_mb(file_path: str) -> float:
    return Path(file_path).stat().st_size / (1024 * 1024)


def _file_error(file_path: str, source_label: str = "PDF") -> str | None:
    path = Path(file_path)
    if not path.exists():
        return f"{source_label} file not found: {file_path}"
    if not path.is_file():
        return f"{source_label} path is not a file: {file_path}"
    if path.stat().st_size == 0:
        return f"{source_label} file is empty: {file_path}"
    return None


def _text_stats(text: str) -> dict[str, int | bool]:
    cleaned = text or ""
    words = re_words(cleaned)
    return {
        "char_count": len(cleaned.strip()),
        "word_count": len(words),
        "has_amount_signal": bool(
            any(token in cleaned.lower() for token in ["total", "subtotal", "tax", "vat", "amount"])
        ),
        "has_number_signal": bool(any(char.isdigit() for char in cleaned)),
    }


def re_words(text: str) -> list[str]:
    import re

    return re.findall(r"[A-Za-z0-9]+", text)


def _quality_score(result: dict) -> int:
    stats = _text_stats(result.get("text") or "")
    score = 0
    score += min(int(stats["char_count"]) // 20, 30)
    score += min(int(stats["word_count"]) * 2, 30)
    score += 15 if stats["has_amount_signal"] else 0
    score += 10 if stats["has_number_signal"] else 0

    confidence = result.get("confidence")
    if confidence is not None:
        try:
            score += min(max(int(float(confidence) // 5), 0), 20)
        except (TypeError, ValueError):
            pass
    else:
        score += 8
    return score


def _quality_issue(result: dict) -> str | None:
    settings = get_settings()
    stats = _text_stats(result.get("text") or "")
    if int(stats["char_count"]) < settings.ocr_min_text_chars:
        return (
            f"OCR text is short: {stats['char_count']} characters, "
            f"minimum is {settings.ocr_min_text_chars}."
        )
    if not stats["has_number_signal"]:
        return "OCR text does not contain numeric values."
    confidence = result.get("confidence")
    if confidence is not None:
        try:
            if float(confidence) < settings.ocr_min_confidence:
                return (
                    f"OCR confidence is low: {confidence}%, "
                    f"minimum is {settings.ocr_min_confidence}%."
                )
        except (TypeError, ValueError):
            return None
    return None


def _annotate_success(result: dict, provider_name: str, attempts: list[dict]) -> dict:
    result["ocr_provider"] = provider_name
    result["quality_score"] = _quality_score(result)
    result["quality_issue"] = _quality_issue(result)
    result["ocr_attempts"] = attempts
    return result


def _provider_plan(file_path: str, provider_override: str | None = None) -> list[str]:
    settings = get_settings()
    provider = _normalize_ocr_provider(provider_override)
    file_size_mb = _file_size_mb(file_path)
    page_count = _pdf_page_count(file_path)

    if provider == "tesseract":
        return ["tesseract"]
    if provider == "ocr_space":
        return ["ocr_space", "google_vision", "tesseract"]
    if provider == "google_vision":
        return ["google_vision", "tesseract", "ocr_space"]

    prefer_local = (
        file_size_mb > settings.ocr_auto_local_above_mb
        or page_count > settings.ocr_auto_local_above_pages
        or file_size_mb > settings.ocr_space_max_file_mb
    )
    return (
        ["tesseract", "google_vision", "ocr_space"]
        if prefer_local
        else ["google_vision", "ocr_space", "tesseract"]
    )


def _run_provider(provider: str, file_path: str) -> tuple[str, dict]:
    if provider == "google_vision":
        return "Google Vision", process_pdf_with_google_vision_ocr(file_path)
    if provider == "ocr_space":
        return "OCR.Space", process_with_ocr_space_api(file_path)
    return "Tesseract", process_with_tesseract_ocr(file_path)


def process_with_tesseract_ocr(file_path: str) -> dict:
    if error := _file_error(file_path):
        return {"error": error}

    settings = get_settings()
    status = settings.tesseract_status()
    if not status["configured"]:
        return {
            "error": "Tesseract OCR is not configured correctly. "
            + " ".join(status["issues"])
        }

    try:
        import pytesseract

        started_at = perf_counter()
        _configure_tesseract()
        page_texts: list[str] = []
        page_confidences: list[float] = []
        page_warnings: list[str] = []
        matrix = fitz.Matrix(settings.ocr_dpi / 72, settings.ocr_dpi / 72)

        with fitz.open(file_path) as document:
            page_count = document.page_count
            for page_number, page in enumerate(document, start=1):
                pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                image = Image.open(BytesIO(pixmap.tobytes("png")))
                processed_image = _preprocess_image(image)

                data = pytesseract.image_to_data(
                    processed_image,
                    lang=settings.tesseract_lang,
                    config=_tesseract_config(),
                    output_type=pytesseract.Output.DICT,
                    timeout=settings.ocr_timeout_seconds,
                )
                text = _extract_text_from_tesseract_data(data)
                page_texts.append(text)
                confidence = _average_confidence(data)
                if confidence is not None:
                    page_confidences.append(confidence)
                if not text:
                    page_warnings.append(f"Page {page_number} produced no OCR text.")

        combined_text = "\n\n".join(text for text in page_texts if text).strip()
        if not combined_text:
            return {"error": "Tesseract OCR completed but no text was detected."}

        issues = page_warnings
        return {
            "text": combined_text,
            "tables": [],
            "confidence": round(mean(page_confidences), 2) if page_confidences else None,
            "page_count": page_count,
            "extraction_method": "tesseract_ocr",
            "processing_time_ms": round((perf_counter() - started_at) * 1000),
            "issues": issues,
        }
    except Exception as exc:
        return {"error": f"Tesseract OCR processing failed: {exc}"}


def process_image_with_tesseract_ocr(file_path: str) -> dict:
    if error := _file_error(file_path, "Image"):
        return {"error": error}

    settings = get_settings()
    status = settings.tesseract_status()
    if not status["configured"]:
        return {
            "error": "Tesseract OCR is not configured correctly. "
            + " ".join(status["issues"])
        }

    try:
        import pytesseract

        started_at = perf_counter()
        _configure_tesseract()
        with Image.open(file_path) as image:
            corrected = ImageOps.exif_transpose(image)
            processed_image = _preprocess_image(corrected)
            width, height = processed_image.size
            longest_side = max(width, height)
            shortest_side = min(width, height)
            scale_factor = 1.0
            if shortest_side < 1400:
                scale_factor = max(scale_factor, 1400 / max(shortest_side, 1))
            if longest_side * scale_factor > 3400:
                scale_factor = 3400 / longest_side
            if scale_factor > 1.05:
                processed_image = processed_image.resize(
                    (
                        max(1, round(width * scale_factor)),
                        max(1, round(height * scale_factor)),
                    ),
                    Image.Resampling.LANCZOS,
                )
            data = pytesseract.image_to_data(
                processed_image,
                lang=settings.tesseract_lang,
                config=_tesseract_config(),
                output_type=pytesseract.Output.DICT,
                timeout=settings.ocr_timeout_seconds,
            )

        text = _extract_text_from_tesseract_data(data)
        if not text:
            return {"error": "Tesseract OCR completed but no text was detected."}

        confidence = _average_confidence(data)
        return {
            "text": text,
            "tables": _tables_from_text_lines(text),
            "confidence": confidence,
            "page_count": 1,
            "extraction_method": "tesseract_image_ocr",
            "processing_time_ms": round((perf_counter() - started_at) * 1000),
            "file_size_mb": round(_file_size_mb(file_path), 3),
            "issues": [],
        }
    except Exception as exc:
        return {"error": f"Tesseract image OCR processing failed: {exc}"}


def _requests_session():
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    settings = get_settings()
    session = requests.Session()
    retry = Retry(
        total=max(settings.ocr_space_retry_count, 0),
        connect=max(settings.ocr_space_retry_count, 0),
        read=max(settings.ocr_space_retry_count, 0),
        status=max(settings.ocr_space_retry_count, 0),
        backoff_factor=0.5,
        status_forcelist=(408, 429, 500, 502, 503, 504),
        allowed_methods=frozenset(["POST"]),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _ocr_space_error_message(payload: dict[str, Any]) -> str:
    error_message = payload.get("ErrorMessage") or payload.get("ErrorDetails")
    if isinstance(error_message, list):
        return "; ".join(str(message) for message in error_message if message)
    return str(error_message or "Unknown error")


def _ocr_space_filetype(file_path: str, source_type: str) -> str:
    if source_type == "pdf":
        return "PDF"

    suffix = Path(file_path).suffix.lower()
    return {
        ".jpg": "JPG",
        ".jpeg": "JPG",
        ".png": "PNG",
        ".gif": "GIF",
        ".bmp": "BMP",
        ".tif": "TIF",
        ".tiff": "TIF",
    }.get(suffix, "")


def _content_type_for_upload(file_path: str, source_type: str) -> str:
    if source_type == "pdf":
        return "application/pdf"
    return mimetypes.guess_type(file_path)[0] or "application/octet-stream"


def _prepare_image_for_ocr_space(file_path: str) -> Path:
    source_path = Path(file_path)
    with Image.open(source_path) as image:
        corrected = ImageOps.exif_transpose(image)
        grayscale = ImageOps.grayscale(corrected)
        contrasted = ImageOps.autocontrast(grayscale)
        sharpened = contrasted.filter(ImageFilter.SHARPEN)

        width, height = sharpened.size
        longest_side = max(width, height)
        shortest_side = min(width, height)
        scale_factor = 1.0
        if shortest_side < 1200:
            scale_factor = max(scale_factor, 1200 / max(shortest_side, 1))
        if longest_side * scale_factor > 2800:
            scale_factor = 2800 / longest_side
        if scale_factor > 1.05 or scale_factor < 0.95:
            sharpened = sharpened.resize(
                (
                    max(1, round(width * scale_factor)),
                    max(1, round(height * scale_factor)),
                ),
                Image.Resampling.LANCZOS,
            )

        prepared = sharpened.convert("RGB")

    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".jpg")
    temp_path = Path(temp_file.name)
    temp_file.close()
    prepared.save(temp_path, format="JPEG", quality=92, optimize=True)
    return temp_path


def _word_text(word: dict[str, Any]) -> str:
    return str(word.get("WordText") or word.get("wordText") or "").strip()


def _word_left(word: dict[str, Any]) -> int:
    try:
        return int(float(word.get("Left") or word.get("left") or 0))
    except (TypeError, ValueError):
        return 0


def _word_width(word: dict[str, Any]) -> int:
    try:
        return int(float(word.get("Width") or word.get("width") or 0))
    except (TypeError, ValueError):
        return 0


def _reconstruct_overlay_line(words: list[dict[str, Any]]) -> str:
    ordered_words = sorted(words, key=_word_left)
    if not ordered_words:
        return ""

    parts: list[str] = []
    previous_right: int | None = None
    char_widths: list[float] = []
    for word in ordered_words:
        text = _word_text(word)
        width = _word_width(word)
        if text and width > 0:
            char_widths.append(width / max(len(text), 1))

    average_char_width = mean(char_widths) if char_widths else 8.0
    for word in ordered_words:
        text = _word_text(word)
        if not text:
            continue
        left = _word_left(word)
        if previous_right is not None:
            gap = max(left - previous_right, 0)
            spaces = max(1, min(10, round(gap / max(average_char_width, 1))))
            parts.append(" " * spaces)
        parts.append(text)
        previous_right = left + _word_width(word)
    return "".join(parts).strip()


def _overlay_text(result: dict[str, Any]) -> str:
    overlay = result.get("TextOverlay") or result.get("textOverlay") or {}
    lines = overlay.get("Lines") or overlay.get("lines") or []
    reconstructed_lines: list[str] = []
    for line in lines:
        words = line.get("Words") or line.get("words") or []
        text = _reconstruct_overlay_line(words)
        if text:
            reconstructed_lines.append(text)
    return "\n".join(reconstructed_lines).strip()


def _tables_from_text_lines(text: str) -> list[list[list[str]]]:
    rows: list[list[str]] = []
    for line in text.splitlines():
        if "|" in line:
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if cells and all(set(cell.replace(" ", "")) <= {"-"} for cell in cells):
                continue
        else:
            cells = [cell.strip() for cell in re_split_columns(line)]
        if len(cells) >= 2:
            rows.append(cells)
    return [rows] if rows else []


def re_split_columns(line: str) -> list[str]:
    import re

    return re.split(r"\s{2,}|\t+", line.strip())


@lru_cache(maxsize=1)
def _google_vision_client():
    _configure_google_vision_credentials()
    from google.cloud import vision

    return vision.ImageAnnotatorClient()


def _google_vision_average_confidence(annotation: Any) -> float | None:
    confidences: list[float] = []
    for page in getattr(annotation, "pages", []) or []:
        for block in getattr(page, "blocks", []) or []:
            confidence = getattr(block, "confidence", None)
            if confidence:
                confidences.append(float(confidence) * 100)
            for paragraph in getattr(block, "paragraphs", []) or []:
                confidence = getattr(paragraph, "confidence", None)
                if confidence:
                    confidences.append(float(confidence) * 100)
                for word in getattr(paragraph, "words", []) or []:
                    confidence = getattr(word, "confidence", None)
                    if confidence:
                        confidences.append(float(confidence) * 100)
    return round(mean(confidences), 2) if confidences else None


def _google_vision_word_text(word: Any) -> str:
    symbols = getattr(word, "symbols", []) or []
    text = "".join(str(getattr(symbol, "text", "") or "") for symbol in symbols).strip()
    return text


def _google_vision_word_bounds(word: Any) -> tuple[int, int, int, int] | None:
    bounding_box = getattr(word, "bounding_box", None)
    vertices = getattr(bounding_box, "vertices", []) or []
    if not vertices:
        return None

    xs = [int(getattr(vertex, "x", 0) or 0) for vertex in vertices]
    ys = [int(getattr(vertex, "y", 0) or 0) for vertex in vertices]
    if not xs or not ys:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _google_vision_layout_words(annotation: Any) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for page_index, page in enumerate(getattr(annotation, "pages", []) or [], start=1):
        for block in getattr(page, "blocks", []) or []:
            for paragraph in getattr(block, "paragraphs", []) or []:
                for word in getattr(paragraph, "words", []) or []:
                    text = _google_vision_word_text(word)
                    bounds = _google_vision_word_bounds(word)
                    if not text or not bounds:
                        continue
                    left, top, right, bottom = bounds
                    width = max(right - left, 1)
                    height = max(bottom - top, 1)
                    words.append(
                        {
                            "page": page_index,
                            "text": text,
                            "left": left,
                            "top": top,
                            "right": right,
                            "bottom": bottom,
                            "center_y": top + (height / 2),
                            "width": width,
                            "height": height,
                        }
                    )
    return words


def _google_vision_group_rows(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not words:
        return []

    heights = [float(word["height"]) for word in words if word.get("height")]
    row_tolerance = max(8.0, (median(heights) if heights else 12.0) * 0.65)
    rows: list[dict[str, Any]] = []

    for word in sorted(words, key=lambda value: (value["page"], value["center_y"], value["left"])):
        matching_row = None
        for row in rows:
            if row["page"] != word["page"]:
                continue
            if abs(float(row["center_y"]) - float(word["center_y"])) <= row_tolerance:
                matching_row = row
                break

        if matching_row is None:
            rows.append(
                {
                    "page": word["page"],
                    "center_y": word["center_y"],
                    "top": word["top"],
                    "count": 1,
                    "words": [word],
                }
            )
            continue

        matching_row["words"].append(word)
        count = int(matching_row["count"])
        matching_row["center_y"] = (
            (float(matching_row["center_y"]) * count) + float(word["center_y"])
        ) / (count + 1)
        matching_row["top"] = min(int(matching_row["top"]), int(word["top"]))
        matching_row["count"] = count + 1

    return sorted(rows, key=lambda value: (value["page"], value["top"], value["center_y"]))


def _google_vision_render_row(row: dict[str, Any]) -> str:
    words = sorted(row.get("words") or [], key=lambda value: value["left"])
    if not words:
        return ""

    char_widths = [
        float(word["width"]) / max(len(str(word["text"])), 1)
        for word in words
        if word.get("width") and word.get("text")
    ]
    average_char_width = max(median(char_widths) if char_widths else 8.0, 1.0)
    parts: list[str] = []
    previous_right: int | None = None

    for word in words:
        text = str(word["text"]).strip()
        if not text:
            continue
        if previous_right is not None:
            gap = max(int(word["left"]) - previous_right, 0)
            spaces = max(1, min(18, round(gap / average_char_width)))
            if gap > average_char_width * 2.2:
                spaces = max(spaces, 2)
            parts.append(" " * spaces)
        parts.append(text)
        previous_right = max(previous_right or 0, int(word["right"]))

    return "".join(parts).strip()


def _google_vision_layout_text(annotation: Any) -> str:
    rows = _google_vision_group_rows(_google_vision_layout_words(annotation))
    lines: list[str] = []
    previous_page: int | None = None

    for row in rows:
        page = int(row["page"])
        if previous_page is not None and page != previous_page and lines:
            lines.append("")
        line = _google_vision_render_row(row)
        if line:
            lines.append(line)
        previous_page = page

    return "\n".join(lines).strip()


def _merge_google_vision_text(raw_text: str, layout_text: str) -> str:
    raw_text = raw_text.strip()
    layout_text = layout_text.strip()
    if not raw_text:
        return layout_text
    if not layout_text:
        return raw_text
    if " ".join(raw_text.split()) == " ".join(layout_text.split()):
        return raw_text
    return f"{raw_text}\n\n{layout_text}"


def _merge_ocr_tables(*table_groups: list[list[list[str]]]) -> list[list[list[str]]]:
    merged: list[list[list[str]]] = []
    seen_tables: set[tuple[tuple[str, ...], ...]] = set()

    for tables in table_groups:
        for table in tables or []:
            rows = []
            for row in table or []:
                compact = [str(cell).strip() for cell in row if str(cell).strip()]
                if len(compact) >= 2:
                    rows.append(compact)
            if not rows:
                continue
            key = tuple(tuple(row) for row in rows)
            if key in seen_tables:
                continue
            seen_tables.add(key)
            merged.append(rows)

    return merged


def _google_vision_response_result(response: Any) -> dict:
    if response.error.message:
        return {"error": response.error.message}

    annotation = response.full_text_annotation
    raw_text = (getattr(annotation, "text", "") or "").strip()
    if not raw_text and response.text_annotations:
        raw_text = (response.text_annotations[0].description or "").strip()

    layout_text = _google_vision_layout_text(annotation)
    text = _merge_google_vision_text(raw_text, layout_text)
    if not text:
        return {"error": "Google Vision OCR completed but no text was detected."}

    return {
        "text": text,
        "tables": _merge_ocr_tables(
            _tables_from_text_lines(layout_text),
            _tables_from_text_lines(raw_text),
        ),
        "confidence": _google_vision_average_confidence(annotation),
        "layout_line_count": len([line for line in layout_text.splitlines() if line.strip()]),
    }


def _run_google_vision_document_text(client: Any, image_content: bytes) -> dict:
    from google.cloud import vision

    settings = get_settings()
    image = vision.Image(content=image_content)
    response = client.document_text_detection(
        image=image,
        timeout=settings.google_cloud_vision_timeout_seconds,
    )
    return _google_vision_response_result(response)


def _google_vision_candidate_batches(
    candidates: list[tuple[str, Path]],
) -> list[list[tuple[int, str, Path]]]:
    settings = get_settings()
    batch_size = max(int(settings.google_cloud_vision_batch_size or 1), 1)
    indexed_candidates = [
        (index, label, image_path)
        for index, (label, image_path) in enumerate(candidates)
    ]
    return [
        indexed_candidates[index : index + batch_size]
        for index in range(0, len(indexed_candidates), batch_size)
    ]


def _run_google_vision_candidate_batch(
    client: Any,
    batch: list[tuple[int, str, Path]],
) -> list[tuple[int, str, dict]]:
    from google.cloud import vision

    settings = get_settings()
    requests = []
    request_meta: list[tuple[int, str, Path, float]] = []
    results: list[tuple[int, str, dict]] = []

    for index, label, image_path in batch:
        file_size_mb = _file_size_mb(str(image_path))
        if file_size_mb > settings.google_cloud_vision_max_image_mb:
            results.append(
                (
                    index,
                    label,
                    {
                        "error": (
                            f"Google Vision skipped because image size is {file_size_mb:.2f} MB, "
                            f"above configured limit {settings.google_cloud_vision_max_image_mb:.2f} MB."
                        )
                    },
                )
            )
            continue

        image = vision.Image(content=image_path.read_bytes())
        feature = vision.Feature(type_=vision.Feature.Type.DOCUMENT_TEXT_DETECTION)
        requests.append(vision.AnnotateImageRequest(image=image, features=[feature]))
        request_meta.append((index, label, image_path, file_size_mb))

    if not requests:
        return results

    started_at = perf_counter()
    response = client.batch_annotate_images(
        requests=requests,
        timeout=settings.google_cloud_vision_timeout_seconds,
    )
    processing_time_ms = round((perf_counter() - started_at) * 1000)

    for (index, label, image_path, file_size_mb), page_response in zip(
        request_meta,
        response.responses,
    ):
        result = _google_vision_response_result(page_response)
        if result.get("error"):
            results.append((index, label, result))
            continue

        result.update(
            {
                "page_count": 1,
                "extraction_method": "google_vision_document_text_batch",
                "processing_time_ms": processing_time_ms,
                "file_size_mb": round(file_size_mb, 3),
            }
        )
        results.append(
            (
                index,
                label,
                _annotate_success(
                    result,
                    "Google Vision",
                    [
                        {
                            "provider": "Google Vision",
                            "success": True,
                            "error": None,
                            "quality_score": None,
                            "quality_issue": None,
                            "processing_time_ms": processing_time_ms,
                        }
                    ],
                ),
            )
        )

    return results


def _run_google_vision_image_candidates(
    candidates: list[tuple[str, Path]],
) -> list[tuple[int, str, dict]]:
    if error := _google_vision_status_error():
        return [
            (index, label, {"error": error})
            for index, (label, _) in enumerate(candidates)
        ]

    client = _google_vision_client()
    results: list[tuple[int, str, dict]] = []
    for batch in _google_vision_candidate_batches(candidates):
        try:
            results.extend(_run_google_vision_candidate_batch(client, batch))
        except Exception as exc:
            results.extend(
                (index, label, {"error": f"Google Vision batch OCR failed: {exc}"})
                for index, label, _ in batch
            )
    return results


def _google_vision_status_error(source_label: str = "Google Vision") -> str | None:
    status = get_settings().google_vision_status()
    if status["configured"]:
        return None
    return f"{source_label} is not configured correctly. " + " ".join(status["issues"])


def process_image_with_google_vision_ocr(file_path: str) -> dict:
    if error := _file_error(file_path, "Image"):
        return {"error": error}
    if error := _google_vision_status_error():
        return {"error": error}

    settings = get_settings()
    file_size_mb = _file_size_mb(file_path)
    if file_size_mb > settings.google_cloud_vision_max_image_mb:
        return {
            "error": (
                f"Google Vision skipped because image size is {file_size_mb:.2f} MB, "
                f"above configured limit {settings.google_cloud_vision_max_image_mb:.2f} MB."
            )
        }

    try:
        started_at = perf_counter()
        client = _google_vision_client()
        with Path(file_path).open("rb") as image_file:
            result = _run_google_vision_document_text(client, image_file.read())
        if result.get("error"):
            return {"error": f"Google Vision OCR failed: {result['error']}"}

        text = result["text"]
        return {
            "text": text,
            "tables": result.get("tables") or _tables_from_text_lines(text),
            "confidence": result.get("confidence"),
            "page_count": 1,
            "extraction_method": "google_vision_document_text",
            "processing_time_ms": round((perf_counter() - started_at) * 1000),
            "file_size_mb": round(file_size_mb, 3),
            "layout_line_count": result.get("layout_line_count", 0),
            "issues": [],
        }
    except Exception as exc:
        return {"error": f"Google Vision image OCR processing failed: {exc}"}


def process_pdf_with_google_vision_ocr(file_path: str) -> dict:
    if error := _file_error(file_path):
        return {"error": error}
    if error := _google_vision_status_error():
        return {"error": error}

    settings = get_settings()
    try:
        started_at = perf_counter()
        client = _google_vision_client()
        matrix = fitz.Matrix(settings.ocr_dpi / 72, settings.ocr_dpi / 72)
        page_texts: list[str] = []
        page_tables: list[list[list[str]]] = []
        confidence_values: list[float] = []
        layout_line_count = 0
        issues: list[str] = []

        with fitz.open(file_path) as document:
            page_count = document.page_count
            for page_number, page in enumerate(document, start=1):
                pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                result = _run_google_vision_document_text(
                    client,
                    pixmap.tobytes("png"),
                )
                if result.get("error"):
                    issues.append(f"Page {page_number}: {result['error']}")
                    continue

                page_texts.append(result["text"])
                page_tables.extend(result.get("tables") or [])
                layout_line_count += int(result.get("layout_line_count") or 0)
                confidence = result.get("confidence")
                if confidence is not None:
                    confidence_values.append(float(confidence))

        combined_text = "\n\n".join(text for text in page_texts if text).strip()
        if not combined_text:
            return {
                "error": "Google Vision OCR completed but no text was detected. "
                + "; ".join(issues)
            }

        return {
            "text": combined_text,
            "tables": page_tables or _tables_from_text_lines(combined_text),
            "confidence": round(mean(confidence_values), 2) if confidence_values else None,
            "page_count": page_count,
            "extraction_method": "google_vision_pdf_rendered_pages",
            "processing_time_ms": round((perf_counter() - started_at) * 1000),
            "file_size_mb": round(_file_size_mb(file_path), 3),
            "layout_line_count": layout_line_count,
            "issues": issues,
        }
    except Exception as exc:
        return {"error": f"Google Vision PDF OCR processing failed: {exc}"}


def _process_with_ocr_space_api(file_path: str, *, source_type: str) -> dict:
    source_label = "PDF" if source_type == "pdf" else "Image"
    if error := _file_error(file_path, source_label):
        return {"error": error}

    settings = get_settings()
    status = settings.ocr_space_status()
    if not status["configured"]:
        return {
            "error": "OCR.Space is not configured correctly. "
            + " ".join(status["issues"])
        }

    try:
        session = _requests_session()
    except ImportError:
        return {"error": "requests is required for OCR.Space. Install backend requirements first."}

    original_file_path_obj = Path(file_path)
    upload_path_obj = original_file_path_obj
    prepared_upload_path: Path | None = None

    try:
        if source_type == "image":
            prepared_upload_path = _prepare_image_for_ocr_space(file_path)
            upload_path_obj = prepared_upload_path
    except Exception as exc:
        return {"error": f"Image preprocessing failed before OCR.Space upload: {exc}"}

    file_size_mb = _file_size_mb(str(upload_path_obj))
    if file_size_mb > settings.ocr_space_max_file_mb:
        if prepared_upload_path:
            prepared_upload_path.unlink(missing_ok=True)
        return {
            "error": (
                f"OCR.Space skipped because file size is {file_size_mb:.2f} MB, "
                f"above configured limit {settings.ocr_space_max_file_mb:.2f} MB."
            )
        }

    ocr_filetype = _ocr_space_filetype(str(upload_path_obj), source_type)
    if source_type == "image" and not ocr_filetype:
        if prepared_upload_path:
            prepared_upload_path.unlink(missing_ok=True)
        return {
            "error": (
                "OCR.Space image upload supports JPG, PNG, GIF, BMP, TIF, and TIFF files. "
                f"Received: {original_file_path_obj.suffix or 'no extension'}."
            )
        }

    data = {
        "language": settings.ocr_space_language,
        "isOverlayRequired": "true" if source_type == "image" else "false",
        "filetype": ocr_filetype,
        "detectOrientation": str(settings.ocr_space_detect_orientation).lower(),
        "scale": str(settings.ocr_space_scale).lower(),
        "isTable": str(settings.ocr_space_is_table).lower(),
        "OCREngine": str(settings.ocr_space_engine),
    }

    try:
        started_at = perf_counter()
        with upload_path_obj.open("rb") as source_file:
            response = session.post(
                settings.ocr_space_endpoint,
                headers={"apikey": settings.ocr_space_api_key or ""},
                data=data,
                files={
                    "file": (
                        upload_path_obj.name,
                        source_file,
                        _content_type_for_upload(str(upload_path_obj), source_type),
                    )
                },
                timeout=settings.ocr_space_timeout_seconds,
            )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        return {"error": f"OCR.Space request failed: {exc}"}
    finally:
        if prepared_upload_path:
            prepared_upload_path.unlink(missing_ok=True)

    if payload.get("IsErroredOnProcessing"):
        return {"error": f"OCR.Space processing failed: {_ocr_space_error_message(payload)}"}

    parsed_results = payload.get("ParsedResults") or []
    page_texts: list[str] = []
    page_errors: list[str] = []

    for index, result in enumerate(parsed_results, start=1):
        text = (result.get("ParsedText") or "").strip()
        overlay_text = _overlay_text(result)
        if source_type == "image" and overlay_text and len(overlay_text) >= len(text) * 0.7:
            text = overlay_text
        if text:
            page_texts.append(text)
        error_message = result.get("ErrorMessage") or result.get("ErrorDetails")
        if error_message:
            page_errors.append(f"Page {index}: {error_message}")

    combined_text = "\n\n".join(page_texts).strip()
    if not combined_text:
        return {
            "error": "OCR.Space completed but returned no parsed text. "
            + "; ".join(page_errors)
        }

    issues = []
    if page_errors:
        issues.append("OCR.Space page warnings: " + "; ".join(page_errors))

    tables = _tables_from_text_lines(combined_text) if source_type == "image" else []

    api_processing_time = payload.get("ProcessingTimeInMilliseconds")
    try:
        processing_time_ms = int(api_processing_time)
    except (TypeError, ValueError):
        processing_time_ms = round((perf_counter() - started_at) * 1000)

    return {
        "text": combined_text,
        "tables": tables,
        "confidence": None,
        "page_count": len(parsed_results)
        or (_pdf_page_count(file_path) if source_type == "pdf" else 1),
        "extraction_method": f"ocr_space_engine_{settings.ocr_space_engine}",
        "processing_time_ms": processing_time_ms,
        "file_size_mb": round(_file_size_mb(file_path), 3),
        "ocr_upload_file_size_mb": round(file_size_mb, 3),
        "issues": issues,
    }


def process_with_ocr_space_api(file_path: str) -> dict:
    return _process_with_ocr_space_api(file_path, source_type="pdf")


def process_image_with_ocr_space_api(file_path: str) -> dict:
    result = _process_with_ocr_space_api(file_path, source_type="image")
    if result.get("error"):
        return result
    return _annotate_success(
        result,
        "OCR.Space",
        [
            {
                "provider": "OCR.Space",
                "success": True,
                "error": None,
                "quality_score": None,
                "quality_issue": None,
                "processing_time_ms": result.get("processing_time_ms"),
            }
        ],
    )


def _image_provider_plan(file_path: str, provider_override: str | None = None) -> list[str]:
    settings = get_settings()
    provider = _normalize_ocr_provider(provider_override)
    if provider == "tesseract":
        if settings.ocr_run_secondary_on_low_quality:
            return ["tesseract", "google_vision", "ocr_space"]
        return ["tesseract"]
    if provider == "ocr_space":
        return ["ocr_space", "google_vision", "tesseract"]
    if provider == "google_vision":
        return ["google_vision", "tesseract", "ocr_space"]
    return ["google_vision", "tesseract", "ocr_space"]


def _run_image_provider(provider: str, file_path: str) -> tuple[str, dict]:
    if provider == "google_vision":
        return "Google Vision", process_image_with_google_vision_ocr(file_path)
    if provider == "ocr_space":
        return "OCR.Space", process_image_with_ocr_space_api(file_path)
    return "Tesseract", process_image_with_tesseract_ocr(file_path)


def process_image_with_best_ocr(file_path: str, provider_override: str | None = None) -> dict:
    if error := _file_error(file_path, "Image"):
        return {"error": error}

    settings = get_settings()
    provider = _normalize_ocr_provider(provider_override)
    attempts: list[dict] = []
    successes: list[dict] = []

    if provider not in SUPPORTED_OCR_PROVIDERS:
        return {
            "error": "Unsupported OCR_PROVIDER. Use auto, google_vision, ocr_space, or tesseract."
        }

    for provider_key in _image_provider_plan(file_path, provider):
        provider_name, result = _run_image_provider(provider_key, file_path)
        attempt = {
            "provider": provider_name,
            "success": not bool(result.get("error")),
            "error": result.get("error"),
            "quality_score": None,
            "quality_issue": None,
            "processing_time_ms": result.get("processing_time_ms"),
        }

        if result.get("error"):
            attempts.append(attempt)
            continue

        result = _annotate_success(result, provider_name, attempts + [attempt])
        attempt["quality_score"] = result.get("quality_score")
        attempt["quality_issue"] = result.get("quality_issue")
        attempts.append(attempt)
        successes.append(result)

        if not result.get("quality_issue"):
            result["ocr_attempts"] = attempts
            return result

        if not settings.ocr_run_secondary_on_low_quality:
            result.setdefault("issues", []).append(result["quality_issue"])
            result["ocr_attempts"] = attempts
            return result

    if successes:
        best_result = max(successes, key=lambda result: result.get("quality_score") or 0)
        if best_result.get("quality_issue"):
            best_result.setdefault("issues", []).append(best_result["quality_issue"])
        best_result["ocr_attempts"] = attempts
        return best_result

    return {
        "error": "All image OCR providers failed. "
        + " ".join(
            f"{attempt['provider']}: {attempt.get('error', 'unknown error')}"
            for attempt in attempts
        ),
        "attempts": attempts,
    }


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


def _image_suffix_from_embedded_info(info: dict[str, Any]) -> str | None:
    for name in _embedded_file_names(info):
        suffix = Path(name).suffix.lower()
        if suffix in PDF_IMAGE_EXTENSIONS:
            return suffix

    content_type = str(
        info.get("type") or info.get("mime") or info.get("content_type") or ""
    ).lower()
    return PDF_IMAGE_CONTENT_TYPE_SUFFIXES.get(content_type)


def _image_extension(ext: str | None) -> str:
    normalized = (ext or "png").lower().lstrip(".")
    if normalized == "jpeg":
        normalized = "jpg"
    if f".{normalized}" not in PDF_IMAGE_EXTENSIONS:
        return "png"
    return normalized


def _write_candidate_image(temp_dir: Path, stem: str, ext: str, image_bytes: bytes) -> Path:
    safe_stem = "".join(char if char.isalnum() or char in {"_", "-"} else "_" for char in stem)
    path = temp_dir / f"{safe_stem}.{_image_extension(ext)}"
    path.write_bytes(image_bytes)
    return path


def _image_is_large_enough(width: int, height: int, coverage: float) -> bool:
    settings = get_settings()
    min_dimension = settings.pdf_image_ocr_min_dimension_px
    return (
        width >= min_dimension
        and height >= min_dimension
    ) or coverage >= settings.pdf_image_ocr_min_coverage


def _extract_pdf_image_candidates(file_path: str, temp_dir: Path) -> list[tuple[str, Path]]:
    settings = get_settings()
    max_images = max(settings.pdf_image_ocr_max_images, 1)
    candidates: list[tuple[str, Path]] = []
    seen_xrefs: set[int] = set()

    with fitz.open(file_path) as document:
        for index in range(_embedded_file_count(document)):
            if len(candidates) >= max_images:
                break
            try:
                info = document.embfile_info(index) or {}
                suffix = _image_suffix_from_embedded_info(info)
                if not suffix:
                    continue
                image_bytes = document.embfile_get(index)
            except Exception:
                continue
            if not image_bytes:
                continue
            path = _write_candidate_image(
                temp_dir,
                f"embedded_file_{index + 1}",
                suffix,
                image_bytes,
            )
            candidates.append((f"embedded file {index + 1}", path))

        for page_number, page in enumerate(document, start=1):
            if len(candidates) >= max_images:
                break
            page_area = max(float(page.rect.get_area()), 1.0)
            for image_info in page.get_images(full=True):
                if len(candidates) >= max_images:
                    break
                try:
                    xref = int(image_info[0])
                except (TypeError, ValueError):
                    continue
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)

                try:
                    rects = page.get_image_rects(xref) or []
                except Exception:
                    rects = []
                visible_area = sum(float(rect.get_area()) for rect in rects)
                coverage = visible_area / page_area if visible_area else 0.0
                try:
                    width = int(image_info[2])
                    height = int(image_info[3])
                except (IndexError, TypeError, ValueError):
                    width = 0
                    height = 0
                if not _image_is_large_enough(width, height, coverage):
                    continue

                try:
                    extracted = document.extract_image(xref)
                except Exception:
                    continue
                image_bytes = extracted.get("image")
                if not image_bytes:
                    continue
                path = _write_candidate_image(
                    temp_dir,
                    f"page_{page_number}_image_{xref}",
                    str(extracted.get("ext") or "png"),
                    image_bytes,
                )
                candidates.append((f"page {page_number} image", path))

    return candidates


def _create_pdf_image_ocr_temp_dir() -> Path:
    base_dir = get_settings().upload_dir / "pdf_image_ocr"
    base_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = base_dir / uuid4().hex
    temp_dir.mkdir()
    return temp_dir


def process_pdf_embedded_images_with_best_ocr(
    file_path: str,
    provider_override: str | None = None,
) -> dict:
    if error := _file_error(file_path):
        return {"error": error}

    settings = get_settings()
    provider = _normalize_ocr_provider(provider_override)
    started_at = perf_counter()
    successes: list[tuple[int, str, dict]] = []
    failures: list[str] = []
    temp_dir: Path | None = None

    try:
        temp_dir = _create_pdf_image_ocr_temp_dir()
        candidates = _extract_pdf_image_candidates(file_path, temp_dir)
        if not candidates:
            return {"error": "No OCR-suitable embedded or page images were found in the PDF."}

        def run_candidate(index: int, label: str, image_path: Path) -> tuple[int, str, dict]:
            return (
                index,
                label,
                process_image_with_best_ocr(
                    str(image_path),
                    provider_override=provider_override,
                ),
            )

        if provider == "google_vision":
            candidate_results = _run_google_vision_image_candidates(candidates)
            worker_count = 1
            batch_count = len(_google_vision_candidate_batches(candidates))
        else:
            batch_count = None
            worker_count = min(
                len(candidates),
                max(int(settings.pdf_image_ocr_max_workers or 1), 1),
            )
            if worker_count == 1:
                candidate_results = [
                    run_candidate(index, label, image_path)
                    for index, (label, image_path) in enumerate(candidates)
                ]
            else:
                candidate_results = []
                with ThreadPoolExecutor(max_workers=worker_count) as executor:
                    futures = [
                        executor.submit(run_candidate, index, label, image_path)
                        for index, (label, image_path) in enumerate(candidates)
                    ]
                    for future in as_completed(futures):
                        try:
                            candidate_results.append(future.result())
                        except Exception as exc:
                            failures.append(f"Candidate OCR worker failed: {exc}")

        for index, label, result in sorted(candidate_results, key=lambda item: item[0]):
            if result.get("error"):
                failures.append(f"{label}: {result['error']}")
                continue
            successes.append((index, label, result))
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)

    if not successes:
        return {
            "error": "All extracted PDF image OCR attempts failed. " + " ".join(failures),
            "attempts": failures,
        }

    text_parts = [result.get("text") or "" for _, _, result in successes]
    tables = [
        table
        for _, _, result in successes
        for table in result.get("tables") or []
    ]
    confidence_values: list[float] = []
    for _, _, result in successes:
        confidence = result.get("confidence")
        if confidence is None:
            continue
        try:
            confidence_values.append(float(confidence))
        except (TypeError, ValueError):
            continue

    issues = []
    if failures:
        issues.append("Some PDF image OCR candidates failed: " + "; ".join(failures))

    return {
        "text": "\n\n".join(text for text in text_parts if text).strip(),
        "tables": tables,
        "confidence": round(mean(confidence_values), 2) if confidence_values else None,
        "page_count": len(successes),
        "extraction_method": "pdf_embedded_image_ocr",
        "processing_time_ms": round((perf_counter() - started_at) * 1000),
        "file_size_mb": round(_file_size_mb(file_path), 3),
        "image_candidate_count": len(candidates),
        "ocr_worker_count": worker_count,
        "ocr_batch_count": batch_count,
        "image_candidates": [
            {
                "source": label,
                "provider": result.get("ocr_provider"),
                "quality_score": result.get("quality_score"),
                "quality_issue": result.get("quality_issue"),
            }
            for _, label, result in successes
        ],
        "issues": issues,
    }


def process_with_best_ocr(file_path: str, provider_override: str | None = None) -> dict:
    if error := _file_error(file_path):
        return {"error": error}

    settings = get_settings()
    provider = _normalize_ocr_provider(provider_override)
    attempts: list[dict] = []
    successes: list[dict] = []

    if provider not in SUPPORTED_OCR_PROVIDERS:
        return {
            "error": "Unsupported OCR_PROVIDER. Use auto, google_vision, ocr_space, or tesseract."
        }

    for provider_key in _provider_plan(file_path, provider):
        provider_name, result = _run_provider(provider_key, file_path)
        attempt = {
            "provider": provider_name,
            "success": not bool(result.get("error")),
            "error": result.get("error"),
            "quality_score": None,
            "quality_issue": None,
            "processing_time_ms": result.get("processing_time_ms"),
        }

        if result.get("error"):
            attempts.append(attempt)
            continue

        result = _annotate_success(result, provider_name, attempts + [attempt])
        attempt["quality_score"] = result.get("quality_score")
        attempt["quality_issue"] = result.get("quality_issue")
        attempts.append(attempt)
        successes.append(result)

        if not result.get("quality_issue"):
            result["ocr_attempts"] = attempts
            return result

        if not settings.ocr_run_secondary_on_low_quality:
            result.setdefault("issues", []).append(result["quality_issue"])
            result["ocr_attempts"] = attempts
            return result

    if successes:
        best_result = max(successes, key=lambda result: result.get("quality_score") or 0)
        if best_result.get("quality_issue"):
            best_result.setdefault("issues", []).append(best_result["quality_issue"])
        best_result["ocr_attempts"] = attempts
        return best_result

    return {
        "error": "All OCR providers failed. "
        + " ".join(
            f"{attempt['provider']}: {attempt.get('error', 'unknown error')}"
            for attempt in attempts
        ),
        "attempts": attempts,
    }
