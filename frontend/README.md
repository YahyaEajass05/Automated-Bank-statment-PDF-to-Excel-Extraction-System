# Automated Estimate to Excel Extraction Frontend

Next.js upload interface for sending estimate PDFs, image-heavy PDFs, and financial images to the FastAPI backend and downloading the generated Excel workbook.

## Tech Stack

- Next.js 16 App Router
- React 19
- TypeScript 6
- Tailwind CSS 4
- Fetch API

## Runtime

- Node.js `>=20.9.0`
- npm `>=10.0.0`

## Setup

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local
```

Edit `.env.local` if your backend is not running on port `8000`.

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## Run

```powershell
npm run dev
```

Open:

```text
http://localhost:3000
```

## Quality Checks

```powershell
npm run typecheck
npm run lint
npm run build
```

## Workflow

Main routes:

- `/`: single estimate or bank statement PDF extraction.
- `/batch`: batch PDF extraction.
- `/image-pdfs`: PDFs where invoice content is inside page images, scans, or embedded image attachments.
- `/images`: raw JPG, PNG, TIFF, BMP, or GIF financial image extraction through the configured OCR provider, including Google Vision.
- `/history`: saved batch lookup and workbook recovery.

Workflow:

1. Drag/drop files or choose them with the file picker.
2. Extraction starts automatically.
3. Browser downloads the generated workbook automatically.
4. A manual workbook download remains available after completion.

## Backend Requirement

Start the backend before uploading files:

```powershell
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The frontend uses these backend endpoints:

```text
POST /api/estimates/single
POST /api/estimates/upload
POST /api/estimates/images/single
POST /api/estimates/images/upload
```

For Google OCR image extraction, set the backend `OCR_PROVIDER` to `google_vision` or `auto` and configure Google Cloud Vision credentials in `backend/.env`.
