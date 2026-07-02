from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from typing import List
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.services.excel_service import generate_estimates_excel
from app.services.extraction_mapper import (
    map_ocr_to_estimate,
    map_text_and_tables_to_estimate,
)
from app.services.ocr_service import get_ocr_status, process_with_best_ocr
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


def _has_pdf_upload_metadata(upload: UploadFile) -> bool:
    filename = upload.filename or ""
    return filename.lower().endswith(".pdf") and upload.content_type in ALLOWED_PDF_CONTENT_TYPES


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


def _process_text_pdf(file_path: Path, original_filename: str) -> dict:
    text = extract_text_with_pymupdf(str(file_path))
    tables = extract_tables_with_pdfplumber(str(file_path))
    return map_text_and_tables_to_estimate(text, tables, original_filename)


def _process_ocr_pdf(file_path: Path, original_filename: str) -> dict:
    ocr_result = process_with_best_ocr(str(file_path))
    if ocr_result.get("error"):
        raise RuntimeError(ocr_result["error"])
    return map_ocr_to_estimate(ocr_result, original_filename)


def _process_saved_pdf(file_path: Path, original_filename: str) -> dict:
    pdf_analysis = analyze_pdf(str(file_path))

    try:
        if pdf_analysis["has_selectable_text"]:
            raw_estimate = _process_text_pdf(file_path, original_filename)
        else:
            raw_estimate = _process_ocr_pdf(file_path, original_filename)
    except Exception as primary_error:
        try:
            raw_estimate = _process_ocr_pdf(file_path, original_filename)
            raw_estimate.setdefault("issues", []).append(
                f"OCR fallback was used after primary extraction error: {primary_error}"
            )
        except Exception as ocr_error:
            raise RuntimeError(
                f"Both primary extraction and OCR failed. "
                f"Primary error: {primary_error}. OCR error: {ocr_error}"
            ) from ocr_error

    validated = validate_estimate(raw_estimate)
    validated["page_count"] = pdf_analysis["page_count"]
    validated["pdf_analysis"] = {
        "text_quality_score": pdf_analysis["text_quality_score"],
        "sample_text_chars": pdf_analysis["sample_text_chars"],
        "image_count": pdf_analysis["image_count"],
        "looks_scanned": pdf_analysis["looks_scanned"],
    }
    return validated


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
) -> FileResponse:
    _validate_upload_batch(files)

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
        "Cache-Control": "no-store",
    }

    return FileResponse(
        path=str(output_path),
        filename="extracted_estimates.xlsx",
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
            "ocr_status": "/api/estimates/ocr/status",
            "db_status": "/api/estimates/db/status",
            "history": "/api/estimates/history",
            "api_status": "/api/estimates/status",
        },
        "limits": settings.api_limits(),
        "ocr": {
            "configured": ocr.get("configured"),
            "preferred_provider": ocr.get("preferred_provider"),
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
) -> FileResponse:
    return await _process_uploads_to_workbook(background_tasks, files)


@router.post("/single")
async def upload_single_estimate(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> FileResponse:
    return await _process_uploads_to_workbook(background_tasks, [file])
