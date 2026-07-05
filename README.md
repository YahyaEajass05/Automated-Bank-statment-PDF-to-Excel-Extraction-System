# Automated Financial Document to Excel Extraction System

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-backend-009688?style=for-the-badge&logo=fastapi&logoColor=white">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-16-000000?style=for-the-badge&logo=nextdotjs&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=111111">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-6-3178C6?style=for-the-badge&logo=typescript&logoColor=white">
  <img alt="Google Cloud" src="https://img.shields.io/badge/Google%20Cloud-integrated-4285F4?style=for-the-badge&logo=googlecloud&logoColor=white">
</p>

<p align="center">
  <img alt="Cloud Vision" src="https://img.shields.io/badge/Cloud%20Vision-OCR-4285F4?style=for-the-badge&logo=googlecloud&logoColor=white">
  <img alt="OCR" src="https://img.shields.io/badge/OCR-Google%20Vision%20%7C%20Tesseract%20%7C%20OCR.Space-7C3AED?style=for-the-badge">
  <img alt="Excel" src="https://img.shields.io/badge/Excel-XLSX-217346?style=for-the-badge&logo=microsoftexcel&logoColor=white">
  <img alt="MongoDB" src="https://img.shields.io/badge/MongoDB-optional-47A248?style=for-the-badge&logo=mongodb&logoColor=white">
  <img alt="Status" src="https://img.shields.io/badge/status-active%20development-0F766E?style=for-the-badge">
  <img alt="License" src="https://img.shields.io/badge/license-not%20specified-lightgrey?style=for-the-badge">
</p>

Full-stack document automation platform for converting bank statements, invoices, estimates, quotations, scanned PDFs, image-heavy PDFs, and raw financial images into clean Excel workbooks. The system combines PDF text extraction, table extraction, Google Cloud Vision OCR, OCR fallback routing, source-grounded mapping, validation checks, workbook generation, and optional MongoDB/GridFS history.

## Table of Contents

