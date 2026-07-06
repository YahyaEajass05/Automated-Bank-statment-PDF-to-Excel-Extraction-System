from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from typing import List
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.services.excel_service import generate_estimates_excel
from app.services.extraction_mapper import (
    map_ocr_to_estimate,
    map_text_and_tables_to_estimate,
)
from app.services.ocr_service import (
    SUPPORTED_OCR_PROVIDERS,
    get_ocr_status,
    process_pdf_embedded_images_with_best_ocr,
    process_image_with_best_ocr,
    process_with_best_ocr,
)
from app.services.mongodb_service import (
    MongoPersistenceError,
    get_extraction_batch,
    get_mongodb_status,
    get_saved_workbook,
    list_extraction_batches,
    save_extraction_batch,
    WORKBOOK_CONTENT_TYPE,
)
from app.services.pdf_service import (
    analyze_pdf,
    extract_tables_with_pdfplumber,
    extract_text_with_pymupdf,
)
from app.services.validation_service import validate_estimate, validate_estimates_batch
from app.utils.file_utils import (
    cleanup_files,
    file_size_mb,
    has_pdf_signature,
    image_metadata,
    save_upload_file,
)

router = APIRouter()
settings = get_settings()

ALLOWED_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/octet-stream",
    "binary/octet-stream",
    "",
    None,
}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif"}
ALLOWED_IMAGE_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/bmp",
    "image/gif",
    "application/octet-stream",
    "binary/octet-stream",
    "",
    None,
}
OCR_PROVIDER_ALIASES = {
    "google": "google_vision",
    "google_cloud": "google_vision",
    "google_cloud_vision": "google_vision",
    "cloud_vision": "google_vision",
    "vision": "google_vision",
    "ocr.space": "ocr_space",
    "ocrspace": "ocr_space",
    "ocr-space": "ocr_space",
}


def _has_pdf_upload_metadata(upload: UploadFile) -> bool:
    filename = upload.filename or ""
    return filename.lower().endswith(".pdf") and upload.content_type in ALLOWED_PDF_CONTENT_TYPES


def _has_image_upload_metadata(upload: UploadFile) -> bool:
    suffix = Path(upload.filename or "").suffix.lower()
    return suffix in ALLOWED_IMAGE_EXTENSIONS and upload.content_type in ALLOWED_IMAGE_CONTENT_TYPES


def _max_upload_bytes() -> int:
    return int(settings.max_upload_file_mb * 1024 * 1024)


def _max_batch_bytes() -> int:
    return int(settings.max_upload_batch_mb * 1024 * 1024)


def _format_mb(value: float) -> str:
    return f"{value:.2f} MB"


def _format_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _duration_ms(started_at: datetime, completed_at: datetime) -> int:
    return round((completed_at - started_at).total_seconds() * 1000)


def _normalize_requested_ocr_provider(ocr_provider: str | None) -> str | None:
    if ocr_provider is None or not str(ocr_provider).strip():
        return None

    normalized = str(ocr_provider).lower().strip()
    normalized = OCR_PROVIDER_ALIASES.get(normalized, normalized)
    if normalized not in SUPPORTED_OCR_PROVIDERS:
        allowed = ", ".join(sorted(SUPPORTED_OCR_PROVIDERS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported OCR provider '{ocr_provider}'. Use one of: {allowed}.",
        )
    return normalized


def _effective_pdf_force_ocr(ocr_provider: str | None, force_ocr: bool) -> bool:
    return force_ocr or bool(ocr_provider and ocr_provider != "auto")


def _is_explicit_pdf_ocr_provider(ocr_provider: str | None) -> bool:
    return bool(ocr_provider and ocr_provider != "auto")


def _validate_upload_batch(files: list[UploadFile]) -> None:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one PDF file.")

    if len(files) > settings.max_upload_files:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Upload up to {settings.max_upload_files} PDFs per batch. "
                f"Received {len(files)} files."
            ),
        )

    invalid_files = [
        file.filename or "unnamed file"
        for file in files
        if not _has_pdf_upload_metadata(file)
    ]
    if invalid_files:
        raise HTTPException(
            status_code=400,
            detail=f"Only PDF files are allowed. Invalid files: {', '.join(invalid_files)}",
        )

    max_file_bytes = _max_upload_bytes()
    oversized_files = [
        file.filename or "unnamed file"
        for file in files
        if file.size and file.size > max_file_bytes
    ]
    if oversized_files:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Each PDF must be {_format_mb(settings.max_upload_file_mb)} or smaller. "
                f"Oversized files: {', '.join(oversized_files)}"
            ),
        )

    known_total_size = sum(file.size or 0 for file in files)
    max_batch_bytes = _max_batch_bytes()
    if known_total_size and known_total_size > max_batch_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Batch is too large: {_format_mb(known_total_size / (1024 * 1024))}. "
                f"Maximum batch size is {_format_mb(settings.max_upload_batch_mb)}."
            ),
        )


