type UploadStatusProps = {
  state: "idle" | "processing" | "complete" | "error";
  errorMessage: string;
};

const statusContent = {
  idle: {
    title: "Ready",
    body: "Add one or more PDFs, then generate the Excel workbook.",
    className: "border-slate-200 bg-white text-slate-700",
  },
  processing: {
    title: "Processing",
    body: "The backend is extracting text, mapping fields, validating totals, and writing the Excel workbook.",
    className: "border-amber-200 bg-amber-50 text-amber-900",
  },
  complete: {
    title: "Workbook ready",
    body: "Download the generated Excel file and review the separated sheets.",
    className: "border-emerald-200 bg-emerald-50 text-emerald-900",
  },
  error: {
    title: "Upload failed",
    body: "The backend returned an error while processing this batch.",
    className: "border-red-200 bg-red-50 text-red-900",
  },
};

export default function UploadStatus({ state, errorMessage }: UploadStatusProps) {
  const content = statusContent[state];

  return (
    <div className={`rounded-lg border p-4 shadow-sm ${content.className}`}>
      <h2 className="text-base font-semibold">{content.title}</h2>
      <p className="mt-2 text-sm leading-6">{errorMessage || content.body}</p>
      {state === "processing" ? (
        <div className="mt-4 h-2 overflow-hidden rounded-full bg-white/80">
          <div className="h-full w-1/2 animate-pulse rounded-full bg-amber-500" />
        </div>
      ) : null}
    </div>
  );
}
