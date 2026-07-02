from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import get_settings


WORKBOOK_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class MongoPersistenceError(RuntimeError):
    pass


def _load_mongo_dependencies():
    try:
        import gridfs
        from bson import ObjectId
        from bson.errors import InvalidId
        from pymongo import MongoClient
        from pymongo.errors import PyMongoError, ServerSelectionTimeoutError
    except ImportError as exc:
        raise MongoPersistenceError(
            "MongoDB support requires pymongo. Run `pip install -r requirements.txt`."
        ) from exc

    return {
        "gridfs": gridfs,
        "ObjectId": ObjectId,
        "InvalidId": InvalidId,
        "MongoClient": MongoClient,
        "PyMongoError": PyMongoError,
        "ServerSelectionTimeoutError": ServerSelectionTimeoutError,
    }


def _mongo_configured() -> bool:
    settings = get_settings()
    return bool(settings.mongodb_uri and settings.mongodb_uri.strip())


@lru_cache
def _get_client():
    settings = get_settings()
    deps = _load_mongo_dependencies()
    if not _mongo_configured():
        raise MongoPersistenceError("MONGODB_URI is not configured.")
    return deps["MongoClient"](
        settings.mongodb_uri,
        serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
    )


def _get_database():
    settings = get_settings()
    return _get_client()[settings.mongodb_database]


def _get_batches_collection():
    settings = get_settings()
    return _get_database()[settings.mongodb_batches_collection]


def _get_gridfs_bucket():
    settings = get_settings()
    deps = _load_mongo_dependencies()
    return deps["gridfs"].GridFSBucket(
        _get_database(),
        bucket_name=settings.mongodb_gridfs_bucket,
    )


def _batch_lookup_filter(batch_id: str) -> dict[str, Any]:
    deps = _load_mongo_dependencies()
    object_id_type = deps["ObjectId"]
    invalid_id_error = deps["InvalidId"]

    try:
        object_id = object_id_type(batch_id)
    except invalid_id_error:
        return {"batch_id": batch_id}

    return {"$or": [{"_id": object_id}, {"batch_id": batch_id}]}


def _serialize_mongo_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_serialize_mongo_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _serialize_mongo_value(item) for key, item in value.items()}
    if value.__class__.__name__ == "ObjectId":
        return str(value)
    return value


def get_mongodb_status() -> dict[str, Any]:
    settings = get_settings()
    base_status = settings.mongodb_status()

    if not base_status["configured"]:
        return {**base_status, "connected": False}

    try:
        deps = _load_mongo_dependencies()
        _get_client().admin.command("ping")
        return {
            **base_status,
            "connected": True,
            "driver": "pymongo",
            "issues": [],
        }
    except Exception as exc:
        error_type = exc.__class__.__name__
        return {
            **base_status,
            "connected": False,
            "driver": "pymongo",
            "issues": [f"{error_type}: {exc}"],
        }


def ensure_mongodb_indexes() -> None:
    if not _mongo_configured():
        return

    collection = _get_batches_collection()
    collection.create_index(
        "batch_id",
        unique=True,
        partialFilterExpression={"batch_id": {"$exists": True}},
    )
    collection.create_index("created_at")
    collection.create_index("uploaded_files")


def save_extraction_batch(
    *,
    batch_id: str,
    estimates: list[dict],
    errors: list[dict],
    workbook_path: Path,
    workbook_filename: str,
    uploaded_files: list[str],
    batch_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not _mongo_configured():
        return {
            "saved": False,
            "configured": False,
            "batch_id": batch_id,
            "mongo_id": None,
            "issues": ["MONGODB_URI is not configured."],
        }

    try:
        ensure_mongodb_indexes()
        workbook_size = workbook_path.stat().st_size
        now = datetime.now(timezone.utc)
        batch_metadata = batch_metadata or {}
        success_count = sum(1 for estimate in estimates if estimate.get("status") == "success")
        review_count = sum(
            1 for estimate in estimates if estimate.get("status") == "needs_review"
        )

        bucket = _get_gridfs_bucket()
        with workbook_path.open("rb") as workbook_file:
            workbook_file_id = bucket.upload_from_stream(
                workbook_filename,
                workbook_file,
                metadata={
                    "batch_id": batch_id,
                    "uploaded_files": uploaded_files,
                    "content_type": WORKBOOK_CONTENT_TYPE,
                    "created_at": now,
                },
            )

        document = {
            "batch_id": batch_id,
            "created_at": now,
            "started_at": batch_metadata.get("started_at"),
            "completed_at": batch_metadata.get("completed_at"),
            "duration_ms": batch_metadata.get("duration_ms"),
            "uploaded_files": uploaded_files,
            "counts": {
                "uploaded_files": len(uploaded_files),
                "success_records": success_count,
                "needs_review_records": review_count,
                "processing_errors": len(errors),
                "line_items": sum(len(estimate.get("items") or []) for estimate in estimates),
            },
            "workbook": {
                "filename": workbook_filename,
                "gridfs_file_id": workbook_file_id,
                "size_bytes": workbook_size,
                "content_type": WORKBOOK_CONTENT_TYPE,
            },
            "estimates": estimates,
            "errors": errors,
        }
        result = _get_batches_collection().insert_one(document)
        return {
            "saved": True,
            "configured": True,
            "batch_id": batch_id,
            "mongo_id": str(result.inserted_id),
            "gridfs_file_id": str(workbook_file_id),
            "issues": [],
        }
    except Exception as exc:
        return {
            "saved": False,
            "configured": True,
            "batch_id": batch_id,
            "mongo_id": None,
            "issues": [f"{exc.__class__.__name__}: {exc}"],
        }


def list_extraction_batches(limit: int = 50) -> list[dict[str, Any]]:
    if not _mongo_configured():
        raise MongoPersistenceError("MONGODB_URI is not configured.")

    safe_limit = min(max(limit, 1), 100)
    cursor = (
        _get_batches_collection()
        .find({}, {"estimates": 0, "errors": 0})
        .sort("created_at", -1)
        .limit(safe_limit)
    )
    return [_serialize_mongo_value(document) for document in cursor]


def get_extraction_batch(batch_id: str, include_records: bool = True) -> dict[str, Any]:
    if not _mongo_configured():
        raise MongoPersistenceError("MONGODB_URI is not configured.")

    projection = None if include_records else {"estimates": 0, "errors": 0}
    document = _get_batches_collection().find_one(
        _batch_lookup_filter(batch_id),
        projection,
    )
    if not document:
        raise MongoPersistenceError("Saved extraction batch was not found.")
    return _serialize_mongo_value(document)


def get_saved_workbook(batch_id: str) -> tuple[bytes, str]:
    if not _mongo_configured():
        raise MongoPersistenceError("MONGODB_URI is not configured.")

    document = _get_batches_collection().find_one(_batch_lookup_filter(batch_id))
    if not document:
        raise MongoPersistenceError("Saved extraction batch was not found.")

    workbook = document.get("workbook") or {}
    gridfs_file_id = workbook.get("gridfs_file_id")
    if not gridfs_file_id:
        raise MongoPersistenceError("Saved extraction batch has no workbook file.")

    grid_out = _get_gridfs_bucket().open_download_stream(gridfs_file_id)
    return grid_out.read(), workbook.get("filename") or "extracted_estimates.xlsx"