def _validate_image_upload_batch(files: list[UploadFile]) -> None:
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one image file.")

    if len(files) > settings.max_upload_files:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Upload up to {settings.max_upload_files} images per batch. "
                f"Received {len(files)} files."
            ),
        )

    invalid_files = [
        file.filename or "unnamed file"
        for file in files
        if not _has_image_upload_metadata(file)
    ]
    if invalid_files:
        allowed = ", ".join(sorted(extension.lstrip(".") for extension in ALLOWED_IMAGE_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=(
                f"Only invoice or financial image files are allowed ({allowed}). "
                f"Invalid files: {', '.join(invalid_files)}"
            ),
        )

    max_file_bytes = _max_upload_bytes()
    oversized_files = [
        file.filename or "unnamed file"
        for file in files
        if file.size and file.size > max_file_bytes
    ]
    if oversized_files:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Each image must be {_format_mb(settings.max_upload_file_mb)} or smaller. "
                f"Oversized files: {', '.join(oversized_files)}"
            ),
        )

    known_total_size = sum(file.size or 0 for file in files)
    max_batch_bytes = _max_batch_bytes()
    if known_total_size and known_total_size > max_batch_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Image batch is too large: {_format_mb(known_total_size / (1024 * 1024))}. "
                f"Maximum batch size is {_format_mb(settings.max_upload_batch_mb)}."
            ),
        )


def _process_text_pdf(file_path: Path, original_filename: str) -> dict:
    text = extract_text_with_pymupdf(str(file_path))
    tables = extract_tables_with_pdfplumber(str(file_path))
    return map_text_and_tables_to_estimate(text, tables, original_filename)


def _process_ocr_pdf(
    file_path: Path,
    original_filename: str,
    ocr_provider: str | None = None,
) -> dict:
    ocr_result = process_with_best_ocr(
        str(file_path),
        provider_override=ocr_provider,
    )
    if ocr_result.get("error"):
        raise RuntimeError(ocr_result["error"])
    return map_ocr_to_estimate(ocr_result, original_filename)


def _process_pdf_images_ocr(
    file_path: Path,
    original_filename: str,
    ocr_provider: str | None = None,
) -> dict:
    ocr_result = process_pdf_embedded_images_with_best_ocr(
        str(file_path),
        provider_override=ocr_provider,
    )
    if ocr_result.get("error"):
        raise RuntimeError(ocr_result["error"])
    return map_ocr_to_estimate(ocr_result, original_filename)


def _estimate_has_useful_data(estimate: dict) -> bool:
    if estimate.get("document_type") == "bank_statement":
        return bool(estimate.get("items")) or any(
            estimate.get(field) is not None
            for field in ("opening_balance", "closing_balance", "total_debits", "total_credits")
        )
    return bool(estimate.get("items")) or any(
        estimate.get(field) is not None
        for field in ("subtotal", "tax", "discount", "additional_charges", "grand_total")
    )


def _complete_item_count(estimate: dict) -> int:
    count = 0
    for item in estimate.get("items") or []:
        if estimate.get("document_type") == "bank_statement":
            if item.get("description") and (
                item.get("debit") is not None
                or item.get("credit") is not None
                or item.get("balance") is not None
            ):
                count += 1
            continue

        if item.get("description") and item.get("line_total") is not None:
            count += 1
    return count


