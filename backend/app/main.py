from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routes.estimate_routes import router as estimate_router


settings = get_settings()

app = FastAPI(
    title="Automated Estimate to Excel Extraction System",
    description="Upload estimate PDFs or financial images and receive a normalized Excel workbook.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "Content-Disposition",
        "X-Estimate-Uploaded-Files",
        "X-Estimate-Success-Records",
        "X-Estimate-Needs-Review-Records",
        "X-Estimate-Processing-Errors",
        "X-Estimate-Workbook-Name",
        "X-Estimate-Storage-Status",
        "X-Estimate-Batch-Id",
        "X-Estimate-Mongo-Id",
        "X-Estimate-Batch-Duration-Ms",
        "X-Estimate-Storage-Issues",
    ],
)

app.include_router(estimate_router, prefix="/api/estimates", tags=["estimates"])


@app.get("/")
def api_root() -> dict:
    return {
        "status": "ok",
        "service": "Automated Estimate to Excel Extraction System",
        "health": "/health",
        "upload_endpoint": "/api/estimates/upload",
        "image_upload_endpoint": "/api/estimates/images/upload",
        "api_status": "/api/estimates/status",
        "ocr_status": "/api/estimates/ocr/status",
        "docs": "/docs",
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
