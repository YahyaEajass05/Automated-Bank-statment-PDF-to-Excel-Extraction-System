# Automated Estimate to Excel Extraction Backend

FastAPI backend for uploading estimate, quotation, bank statement PDFs, and financial images, extracting structured data, validating totals, and returning an Excel workbook.

<p align="center">
  <img alt="Google Cloud" src="https://img.shields.io/badge/Google%20Cloud-integrated-4285F4?style=for-the-badge&logo=googlecloud&logoColor=white">
  <img alt="Cloud Vision" src="https://img.shields.io/badge/Cloud%20Vision-OCR-4285F4?style=for-the-badge&logo=googlecloud&logoColor=white">
  <img alt="OCR Providers" src="https://img.shields.io/badge/OCR-Google%20Vision%20%7C%20OCR.Space%20%7C%20Tesseract-7C3AED?style=for-the-badge">
</p>

## Tech Stack

- FastAPI and Python
- PyMuPDF for PDF text checks and text extraction
- pdfplumber for table extraction from text-based PDFs
- Google Cloud Vision API for layout-aware image OCR
- OCR.Space API for scanned PDFs and financial image OCR
- Tesseract OCR as a local fallback OCR engine
- Direct image OCR for invoice screenshots placed on PDF pages or attached as embedded image files
- XlsxWriter for Excel workbook generation
- OpenPyXL included for future Excel template editing

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` for your local settings. `TESSERACT_CMD` is optional when the `tesseract` executable is already on your system `PATH`.

```env
FRONTEND_ORIGIN=http://localhost:3000
MAX_UPLOAD_FILES=25
MAX_UPLOAD_FILE_MB=25
MAX_UPLOAD_BATCH_MB=150
PDF_TEXT_SAMPLE_PAGES=3
PDF_MIN_SELECTABLE_TEXT_CHARS=80
PDF_MIN_TEXT_CHARS_PER_PAGE=20
PDF_MIN_TEXT_QUALITY_SCORE=45
PDF_TABLE_EXTRACTION_MAX_PAGES=0
PDF_ENABLE_IMAGE_OCR_FALLBACK=true
PDF_IMAGE_OCR_MIN_COVERAGE=0.20
PDF_IMAGE_OCR_MIN_DIMENSION_PX=600
PDF_IMAGE_OCR_MAX_IMAGES=50
PDF_IMAGE_OCR_MAX_WORKERS=3
VALIDATION_AMOUNT_ABS_TOLERANCE=0.02
VALIDATION_AMOUNT_RELATIVE_TOLERANCE=0.005
VALIDATION_REQUIRE_LINE_ITEMS=true
VALIDATION_ALLOW_NEGATIVE_DISCOUNT=false
OCR_PROVIDER=auto
OCR_SPACE_API_KEY=your-ocr-space-api-key
OCR_SPACE_ENDPOINT=https://api.ocr.space/parse/image
OCR_SPACE_LANGUAGE=eng
OCR_SPACE_ENGINE=2
OCR_SPACE_SCALE=true
OCR_SPACE_DETECT_ORIENTATION=true
OCR_SPACE_IS_TABLE=true
OCR_SPACE_TIMEOUT_SECONDS=120
OCR_SPACE_MAX_FILE_MB=5
OCR_SPACE_RETRY_COUNT=2
GOOGLE_CLOUD_VISION_CREDENTIALS_FILE=
GOOGLE_CLOUD_VISION_TIMEOUT_SECONDS=120
GOOGLE_CLOUD_VISION_MAX_IMAGE_MB=20
GOOGLE_CLOUD_VISION_BATCH_SIZE=8
TESSERACT_CMD=
TESSERACT_LANG=eng
OCR_DPI=300
OCR_MIN_CONFIDENCE=60
OCR_MIN_TEXT_CHARS=40
OCR_RUN_SECONDARY_ON_LOW_QUALITY=true
OCR_AUTO_LOCAL_ABOVE_PAGES=4
OCR_AUTO_LOCAL_ABOVE_MB=4
OCR_TIMEOUT_SECONDS=120
OCR_TESSERACT_OEM=1
OCR_TESSERACT_PSM=6
OCR_PREPROCESS_THRESHOLD=false
MONGODB_URI=
MONGODB_DATABASE=estimates_automation
MONGODB_BATCHES_COLLECTION=extraction_batches
MONGODB_GRIDFS_BUCKET=extracted_workbooks
MONGODB_TIMEOUT_MS=3000
```

On Windows, if Tesseract is not on `PATH`, set the full executable path:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

## Run

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Health check:

```text
GET http://localhost:8000/health
```

API discovery:

```text
GET http://localhost:8000/
GET http://localhost:8000/api/estimates
GET http://localhost:8000/api/estimates/status
```

OCR configuration check:

```text
GET http://localhost:8000/api/estimates/ocr/status
```

This endpoint returns OCR readiness information for Google Vision, OCR.Space, and Tesseract without exposing API keys or credential contents.

MongoDB configuration check:

```text
GET http://localhost:8000/api/estimates/db/status
```

Saved extraction history:

```text
GET http://localhost:8000/api/estimates/history
GET http://localhost:8000/api/estimates/history/{batch_id}
GET http://localhost:8000/api/estimates/history/{batch_id}/workbook
```

## API

### Upload estimates

```text
POST /api/estimates/upload
Content-Type: multipart/form-data
Field: files
Optional field: ocr_provider=auto|google_vision|ocr_space|tesseract
Optional field: force_ocr=true|false
```

Accepts one or more PDF files. Returns:

```text
Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
Filename: extracted_estimates.xlsx
```

For a single PDF:

```text
POST /api/estimates/single
Content-Type: multipart/form-data
Field: file
Optional field: ocr_provider=auto|google_vision|ocr_space|tesseract
Optional field: force_ocr=true|false
```

The endpoint validates filename, content type, PDF signature, per-file size, batch size, page count, encryption status, and PDF readability before extraction. Synchronous PDF/OCR work is executed through FastAPI's threadpool so the API event loop stays responsive during long OCR batches.

When a non-auto `ocr_provider` is supplied for a PDF upload, the backend treats the request as an explicit OCR workflow. It still evaluates selectable text, tries the selected OCR provider against image candidates, and falls back to rendered-page OCR only when needed. This is the backend contract for a frontend popup that lets the user choose `google_vision` or `ocr_space` before continuing.

### Upload financial images

```text
POST /api/estimates/images/upload
Content-Type: multipart/form-data
Field: files
Optional field: ocr_provider=auto|google_vision|ocr_space|tesseract
```

For a single image:

```text
POST /api/estimates/images/single
Content-Type: multipart/form-data
Field: file
Optional field: ocr_provider=auto|google_vision|ocr_space|tesseract
```

Accepts JPG, JPEG, PNG, TIF, TIFF, BMP, and GIF invoice or financial document images. The backend validates file metadata, size limits, and real image readability with Pillow, sends the image through the configured OCR provider, maps the parsed text into the same financial document model, and returns an Excel workbook.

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
- `X-Estimate-OCR-Provider`
- `X-Estimate-Force-OCR` for PDF uploads

The workbook contains only the relevant sheets for the processed documents:

1. `Summary`
2. `Bank Statements` when bank statement rows are extracted.
3. `Extracted Estimates` when estimate or quotation rows are extracted.
4. `Statement Review` or `Needs Review` when records require review.
5. `Processing Errors` only when one or more PDFs fail processing.

Estimate sheets include estimate-specific fields and calculated check columns for line totals and grand totals. Bank statement sheets use compact statement-specific columns such as account number, statement holder, branch, balances, transaction date, particulars, payments/debits, receipts/credits, and running balance. Optional statement columns such as reference, bank name, and statement period are omitted when they are blank for the whole export.
Bank and finance fields are included when present: bank name, branch, account name, account number, SWIFT/BIC, IBAN, routing/IFSC/sort code, and payment or repayment terms.
Bank statement fields are also written when detected: statement period start and end, opening balance, closing balance, total debits, total credits, transaction date, transaction reference, debit, credit, and running balance.

## Processing Flow

### PDF flow

1. Validate that every upload is a PDF.
2. Enforce configured upload limits.
3. Save each file with a UUID-based temporary filename.
4. Verify the saved file has a valid PDF signature.
5. Use PyMuPDF to validate that the PDF opens, has pages, and is not encrypted.
6. Analyze selectable text quality, page image coverage, embedded image attachments, and OCR-suitable image candidates.
7. For high-quality text PDFs, extract sorted text with PyMuPDF and tables with pdfplumber.
8. Assign one backend batch ID for the whole request.
9. For scanned, image-based, poor-quality text, or failed text extraction, run Google Vision, OCR.Space, or local Tesseract based on provider configuration and fallback quality.
10. If a selectable-text PDF still produces weak records and has meaningful image content, OCR rendered pages and direct embedded/page images, then keep the strongest structured result.
11. Normalize the extracted data into one document structure per successfully processed PDF.
12. Detect estimate-style documents versus bank statements, then validate required fields, calculations, duplicate rows, and duplicate estimate numbers across the batch.
13. Preserve per-file failures in the Processing Errors sheet instead of stopping the whole batch.
14. Generate one Excel workbook using XlsxWriter, including the batch ID and processing duration in the Summary sheet.
15. If MongoDB is configured, save the extraction batch document and workbook binary.
16. Remove temporary uploads and remove the generated workbook after the response is sent.

### Image flow

1. Validate that every upload is a supported image type.
2. Enforce configured upload limits.
3. Save each image with a UUID-based temporary filename.
4. Verify that Pillow can open and validate the saved image.
5. Send the image through Google Vision, OCR.Space, or Tesseract based on `OCR_PROVIDER`.
6. Normalize OCR text into the same estimate, invoice, and bank statement data structure used by PDF extraction.
7. Validate required fields, line items, totals, and duplicate document numbers.
8. Generate the same Excel workbook format, including per-file processing errors.
9. If MongoDB is configured, save the extraction batch document and workbook binary.
10. Remove temporary uploads and remove the generated workbook after the response is sent.

## MongoDB Persistence

Set `MONGODB_URI` in `backend/.env` to enable persistence. The upload endpoint will keep returning the Excel workbook even if MongoDB is not configured or is temporarily unavailable.

When configured, the backend stores:

- One document per upload batch in `MONGODB_BATCHES_COLLECTION`.
- Stable backend `batch_id`, Mongo `_id`, processing timestamps, duration, and source filenames.
- Extracted estimate records, validation issues, processing errors, source filenames, counts, and workbook metadata.
- The generated `.xlsx` workbook in GridFS using `MONGODB_GRIDFS_BUCKET`.

For local MongoDB:

```env
MONGODB_URI=mongodb://localhost:27017
```

For MongoDB Atlas, use your Atlas connection string in `MONGODB_URI`.

## PDF Extraction Settings

The PDF service is responsible for deciding whether to use text extraction or OCR. It now performs PDF validation, metadata extraction, text quality scoring, scanned-PDF detection, sorted PyMuPDF text extraction, and safer pdfplumber table extraction with a text-based fallback strategy.

Useful PDF settings:

- `PDF_TEXT_SAMPLE_PAGES`: number of pages sampled before choosing text extraction or OCR.
- `PDF_MIN_SELECTABLE_TEXT_CHARS`: minimum selectable text characters required before text extraction is trusted.
- `PDF_MIN_TEXT_CHARS_PER_PAGE`: per-page text threshold used with the global minimum.
- `PDF_MIN_TEXT_QUALITY_SCORE`: quality score required for text extraction. Lower scores route to OCR.
- `PDF_TABLE_EXTRACTION_MAX_PAGES`: maximum pages to scan for tables. Use `0` for all pages.
- `PDF_ENABLE_IMAGE_OCR_FALLBACK`: enables rendered-page and direct embedded-image OCR for image-heavy PDFs.
- `PDF_IMAGE_OCR_MIN_COVERAGE`: minimum visible page area ratio before a page image is treated as OCR-worthy.
- `PDF_IMAGE_OCR_MIN_DIMENSION_PX`: minimum image dimensions for direct page-image OCR.
- `PDF_IMAGE_OCR_MAX_IMAGES`: cap for embedded/page images OCRed from one PDF. The default supports long image PDFs up to 50 OCR-suitable page images.
- `PDF_IMAGE_OCR_MAX_WORKERS`: maximum extracted PDF images OCRed concurrently for non-batched providers such as OCR.Space or Tesseract. Google Vision image-PDF extraction uses `GOOGLE_CLOUD_VISION_BATCH_SIZE`.

Per-request OCR selection:

- Use multipart `ocr_provider=google_vision` when the uploaded PDF contains invoice screenshots or image-heavy pages and Google Cloud Vision should be tried first.
- Use `ocr_provider=ocr_space` when OCR.Space should be tried first.
- Use `force_ocr=true` to force OCR candidates even when the PDF contains selectable text.
- Use `ocr_provider=auto` for normal backend routing without forcing extra OCR candidates.
- Accepted aliases include `google`, `google_cloud`, `cloud_vision`, `vision`, `ocr.space`, `ocrspace`, and `ocr-space`.

When a non-auto OCR provider is selected and the PDF has OCR-suitable embedded/page images, the backend tries direct image OCR first. If that produces useful structured data, rendered full-page OCR is skipped to avoid duplicate cloud OCR calls. Rendered OCR remains as a fallback for weak direct-image results or PDFs without usable image candidates.

## Google Cloud Vision

Google Cloud Vision can be used as the primary OCR provider for image uploads, scanned PDFs, image-heavy PDFs, and PDF image attachments.

Recommended local settings:

```env
OCR_PROVIDER=google_vision
GOOGLE_CLOUD_VISION_CREDENTIALS_FILE=google-vision-key.json
GOOGLE_CLOUD_VISION_TIMEOUT_SECONDS=120
GOOGLE_CLOUD_VISION_MAX_IMAGE_MB=20
GOOGLE_CLOUD_VISION_BATCH_SIZE=8
```

`GOOGLE_CLOUD_VISION_CREDENTIALS_FILE` is resolved relative to the `backend/` directory when it is not an absolute path. If the variable is empty, `backend/google-vision-key.json` is auto-detected when present. You can also use Google Application Default Credentials with `GOOGLE_APPLICATION_CREDENTIALS`.

Google Vision output is reconstructed from word bounding boxes before mapping. This preserves invoice-like columns for item description, quantity, unit price, line total, subtotal, and grand total, reducing blank Excel fields when raw OCR text collapses table spacing. For extracted image-PDF page images, Google Vision requests are batched by `GOOGLE_CLOUD_VISION_BATCH_SIZE` to reduce network round trips on long documents. In `auto` mode, Google Vision is prioritized for image uploads and OCR-friendly image PDF content, while OCR.Space and Tesseract remain available as fallback providers.

Do not commit service-account JSON files. Local Google credential filenames are ignored by `.gitignore`.

## OCR.Space

OCR.Space can be used as a cloud OCR provider for small scanned and image-based PDFs. The backend sends PDFs to the official POST endpoint using a multipart `file` upload and sends the API key in the request header.

Recommended OCR.Space defaults for estimates and quotations:

- `OCR_SPACE_ENGINE=2`: balanced accuracy and speed.
- `OCR_SPACE_SCALE=true`: improves lower-resolution scans.
- `OCR_SPACE_DETECT_ORIENTATION=true`: lets OCR.Space rotate pages when needed.
- `OCR_SPACE_IS_TABLE=true`: keeps invoice and estimate table-like text more structured.

The API key must stay in `backend/.env`; do not hardcode it into source files.

OCR.Space plan limits depend on your account tier. If the API rejects a PDF because of file size, page count, quota, or timeout, the backend automatically falls back to Tesseract when it is configured.

Useful OCR.Space settings:

- `OCR_SPACE_MAX_FILE_MB`: local guardrail before sending a file to OCR.Space. Larger files fall back to Tesseract.
- `OCR_SPACE_RETRY_COUNT`: retry count for transient API failures such as 429 or 5xx responses.
- `OCR_PROVIDER`: use `auto`, `google_vision`, `ocr_space`, or `tesseract`. `auto` chooses between configured providers based on file size, page count, provider readiness, and OCR quality.
- `OCR_MIN_TEXT_CHARS`: minimum useful OCR text length before the second provider may be tried.
- `OCR_RUN_SECONDARY_ON_LOW_QUALITY`: when enabled, the backend tries the second OCR provider if the first result is too short, has no numbers, or has low confidence.
- `OCR_AUTO_LOCAL_ABOVE_PAGES`: in `auto` mode, PDFs above this page count start with Tesseract for speed and to avoid API limits.
- `OCR_AUTO_LOCAL_ABOVE_MB`: in `auto` mode, PDFs above this size start with Tesseract.

## Tesseract OCR

Install the Tesseract OCR engine and the language traineddata you need. English uses `eng`. Tesseract is used as a fallback if OCR.Space is unavailable, fails, or is not configured.

Recommended Windows installer: UB Mannheim Tesseract builds.

Common Windows path:

```text
C:\Program Files\Tesseract-OCR\tesseract.exe
```

If neither OCR.Space nor Tesseract is available, scanned PDFs are written to the Processing Errors sheet with a clear configuration message. Text-based PDFs continue to work without OCR.

Useful OCR settings:

- `TESSERACT_LANG`: OCR language code, for example `eng`.
- `OCR_DPI`: render resolution used before OCR. Higher values can improve OCR quality but increase processing time.
- `OCR_MIN_CONFIDENCE`: OCR records below this average confidence are marked for review.
- `OCR_TIMEOUT_SECONDS`: per-page timeout for Tesseract calls.
- `OCR_TESSERACT_OEM`: Tesseract OCR engine mode.
- `OCR_TESSERACT_PSM`: Tesseract page segmentation mode.
- `OCR_PREPROCESS_THRESHOLD`: enables aggressive black/white thresholding for difficult scans.

## Validation

Records are marked `needs_review` when:

- Estimate number, estimate date, supplier name, or grand total is missing on estimate-style documents.
- Account number or bank name is missing on bank statement documents.
- Estimate date is not in a recognized date format.
- Currency is present but is not a valid 3-letter currency code.
- No line items or statement transaction rows are extracted.
- Quantity is missing, zero, negative, or invalid where a price was extracted.
- Unit price, line total, subtotal, tax, discount, or grand total contains an invalid negative value.
- `quantity x unit price` does not match the extracted line total.
- The sum of line totals does not match subtotal.
- `subtotal + tax - discount` does not match grand total.
- Bank statement closing balance does not match `opening balance + total credits - total debits`.
- Duplicate line items or statement transactions are detected inside a document.
- The same estimate number appears across multiple uploaded PDFs.

One failed PDF does not stop the batch. It is recorded in Processing Errors and the remaining PDFs continue.

Validation uses Decimal-based amount calculations instead of binary floating point. The validator stores a `validation_summary` object on each normalized estimate for backend diagnostics while preserving the Excel-facing `issues` and `status` fields.

Useful validation settings:

- `VALIDATION_AMOUNT_ABS_TOLERANCE`: allowed absolute currency difference.
- `VALIDATION_AMOUNT_RELATIVE_TOLERANCE`: allowed relative currency difference for larger totals.
- `VALIDATION_REQUIRE_LINE_ITEMS`: when true, estimates without line items are marked for review.
- `VALIDATION_ALLOW_NEGATIVE_DISCOUNT`: when false, negative discount values are marked for review.

## Extraction Mapping

The mapper normalizes text-based and OCR output into one estimate structure. It supports:

- Common estimate, quotation, quote, reference, date, supplier, customer, subtotal, VAT/tax, discount, and total labels.
- Bank and finance estimate labels such as proposal, application, facility, loan estimate, sanction, offer letter, borrower, applicant, lender, principal amount, loan amount, facility amount, processing fees, bank charges, repayment terms, and payment terms.
- Bank payment details such as beneficiary bank, branch, account name, account number, SWIFT/BIC, IBAN, routing number, IFSC, sort code, BSB, and ABA.
- Bank statement labels such as account statement, statement period, opening balance, closing balance, total debits, total credits, withdrawals, deposits, paid out, paid in, transaction date, reference, debit, credit, and running balance.
- Multi-line blocks such as `Bill To` and `From`.
- US and European number formats such as `1,234.56` and `1.234,56`.
- Header-based item tables and simple headerless item rows.
- Layout-aware Google Vision OCR table rows reconstructed from word coordinates.
- Derived quantity, unit price, line total, subtotal, and grand total values when OCR provides enough related values but misses one column.
- Header-based bank statement transaction tables with date, description, reference, debit, credit, and balance columns.
- Text fallback item rows such as `Design Work 3 40.00 120.00`.
- Deduplication of repeated line items and issue messages.

Extraction is source-grounded: supplier names, customer names, transaction descriptions, references, dates, account details, and source amounts are taken from the uploaded PDF text or PDF tables. The mapper may normalize dates and numbers for Excel, calculate validation/check columns, and derive related amount fields from extracted line values, but it must not invent business names, transaction descriptions, references, or account details that are not present in the source PDF.

## Limitations

The text-based and OCR extraction uses starter regex and table mapping logic for common estimate layouts. OCR quality depends on scan quality, language data, page orientation, and the installed Tesseract engine. The architecture is modular so future improvements can be made in `app/services/extraction_mapper.py` and `app/services/ocr_service.py` without changing the upload API or Excel output layer.