def _pdf_candidate_score(estimate: dict) -> int:
    issue_count = len(estimate.get("issues") or [])
    item_count = len(estimate.get("items") or [])
    complete_items = _complete_item_count(estimate)
    score = 100 if estimate.get("status") == "success" else 25
    score += min(item_count, 25) * 5
    score += min(complete_items, 25) * 3

    if estimate.get("document_type") == "bank_statement":
        for field in ("account_number", "bank_name", "opening_balance", "closing_balance"):
            if estimate.get(field) is not None:
                score += 12
        for field in ("total_debits", "total_credits"):
            if estimate.get(field) not in (None, 0, 0.0):
                score += 8
    else:
        for field in ("grand_total", "subtotal", "supplier_name"):
            if estimate.get(field) is not None:
                score += 18
        for field in ("estimate_no", "estimate_date", "customer_name", "currency"):
            if estimate.get(field):
                score += 8

    score -= issue_count * 10
    return score


def _critical_pdf_review_issue(estimate: dict) -> bool:
    issue_text = " ".join(str(issue).lower() for issue in estimate.get("issues") or [])
    markers = (
        "grand total is missing",
        "no line items were extracted",
        "supplier/company name is missing",
        "account number is missing",
        "bank name is missing",
    )
    return any(marker in issue_text for marker in markers)


def _should_try_pdf_ocr_fallback(pdf_analysis: dict, estimate: dict | None) -> bool:
    if not settings.pdf_enable_image_ocr_fallback:
        return False
    if not pdf_analysis.get("has_image_content"):
        return False
    if estimate is None:
        return True
    if estimate.get("status") == "success":
        return int(pdf_analysis.get("ocr_candidate_image_count") or 0) > 0 and not bool(
            estimate.get("items")
        )
    return _critical_pdf_review_issue(estimate) or not _estimate_has_useful_data(estimate)


def _should_try_pdf_image_ocr(pdf_analysis: dict, estimate: dict | None) -> bool:
    if not settings.pdf_enable_image_ocr_fallback:
        return False
    if int(pdf_analysis.get("ocr_candidate_image_count") or 0) <= 0:
        return False
    if estimate is None:
        return True
    if estimate.get("status") == "success":
        return not bool(estimate.get("items"))
    return estimate.get("status") != "success"


def _should_run_rendered_pdf_ocr(
    pdf_analysis: dict,
    text_candidate: dict | None,
    force_ocr: bool,
) -> bool:
    return force_ocr or not pdf_analysis["has_selectable_text"] or _should_try_pdf_ocr_fallback(
        pdf_analysis,
        text_candidate,
    )


def _should_run_direct_pdf_image_ocr(
    pdf_analysis: dict,
    best_candidate: dict | None,
    force_ocr: bool,
) -> bool:
    if not settings.pdf_enable_image_ocr_fallback:
        return False
    if int(pdf_analysis.get("ocr_candidate_image_count") or 0) <= 0:
        return False
    return force_ocr or _should_try_pdf_image_ocr(pdf_analysis, best_candidate)


def _pdf_candidate_is_fast_path_complete(estimate: dict | None) -> bool:
    if not estimate or not _estimate_has_useful_data(estimate):
        return False
    if estimate.get("status") == "success":
        return True
    return not _critical_pdf_review_issue(estimate)


def _validated_pdf_candidate(
    raw_estimate: dict,
    pdf_analysis: dict,
    extraction_path: str,
) -> dict:
    validated = validate_estimate(raw_estimate)
    validated["page_count"] = pdf_analysis["page_count"]
    validated["pdf_extraction_path"] = extraction_path
    return validated


def _select_best_pdf_candidate(candidates: list[dict]) -> dict:
    return max(candidates, key=_pdf_candidate_score)


