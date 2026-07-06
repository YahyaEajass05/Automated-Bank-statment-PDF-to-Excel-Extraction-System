const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export type ServiceStatus = {
  status?: string;
  limits?: {
    max_upload_file_mb?: number;
    max_upload_batch_mb?: number;
    max_upload_files?: number;
    pdf_enable_image_ocr_fallback?: boolean;
    pdf_image_ocr_min_coverage?: number;
    pdf_image_ocr_min_dimension_px?: number;
    pdf_image_ocr_max_images?: number;
    mongodb_configured?: boolean;
  };
  ocr?: {
    configured?: boolean;
    preferred_provider?: string;
    supported_upload_providers?: OcrUploadProvider[];
    provider_aliases?: Record<string, OcrUploadProvider>;
    quality_thresholds?: {
      min_text_chars?: number;
      min_confidence?: number;
      run_secondary_on_low_quality?: boolean;
    };
    auto_routing?: {
      local_above_pages?: number;
      local_above_mb?: number;
    };
    providers?: {
      google_vision?: OcrProviderStatus;
      ocr_space?: OcrProviderStatus;
      tesseract?: OcrProviderStatus;
    };
    issues?: string[];
  };
  mongodb?: {
    configured?: boolean;
    connected?: boolean;
    database?: string;
    issues?: string[];
  };
};

export type OcrProviderStatus = {
  configured?: boolean;
  package_available?: boolean;
  credentials_configured?: boolean;
  credentials_file_exists?: boolean | null;
  credentials_filename?: string | null;
  credentials_mode?: string;
  api_key_configured?: boolean;
  tesseract_available?: boolean;
  tesseract_version?: string | null;
  language?: string;
  timeout_seconds?: number;
  max_image_mb?: number;
  max_file_mb?: number;
  issues?: string[];
};

export type DbStatus = {
  configured: boolean;
  connected: boolean;
  database?: string;
  batches_collection?: string;
  gridfs_bucket?: string;
  issues?: string[];
};

export type UploadResult = {
  blob: Blob;
  workbookName: string;
  storageStatus: string;
  batchId: string;
  mongoId: string;
  durationMs: number | null;
  storageIssues: string;
  ocrProvider: string;
  forceOcr: boolean | null;
  successRecords: number;
  needsReviewRecords: number;
  processingErrors: number;
};

export type OcrUploadProvider = "auto" | "google_vision" | "ocr_space" | "tesseract";

export type UploadOcrOptions = {
  ocrProvider?: OcrUploadProvider;
  forceOcr?: boolean;
};

export type ExtractedItem = {
  transaction_date?: string | null;
  description?: string | null;
  reference?: string | null;
  debit?: number | null;
  credit?: number | null;
  balance?: number | null;
  quantity?: number | null;
  unit_price?: number | null;
  line_total?: number | null;
};

export type ExtractedRecord = {
  document_type?: string;
  estimate_no?: string | null;
  estimate_date?: string | null;
  supplier_name?: string | null;
  customer_name?: string | null;
  bank_name?: string | null;
  branch_name?: string | null;
  account_number?: string | null;
  currency?: string | null;
  source_file?: string;
  extraction_method?: string;
  status?: "success" | "needs_review" | "error";
  issues?: string[];
  items?: ExtractedItem[];
  subtotal?: number | null;
  opening_balance?: number | null;
  closing_balance?: number | null;
  total_debits?: number | null;
  total_credits?: number | null;
  grand_total?: number | null;
};

export type ProcessingError = {
  source_file?: string;
  error_message?: string;
  status?: string;
};

export type BatchDetail = {
  _id?: string;
  batch_id?: string;
  created_at?: string;
  duration_ms?: number;
  uploaded_files?: string[];
  counts?: {
    uploaded_files?: number;
    success_records?: number;
    needs_review_records?: number;
    processing_errors?: number;
    line_items?: number;
  };
  workbook?: {
    filename?: string;
    size_bytes?: number;
    content_type?: string;
  };
  estimates?: ExtractedRecord[];
  errors?: ProcessingError[];
};

export type BatchHistoryResponse = {
  items: BatchDetail[];
};

async function extractErrorMessage(response: Response) {
  try {
    const payload = await response.json();
    if (typeof payload.detail === "string") {
      return payload.detail;
    }
    if (Array.isArray(payload.detail)) {
      return payload.detail
        .map((item: { msg?: string } | string) =>
          typeof item === "string" ? item : item.msg || JSON.stringify(item),
        )
        .join("; ");
    }
    return payload.message || "The backend rejected the request.";
  } catch {
    return "The backend rejected the request.";
  }
}

