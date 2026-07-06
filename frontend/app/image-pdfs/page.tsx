"use client";

import { ChangeEvent, DragEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  BatchDetail,
  DbStatus,
  OcrUploadProvider,
  ServiceStatus,
  UploadResult,
  downloadSavedWorkbook,
  getBatchDetail,
  getDbStatus,
  getServiceStatus,
  uploadEstimatePdfs,
  uploadSingleEstimatePdf,
} from "@/lib/api";

type WorkState = "idle" | "processing" | "complete" | "error";
type HealthState = "checking" | "online" | "degraded" | "offline";
type PdfOcrProvider = Extract<OcrUploadProvider, "google_vision" | "ocr_space">;

const PDF_OCR_OPTIONS: {
  value: PdfOcrProvider;
  label: string;
  badge: string;
}[] = [
  {
    value: "google_vision",
    label: "Google Vision",
    badge: "Layout OCR",
  },
  {
    value: "ocr_space",
    label: "OCR.Space",
    badge: "Cloud OCR",
  },
];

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
  if (status.ocr?.configured === false || status.limits?.pdf_enable_image_ocr_fallback === false) {
    return "degraded";
  }
  return db.connected ? "online" : "degraded";
}

function statusClass(state: HealthState) {
  return {
    checking: "border-slate-200 bg-white text-slate-700",
    online: "border-emerald-200 bg-emerald-50 text-emerald-900",
    degraded: "border-amber-200 bg-amber-50 text-amber-900",
    offline: "border-red-200 bg-red-50 text-red-900",
  }[state];
}