def _process_saved_pdf(
    file_path: Path,
    original_filename: str,
    ocr_provider: str | None = None,
    force_ocr: bool = False,
) -> dict:
    pdf_analysis = analyze_pdf(str(file_path))

    candidates: list[dict] = []
    extraction_errors: list[str] = []
    text_candidate: dict | None = None
    ocr_candidate: dict | None = None
    image_ocr_candidate: dict | None = None
    direct_image_ocr_first = (
        _is_explicit_pdf_ocr_provider(ocr_provider)
        and _should_run_direct_pdf_image_ocr(pdf_analysis, text_candidate, force_ocr)
    )
    rendered_ocr_skipped = False

    if pdf_analysis["has_selectable_text"]:
        try:
            text_candidate = _validated_pdf_candidate(
                _process_text_pdf(file_path, original_filename),
                pdf_analysis,
                "selectable_text",
            )
            candidates.append(text_candidate)
        except Exception as exc:
            extraction_errors.append(f"Selectable text extraction failed: {exc}")

    if direct_image_ocr_first:
        try:
            image_ocr_candidate = _validated_pdf_candidate(
                _process_pdf_images_ocr(file_path, original_filename, ocr_provider),
                pdf_analysis,
                "embedded_image_ocr",
            )
            candidates.append(image_ocr_candidate)
        except Exception as exc:
            extraction_errors.append(f"Embedded image OCR failed: {exc}")

    if _should_run_rendered_pdf_ocr(
        pdf_analysis,
        text_candidate,
        force_ocr,
    ):
        if _pdf_candidate_is_fast_path_complete(image_ocr_candidate):
            rendered_ocr_skipped = True
        else:
            try:
                ocr_candidate = _validated_pdf_candidate(
                    _process_ocr_pdf(file_path, original_filename, ocr_provider),
                    pdf_analysis,
                    "rendered_page_ocr",
                )
                candidates.append(ocr_candidate)
            except Exception as exc:
                extraction_errors.append(f"Rendered page OCR failed: {exc}")

    if not direct_image_ocr_first and _should_run_direct_pdf_image_ocr(
        pdf_analysis,
        ocr_candidate or text_candidate,
        force_ocr,
    ):
        try:
            image_ocr_candidate = _validated_pdf_candidate(
                _process_pdf_images_ocr(file_path, original_filename, ocr_provider),
                pdf_analysis,
                "embedded_image_ocr",
            )
            candidates.append(image_ocr_candidate)
        except Exception as exc:
            extraction_errors.append(f"Embedded image OCR failed: {exc}")

    if not candidates:
        raise RuntimeError(" ".join(extraction_errors) or "No PDF extraction method produced data.")

    validated = _select_best_pdf_candidate(candidates)
    if extraction_errors and validated.get("status") != "success":
        validated.setdefault("issues", []).extend(extraction_errors)
        validated = validate_estimate(validated)
        validated["page_count"] = pdf_analysis["page_count"]

    validated["pdf_analysis"] = {
        "text_quality_score": pdf_analysis["text_quality_score"],
        "sample_text_chars": pdf_analysis["sample_text_chars"],
        "image_count": pdf_analysis["image_count"],
        "page_image_count": pdf_analysis.get("page_image_count"),
        "embedded_file_count": pdf_analysis.get("embedded_file_count"),
        "embedded_image_count": pdf_analysis.get("embedded_image_count"),
        "ocr_candidate_image_count": pdf_analysis.get("ocr_candidate_image_count"),
        "max_page_image_coverage": pdf_analysis.get("max_page_image_coverage"),
        "looks_scanned": pdf_analysis["looks_scanned"],
        "selected_extraction_path": validated.get("pdf_extraction_path"),
        "requested_ocr_provider": ocr_provider or settings.ocr_provider,
        "force_ocr": force_ocr,
        "ocr_speed_strategy": "direct_image_first" if direct_image_ocr_first else "standard",
        "rendered_ocr_skipped": rendered_ocr_skipped,
        "candidate_scores": [
            {
                "path": candidate.get("pdf_extraction_path"),
                "method": candidate.get("extraction_method"),
                "status": candidate.get("status"),
                "score": _pdf_candidate_score(candidate),
                "issue_count": len(candidate.get("issues") or []),
                "item_count": len(candidate.get("items") or []),
            }
            for candidate in candidates
        ],
    }
    return validated


