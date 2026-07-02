"use client";

import { ChangeEvent, DragEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  BatchDetail,
  DbStatus,
  ServiceStatus,
  UploadResult,
  downloadSavedWorkbook,
  getBatchDetail,
  getDbStatus,
  getServiceStatus,
  uploadSingleEstimatePdf,
} from "@/lib/api";

type WorkState = "idle" | "processing" | "complete" | "error";
type HealthState = "checking" | "online" | "degraded" | "offline";

function formatFileSize(bytes: number) {
  if (!bytes) {
    return "0 MB";
  }
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function healthState(status?: ServiceStatus, db?: DbStatus): HealthState {
  if (!status || !db) {
    return "checking";
  }
  if (status.status !== "ok") {
    return "offline";
  }
  if (!db.configured || !db.connected || status.ocr?.configured === false) {
    return "degraded";
  }
  return "online";
}

function statusClass(state: HealthState) {
  return {
    checking: "border-slate-200 bg-white text-slate-700",
    online: "border-emerald-200 bg-emerald-50 text-emerald-900",
    degraded: "border-amber-200 bg-amber-50 text-amber-900",
    offline: "border-red-200 bg-red-50 text-red-900",
  }[state];
}

function downloadName(result: UploadResult | null) {
  return result?.workbookName || "extracted_estimates.xlsx";
}

export default function HomePage() {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const activeExtractionRef = useRef(0);
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [state, setState] = useState<WorkState>("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const [downloadUrl, setDownloadUrl] = useState("");
  const [result, setResult] = useState<UploadResult | null>(null);
  const [batchDetail, setBatchDetail] = useState<BatchDetail | null>(null);
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus | undefined>();
  const [dbStatus, setDbStatus] = useState<DbStatus | undefined>();
  const [healthError, setHealthError] = useState("");
  const [lookupBatchId, setLookupBatchId] = useState("");
  const [lookupState, setLookupState] = useState<"idle" | "loading" | "error">("idle");
  const [lookupError, setLookupError] = useState("");

  const currentHealth = healthState(serviceStatus, dbStatus);
  const maxFileMb = serviceStatus?.limits?.max_upload_file_mb;

  const resultCounts = useMemo(
    () => [
      ["Success", result?.successRecords ?? 0],
      ["Needs review", result?.needsReviewRecords ?? 0],
      ["Errors", result?.processingErrors ?? 0],
    ],
    [result],
  );

  useEffect(() => {
    refreshHealth();
    return () => {
      if (downloadUrl) {
        window.URL.revokeObjectURL(downloadUrl);
      }
    };
  }, [downloadUrl]);

  async function refreshHealth() {
    setHealthError("");
    try {
      const [apiStatus, databaseStatus] = await Promise.all([
        getServiceStatus(),
        getDbStatus(),
      ]);
      setServiceStatus(apiStatus);
      setDbStatus(databaseStatus);
    } catch (error) {
      setHealthError(error instanceof Error ? error.message : "Backend status check failed.");
      setServiceStatus(undefined);
      setDbStatus(undefined);
    }
  }

  function clearResult(nextState: WorkState = "idle") {
    if (downloadUrl) {
      window.URL.revokeObjectURL(downloadUrl);
    }
    setDownloadUrl("");
    setResult(null);
    setBatchDetail(null);
    setErrorMessage("");
    setState(nextState);
  }

  function triggerWorkbookDownload(url: string, workbookName: string) {
    const link = document.createElement("a");
    link.href = url;
    link.download = workbookName;
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    link.remove();
  }

  async function startSingleExtraction(nextFile: File) {
    const extractionId = activeExtractionRef.current + 1;
    activeExtractionRef.current = extractionId;

    clearResult("processing");

    try {
      const upload = await uploadSingleEstimatePdf(nextFile);
      if (activeExtractionRef.current !== extractionId) {
        return;
      }

      const url = window.URL.createObjectURL(upload.blob);
      setDownloadUrl(url);
      setResult(upload);
      setLookupBatchId(upload.batchId);

      setState("complete");
      triggerWorkbookDownload(url, upload.workbookName || "extracted_estimates.xlsx");

      if (upload.batchId && upload.storageStatus === "saved") {
        void getBatchDetail(upload.batchId)
          .then((detail) => {
            if (activeExtractionRef.current === extractionId) {
              setBatchDetail(detail);
            }
          })
          .catch(() => {
            // Workbook delivery should not fail because saved-record lookup is unavailable.
          });
      }

      await refreshHealth();
    } catch (error) {
      if (activeExtractionRef.current !== extractionId) {
        return;
      }
      setState("error");
      setErrorMessage(
        error instanceof Error ? error.message : "Single extraction failed.",
      );
    }
  }

  function acceptFile(nextFile: File | undefined) {
    if (!nextFile) {
      return;
    }
    if (nextFile.type && nextFile.type !== "application/pdf") {
      activeExtractionRef.current += 1;
      setErrorMessage("Select a PDF file.");
      setState("error");
      return;
    }
    if (!nextFile.name.toLowerCase().endsWith(".pdf")) {
      activeExtractionRef.current += 1;
      setErrorMessage("Select a file with a .pdf extension.");
      setState("error");
      return;
    }
    setFile(nextFile);
    void startSingleExtraction(nextFile);
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    acceptFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    acceptFile(event.dataTransfer.files?.[0]);
  }

  async function handleLookup() {
    const batchId = lookupBatchId.trim();
    if (!batchId) {
      return;
    }

    setLookupState("loading");
    setLookupError("");
    try {
      const detail = await getBatchDetail(batchId);
      setBatchDetail(detail);
      setLookupState("idle");
    } catch (error) {
      setLookupState("error");
      setLookupError(error instanceof Error ? error.message : "Batch lookup failed.");
    }
  }

  async function handleDownloadSaved() {
    const batchId = (batchDetail?.batch_id || lookupBatchId).trim();
    if (!batchId) {
      return;
    }

    setLookupState("loading");
    setLookupError("");
    try {
      const saved = await downloadSavedWorkbook(batchId);
      if (downloadUrl) {
        window.URL.revokeObjectURL(downloadUrl);
      }
      setDownloadUrl(window.URL.createObjectURL(saved.blob));
      setResult((current) => ({
        ...saved,
        workbookName: batchDetail?.workbook?.filename || saved.workbookName,
        storageStatus: current?.storageStatus || "saved",
        batchId,
        mongoId: current?.mongoId || "",
        durationMs: batchDetail?.duration_ms ?? current?.durationMs ?? null,
        storageIssues: "",
        successRecords: batchDetail?.counts?.success_records ?? current?.successRecords ?? 0,
        needsReviewRecords:
          batchDetail?.counts?.needs_review_records ?? current?.needsReviewRecords ?? 0,
        processingErrors:
          batchDetail?.counts?.processing_errors ?? current?.processingErrors ?? 0,
      }));
      setLookupState("idle");
    } catch (error) {
      setLookupState("error");
      setLookupError(
        error instanceof Error ? error.message : "Saved workbook download failed.",
      );
    }
  }

  return (
    <main className="min-h-screen px-4 py-5 text-slate-900 sm:px-6 lg:px-8">
      <div className="mx-auto grid w-full max-w-7xl gap-5">
        <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="flex items-center gap-3">
              <p className="text-sm font-semibold uppercase tracking-wide text-teal-700">
                Single extraction
              </p>
            </div>
            <h1 className="mt-2 text-3xl font-semibold text-slate-950">
              Estimate and Bank Statement PDF to Excel
            </h1>
          </div>
          <div className="grid gap-3 text-sm sm:grid-cols-3 lg:w-[560px]">
            <div className={`rounded-lg border px-4 py-3 shadow-sm ${statusClass(currentHealth)}`}>
              <p className="text-xs font-semibold uppercase tracking-wide">Backend</p>
              <p className="mt-1 text-lg font-semibold">{currentHealth}</p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                MongoDB
              </p>
              <p className="mt-1 text-lg font-semibold">
                {dbStatus?.connected ? "connected" : "not ready"}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                OCR
              </p>
              <p className="mt-1 text-lg font-semibold">
                {serviceStatus?.ocr?.preferred_provider || "checking"}
              </p>
            </div>
          </div>
        </header>

        {healthError ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
            {healthError}
          </div>
        ) : null}

        <section className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_420px]">
          <div className="grid gap-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-slate-950">
                    Source estimate or bank statement PDF
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    {maxFileMb
                      ? `Maximum file size ${maxFileMb} MB. Statement transactions, balances, bank details, and payment terms are captured when present.`
                      : "PDF file input with estimate and bank statement support."}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={refreshHealth}
                  className="rounded-md border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-teal-700 hover:text-teal-800"
                >
                  Refresh
                </button>
              </div>

              <div
                onDragOver={(event) => {
                  event.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
                className={`mt-5 flex min-h-56 flex-col justify-center rounded-md border-2 border-dashed px-5 py-6 transition ${
                  isDragging ? "border-teal-600 bg-teal-50" : "border-slate-300 bg-slate-50"
                }`}
              >
                <input
                  ref={inputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  className="hidden"
                  onChange={handleInputChange}
                />
                {file ? (
                  <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-center">
                    <div className="min-w-0">
                      <p className="truncate text-base font-semibold text-slate-950">
                        {file.name}
                      </p>
                      <p className="mt-1 text-sm text-slate-500">
                        {formatFileSize(file.size)}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        activeExtractionRef.current += 1;
                        setFile(null);
                        clearResult();
                      }}
                      disabled={state === "processing"}
                      className="rounded-md border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-red-400 hover:text-red-700"
                    >
                      Remove
                    </button>
                  </div>
                ) : (
                  <div className="text-center">
                    <p className="text-base font-semibold text-slate-950">
                      Drop one estimate or bank statement PDF here
                    </p>
                    <p className="mt-2 text-sm text-slate-500">or select from your computer</p>
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  className="mx-auto mt-5 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 shadow-sm transition hover:border-teal-700 hover:text-teal-800"
                >
                  Choose PDF
                </button>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-950">Saved batch</h2>
                  <p className="mt-1 text-sm text-slate-500">MongoDB lookup and workbook recovery.</p>
                </div>
                <button
                  type="button"
                  onClick={handleDownloadSaved}
                  disabled={!batchDetail?.batch_id || lookupState === "loading"}
                  className="rounded-md border border-emerald-700 px-4 py-2 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50 disabled:cursor-not-allowed disabled:border-slate-300 disabled:text-slate-400"
                >
                  Download saved workbook
                </button>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto]">
                <input
                  value={lookupBatchId}
                  onChange={(event) => setLookupBatchId(event.target.value)}
                  placeholder="Batch ID"
                  className="min-h-11 rounded-md border border-slate-300 px-3 text-sm outline-none transition focus:border-teal-700 focus:ring-2 focus:ring-teal-100"
                />
                <button
                  type="button"
                  onClick={handleLookup}
                  disabled={!lookupBatchId.trim() || lookupState === "loading"}
                  className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
                >
                  {lookupState === "loading" ? "Loading" : "Lookup"}
                </button>
              </div>
              {lookupError ? (
                <p className="mt-3 text-sm text-red-700">{lookupError}</p>
              ) : null}
            </div>
          </div>

          <aside className="grid content-start gap-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-950">Extraction</h2>
              <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 px-4 py-3">
                <p className="text-sm font-semibold capitalize text-slate-800">{state}</p>
                <p className="mt-1 text-sm leading-6 text-slate-600">
                  {state === "idle"
                    ? "Drop or choose a PDF to start extraction automatically."
                    : state === "processing"
                      ? `Extracting ${file?.name || "selected PDF"} and preparing the workbook.`
                      : state === "complete"
                        ? "Workbook downloaded automatically."
                        : errorMessage}
                </p>
                {state === "processing" ? (
                  <div className="mt-4 h-2 overflow-hidden rounded-full bg-white">
                    <div className="h-full w-1/2 animate-pulse rounded-full bg-teal-700" />
                  </div>
                ) : null}
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-950">Result</h2>
              <div className="mt-4 grid grid-cols-3 gap-2">
                {resultCounts.map(([label, value]) => (
                  <div key={label} className="rounded-md border border-slate-200 px-3 py-2">
                    <p className="text-xs text-slate-500">{label}</p>
                    <p className="mt-1 text-xl font-semibold text-slate-950">{value}</p>
                  </div>
                ))}
              </div>
              <dl className="mt-4 grid gap-2 text-sm">
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500">Batch ID</dt>
                  <dd className="break-all text-right font-medium text-slate-900">
                    {result?.batchId || batchDetail?.batch_id || "-"}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500">MongoDB</dt>
                  <dd className="font-medium text-slate-900">
                    {result?.storageStatus || (dbStatus?.connected ? "connected" : "-")}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-500">Duration</dt>
                  <dd className="font-medium text-slate-900">
                    {result?.durationMs ?? batchDetail?.duration_ms ?? "-"} ms
                  </dd>
                </div>
              </dl>
              {result?.storageIssues ? (
                <p className="mt-3 text-sm text-amber-700">{result.storageIssues}</p>
              ) : null}
              {downloadUrl ? (
                <a
                  href={downloadUrl}
                  download={downloadName(result)}
                  className="mt-4 inline-flex min-h-12 w-full items-center justify-center rounded-md border border-emerald-700 bg-white px-5 py-3 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50"
                >
                  Download workbook
                </a>
              ) : (
                <p className="mt-4 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
                  No workbook generated yet.
                </p>
              )}
            </div>

            {batchDetail ? (
              <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="text-lg font-semibold text-slate-950">Mongo record</h2>
                <dl className="mt-4 grid gap-2 text-sm">
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500">Files</dt>
                    <dd className="font-medium text-slate-900">
                      {batchDetail.counts?.uploaded_files ?? 0}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500">Rows</dt>
                    <dd className="font-medium text-slate-900">
                      {batchDetail.counts?.line_items ?? 0}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-3">
                    <dt className="text-slate-500">Workbook</dt>
                    <dd className="break-all text-right font-medium text-slate-900">
                      {batchDetail.workbook?.filename || "-"}
                    </dd>
                  </div>
                </dl>
              </div>
            ) : null}
          </aside>
        </section>
      </div>
    </main>
  );
}