function numberHeader(response: Response, name: string) {
  const value = response.headers.get(name);
  if (!value) {
    return 0;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function uploadResultFromResponse(response: Response, blob: Blob): UploadResult {
  const duration = response.headers.get("X-Estimate-Batch-Duration-Ms");
  const parsedDuration = duration ? Number(duration) : Number.NaN;
  const forceOcr = response.headers.get("X-Estimate-Force-OCR");

  return {
    blob,
    workbookName:
      response.headers.get("X-Estimate-Workbook-Name") || "extracted_estimates.xlsx",
    storageStatus: response.headers.get("X-Estimate-Storage-Status") || "unknown",
    batchId: response.headers.get("X-Estimate-Batch-Id") || "",
    mongoId: response.headers.get("X-Estimate-Mongo-Id") || "",
    durationMs: Number.isFinite(parsedDuration) ? parsedDuration : null,
    storageIssues: response.headers.get("X-Estimate-Storage-Issues") || "",
    ocrProvider: response.headers.get("X-Estimate-OCR-Provider") || "",
    forceOcr: forceOcr ? forceOcr === "true" : null,
    successRecords: numberHeader(response, "X-Estimate-Success-Records"),
    needsReviewRecords: numberHeader(response, "X-Estimate-Needs-Review-Records"),
    processingErrors: numberHeader(response, "X-Estimate-Processing-Errors"),
  };
}

function appendOcrOptions(formData: FormData, options?: UploadOcrOptions) {
  if (options?.ocrProvider) {
    formData.append("ocr_provider", options.ocrProvider);
  }
  if (typeof options?.forceOcr === "boolean") {
    formData.append("force_ocr", String(options.forceOcr));
  }
}

export async function getServiceStatus(): Promise<ServiceStatus> {
  const response = await fetch(`${API_BASE_URL}/api/estimates/status`, {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return response.json();
}

export async function getDbStatus(): Promise<DbStatus> {
  const response = await fetch(`${API_BASE_URL}/api/estimates/db/status`, {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return response.json();
}

export async function getBatchDetail(
  batchId: string,
  includeRecords = false,
): Promise<BatchDetail> {
  const response = await fetch(
    `${API_BASE_URL}/api/estimates/history/${encodeURIComponent(batchId)}?include_records=${includeRecords ? "true" : "false"}`,
    { cache: "no-store" },
  );

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return response.json();
}

export async function getBatchHistory(limit = 10): Promise<BatchHistoryResponse> {
  const response = await fetch(
    `${API_BASE_URL}/api/estimates/history?limit=${encodeURIComponent(limit)}`,
    { cache: "no-store" },
  );

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return response.json();
}

export async function downloadSavedWorkbook(batchId: string): Promise<UploadResult> {
  const response = await fetch(
    `${API_BASE_URL}/api/estimates/history/${encodeURIComponent(batchId)}/workbook`,
    { cache: "no-store" },
  );

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return uploadResultFromResponse(response, await response.blob());
}

export async function uploadSingleEstimatePdf(file: File, options?: UploadOcrOptions) {
  const formData = new FormData();
  formData.append("file", file);
  appendOcrOptions(formData, options);

  const response = await fetch(`${API_BASE_URL}/api/estimates/single`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return uploadResultFromResponse(response, await response.blob());
}

export async function uploadEstimatePdfs(files: File[], options?: UploadOcrOptions) {
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));
  appendOcrOptions(formData, options);

  const response = await fetch(`${API_BASE_URL}/api/estimates/upload`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return uploadResultFromResponse(response, await response.blob());
}

export async function uploadSingleFinancialImage(file: File, options?: UploadOcrOptions) {
  const formData = new FormData();
  formData.append("file", file);
  appendOcrOptions(formData, options);

  const response = await fetch(`${API_BASE_URL}/api/estimates/images/single`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return uploadResultFromResponse(response, await response.blob());
}

export async function uploadFinancialImages(files: File[], options?: UploadOcrOptions) {
  const formData = new FormData();
  files.forEach((file) => formData.append("files", file));
  appendOcrOptions(formData, options);

  const response = await fetch(`${API_BASE_URL}/api/estimates/images/upload`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response));
  }

  return uploadResultFromResponse(response, await response.blob());
}