def _process_saved_image(
    file_path: Path,
    original_filename: str,
    ocr_provider: str | None = None,
) -> dict:
    metadata = image_metadata(file_path)
    ocr_result = process_image_with_best_ocr(
        str(file_path),
        provider_override=ocr_provider,
    )
    if ocr_result.get("error"):
        raise RuntimeError(ocr_result["error"])

    raw_estimate = map_ocr_to_estimate(ocr_result, original_filename)
    validated = validate_estimate(raw_estimate)

    validated["page_count"] = 1
    validated["image_analysis"] = {
        "format": metadata.get("format"),
        "width": metadata.get("width"),
        "height": metadata.get("height"),
        "mode": metadata.get("mode"),
        "file_size_mb": round(file_size_mb(file_path), 3),
        "ocr_provider": ocr_result.get("ocr_provider") or "unknown",
        "confidence": ocr_result.get("confidence"),
        "quality_score": ocr_result.get("quality_score"),
        "quality_issue": ocr_result.get("quality_issue"),
        "layout_line_count": ocr_result.get("layout_line_count"),
        "table_count": len(ocr_result.get("tables") or []),
        "ocr_attempts": ocr_result.get("ocr_attempts") or [],
    }
    return validated


def _is_mergeable_estimate_page(estimate: dict) -> bool:
    if estimate.get("document_type") == "bank_statement":
        return False
    return bool(estimate.get("items")) or estimate.get("grand_total") is not None


def _first_value(estimates: list[dict], key: str):
    for estimate in estimates:
        value = estimate.get(key)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _merge_related_image_estimates(estimates: list[dict]) -> list[dict]:
    merge_candidates = [
        estimate for estimate in estimates if _is_mergeable_estimate_page(estimate)
    ]
    if len(merge_candidates) < 2:
        return estimates

    total_pages = [
        estimate
        for estimate in merge_candidates
        if estimate.get("grand_total") is not None or estimate.get("subtotal") is not None
    ]
    if len(total_pages) != 1:
        return estimates

    total_page = total_pages[0]
    remaining = [estimate for estimate in estimates if estimate not in merge_candidates]
    merged_items = [
        item
        for estimate in merge_candidates
        for item in estimate.get("items") or []
    ]
    merged_issues = [
        issue
        for estimate in merge_candidates
        for issue in estimate.get("issues") or []
        if "missing" not in str(issue).lower()
        and "mismatch" not in str(issue).lower()
    ]
    source_files = [
        str(estimate.get("source_file"))
        for estimate in merge_candidates
        if estimate.get("source_file")
    ]
    methods = [
        str(estimate.get("extraction_method"))
        for estimate in merge_candidates
        if estimate.get("extraction_method")
    ]

    merged = {
        "document_type": "estimate",
        "estimate_no": _first_value(merge_candidates, "estimate_no"),
        "estimate_date": _first_value(merge_candidates, "estimate_date"),
        "statement_period_start": None,
        "statement_period_end": None,
        "supplier_name": _first_value(merge_candidates, "supplier_name"),
        "customer_name": _first_value(merge_candidates, "customer_name"),
        "bank_name": _first_value(merge_candidates, "bank_name"),
        "branch_name": _first_value(merge_candidates, "branch_name"),
        "account_name": _first_value(merge_candidates, "account_name"),
        "account_number": _first_value(merge_candidates, "account_number"),
        "swift_code": _first_value(merge_candidates, "swift_code"),
        "iban": _first_value(merge_candidates, "iban"),
        "routing_number": _first_value(merge_candidates, "routing_number"),
        "payment_terms": _first_value(merge_candidates, "payment_terms"),
        "currency": _first_value(merge_candidates, "currency"),
        "items": merged_items,
        "subtotal": total_page.get("subtotal"),
        "opening_balance": None,
        "closing_balance": None,
        "total_debits": 0.0,
        "total_credits": 0.0,
        "tax": total_page.get("tax") or 0.0,
        "discount": total_page.get("discount") or 0.0,
        "additional_charges": total_page.get("additional_charges") or 0.0,
        "grand_total": total_page.get("grand_total"),
        "source_file": "; ".join(source_files),
        "extraction_method": "multi_image_" + "+".join(sorted(set(methods))),
        "status": "success",
        "issues": merged_issues,
    }
    merged = validate_estimate(merged)
    merged["page_count"] = sum(int(estimate.get("page_count") or 1) for estimate in merge_candidates)
    merged["image_analysis"] = {
        "merged_pages": len(merge_candidates),
        "source_files": source_files,
        "ocr_methods": sorted(set(methods)),
    }
    return [*remaining, merged]


