"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BatchDetail,
  DbStatus,
  ExtractedRecord,
  ServiceStatus,
  downloadSavedWorkbook,
  getBatchDetail,
  getBatchHistory,
  getDbStatus,
  getServiceStatus,
} from "@/lib/api";

type LoadState = "idle" | "loading" | "error";

function batchIdOf(batch: BatchDetail) {
  return batch.batch_id || batch._id || "";
}

function formatDate(value?: string) {
  if (!value) {
    return "-";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatBytes(bytes?: number) {
  if (!bytes) {
    return "-";
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function formatDuration(ms?: number) {
  if (ms === undefined || ms === null) {
    return "-";
  }
  if (ms < 1000) {
    return `${ms} ms`;
  }
  return `${(ms / 1000).toFixed(2)} s`;
}

function documentLabel(record: ExtractedRecord) {
  if (record.document_type === "bank_statement") {
    return "Bank statement";
  }
  return "Estimate";
}

function primaryRecordValue(record: ExtractedRecord) {
  if (record.document_type === "bank_statement") {
    return record.account_number || record.estimate_no || "-";
  }
  return record.estimate_no || "-";
}

function statusClass(status?: string) {
  if (status === "success") {
    return "border-emerald-200 bg-emerald-50 text-emerald-800";
  }
  if (status === "needs_review") {
    return "border-amber-200 bg-amber-50 text-amber-800";
  }
  if (status === "error") {
    return "border-red-200 bg-red-50 text-red-800";
  }
  return "border-slate-200 bg-slate-50 text-slate-600";
}

export default function ExtractionHistoryPage() {
  const [history, setHistory] = useState<BatchDetail[]>([]);
  const [selectedBatch, setSelectedBatch] = useState<BatchDetail | null>(null);
  const [serviceStatus, setServiceStatus] = useState<ServiceStatus | undefined>();
  const [dbStatus, setDbStatus] = useState<DbStatus | undefined>();
  const [loadState, setLoadState] = useState<LoadState>("idle");
  const [detailState, setDetailState] = useState<LoadState>("idle");
  const [downloadState, setDownloadState] = useState<LoadState>("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const [lookupBatchId, setLookupBatchId] = useState("");
  const [limit, setLimit] = useState(25);

  const totals = useMemo(
    () =>
      history.reduce(
        (acc, batch) => {
          acc.files += batch.counts?.uploaded_files ?? 0;
          acc.rows += batch.counts?.line_items ?? 0;
          acc.success += batch.counts?.success_records ?? 0;
          acc.review += batch.counts?.needs_review_records ?? 0;
          acc.errors += batch.counts?.processing_errors ?? 0;
          return acc;
        },
        { files: 0, rows: 0, success: 0, review: 0, errors: 0 },
      ),
    [history],
  );

  const loadBatch = useCallback(async (batchId: string) => {
    if (!batchId) {
      return;
    }
    setDetailState("loading");
    setErrorMessage("");
    try {
      const detail = await getBatchDetail(batchId, true);
      setSelectedBatch(detail);
      setLookupBatchId(batchId);
      setDetailState("idle");
    } catch (error) {
      setDetailState("error");
      setErrorMessage(error instanceof Error ? error.message : "Batch detail lookup failed.");
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    setLoadState("loading");
    setErrorMessage("");
    try {
      const [apiStatus, databaseStatus, historyResponse] = await Promise.all([
        getServiceStatus(),
        getDbStatus(),
        getBatchHistory(limit),
      ]);
      setServiceStatus(apiStatus);
      setDbStatus(databaseStatus);
      setHistory(historyResponse.items || []);
      if (!selectedBatch && historyResponse.items?.[0]) {
        await loadBatch(batchIdOf(historyResponse.items[0]));
      }
      setLoadState("idle");
    } catch (error) {
      setLoadState("error");
      setErrorMessage(error instanceof Error ? error.message : "History load failed.");
    }
  }, [limit, loadBatch, selectedBatch]);

  useEffect(() => {
    const refreshTimer = window.setTimeout(() => {
      void refreshHistory();
    }, 0);
    return () => window.clearTimeout(refreshTimer);
  }, [refreshHistory]);

  async function downloadWorkbook(batchId: string, filename?: string) {
    if (!batchId) {
      return;
    }
    setDownloadState("loading");
    setErrorMessage("");
    try {
      const saved = await downloadSavedWorkbook(batchId);
      const url = window.URL.createObjectURL(saved.blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename || saved.workbookName || "extracted_estimates.xlsx";
      link.style.display = "none";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      setDownloadState("idle");
    } catch (error) {
      setDownloadState("error");
      setErrorMessage(error instanceof Error ? error.message : "Workbook download failed.");
    }
  }

  const selectedId = selectedBatch ? batchIdOf(selectedBatch) : "";
  const selectedRecords = selectedBatch?.estimates || [];
  const selectedErrors = selectedBatch?.errors || [];

  return (
    <main className="min-h-screen px-4 py-5 text-slate-900 sm:px-6 lg:px-8">
      <div className="mx-auto grid w-full max-w-7xl gap-5">
        <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div className="flex items-center gap-3">
              <p className="text-sm font-semibold uppercase tracking-wide text-teal-700">
                Extraction history
              </p>
            </div>
            <h1 className="mt-2 text-3xl font-semibold text-slate-950">
              Saved MongoDB Extractions
            </h1>
          </div>
          <div className="grid gap-3 text-sm sm:grid-cols-3 lg:w-[560px]">
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Backend
              </p>
              <p className="mt-1 text-lg font-semibold">{serviceStatus?.status || "checking"}</p>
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
                Records
              </p>
              <p className="mt-1 text-lg font-semibold">{history.length}</p>
            </div>
          </div>
        </header>

        {errorMessage ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
            {errorMessage}
          </div>
        ) : null}

        <section className="grid gap-5 lg:grid-cols-[minmax(0,420px)_1fr]">
          <div className="grid content-start gap-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold text-slate-950">History</h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Recent saved batches from MongoDB.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void refreshHistory()}
                  disabled={loadState === "loading"}
                  className="rounded-md border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-teal-700 hover:text-teal-800 disabled:cursor-not-allowed disabled:text-slate-400"
                >
                  {loadState === "loading" ? "Refreshing" : "Refresh"}
                </button>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_auto]">
                <input
                  value={lookupBatchId}
                  onChange={(event) => setLookupBatchId(event.target.value)}
                  placeholder="Batch ID or Mongo ID"
                  className="min-h-11 rounded-md border border-slate-300 px-3 text-sm outline-none transition focus:border-teal-700 focus:ring-2 focus:ring-teal-100"
                />
                <button
                  type="button"
                  onClick={() => void loadBatch(lookupBatchId.trim())}
                  disabled={!lookupBatchId.trim() || detailState === "loading"}
                  className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-600"
                >
                  Lookup
                </button>
              </div>

              <div className="mt-4 flex items-center justify-between gap-3">
                <p className="text-sm text-slate-500">Rows shown</p>
                <select
                  value={limit}
                  onChange={(event) => setLimit(Number(event.target.value))}
                  className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-700 focus:ring-2 focus:ring-teal-100"
                >
                  {[10, 25, 50, 100].map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </div>

              <div className="mt-5 grid grid-cols-3 gap-2">
                <div className="rounded-md border border-slate-200 px-3 py-2">
                  <p className="text-xs text-slate-500">Files</p>
                  <p className="mt-1 text-xl font-semibold text-slate-950">{totals.files}</p>
                </div>
                <div className="rounded-md border border-slate-200 px-3 py-2">
                  <p className="text-xs text-slate-500">Rows</p>
                  <p className="mt-1 text-xl font-semibold text-slate-950">{totals.rows}</p>
                </div>
                <div className="rounded-md border border-slate-200 px-3 py-2">
                  <p className="text-xs text-slate-500">Review</p>
                  <p className="mt-1 text-xl font-semibold text-slate-950">{totals.review}</p>
                </div>
              </div>

              <div className="mt-5 max-h-[640px] overflow-auto pr-1">
                {history.length === 0 ? (
                  <p className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
                    No saved history records loaded.
                  </p>
                ) : (
                  <ul className="grid gap-2">
                    {history.map((batch) => {
                      const id = batchIdOf(batch);
                      const isSelected = id === selectedId || batch._id === selectedId;
                      return (
                        <li key={id}>
                          <button
                            type="button"
                            onClick={() => void loadBatch(id)}
                            className={`w-full rounded-md border px-3 py-3 text-left transition ${
                              isSelected
                                ? "border-teal-600 bg-teal-50"
                                : "border-slate-200 hover:border-teal-300 hover:bg-slate-50"
                            }`}
                          >
                            <p className="truncate text-sm font-semibold text-slate-950">
                              {id}
                            </p>
                            <p className="mt-1 text-xs text-slate-500">
                              {formatDate(batch.created_at)} ·{" "}
                              {batch.counts?.uploaded_files ?? 0} files ·{" "}
                              {batch.counts?.line_items ?? 0} rows
                            </p>
                            <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                              <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-1 text-emerald-800">
                                {batch.counts?.success_records ?? 0} success
                              </span>
                              <span className="rounded border border-amber-200 bg-amber-50 px-2 py-1 text-amber-800">
                                {batch.counts?.needs_review_records ?? 0} review
                              </span>
                              <span className="rounded border border-red-200 bg-red-50 px-2 py-1 text-red-800">
                                {batch.counts?.processing_errors ?? 0} errors
                              </span>
                            </div>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>
          </div>

          <div className="grid content-start gap-5">
            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <h2 className="text-lg font-semibold text-slate-950">Batch detail</h2>
                  <p className="mt-1 break-all text-sm text-slate-500">
                    {selectedId || "Select a saved extraction batch."}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    void downloadWorkbook(
                      selectedId,
                      selectedBatch?.workbook?.filename,
                    )
                  }
                  disabled={!selectedId || downloadState === "loading"}
                  className="rounded-md border border-emerald-700 px-4 py-2 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50 disabled:cursor-not-allowed disabled:border-slate-300 disabled:text-slate-400"
                >
                  {downloadState === "loading" ? "Downloading" : "Download workbook"}
                </button>
              </div>

              <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                {[
                  ["Created", formatDate(selectedBatch?.created_at)],
                  ["Duration", formatDuration(selectedBatch?.duration_ms)],
                  ["Workbook", formatBytes(selectedBatch?.workbook?.size_bytes)],
                  ["Rows", String(selectedBatch?.counts?.line_items ?? 0)],
                ].map(([label, value]) => (
                  <div key={label} className="rounded-md border border-slate-200 px-3 py-2">
                    <p className="text-xs text-slate-500">{label}</p>
                    <p className="mt-1 truncate text-sm font-semibold text-slate-950">
                      {value}
                    </p>
                  </div>
                ))}
              </div>

              <div className="mt-5 grid gap-4 lg:grid-cols-2">
                <div>
                  <h3 className="text-sm font-semibold text-slate-800">Source PDFs</h3>
                  {selectedBatch?.uploaded_files?.length ? (
                    <ul className="mt-3 grid gap-2">
                      {selectedBatch.uploaded_files.map((file) => (
                        <li
                          key={file}
                          className="rounded-md border border-slate-200 px-3 py-2 text-sm text-slate-700"
                        >
                          {file}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
                      No source files loaded.
                    </p>
                  )}
                </div>

                <div>
                  <h3 className="text-sm font-semibold text-slate-800">Workbook</h3>
                  <dl className="mt-3 grid gap-2 rounded-md border border-slate-200 px-3 py-3 text-sm">
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Filename</dt>
                      <dd className="break-all text-right font-medium text-slate-900">
                        {selectedBatch?.workbook?.filename || "-"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Size</dt>
                      <dd className="font-medium text-slate-900">
                        {formatBytes(selectedBatch?.workbook?.size_bytes)}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-3">
                      <dt className="text-slate-500">Storage</dt>
                      <dd className="font-medium text-slate-900">
                        {selectedBatch?.workbook ? "GridFS" : "-"}
                      </dd>
                    </div>
                  </dl>
                </div>
              </div>
            </div>

            <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-slate-950">
                    Extracted records
                  </h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Preview of saved estimate and bank statement records.
                  </p>
                </div>
                {detailState === "loading" ? (
                  <p className="text-sm font-semibold text-teal-700">Loading</p>
                ) : null}
              </div>

              {selectedRecords.length === 0 ? (
                <p className="mt-4 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
                  No extracted records loaded for this batch.
                </p>
              ) : (
                <div className="mt-4 overflow-auto">
                  <table className="w-full min-w-[860px] border-separate border-spacing-0 text-left text-sm">
                    <thead>
                      <tr className="text-xs uppercase tracking-wide text-slate-500">
                        {[
                          "Source",
                          "Type",
                          "Identifier",
                          "Party",
                          "Currency",
                          "Rows",
                          "Total",
                          "Status",
                        ].map((header) => (
                          <th
                            key={header}
                            className="border-b border-slate-200 bg-slate-50 px-3 py-2 font-semibold"
                          >
                            {header}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {selectedRecords.map((record, index) => (
                        <tr key={`${record.source_file}-${index}`} className="align-top">
                          <td className="border-b border-slate-100 px-3 py-3">
                            <p className="max-w-56 truncate font-medium text-slate-900">
                              {record.source_file || "-"}
                            </p>
                            <p className="mt-1 text-xs text-slate-500">
                              {record.extraction_method || "-"}
                            </p>
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            {documentLabel(record)}
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            {primaryRecordValue(record)}
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            {record.supplier_name ||
                              record.customer_name ||
                              record.bank_name ||
                              "-"}
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            {record.currency || "-"}
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            {record.items?.length ?? 0}
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            {record.document_type === "bank_statement"
                              ? record.closing_balance ?? "-"
                              : record.grand_total ?? "-"}
                          </td>
                          <td className="border-b border-slate-100 px-3 py-3">
                            <span
                              className={`inline-flex rounded border px-2 py-1 text-xs font-semibold ${statusClass(record.status)}`}
                            >
                              {record.status || "-"}
                            </span>
                            {record.issues?.length ? (
                              <p className="mt-2 max-w-64 text-xs text-amber-700">
                                {record.issues.join("; ")}
                              </p>
                            ) : null}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {selectedErrors.length > 0 ? (
              <div className="rounded-lg border border-red-200 bg-red-50 p-5 shadow-sm">
                <h2 className="text-lg font-semibold text-red-950">Processing errors</h2>
                <ul className="mt-4 grid gap-2">
                  {selectedErrors.map((error, index) => (
                    <li
                      key={`${error.source_file}-${index}`}
                      className="rounded-md border border-red-200 bg-white px-3 py-2 text-sm text-red-900"
                    >
                      <p className="font-semibold">{error.source_file || "Unknown file"}</p>
                      <p className="mt-1">{error.error_message || error.status || "Error"}</p>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </section>
      </div>
    </main>
  );
}
