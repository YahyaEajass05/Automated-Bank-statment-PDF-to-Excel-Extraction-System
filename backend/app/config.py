import os
from functools import lru_cache
from pathlib import Path
from typing import Any, List

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


class Settings(BaseSettings):
    upload_dir: Path = Field(default=BASE_DIR / "uploads")
    output_dir: Path = Field(default=BASE_DIR / "outputs")
    frontend_origin: str = Field(default="http://localhost:3000", alias="FRONTEND_ORIGIN")
    max_upload_files: int = Field(default=25, alias="MAX_UPLOAD_FILES")
    max_upload_file_mb: float = Field(default=25.0, alias="MAX_UPLOAD_FILE_MB")
    max_upload_batch_mb: float = Field(default=150.0, alias="MAX_UPLOAD_BATCH_MB")
    pdf_text_sample_pages: int = Field(default=3, alias="PDF_TEXT_SAMPLE_PAGES")
    pdf_min_selectable_text_chars: int = Field(
        default=80, alias="PDF_MIN_SELECTABLE_TEXT_CHARS"
    )
    pdf_min_text_chars_per_page: int = Field(default=20, alias="PDF_MIN_TEXT_CHARS_PER_PAGE")
    pdf_min_text_quality_score: int = Field(default=45, alias="PDF_MIN_TEXT_QUALITY_SCORE")
    pdf_table_extraction_max_pages: int = Field(
        default=0, alias="PDF_TABLE_EXTRACTION_MAX_PAGES"
    )
    pdf_enable_image_ocr_fallback: bool = Field(
        default=True, alias="PDF_ENABLE_IMAGE_OCR_FALLBACK"
    )
    pdf_image_ocr_min_coverage: float = Field(
        default=0.20, alias="PDF_IMAGE_OCR_MIN_COVERAGE"
    )
    pdf_image_ocr_min_dimension_px: int = Field(
        default=600, alias="PDF_IMAGE_OCR_MIN_DIMENSION_PX"
    )
    pdf_image_ocr_max_images: int = Field(
        default=50, alias="PDF_IMAGE_OCR_MAX_IMAGES"
    )
    pdf_image_ocr_max_workers: int = Field(
        default=3, alias="PDF_IMAGE_OCR_MAX_WORKERS"
    )
    validation_amount_abs_tolerance: float = Field(
        default=0.02, alias="VALIDATION_AMOUNT_ABS_TOLERANCE"
    )
    validation_amount_relative_tolerance: float = Field(
        default=0.005, alias="VALIDATION_AMOUNT_RELATIVE_TOLERANCE"
    )
    validation_require_line_items: bool = Field(
        default=True, alias="VALIDATION_REQUIRE_LINE_ITEMS"
    )
    validation_allow_negative_discount: bool = Field(
        default=False, alias="VALIDATION_ALLOW_NEGATIVE_DISCOUNT"
    )
    validation_require_estimate_metadata: bool = Field(
        default=False, alias="VALIDATION_REQUIRE_ESTIMATE_METADATA"
    )
    ocr_provider: str = Field(default="auto", alias="OCR_PROVIDER")
    tesseract_cmd: str | None = Field(default=None, alias="TESSERACT_CMD")
    tesseract_lang: str = Field(default="eng", alias="TESSERACT_LANG")
    ocr_dpi: int = Field(default=300, alias="OCR_DPI")
    ocr_min_confidence: float = Field(default=60.0, alias="OCR_MIN_CONFIDENCE")
    ocr_min_text_chars: int = Field(default=40, alias="OCR_MIN_TEXT_CHARS")
    ocr_run_secondary_on_low_quality: bool = Field(
        default=True, alias="OCR_RUN_SECONDARY_ON_LOW_QUALITY"
    )
    ocr_auto_local_above_pages: int = Field(default=4, alias="OCR_AUTO_LOCAL_ABOVE_PAGES")
    ocr_auto_local_above_mb: float = Field(default=4.0, alias="OCR_AUTO_LOCAL_ABOVE_MB")
    ocr_timeout_seconds: int = Field(default=120, alias="OCR_TIMEOUT_SECONDS")
    ocr_tesseract_oem: int = Field(default=1, alias="OCR_TESSERACT_OEM")
    ocr_tesseract_psm: int = Field(default=6, alias="OCR_TESSERACT_PSM")
    ocr_preprocess_threshold: bool = Field(default=False, alias="OCR_PREPROCESS_THRESHOLD")
    ocr_space_api_key: str | None = Field(default=None, alias="OCR_SPACE_API_KEY")
    ocr_space_endpoint: str = Field(
        default="https://api.ocr.space/parse/image", alias="OCR_SPACE_ENDPOINT"
    )
    ocr_space_language: str = Field(default="eng", alias="OCR_SPACE_LANGUAGE")
    ocr_space_engine: int = Field(default=2, alias="OCR_SPACE_ENGINE")
    ocr_space_scale: bool = Field(default=True, alias="OCR_SPACE_SCALE")
    ocr_space_detect_orientation: bool = Field(
        default=True, alias="OCR_SPACE_DETECT_ORIENTATION"
    )
    ocr_space_is_table: bool = Field(default=True, alias="OCR_SPACE_IS_TABLE")
    ocr_space_timeout_seconds: int = Field(default=120, alias="OCR_SPACE_TIMEOUT_SECONDS")
    ocr_space_max_file_mb: float = Field(default=5.0, alias="OCR_SPACE_MAX_FILE_MB")
    ocr_space_retry_count: int = Field(default=2, alias="OCR_SPACE_RETRY_COUNT")
    google_cloud_vision_credentials_file: str | None = Field(
        default=None, alias="GOOGLE_CLOUD_VISION_CREDENTIALS_FILE"
    )
    google_cloud_vision_timeout_seconds: int = Field(
        default=120, alias="GOOGLE_CLOUD_VISION_TIMEOUT_SECONDS"
    )
    google_cloud_vision_max_image_mb: float = Field(
        default=20.0, alias="GOOGLE_CLOUD_VISION_MAX_IMAGE_MB"
    )
    google_cloud_vision_batch_size: int = Field(
        default=8, alias="GOOGLE_CLOUD_VISION_BATCH_SIZE"
    )
    mongodb_uri: str | None = Field(default=None, alias="MONGODB_URI")
    mongodb_database: str = Field(
        default="estimates_automation", alias="MONGODB_DATABASE"
    )
    mongodb_batches_collection: str = Field(
        default="extraction_batches", alias="MONGODB_BATCHES_COLLECTION"
    )
    mongodb_gridfs_bucket: str = Field(
        default="extracted_workbooks", alias="MONGODB_GRIDFS_BUCKET"
    )
    mongodb_timeout_ms: int = Field(default=3000, alias="MONGODB_TIMEOUT_MS")

    @property
    def allowed_origins(self) -> List[str]:
        return [origin.strip() for origin in self.frontend_origin.split(",") if origin.strip()]

    @property
    def resolved_tesseract_cmd(self) -> Path | None:
        if not self.tesseract_cmd:
            return None
        command_path = Path(self.tesseract_cmd)
        if command_path.is_absolute():
            resolved_path = command_path
        else:
            resolved_path = BASE_DIR / command_path

        if resolved_path.is_dir():
            windows_executable = resolved_path / "tesseract.exe"
            if windows_executable.exists():
                return windows_executable
            unix_executable = resolved_path / "tesseract"
            if unix_executable.exists():
                return unix_executable
        return resolved_path

    @property
    def resolved_google_vision_credentials_file(self) -> Path | None:
        configured_path = (
            self.google_cloud_vision_credentials_file
            or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        )
        if not configured_path:
            local_credentials_file = BASE_DIR / "google-vision-key.json"
            return local_credentials_file if local_credentials_file.exists() else None

        credentials_path = Path(configured_path)
        if credentials_path.is_absolute():
            return credentials_path
        return BASE_DIR / credentials_path

    def tesseract_status(self) -> dict[str, Any]:
        issues: list[str] = []
        resolved_command = self.resolved_tesseract_cmd
        configured_command_exists = bool(resolved_command and resolved_command.exists())

        try:
            import pytesseract

            if resolved_command:
                pytesseract.pytesseract.tesseract_cmd = str(resolved_command)
            version = str(pytesseract.get_tesseract_version())
            tesseract_available = True
        except Exception as exc:
            version = None
            tesseract_available = False
            issues.append(f"Tesseract executable is not available: {exc}")

        return {
            "configured": tesseract_available,
            "tesseract_cmd_configured": bool(self.tesseract_cmd),
            "tesseract_cmd_exists": configured_command_exists if resolved_command else None,
            "tesseract_cmd_filename": resolved_command.name if resolved_command else None,
            "tesseract_available": tesseract_available,
            "tesseract_version": version,
            "language": self.tesseract_lang,
            "ocr_dpi": self.ocr_dpi,
            "ocr_min_confidence": self.ocr_min_confidence,
            "ocr_min_text_chars": self.ocr_min_text_chars,
            "ocr_timeout_seconds": self.ocr_timeout_seconds,
            "oem": self.ocr_tesseract_oem,
            "psm": self.ocr_tesseract_psm,
            "preprocess_threshold": self.ocr_preprocess_threshold,
            "issues": issues,
        }

    def ocr_space_status(self) -> dict[str, Any]:
        api_key_configured = bool(
            self.ocr_space_api_key and not self.ocr_space_api_key.startswith("your-")
        )
        issues = []
        if not api_key_configured:
            issues.append("OCR.Space API key is not configured.")

        return {
            "configured": api_key_configured,
            "api_key_configured": api_key_configured,
            "endpoint": self.ocr_space_endpoint,
            "language": self.ocr_space_language,
            "engine": self.ocr_space_engine,
            "scale": self.ocr_space_scale,
            "detect_orientation": self.ocr_space_detect_orientation,
            "is_table": self.ocr_space_is_table,
            "timeout_seconds": self.ocr_space_timeout_seconds,
            "max_file_mb": self.ocr_space_max_file_mb,
            "retry_count": self.ocr_space_retry_count,
            "issues": issues,
        }

    def google_vision_status(self) -> dict[str, Any]:
        issues: list[str] = []
        try:
            from google.cloud import vision  # noqa: F401

            package_available = True
        except Exception as exc:
            package_available = False
            issues.append(f"google-cloud-vision package is not available: {exc}")

        credentials_file = self.resolved_google_vision_credentials_file
        credentials_configured = bool(credentials_file)
        credentials_file_exists = credentials_file.exists() if credentials_file else None
        if credentials_file and not credentials_file_exists:
            issues.append(f"Google Vision credentials file was not found: {credentials_file}")
        if not credentials_file:
            issues.append(
                "No explicit Google Vision credentials file configured; "
                "Application Default Credentials will be used if available."
            )

        return {
            "configured": package_available and (credentials_file_exists is not False),
            "package_available": package_available,
            "credentials_configured": credentials_configured,
            "credentials_file_exists": credentials_file_exists,
            "credentials_filename": credentials_file.name if credentials_file else None,
            "credentials_mode": "service_account_file" if credentials_file else "application_default_credentials",
            "timeout_seconds": self.google_cloud_vision_timeout_seconds,
            "max_image_mb": self.google_cloud_vision_max_image_mb,
            "batch_size": self.google_cloud_vision_batch_size,
            "issues": issues,
        }

    def ocr_status(self) -> dict[str, Any]:
        ocr_space = self.ocr_space_status()
        tesseract = self.tesseract_status()
        google_vision = self.google_vision_status()
        provider = self.ocr_provider.lower().strip()
        supported_provider = provider in {"auto", "ocr_space", "tesseract", "google_vision"}

        issues = []
        if not supported_provider:
            issues.append(
                "Unsupported OCR_PROVIDER. Use auto, google_vision, ocr_space, or tesseract."
            )
        if not ocr_space["configured"] and not tesseract["configured"] and not google_vision["configured"]:
            issues.append("No OCR provider is currently configured.")

        return {
            "configured": supported_provider
            and (ocr_space["configured"] or tesseract["configured"] or google_vision["configured"]),
            "preferred_provider": provider,
            "quality_thresholds": {
                "min_text_chars": self.ocr_min_text_chars,
                "min_confidence": self.ocr_min_confidence,
                "run_secondary_on_low_quality": self.ocr_run_secondary_on_low_quality,
            },
            "auto_routing": {
                "local_above_pages": self.ocr_auto_local_above_pages,
                "local_above_mb": self.ocr_auto_local_above_mb,
            },
            "providers": {
                "google_vision": google_vision,
                "ocr_space": ocr_space,
                "tesseract": tesseract,
            },
            "issues": issues,
        }

    def mongodb_status(self) -> dict[str, Any]:
        configured = bool(self.mongodb_uri and self.mongodb_uri.strip())
        return {
            "configured": configured,
            "database": self.mongodb_database,
            "batches_collection": self.mongodb_batches_collection,
            "gridfs_bucket": self.mongodb_gridfs_bucket,
            "timeout_ms": self.mongodb_timeout_ms,
            "issues": [] if configured else ["MONGODB_URI is not configured."],
        }

    def api_limits(self) -> dict[str, Any]:
        return {
            "max_upload_files": self.max_upload_files,
            "max_upload_file_mb": self.max_upload_file_mb,
            "max_upload_batch_mb": self.max_upload_batch_mb,
            "allowed_file_types": [
                "application/pdf",
                "image/jpeg",
                "image/png",
                "image/tiff",
                "image/bmp",
                "image/gif",
            ],
            "output_format": "xlsx",
            "pdf_text_sample_pages": self.pdf_text_sample_pages,
            "pdf_min_selectable_text_chars": self.pdf_min_selectable_text_chars,
            "pdf_min_text_chars_per_page": self.pdf_min_text_chars_per_page,
            "pdf_min_text_quality_score": self.pdf_min_text_quality_score,
            "pdf_table_extraction_max_pages": self.pdf_table_extraction_max_pages,
            "pdf_enable_image_ocr_fallback": self.pdf_enable_image_ocr_fallback,
            "pdf_image_ocr_min_coverage": self.pdf_image_ocr_min_coverage,
            "pdf_image_ocr_min_dimension_px": self.pdf_image_ocr_min_dimension_px,
            "pdf_image_ocr_max_images": self.pdf_image_ocr_max_images,
            "pdf_image_ocr_max_workers": self.pdf_image_ocr_max_workers,
            "validation_amount_abs_tolerance": self.validation_amount_abs_tolerance,
            "validation_amount_relative_tolerance": self.validation_amount_relative_tolerance,
            "validation_require_line_items": self.validation_require_line_items,
            "validation_allow_negative_discount": self.validation_allow_negative_discount,
            "validation_require_estimate_metadata": self.validation_require_estimate_metadata,
            "google_cloud_vision_max_image_mb": self.google_cloud_vision_max_image_mb,
            "google_cloud_vision_batch_size": self.google_cloud_vision_batch_size,
            "mongodb_configured": bool(self.mongodb_uri and self.mongodb_uri.strip()),
        }

    model_config = {
        "env_file": str(BASE_DIR / ".env"),
        "env_file_encoding": "utf-8",
        "populate_by_name": True,
        "extra": "ignore",
    }


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    return settings