def _processing_error(filename: str, error: Exception | str) -> dict:
    return {
        "source_file": filename,
        "error_message": str(error),
        "status": "error",
    }


@router.get("/ocr/status")
def ocr_status() -> dict:
    return get_ocr_status()


@router.get("/db/status")
def db_status() -> dict:
    return get_mongodb_status()


@router.get("/history")
def extraction_history(limit: int = Query(default=50, ge=1, le=100)) -> dict:
    try:
        return {"items": list_extraction_batches(limit=limit)}
    except MongoPersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB history lookup failed: {exc}",
        ) from exc


@router.get("/history/{batch_id}")
def extraction_batch_detail(
    batch_id: str,
    include_records: bool = Query(default=True),
) -> dict:
    try:
        return get_extraction_batch(batch_id, include_records=include_records)
    except MongoPersistenceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB batch lookup failed: {exc}",
        ) from exc


@router.get("/history/{batch_id}/workbook")
def download_saved_workbook(batch_id: str) -> StreamingResponse:
    try:
        workbook_bytes, filename = get_saved_workbook(batch_id)
    except MongoPersistenceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"MongoDB workbook download failed: {exc}",
        ) from exc

    safe_filename = filename.replace('"', "")
    return StreamingResponse(
        BytesIO(workbook_bytes),
        media_type=WORKBOOK_CONTENT_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
    )


async def _process_uploads_to_workbook(
    background_tasks: BackgroundTasks,
    files: List[UploadFile],
    ocr_provider: str | None = None,
    force_ocr: bool = False,
) -> FileResponse:
    _validate_upload_batch(files)
    normalized_ocr_provider = _normalize_requested_ocr_provider(ocr_provider)
    force_ocr = _effective_pdf_force_ocr(normalized_ocr_provider, force_ocr)

    batch_id = uuid4().hex
    started_at = datetime.now(timezone.utc)
    estimates: list[dict] = []
    errors: list[dict] = []
    uploaded_filenames = [file.filename or "unknown.pdf" for file in files]
    processed_bytes = 0

    for upload in files:
        original_filename = upload.filename or "unknown.pdf"
        saved_path: Path | None = None
        try:
            saved_path = await save_upload_file(
                upload,
                settings.upload_dir,
                max_bytes=_max_upload_bytes(),
            )

            upload_size_mb = file_size_mb(saved_path)
            processed_bytes += saved_path.stat().st_size
            if processed_bytes > _max_batch_bytes():
                raise ValueError(
                    f"Batch is too large: {_format_mb(processed_bytes / (1024 * 1024))}. "
                    f"Maximum batch size is {_format_mb(settings.max_upload_batch_mb)}."
                )
            if upload_size_mb > settings.max_upload_file_mb:
                raise ValueError(
                    f"File is too large: {_format_mb(upload_size_mb)}. "
                    f"Maximum file size is {_format_mb(settings.max_upload_file_mb)}."
                )
            if not has_pdf_signature(saved_path):
                raise ValueError("The uploaded file does not contain a valid PDF signature.")

            estimate = await run_in_threadpool(
                _process_saved_pdf,
                saved_path,
                original_filename,
                normalized_ocr_provider,
                force_ocr,
            )
            estimates.append(estimate)
        except Exception as exc:
            errors.append(_processing_error(original_filename, exc))
        finally:
            if saved_path:
                cleanup_files([saved_path])
            await upload.close()

    estimates = validate_estimates_batch(estimates)
    completed_at = datetime.now(timezone.utc)
    batch_metadata = {
        "batch_id": batch_id,
        "started_at": started_at,
        "completed_at": completed_at,
        "generated_at": _format_utc(completed_at),
        "duration_ms": _duration_ms(started_at, completed_at),
        "uploaded_files": uploaded_filenames,
        "requested_ocr_provider": normalized_ocr_provider or settings.ocr_provider,
        "force_ocr": force_ocr,
    }

    output_name = f"estimate_extraction_{batch_id}.xlsx"
    output_path = settings.output_dir / output_name
    generate_estimates_excel(
        estimates,
        errors,
        str(output_path),
        batch_metadata=batch_metadata,
    )

    storage_result = save_extraction_batch(
        batch_id=batch_id,
        estimates=estimates,
        errors=errors,
        workbook_path=output_path,
        workbook_filename=output_name,
        uploaded_files=uploaded_filenames,
        batch_metadata=batch_metadata,
    )

    background_tasks.add_task(cleanup_files, [output_path])

    success_count = sum(1 for estimate in estimates if estimate.get("status") == "success")
    review_count = sum(1 for estimate in estimates if estimate.get("status") == "needs_review")
    headers = {
        "X-Estimate-Uploaded-Files": str(len(files)),
        "X-Estimate-Success-Records": str(success_count),
        "X-Estimate-Needs-Review-Records": str(review_count),
        "X-Estimate-Processing-Errors": str(len(errors)),
        "X-Estimate-Workbook-Name": output_name,
        "X-Estimate-Storage-Status": "saved" if storage_result.get("saved") else "not_saved",
        "X-Estimate-Batch-Id": batch_id,
        "X-Estimate-Mongo-Id": storage_result.get("mongo_id") or "",
        "X-Estimate-Batch-Duration-Ms": str(batch_metadata["duration_ms"]),
        "X-Estimate-Storage-Issues": "; ".join(storage_result.get("issues") or []),
        "X-Estimate-OCR-Provider": normalized_ocr_provider or settings.ocr_provider,
        "X-Estimate-Force-OCR": str(force_ocr).lower(),
        "Cache-Control": "no-store",
    }

    return FileResponse(
        path=str(output_path),
        filename="extracted_estimates.xlsx",
        media_type=WORKBOOK_CONTENT_TYPE,
        headers=headers,
        background=background_tasks,
    )


