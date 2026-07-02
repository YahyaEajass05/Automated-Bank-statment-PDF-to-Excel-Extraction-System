# Automated Estimate to Excel Extraction Frontend

Next.js upload interface for accountants to send one or more estimate PDFs to the FastAPI backend and download the generated Excel workbook.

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

1. Drag and drop PDF estimates or choose them with the file picker.
2. Review the selected filenames.
3. Click `Generate Excel`.
4. Wait while the backend processes the batch.
5. Download `extracted_estimates.xlsx`.

## Backend Requirement

Start the backend before uploading files:

```powershell
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The frontend expects the backend endpoint:

```text
POST /api/estimates/upload
```
