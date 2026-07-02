from io import BytesIO
from pathlib import Path
from statistics import mean
from time import perf_counter
from typing import Any

import fitz
from PIL import Image, ImageFilter, ImageOps

from app.config import get_settings


def _configure_tesseract() -> None:
    settings = get_settings()
    if settings.resolved_tesseract_cmd:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = str(settings.resolved_tesseract_cmd)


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


def _file_error(file_path: str) -> str | None:
    path = Path(file_path)
    if not path.exists():
        return f"PDF file not found: {file_path}"
    if not path.is_file():
        return f"PDF path is not a file: {file_path}"
    if path.stat().st_size == 0:
        return f"PDF file is empty: {file_path}"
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


def _provider_plan(file_path: str) -> list[str]:
    settings = get_settings()
    provider = settings.ocr_provider.lower().strip()
    file_size_mb = _file_size_mb(file_path)
    page_count = _pdf_page_count(file_path)

    if provider == "tesseract":
        return ["tesseract"]
    if provider == "ocr_space":
        return ["ocr_space", "tesseract"]

    prefer_local = (
        file_size_mb > settings.ocr_auto_local_above_mb
        or page_count > settings.ocr_auto_local_above_pages
        or file_size_mb > settings.ocr_space_max_file_mb
    )
    return ["tesseract", "ocr_space"] if prefer_local else ["ocr_space", "tesseract"]


def _run_provider(provider: str, file_path: str) -> tuple[str, dict]:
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


def process_with_ocr_space_api(file_path: str) -> dict:
    if error := _file_error(file_path):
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

    file_path_obj = Path(file_path)
    file_size_mb = _file_size_mb(file_path)
    if file_size_mb > settings.ocr_space_max_file_mb:
        return {
            "error": (
                f"OCR.Space skipped because file size is {file_size_mb:.2f} MB, "
                f"above configured limit {settings.ocr_space_max_file_mb:.2f} MB."
            )
        }

    data = {
        "language": settings.ocr_space_language,
        "isOverlayRequired": "false",
        "filetype": "PDF",
        "detectOrientation": str(settings.ocr_space_detect_orientation).lower(),
        "scale": str(settings.ocr_space_scale).lower(),
        "isTable": str(settings.ocr_space_is_table).lower(),
        "OCREngine": str(settings.ocr_space_engine),
    }

    try:
        started_at = perf_counter()
        with file_path_obj.open("rb") as pdf_file:
            response = session.post(
                settings.ocr_space_endpoint,
                headers={"apikey": settings.ocr_space_api_key or ""},
                data=data,
                files={
                    "file": (
                        file_path_obj.name,
                        pdf_file,
                        "application/pdf",
                    )
                },
                timeout=settings.ocr_space_timeout_seconds,
            )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        return {"error": f"OCR.Space request failed: {exc}"}

    if payload.get("IsErroredOnProcessing"):
        return {"error": f"OCR.Space processing failed: {_ocr_space_error_message(payload)}"}

    parsed_results = payload.get("ParsedResults") or []
    page_texts: list[str] = []
    page_errors: list[str] = []

    for index, result in enumerate(parsed_results, start=1):
        text = (result.get("ParsedText") or "").strip()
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

    api_processing_time = payload.get("ProcessingTimeInMilliseconds")
    try:
        processing_time_ms = int(api_processing_time)
    except (TypeError, ValueError):
        processing_time_ms = round((perf_counter() - started_at) * 1000)

    return {
        "text": combined_text,
        "tables": [],
        "confidence": None,
        "page_count": len(parsed_results) or _pdf_page_count(file_path),
        "extraction_method": f"ocr_space_engine_{settings.ocr_space_engine}",
        "processing_time_ms": processing_time_ms,
        "file_size_mb": round(file_size_mb, 3),
        "issues": issues,
    }


def process_with_best_ocr(file_path: str) -> dict:
    if error := _file_error(file_path):
        return {"error": error}

    settings = get_settings()
    provider = settings.ocr_provider.lower().strip()
    attempts: list[dict] = []
    successes: list[dict] = []

    if provider not in {"auto", "ocr_space", "tesseract"}:
        return {
            "error": "Unsupported OCR_PROVIDER. Use auto, ocr_space, or tesseract."
        }

    for provider_key in _provider_plan(file_path):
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