async def _process_image_uploads_to_workbook(
    background_tasks: BackgroundTasks,
    files: List[UploadFile],
    ocr_provider: str | None = None,
) -> FileResponse:
    _validate_image_upload_batch(files)
    normalized_ocr_provider = _normalize_requested_ocr_provider(ocr_provider)

    batch_id = uuid4().hex
    started_at = datetime.now(timezone.utc)
    estimates: list[dict] = []
    errors: list[dict] = []
    uploaded_filenames = [file.filename or "unknown_image" for file in files]
    processed_bytes = 0

    for upload in files:
        original_filename = upload.filename or "unknown_image"
        saved_path: Path | None = None
        try:
            saved_path = await save_upload_file(
                upload,
                settings.upload_dir,
                max_bytes=_max_upload_bytes(),
            )

            upload_size_mb = file_size_mb(saved_path)
            processed_bytes += saved_path.stat().st_size
            if processed_bytes > _max_batch_bytes():
                raise ValueError(
                    f"Image batch is too large: {_format_mb(processed_bytes / (1024 * 1024))}. "
                    f"Maximum batch size is {_format_mb(settings.max_upload_batch_mb)}."
                )
            if upload_size_mb > settings.max_upload_file_mb:
                raise ValueError(
                    f"Image is too large: {_format_mb(upload_size_mb)}. "
                    f"Maximum file size is {_format_mb(settings.max_upload_file_mb)}."
                )

            estimate = await run_in_threadpool(
                _process_saved_image,
                saved_path,
                original_filename,
                normalized_ocr_provider,
            )
            estimates.append(estimate)
        except Exception as exc:
            errors.append(_processing_error(original_filename, exc))
        finally:
            if saved_path:
                cleanup_files([saved_path])
            await upload.close()

    estimates = _merge_related_image_estimates(estimates)
    estimates = validate_estimates_batch(estimates)
    completed_at = datetime.now(timezone.utc)
    batch_metadata = {
        "batch_id": batch_id,
        "source_type": "image",
        "started_at": started_at,
        "completed_at": completed_at,
        "generated_at": _format_utc(completed_at),
        "duration_ms": _duration_ms(started_at, completed_at),
        "uploaded_files": uploaded_filenames,
        "requested_ocr_provider": normalized_ocr_provider or settings.ocr_provider,
    }

    output_name = f"image_extraction_{batch_id}.xlsx"
    output_path = settings.output_dir / output_name
    generate_estimates_excel(
        estimates,
        errors,
        str(output_path),
        batch_metadata=batch_metadata,
    )

    storage_result = save_extraction_batch(
        batch_id=batch_id,
        estimates=estimates,
        errors=errors,
        workbook_path=output_path,
        workbook_filename=output_name,
        uploaded_files=uploaded_filenames,
        batch_metadata=batch_metadata,
    )

    background_tasks.add_task(cleanup_files, [output_path])

    success_count = sum(1 for estimate in estimates if estimate.get("status") == "success")
    review_count = sum(1 for estimate in estimates if estimate.get("status") == "needs_review")
    headers = {
        "X-Estimate-Uploaded-Files": str(len(files)),
        "X-Estimate-Success-Records": str(success_count),
        "X-Estimate-Needs-Review-Records": str(review_count),
        "X-Estimate-Processing-Errors": str(len(errors)),
        "X-Estimate-Workbook-Name": output_name,
        "X-Estimate-Storage-Status": "saved" if storage_result.get("saved") else "not_saved",
        "X-Estimate-Batch-Id": batch_id,
        "X-Estimate-Mongo-Id": storage_result.get("mongo_id") or "",
        "X-Estimate-Batch-Duration-Ms": str(batch_metadata["duration_ms"]),
        "X-Estimate-Storage-Issues": "; ".join(storage_result.get("issues") or []),
        "X-Estimate-OCR-Provider": normalized_ocr_provider or settings.ocr_provider,
        "Cache-Control": "no-store",
    }

    return FileResponse(
        path=str(output_path),
        filename="extracted_financial_images.xlsx",
        media_type=WORKBOOK_CONTENT_TYPE,
        headers=headers,
        background=background_tasks,
    )


