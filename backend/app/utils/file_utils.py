from pathlib import Path
from time import sleep
from uuid import uuid4

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError


async def save_upload_file(
    upload: UploadFile,
    upload_dir: Path,
    max_bytes: int | None = None,
) -> Path:
    upload_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(upload.filename or "upload.pdf").suffix.lower() or ".pdf"
    destination = upload_dir / f"{uuid4().hex}{suffix}"
    bytes_written = 0

    try:
        with destination.open("wb") as buffer:
            while chunk := await upload.read(1024 * 1024):
                bytes_written += len(chunk)
                if max_bytes is not None and bytes_written > max_bytes:
                    raise ValueError("Uploaded file exceeds the configured size limit.")
                buffer.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    await upload.seek(0)
    return destination


def file_size_mb(path: Path) -> float:
    return Path(path).stat().st_size / (1024 * 1024)


def has_pdf_signature(path: Path) -> bool:
    try:
        with Path(path).open("rb") as file_obj:
            return file_obj.read(5) == b"%PDF-"
    except OSError:
        return False


def image_metadata(path: Path) -> dict:
    try:
        with Image.open(path) as image:
            image.verify()
            return {
                "format": image.format,
                "width": image.width,
                "height": image.height,
                "mode": image.mode,
            }
    except (OSError, UnidentifiedImageError) as exc:
        raise ValueError(f"The uploaded file is not a valid image: {exc}") from exc


def cleanup_files(paths: list[Path], attempts: int = 5, delay_seconds: float = 0.2) -> list[Path]:
    failed_paths: list[Path] = []
    for path in paths:
        target = Path(path)
        deleted = False
        for attempt in range(1, attempts + 1):
            try:
                target.unlink(missing_ok=True)
                deleted = True
                break
            except OSError:
                if attempt == attempts:
                    break
                sleep(delay_seconds)
        if deleted or not target.exists():
            continue

        try:
            # Some locked-down Windows environments allow writes but deny deletes.
            # Truncate as a privacy fallback so temporary PDF/Excel content is cleared.
            target.write_bytes(b"")
        except OSError:
            failed_paths.append(target)
    return failed_paths
