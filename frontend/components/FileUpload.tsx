"use client";

import { ChangeEvent, DragEvent, useRef, useState } from "react";

type FileUploadProps = {
  files: File[];
  onFilesChange: (files: File[]) => void;
};

function uniquePdfFiles(files: File[]) {
  const seen = new Set<string>();
  return files.filter((file) => {
    const key = `${file.name}-${file.size}-${file.lastModified}`;
    if (seen.has(key) || file.type !== "application/pdf") {
      return false;
    }
    seen.add(key);
    return true;
  });
}

export default function FileUpload({ files, onFilesChange }: FileUploadProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  function addFiles(fileList: FileList | null) {
    if (!fileList) {
      return;
    }
    onFilesChange(uniquePdfFiles([...files, ...Array.from(fileList)]));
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

  function removeFile(index: number) {
    onFilesChange(files.filter((_, fileIndex) => fileIndex !== index));
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`flex min-h-64 flex-col items-center justify-center rounded-md border-2 border-dashed px-5 py-8 text-center transition ${
          isDragging
            ? "border-teal-600 bg-teal-50"
            : "border-slate-300 bg-slate-50"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          className="hidden"
          onChange={handleInputChange}
        />
        <div className="flex h-12 w-12 items-center justify-center rounded-md bg-white text-2xl text-teal-700 shadow-sm">
          PDF
        </div>
        <h2 className="mt-5 text-xl font-semibold text-slate-950">
          Drop estimate PDFs here
        </h2>
        <p className="mt-2 max-w-md text-sm leading-6 text-slate-600">
          Select multiple text-based, scanned, or complex estimate files. The
          backend will choose PyMuPDF, pdfplumber, Google Vision, OCR.Space, or Tesseract per file.
        </p>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="mt-5 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 shadow-sm transition hover:border-teal-700 hover:text-teal-800"
        >
          Choose PDF files
        </button>
      </div>

      <div className="mt-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-800">Selected files</h3>
          {files.length > 0 ? (
            <button
              type="button"
              onClick={() => onFilesChange([])}
              className="text-sm font-medium text-slate-500 hover:text-red-700"
            >
              Clear all
            </button>
          ) : null}
        </div>

        {files.length === 0 ? (
          <p className="mt-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-500">
            No PDFs selected yet.
          </p>
        ) : (
          <ul className="mt-3 max-h-72 space-y-2 overflow-auto pr-1">
            {files.map((file, index) => (
              <li
                key={`${file.name}-${file.lastModified}-${index}`}
                className="flex items-center justify-between gap-3 rounded-md border border-slate-200 px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900">
                    {file.name}
                  </p>
                  <p className="text-xs text-slate-500">
                    {(file.size / 1024 / 1024).toFixed(2)} MB
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => removeFile(index)}
                  className="shrink-0 rounded-md px-2 py-1 text-sm font-medium text-slate-500 hover:bg-red-50 hover:text-red-700"
                  aria-label={`Remove ${file.name}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
