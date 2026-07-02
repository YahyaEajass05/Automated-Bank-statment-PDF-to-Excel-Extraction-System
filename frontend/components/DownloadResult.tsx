type DownloadResultProps = {
  downloadUrl: string;
  storageStatus?: string;
  batchId?: string;
};

export default function DownloadResult({
  downloadUrl,
  storageStatus,
  batchId,
}: DownloadResultProps) {
  if (!downloadUrl) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-4 text-sm leading-6 text-slate-600 shadow-sm">
        The generated workbook will include Summary, Extracted Estimates,
        Needs Review, and Processing Errors sheets.
      </div>
    );
  }

  const storageMessage =
    storageStatus === "saved"
      ? `Saved to MongoDB${batchId ? ` as batch ${batchId}` : ""}.`
      : storageStatus === "not_saved"
        ? "MongoDB storage is not configured or was unavailable."
        : "";

  return (
    <div className="rounded-lg border border-emerald-200 bg-white p-4 shadow-sm">
      <a
        href={downloadUrl}
        download="extracted_estimates.xlsx"
        className="inline-flex min-h-12 w-full items-center justify-center rounded-md border border-emerald-700 bg-white px-5 py-3 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50"
      >
        Download Excel workbook
      </a>
      {storageMessage ? (
        <p className="mt-3 break-words text-xs leading-5 text-slate-600">
          {storageMessage}
        </p>
      ) : null}
    </div>
  );
}