function uniquePdfFiles(files: File[], maxFiles: number) {
  const seen = new Set<string>();
  return files
    .filter((file) => {
      const key = `${file.name}-${file.size}-${file.lastModified}`;
      if (seen.has(key)) {
        return false;
      }
      if (file.type && file.type !== "application/pdf") {
        return false;
      }
      if (!file.name.toLowerCase().endsWith(".pdf")) {
        return false;
      }
      seen.add(key);
      return true;
    })
    .slice(0, maxFiles);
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

function workbookName(result: UploadResult | null, batchDetail: BatchDetail | null) {
  return (
    result?.workbookName ||
    batchDetail?.workbook?.filename ||
    "extracted_image_pdfs.xlsx"
  );
}

function providerLabel(provider?: string) {
  return (
    {
      google_vision: "Google Vision",
      ocr_space: "OCR.Space",
      auto: "Auto",
      tesseract: "Tesseract",
    }[provider || ""] || "Not selected"
  );
}

function providerReadiness(status: ServiceStatus | undefined, provider: PdfOcrProvider) {
  const configured =
    provider === "google_vision"
      ? status?.ocr?.providers?.google_vision?.configured
      : status?.ocr?.providers?.ocr_space?.configured;

  if (configured === undefined) {
    return "Checking";
  }
  return configured ? "Ready" : "Needs setup";
}

export default function ImagePdfExtractionPage() {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const activeExtractionRef = useRef(0);
  const [files, setFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [state, setState] = useState<WorkState>("idle");
  const [showOcrDialog, setShowOcrDialog] = useState(false);
  const [selectedOcrProvider, setSelectedOcrProvider] =
    useState<PdfOcrProvider>("google_vision");
  const [activeOcrProvider, setActiveOcrProvider] = useState<PdfOcrProvider | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [noticeMessage, setNoticeMessage] = useState("");
  const [downloadUrl, setDownloadUrl] = useState("");
  const [result, setResult] = useState<UploadResult | null>(null);
  const [batchDetail, setBatchDetail] = useState<BatchDetail | null>(null);
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus | undefined>();
  const [dbStatus, setDbStatus] = useState<DbStatus | undefined>();
  const [healthError, setHealthError] = useState("");
  const [lookupBatchId, setLookupBatchId] = useState("");
  const [lookupState, setLookupState] = useState<"idle" | "loading" | "error">("idle");
  const [lookupError, setLookupError] = useState("");

  const totalSize = useMemo(
    () => files.reduce((sum, file) => sum + file.size, 0),
    [files],
  );
  const currentHealth = healthState(serviceStatus, dbStatus);
  const maxFiles = serviceStatus?.limits?.max_upload_files ?? 25;
  const maxFileMb = serviceStatus?.limits?.max_upload_file_mb ?? 25;
  const maxBatchMb = serviceStatus?.limits?.max_upload_batch_mb ?? 150;
  const imageFallbackEnabled = serviceStatus?.limits?.pdf_enable_image_ocr_fallback;
  const ocrProvider = serviceStatus?.ocr?.preferred_provider || "checking";
  const selectedProviderLabel = activeOcrProvider
    ? providerLabel(activeOcrProvider)
    : showOcrDialog
      ? providerLabel(selectedOcrProvider)
      : "Not selected";

  useEffect(() => {
    refreshHealth();
  }, []);

  useEffect(() => {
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

  function resetResult(nextState: WorkState = "idle") {
    if (downloadUrl) {
      window.URL.revokeObjectURL(downloadUrl);
    }
    setDownloadUrl("");
    setResult(null);
    setBatchDetail(null);
    setErrorMessage("");
    setState(nextState);
  }

  async function startImagePdfExtraction(
    nextFiles: File[],
    ocrProviderOverride: PdfOcrProvider,
  ) {
    if (nextFiles.length === 0) {
      return;
    }

    const extractionId = activeExtractionRef.current + 1;
    activeExtractionRef.current = extractionId;
    resetResult("processing");

    try {
      const upload =
        nextFiles.length === 1
          ? await uploadSingleEstimatePdf(nextFiles[0], {
              ocrProvider: ocrProviderOverride,
            })
          : await uploadEstimatePdfs(nextFiles, {
              ocrProvider: ocrProviderOverride,
            });

      if (activeExtractionRef.current !== extractionId) {
        return;
      }

      const url = window.URL.createObjectURL(upload.blob);
      setDownloadUrl(url);
      setResult(upload);
      setLookupBatchId(upload.batchId);
      setState("complete");
      triggerWorkbookDownload(url, upload.workbookName || "extracted_image_pdfs.xlsx");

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
      setErrorMessage(error instanceof Error ? error.message : "Image PDF extraction failed.");
    }
  }

  function addFiles(fileList: FileList | null) {
    if (!fileList || state === "processing") {
      return;
    }

    const incomingFiles = Array.from(fileList);
    const nextFiles = uniquePdfFiles(incomingFiles, maxFiles);
    if (nextFiles.length === 0) {
      activeExtractionRef.current += 1;
      setFiles([]);
      setNoticeMessage("");
      resetResult("error");
      setErrorMessage("Select one or more PDF files.");
      return;
    }

    const ignoredCount = incomingFiles.length - nextFiles.length;
    setFiles(nextFiles);
    setNoticeMessage(
      ignoredCount > 0
        ? `${ignoredCount} unsupported or duplicate file${ignoredCount === 1 ? "" : "s"} ignored.`
        : "",
    );
    setActiveOcrProvider(null);
    resetResult();
    setShowOcrDialog(true);
  }

  function handleInputChange(event: ChangeEvent<HTMLInputElement>) {
    addFiles(event.target.files);
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    addFiles(event.dataTransfer.files);
  }

  function confirmOcrSelection() {
    if (files.length === 0 || state === "processing") {
      return;
    }
    setShowOcrDialog(false);
    setActiveOcrProvider(selectedOcrProvider);
    void startImagePdfExtraction(files, selectedOcrProvider);
  }

  function cancelOcrSelection() {
    activeExtractionRef.current += 1;
    setShowOcrDialog(false);
    setActiveOcrProvider(null);
    setFiles([]);
    setNoticeMessage("");
    resetResult();
  }

  function clearFiles() {
    activeExtractionRef.current += 1;
    setFiles([]);
    setNoticeMessage("");
    setShowOcrDialog(false);
    setActiveOcrProvider(null);
    resetResult();
  }

  function removeFile(index: number) {
    activeExtractionRef.current += 1;
    setFiles(files.filter((_, fileIndex) => fileIndex !== index));
    setNoticeMessage("");
    setShowOcrDialog(false);
    setActiveOcrProvider(null);
    resetResult();
  }

  async function lookupBatch() {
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

  async function downloadBatchWorkbook() {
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
      const url = window.URL.createObjectURL(saved.blob);
      setDownloadUrl(url);
      setResult((current) => ({
        ...saved,
        workbookName: batchDetail?.workbook?.filename || saved.workbookName,
        storageStatus: "saved",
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
      triggerWorkbookDownload(url, batchDetail?.workbook?.filename || saved.workbookName);
    } catch (error) {
      setLookupState("error");
      setLookupError(error instanceof Error ? error.message : "Saved workbook download failed.");
    }
  }

  return (
    <main className="min-h-screen px-4 py-5 text-slate-900 sm:px-6 lg:px-8">
      <div className="mx-auto grid w-full max-w-7xl gap-5">
        <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-teal-700">
              Image PDF OCR
            </p>
            <h1 className="mt-2 text-3xl font-semibold text-slate-950">
              Image PDFs to Excel
            </h1>
          </div>
          <div className="grid gap-3 text-sm sm:grid-cols-3 lg:w-[560px]">
            <div className={`rounded-lg border px-4 py-3 shadow-sm ${statusClass(currentHealth)}`}>
              <p className="text-xs font-semibold uppercase tracking-wide">Backend</p>
              <p className="mt-1 text-lg font-semibold">{currentHealth}</p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Image PDF OCR
              </p>
              <p className="mt-1 text-lg font-semibold">
                {imageFallbackEnabled === undefined
                  ? "checking"
                  : imageFallbackEnabled
                    ? "enabled"
                    : "off"}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                OCR provider
              </p>
              <p className="mt-1 text-lg font-semibold">{ocrProvider}</p>
            </div>
          </div>
        </header>

        {healthError ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
            {healthError}
          </div>
        ) : null}

        {showOcrDialog ? (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 px-4 py-6">
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby="ocr-provider-title"
              className="w-full max-w-lg rounded-lg border border-slate-200 bg-white p-5 shadow-xl"
            >
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-sm font-semibold uppercase tracking-wide text-teal-700">
                    Image PDF OCR
                  </p>
                  <h2 id="ocr-provider-title" className="mt-1 text-xl font-semibold text-slate-950">
                    Select OCR provider
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={cancelOcrSelection}
                  className="rounded-md border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-600 transition hover:border-red-300 hover:text-red-700"
                >
                  Close
                </button>
              </div>

              <div className="mt-5 grid gap-3">
                {PDF_OCR_OPTIONS.map((option) => {
                  const selected = selectedOcrProvider === option.value;
                  return (
                    <button
                      key={option.value}
                      type="button"
                      onClick={() => setSelectedOcrProvider(option.value)}
                      aria-pressed={selected}
                      className={`grid gap-3 rounded-md border p-4 text-left transition sm:grid-cols-[1fr_auto] sm:items-center ${
                        selected
                          ? "border-teal-700 bg-teal-50 text-slate-950 shadow-sm"
                          : "border-slate-200 bg-white text-slate-800 hover:border-teal-500"
                      }`}
                    >
                      <span>
                        <span className="block text-base font-semibold">{option.label}</span>
                        <span className="mt-1 block text-sm text-slate-500">{option.badge}</span>
                      </span>
                      <span
                        className={`inline-flex min-h-9 items-center justify-center rounded-md border px-3 text-sm font-semibold ${
                          selected
                            ? "border-teal-700 bg-white text-teal-800"
                            : "border-slate-200 bg-slate-50 text-slate-600"
                        }`}
                      >
                        {providerReadiness(serviceStatus, option.value)}
                      </span>
                    </button>
                  );
                })}
              </div>

              <div className="mt-5 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-center">
                <p className="text-sm text-slate-500">
                  {files.length} PDF{files.length === 1 ? "" : "s"} selected
                </p>
                <div className="flex gap-3">
                  <button
                    type="button"
                    onClick={cancelOcrSelection}
                    className="min-h-11 rounded-md border border-slate-300 px-4 text-sm font-semibold text-slate-700 transition hover:border-red-400 hover:text-red-700"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={confirmOcrSelection}
                    className="min-h-11 rounded-md bg-teal-700 px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-800"
                  >
                    Continue
                  </button>
                </div>
              </div>
            </div>
          </div>
        ) : null}

        <section className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_420px]">
          <div className="grid gap-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-950">
                    Invoice image PDF queue
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Up to {maxFiles} PDFs, {maxFileMb} MB per file, {maxBatchMb} MB per batch.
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
                className={`mt-5 flex min-h-52 flex-col justify-center rounded-md border-2 border-dashed px-5 py-6 transition ${
                  isDragging ? "border-teal-600 bg-teal-50" : "border-slate-300 bg-slate-50"
                }`}
              >
                <input
                  ref={inputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  multiple
                  className="hidden"
                  onChange={handleInputChange}
                  disabled={state === "processing"}
                />
                <div className="text-center">
                  <p className="text-base font-semibold text-slate-950">
                    Drop image-based invoice PDFs here
                  </p>
                  <p className="mt-2 text-sm text-slate-500">
                    {files.length > 0
                      ? `${files.length} selected, ${formatFileSize(totalSize)}`
                      : "Choose PDFs, then select the OCR provider."}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  disabled={state === "processing"}
                  className="mx-auto mt-5 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 shadow-sm transition hover:border-teal-700 hover:text-teal-800 disabled:cursor-not-allowed disabled:border-slate-200 disabled:text-slate-400"
                >
                  Choose PDFs
                </button>
              </div>

              {noticeMessage ? (
                <p className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                  {noticeMessage}
                </p>
              ) : null}

              <div className="mt-5 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-800">Queue</h3>
                {files.length > 0 ? (
                  <button
                    type="button"
                    onClick={clearFiles}
                    disabled={state === "processing"}
                    className="text-sm font-semibold text-slate-500 hover:text-red-700 disabled:cursor-not-allowed disabled:text-slate-300"
                  >
                    Clear
                  </button>
                ) : null}
              </div>

              {files.length === 0 ? (
                <p className="mt-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
                  No PDFs selected.
                </p>
              ) : (
                <ul className="mt-3 max-h-80 space-y-2 overflow-auto pr-1">
                  {files.map((file, index) => (
                    <li
                      key={`${file.name}-${file.lastModified}-${index}`}
                      className="grid gap-3 rounded-md border border-slate-200 px-3 py-2 sm:grid-cols-[1fr_auto] sm:items-center"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-900">
                          {file.name}
                        </p>
                        <p className="text-xs text-slate-500">{formatFileSize(file.size)}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeFile(index)}
                        disabled={state === "processing"}
                        className="rounded-md px-2 py-1 text-sm font-semibold text-slate-500 hover:bg-red-50 hover:text-red-700 disabled:cursor-not-allowed disabled:text-slate-300"
                      >
                        Remove
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-950">
                    Saved image PDF batch
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    MongoDB lookup and workbook recovery.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={downloadBatchWorkbook}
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
                  onClick={lookupBatch}
                  disabled={!lookupBatchId.trim() || lookupState === "loading"}
                  className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
                >
                  {lookupState === "loading" ? "Loading" : "Lookup"}
                </button>
              </div>
              {lookupError ? <p className="mt-3 text-sm text-red-700">{lookupError}</p> : null}
            </div>
          </div>

          <aside className="grid content-start gap-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-950">Extraction</h2>
              <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 px-4 py-3">
                <p className="text-sm font-semibold capitalize text-slate-800">{state}</p>
                <p className="mt-1 text-sm leading-6 text-slate-600">
                  {state === "idle"
                    ? "Drop or choose PDFs, then select Google Vision or OCR.Space."
                    : state === "processing"
                      ? `Extracting ${files.length} PDF${files.length === 1 ? "" : "s"} with ${selectedProviderLabel}.`
                      : state === "complete"
                        ? "Workbook downloaded automatically."
                        : errorMessage}
                </p>
                <dl className="mt-3 grid gap-1 text-xs text-slate-500">
                  <div className="flex justify-between gap-3">
                    <dt>Selected OCR</dt>
                    <dd className="font-medium text-slate-700">
                      {result?.ocrProvider || selectedProviderLabel}
                    </dd>
                  </div>
                  {result?.forceOcr !== null && result?.forceOcr !== undefined ? (
                    <div className="flex justify-between gap-3">
                      <dt>Forced OCR</dt>
                      <dd className="font-medium text-slate-700">
                        {result.forceOcr ? "Yes" : "No"}
                      </dd>
                    </div>
                  ) : null}
                </dl>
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
                {[
                  ["Success", result?.successRecords ?? batchDetail?.counts?.success_records ?? 0],
                  [
                    "Review",
                    result?.needsReviewRecords ?? batchDetail?.counts?.needs_review_records ?? 0,
                  ],
                  ["Errors", result?.processingErrors ?? batchDetail?.counts?.processing_errors ?? 0],
                ].map(([label, value]) => (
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
                  <dt className="text-slate-500">Workbook</dt>
                  <dd className="break-all text-right font-medium text-slate-900">
                    {workbookName(result, batchDetail)}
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
                  download={workbookName(result, batchDetail)}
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
                    <dt className="text-slate-500">Storage</dt>
                    <dd className="font-medium text-slate-900">
                      {batchDetail.workbook?.size_bytes
                        ? formatFileSize(batchDetail.workbook.size_bytes)
                        : "-"}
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