- [Highlights](#highlights)
- [Supported Inputs](#supported-inputs)
- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [Project Structure](#project-structure)
- [Tech Stack](#tech-stack)
- [Application Pages](#application-pages)
- [Backend API](#backend-api)
- [Workbook Output](#workbook-output)
- [Extraction Behavior](#extraction-behavior)
- [Source-Grounded Extraction](#source-grounded-extraction)
- [Validation Rules](#validation-rules)
- [MongoDB Persistence](#mongodb-persistence)
- [OCR Support](#ocr-support)
- [Local Setup](#local-setup)
- [Environment Variables](#environment-variables)
- [Quality Checks](#quality-checks)
- [Deployment Notes](#deployment-notes)
- [Known Limitations](#known-limitations)

## Highlights

| Capability | Details |
| --- | --- |
| PDF to Excel | Single and batch extraction for estimates, invoices, quotations, finance PDFs, and bank statements. |
| Image PDF OCR | Handles scanned PDFs, invoice screenshots placed on PDF pages, and image files embedded as PDF attachments. |
| Raw image OCR | Dedicated image workflow for JPG, PNG, TIFF, BMP, and GIF financial documents. |
| Google Cloud Vision OCR | Uses Cloud Vision document text detection for scanned PDFs, image PDFs, embedded PDF images, and direct financial image uploads. |
| Bank statements | Extracts transaction rows, debit/payment, credit/receipt, running balance, opening balance, closing balance, total debits, and total credits. |
| Estimate-style documents | Extracts line items, quantities, prices, tax, discounts, charges, subtotals, and grand totals. |
| OCR routing | Supports Google Cloud Vision, OCR.Space cloud OCR, and local Tesseract fallback with quality-based provider selection. |
| Layout-aware OCR | Rebuilds Google Vision word coordinates into table-like rows before mapping image invoices to Excel. |
| Candidate scoring | Compares selectable text, rendered-page OCR, and embedded-image OCR before keeping the strongest result. |
| Excel output | Generates dynamic workbook sheets for successful records, review records, bank statements, and processing errors. |
| Persistence | Stores batch metadata and workbook binaries in MongoDB/GridFS when configured. |
| Validation | Flags missing required fields, duplicate rows, amount mismatches, and bank statement balance inconsistencies. |

## Supported Inputs

| Input type | Frontend page | Backend endpoint | Notes |
| --- | --- | --- | --- |
| Single PDF | `/` | `POST /api/estimates/single` | Best for one text-based or scanned document. |
| Batch PDFs | `/batch` | `POST /api/estimates/upload` | Produces one consolidated workbook. |
| Image-heavy PDFs | `/image-pdfs` | `POST /api/estimates/single` or `/upload` | Uses PDF image analysis, rendered OCR, and direct embedded-image OCR. |
| Raw financial images | `/images` | `POST /api/estimates/images/single` or `/images/upload` | Supports JPG, JPEG, PNG, TIFF, BMP, and GIF. |
| Saved batches | `/history` | `GET /api/estimates/history` | Requires MongoDB configuration. |

## Architecture

```text
Browser / Next.js
  |
  | multipart upload
  v
FastAPI routes
  |
  +--> pdf_service.py
  |      - PDF validation
  |      - selectable text scoring
  |      - image coverage and embedded attachment analysis
  |      - pdfplumber table extraction
  |
  +--> ocr_service.py
  |      - Google Cloud Vision API
  |      - OCR.Space API
  |      - local Tesseract OCR
  |      - rendered-page OCR
  |      - direct PDF page-image and embedded-image OCR
  |
  +--> extraction_mapper.py
  |      - source-grounded field extraction
  |      - line item and statement transaction mapping
  |
  +--> validation_service.py
  |      - required-field checks
  |      - amount and balance consistency checks
  |
  +--> excel_service.py
  |      - dynamic XLSX workbook generation
  |
  +--> mongodb_service.py
         - optional batch metadata persistence
         - optional workbook storage in GridFS
```

## Quick Start

Run the backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run the frontend in a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
npm run dev
```

Open the app:

```text
http://localhost:3000
```

## Project Structure

```text
.
|-- backend/
|   |-- app/
|   |   |-- routes/
|   |   |   `-- estimate_routes.py
|   |   |-- schemas/
|   |   |   `-- estimate_schema.py
|   |   |-- services/
|   |   |   |-- excel_service.py
|   |   |   |-- extraction_mapper.py
|   |   |   |-- mongodb_service.py
|   |   |   |-- ocr_service.py
|   |   |   |-- pdf_service.py
|   |   |   `-- validation_service.py
|   |   |-- utils/
|   |   |   `-- file_utils.py
|   |   |-- config.py
|   |   `-- main.py
|   |-- uploads/
|   |-- outputs/
|   |-- .env.example
|   |-- requirements.txt
|   `-- README.md
|-- frontend/
|   |-- app/
|   |   |-- batch/
|   |   |-- components/
|   |   |   `-- AppNavbar.tsx
|   |   |-- history/
|   |   |-- image-pdfs/
|   |   |-- images/
|   |   |-- globals.css
|   |   |-- layout.tsx
|   |   `-- page.tsx
|   |-- lib/
|   |   `-- api.ts
|   |-- .env.example
|   |-- package.json
|   `-- README.md
|-- .gitignore
`-- README.md
```

## Tech Stack

### Backend

- Python
- FastAPI
- Uvicorn
- PyMuPDF for PDF validation and selectable text extraction
- pdfplumber for PDF table extraction
- Google Cloud Vision API for image OCR
- OCR.Space API for cloud OCR
- Tesseract OCR for local OCR fallback
- XlsxWriter for workbook generation
- OpenPyXL for workbook verification/support
- MongoDB and GridFS for history and workbook storage

### Frontend

- Next.js 16 App Router
- React 19
- TypeScript 6
- Tailwind CSS 4
- Fetch API

## Application Pages

### Single Extraction

URL:

```text
http://localhost:3000
```

Behavior:

1. Drag/drop one PDF or choose one PDF.
2. Extraction starts automatically.
3. Backend returns the generated Excel workbook.
4. Browser downloads the workbook automatically.
5. A fallback manual download link remains visible after completion.

### Batch Extraction

URL:

```text
http://localhost:3000/batch
```

Behavior:

1. Drag/drop multiple PDFs or choose multiple PDFs.
2. Batch extraction starts automatically.
3. Backend validates and processes each PDF independently.
4. One combined workbook is generated.
5. Browser downloads the workbook automatically.
6. MongoDB history refreshes when persistence is available.

### Image PDF Extraction

URL:

```text
http://localhost:3000/image-pdfs
```

Behavior:

1. Drag/drop one or more PDFs that contain invoice images, scans, or embedded image attachments.
2. Extraction starts automatically.
3. Backend evaluates selectable text, rendered-page OCR, and direct embedded-image OCR.
4. Browser downloads the generated workbook automatically.
5. Batch ID lookup can recover the saved workbook when MongoDB persistence is available.

### Raw Image Extraction

URL:

```text
http://localhost:3000/images
```

Behavior:

1. Drag/drop invoice or financial images such as JPG, PNG, TIFF, BMP, or GIF.
2. OCR extraction starts automatically.
3. Browser downloads the generated workbook automatically.

### Extraction History

URL:

```text
http://localhost:3000/history
```

Behavior:

1. Loads recent saved extraction batches from MongoDB.
2. Shows file counts, row counts, success/review/error counts, duration, workbook size, and source PDFs.
3. Supports batch ID or Mongo ID lookup.
4. Shows extracted record previews.
5. Downloads saved workbooks from GridFS.

## Backend API

Base URL:

```text
http://localhost:8000
```

Main endpoints:

```text
GET  /health
GET  /api/estimates/status
GET  /api/estimates/ocr/status
GET  /api/estimates/db/status
POST /api/estimates/single
POST /api/estimates/upload
POST /api/estimates/images/single
POST /api/estimates/images/upload
GET  /api/estimates/history
GET  /api/estimates/history/{batch_id}
GET  /api/estimates/history/{batch_id}/workbook
```

### Single Upload

```text
POST /api/estimates/single
Content-Type: multipart/form-data
Field: file
```

Accepts one PDF and returns an Excel workbook.

### Batch Upload

```text
POST /api/estimates/upload
Content-Type: multipart/form-data
Field: files
```

Accepts one or more PDFs and returns one combined Excel workbook.

The `/image-pdfs` frontend page uses the same PDF endpoints. The backend decides when to use selectable text, rendered-page OCR, or direct embedded-image OCR.

Useful response headers:

- `X-Estimate-Uploaded-Files`
- `X-Estimate-Success-Records`
- `X-Estimate-Needs-Review-Records`
- `X-Estimate-Processing-Errors`
- `X-Estimate-Workbook-Name`
- `X-Estimate-Storage-Status`
- `X-Estimate-Batch-Id`
- `X-Estimate-Mongo-Id`
- `X-Estimate-Batch-Duration-Ms`
- `X-Estimate-Storage-Issues`

## Workbook Output

The workbook is generated dynamically based on extracted document types.

### Bank Statement Sheet

The `Bank Statements` sheet includes statement-specific columns such as:

- Record ID
- Source PDF Filename
- Account Number
- Statement Holder
- Branch Name
- Currency
- Opening Balance
- Transaction Number
- Transaction Date
- Particulars
- Payments/Debit
- Receipts/Credit
- Balance
- Closing Balance
- Total Debits
- Total Credits
- Extraction Method
- Status
- Issue Count

Optional statement columns such as bank name, reference, and statement period are omitted when blank for the whole export.

### Estimate Sheet

The `Extracted Estimates` sheet includes estimate-specific columns such as:

- Estimate Number
- Estimate Date
- Supplier/Company Name
- Customer/Client Name
- Bank and account details when present
- Currency
- Item Description
- Quantity
- Unit Price
- Line Total
- Subtotal
- Tax/VAT
- Discount
- Additional Charges
- Grand Total
- Calculated check columns
- Status and validation issues

### Review and Error Sheets

- `Statement Review` appears when bank statement records need review.
- `Needs Review` appears when estimate records need review.
- `Processing Errors` appears only when at least one PDF fails processing.

## Extraction Behavior

The backend performs the following pipeline:

1. Validate upload metadata and file size limits.
2. Save each upload temporarily with a UUID filename.
3. Verify PDF signature.
4. Validate page count and encryption status with PyMuPDF.
5. Analyze selectable text quality, page image coverage, and embedded image attachments.
6. Use PyMuPDF and pdfplumber for strong text-based PDFs.
7. Use Google Vision, OCR.Space, or Tesseract for scanned, low-quality, or image-heavy PDFs.
8. When a selectable-text PDF still produces weak records, OCR the rendered page and OCR large embedded/page images, then keep the strongest structured result.
9. Detect document type: bank statement, estimate, quotation, or finance estimate.
10. Map extracted text and tables into a normalized record structure.
11. Validate required fields, row quality, totals, duplicate rows, and balance checks.
12. Generate a dynamic Excel workbook.
13. Save batch metadata and workbook to MongoDB/GridFS when configured.
14. Return the workbook to the frontend.
15. Clean temporary upload/output files after the response.

## Source-Grounded Extraction

The extractor is designed to use only words and values present in the uploaded PDF text or tables.

Allowed normalization:

- Clean whitespace.
- Normalize dates and numeric values for Excel.
- Parse debit/credit direction from statement running balance movement.
- Calculate validation/check columns.

Not allowed:

- Inventing company names.
- Inventing account details.
- Inventing transaction descriptions.
- Inventing references.
- Inventing missing business fields that are not present in the source PDF.

## Validation Rules

Records are marked `needs_review` when validation issues are found.

Examples:

- Missing account number on a bank statement.
- Missing estimate number, estimate date, supplier, or grand total on an estimate.
- No line items or no statement transaction rows extracted.
- Invalid currency code.
- Negative totals where not allowed.
- Line total mismatch.
- Grand total mismatch.
- Bank statement closing balance mismatch:

```text
opening balance + total credits - total debits = closing balance
```

- Duplicate estimate line items or statement transactions.
- Duplicate estimate numbers across uploaded estimate PDFs.

## MongoDB Persistence

MongoDB is optional but recommended.

When `MONGODB_URI` is configured, the backend stores:

- Batch ID
- MongoDB `_id`
- Uploaded filenames
- Processing timestamps
- Duration
- Counts
- Extracted records
- Processing errors
- Workbook metadata
- Workbook binary in GridFS

Default MongoDB settings:

```env
MONGODB_DATABASE=estimates_automation
MONGODB_BATCHES_COLLECTION=extraction_batches
MONGODB_GRIDFS_BUCKET=extracted_workbooks
```

Local MongoDB example:

```env
MONGODB_URI=mongodb://localhost:27017
```

MongoDB Atlas example:

```env
MONGODB_URI=mongodb+srv://<user>:<password>@<cluster>/<database>?retryWrites=true&w=majority
```

Do not commit real MongoDB credentials.

## OCR Support

The backend can process both text-based PDFs and scanned/image-based PDFs.

OCR modes:

```env
OCR_PROVIDER=auto
OCR_PROVIDER=google_vision
OCR_PROVIDER=ocr_space
OCR_PROVIDER=tesseract
```

### Google Cloud Vision

Google Cloud Vision can be used as the primary OCR provider for image uploads, scanned PDFs, and extracted PDF image content.

```env
OCR_PROVIDER=google_vision
GOOGLE_CLOUD_VISION_CREDENTIALS_FILE=google-vision-key.json
GOOGLE_CLOUD_VISION_TIMEOUT_SECONDS=120
GOOGLE_CLOUD_VISION_MAX_IMAGE_MB=20
```

You can also use Google Application Default Credentials by setting `GOOGLE_APPLICATION_CREDENTIALS` outside the app environment.
For local development, `backend/google-vision-key.json` is auto-detected when present and is ignored by git.

Google Vision OCR is post-processed with word bounding boxes so invoice rows keep table spacing. The backend rebuilds table-like rows before mapping, then uses those rows to populate item descriptions, quantities, unit prices, line totals, subtotals, and grand totals more reliably. If `OCR_PROVIDER=auto`, Google Vision is attempted first for image uploads and for OCR-friendly scanned/image PDF content, with fallback providers used when configured.

### OCR.Space

OCR.Space can be used for cloud OCR.

```env
OCR_SPACE_API_KEY=your-ocr-space-api-key
OCR_SPACE_ENDPOINT=https://api.ocr.space/parse/image
OCR_SPACE_LANGUAGE=eng
OCR_SPACE_ENGINE=2
```

### Tesseract

Tesseract is used as a local fallback when configured.

Common Windows path:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

If Tesseract is already available on `PATH`, `TESSERACT_CMD` can be left blank.

## Local Setup

### Requirements

- Python 3.11 or newer recommended
- Node.js `>=20.9.0`
- npm `>=10.0.0`
- MongoDB local or Atlas connection string for history persistence
- Google Cloud Vision service account or Application Default Credentials optional
- Tesseract OCR optional but recommended for scanned PDFs
- OCR.Space API key optional

### 1. Clone Repository

```powershell
git clone https://github.com/YahyaEajass05/Automated-Bank-statment-PDF-to-Excel-Extraction-System.git
cd Automated-Bank-statment-PDF-to-Excel-Extraction-System
```

### 2. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`:

```env
FRONTEND_ORIGIN=http://localhost:3000
MONGODB_URI=mongodb://localhost:27017
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
OCR_PROVIDER=auto
```

Start backend:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend health:

```text
http://localhost:8000/health
http://localhost:8000/api/estimates/status
```

### 3. Frontend Setup

Open a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
```

Edit `frontend/.env.local` if needed:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

Start frontend:

```powershell
npm run dev
```

Open:

```text
http://localhost:3000
```

## Environment Variables

### Backend

| Variable | Purpose |
| --- | --- |
| `FRONTEND_ORIGIN` | Allowed frontend origin for CORS |
| `MAX_UPLOAD_FILES` | Maximum PDFs per batch |
| `MAX_UPLOAD_FILE_MB` | Maximum size per PDF |
| `MAX_UPLOAD_BATCH_MB` | Maximum combined batch size |
| `PDF_TEXT_SAMPLE_PAGES` | Pages sampled for text quality |
| `PDF_MIN_SELECTABLE_TEXT_CHARS` | Minimum text characters for text extraction |
| `PDF_MIN_TEXT_QUALITY_SCORE` | Minimum score before OCR fallback |
| `PDF_TABLE_EXTRACTION_MAX_PAGES` | Maximum pages for table extraction, `0` means all |
| `PDF_ENABLE_IMAGE_OCR_FALLBACK` | Run OCR fallback when PDFs contain meaningful image content |
| `PDF_IMAGE_OCR_MIN_COVERAGE` | Minimum page-area coverage for page images treated as OCR-worthy |
| `PDF_IMAGE_OCR_MIN_DIMENSION_PX` | Minimum width and height for direct embedded/page image OCR |
| `PDF_IMAGE_OCR_MAX_IMAGES` | Maximum embedded/page images to OCR per PDF fallback |
| `VALIDATION_AMOUNT_ABS_TOLERANCE` | Absolute amount tolerance |
| `VALIDATION_AMOUNT_RELATIVE_TOLERANCE` | Relative amount tolerance |
| `VALIDATION_REQUIRE_LINE_ITEMS` | Require extracted rows |
| `OCR_PROVIDER` | `auto`, `google_vision`, `ocr_space`, or `tesseract` |
| `GOOGLE_CLOUD_VISION_CREDENTIALS_FILE` | Optional service-account JSON path relative to `backend/` |
| `GOOGLE_CLOUD_VISION_TIMEOUT_SECONDS` | Google Vision request timeout |
| `GOOGLE_CLOUD_VISION_MAX_IMAGE_MB` | Maximum image size sent to Google Vision |
| `OCR_SPACE_API_KEY` | OCR.Space API key |
| `TESSERACT_CMD` | Local Tesseract executable path |
| `TESSERACT_LANG` | Tesseract language code |
| `OCR_DPI` | Render DPI for OCR |
| `MONGODB_URI` | MongoDB connection URI |
| `MONGODB_DATABASE` | MongoDB database name |
| `MONGODB_BATCHES_COLLECTION` | Batch metadata collection |
| `MONGODB_GRIDFS_BUCKET` | GridFS bucket for workbooks |

### Frontend

| Variable | Purpose |
| --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | FastAPI backend URL |

## Quality Checks

### Backend Syntax Check

```powershell
cd backend
python -m compileall app
```

### Frontend Checks

```powershell
cd frontend
npm run typecheck
npm run lint
npm run build
```

## Git Ignore Policy

The repository intentionally excludes:

- Real `.env` files
- MongoDB credentials
- OCR API keys
- `node_modules`
- Next.js build output
- Python caches
- Runtime uploads
- Generated workbooks
- Local OCR binaries
- Local test PDFs/images
- Log files

Commit only source code, configuration examples, and documentation.

## Deployment Notes

Backend deployment needs:

- Python runtime
- Installed requirements from `backend/requirements.txt`
- Writable upload/output directories
- Environment variables
- Optional Tesseract binary if local OCR is required
- MongoDB URI if history persistence is required

Frontend deployment needs:

- Node.js runtime
- `NEXT_PUBLIC_API_BASE_URL` pointing to the backend
- Production build with:

```powershell
npm run build
npm run start
```

## Known Limitations

- PDF layouts vary widely. The mapper supports common bank statement and estimate layouts, but unusual tables may need mapper enhancements.
- OCR quality depends on scan resolution, rotation, contrast, and language data.
- OCR.Space accuracy and availability depend on network access, API key validity, quota, and provider limits.
- Google Cloud Vision availability depends on Google Cloud credentials, API enablement, quota, and billing configuration.
- Tesseract accuracy depends on the installed executable, trained language data, and local image quality.
- Bank statement debit/credit inference depends on visible running balance movement when columns are not clearly separated.
- Source-grounded extraction intentionally leaves fields blank when the uploaded PDF does not contain the value.

## License

No license file is currently included. Add a license before distributing or publishing for external production use.