@router.get("")
@router.get("/")
@router.get("/status")
def api_status() -> dict:
    ocr = get_ocr_status()
    mongodb = get_mongodb_status()
    return {
        "status": "ok",
        "service": "Automated Estimate to Excel Extraction API",
        "endpoints": {
            "upload": "/api/estimates/upload",
            "single_upload": "/api/estimates/single",
            "image_upload": "/api/estimates/images/upload",
            "single_image_upload": "/api/estimates/images/single",
            "ocr_status": "/api/estimates/ocr/status",
            "db_status": "/api/estimates/db/status",
            "history": "/api/estimates/history",
            "api_status": "/api/estimates/status",
        },
        "limits": settings.api_limits(),
        "ocr": {
            "configured": ocr.get("configured"),
            "preferred_provider": ocr.get("preferred_provider"),
            "supported_upload_providers": sorted(SUPPORTED_OCR_PROVIDERS),
            "provider_aliases": OCR_PROVIDER_ALIASES,
            "providers": ocr.get("providers", {}),
            "quality_thresholds": ocr.get("quality_thresholds", {}),
            "auto_routing": ocr.get("auto_routing", {}),
            "issues": ocr.get("issues", []),
        },
        "mongodb": {
            "configured": mongodb.get("configured"),
            "connected": mongodb.get("connected"),
            "database": mongodb.get("database"),
            "issues": mongodb.get("issues", []),
        },
    }


@router.post("/upload")
async def upload_estimates(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    ocr_provider: str | None = Form(default=None),
    force_ocr: bool = Form(default=False),
) -> FileResponse:
    return await _process_uploads_to_workbook(
        background_tasks,
        files,
        ocr_provider=ocr_provider,
        force_ocr=force_ocr,
    )


@router.post("/single")
async def upload_single_estimate(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    ocr_provider: str | None = Form(default=None),
    force_ocr: bool = Form(default=False),
) -> FileResponse:
    return await _process_uploads_to_workbook(
        background_tasks,
        [file],
        ocr_provider=ocr_provider,
        force_ocr=force_ocr,
    )


@router.post("/images/upload")
async def upload_financial_images(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    ocr_provider: str | None = Form(default=None),
) -> FileResponse:
    return await _process_image_uploads_to_workbook(
        background_tasks,
        files,
        ocr_provider=ocr_provider,
    )


@router.post("/images/single")
async def upload_single_financial_image(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    ocr_provider: str | None = Form(default=None),
) -> FileResponse:
    return await _process_image_uploads_to_workbook(
        background_tasks,
        [file],
        ocr_provider=ocr_provider,
    )
