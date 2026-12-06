"use client";

/**
 * Upload a PDF.
 *
 * The native file input is the primary control: it works with keyboards,
 * screen readers and switch access with no extra code. Dragging a file onto
 * the box is an extra convenience, not the only way.
 */

import { FileUp } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { ApiError, type ServerConfig, browser } from "@/lib/api";

const ACCEPTED = /\.(pdf|epub|mobi|fb2|xps|txt)$/i;

export function UploadForm({ config }: { config: ServerConfig | null }) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [useAi, setUseAi] = useState(false);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);

  const maxMb = config?.max_upload_mb ?? 50;

  function choose(selected: File | null) {
    setError("");
    setFile(selected);
  }

  function validate(selected: File | null): string {
    if (!selected) return "Choose a file first.";
    if (!ACCEPTED.test(selected.name) && selected.type !== "application/pdf") {
      return `AccessLayer can’t read “${selected.name}”. Choose a PDF, EPUB, MOBI, FB2, XPS or text file.`;
    }
    if (selected.size > maxMb * 1024 * 1024) {
      return `“${selected.name}” is larger than ${maxMb} MB, the upload limit.`;
    }
    return "";
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (uploading) return;
    const problem = validate(file);
    if (problem) {
      setError(problem);
      inputRef.current?.focus();
      return;
    }
    setUploading(true);
    setError("");
    try {
      const created = await browser.upload(file as File, useAi);
      router.push(`/documents/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The upload failed. Please try again.");
      setUploading(false);
      inputRef.current?.focus();
    }
  }

  function onDrop(event: React.DragEvent) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0] ?? null;
    if (dropped && inputRef.current) {
      // Keep the native input in sync so assistive tech reports the chosen file.
      const transfer = new DataTransfer();
      transfer.items.add(dropped);
      inputRef.current.files = transfer.files;
    }
    choose(dropped);
  }

  const describedBy = ["file-hint", error ? "file-error" : ""].filter(Boolean).join(" ");

  return (
    // Labelled by the heading of the section it sits in (id "upload-heading").
    <form onSubmit={submit} noValidate aria-labelledby="upload-heading">
      <div
        className="dropzone"
        data-dragging={dragging}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <span className="dropzone-icon" aria-hidden="true">
          <FileUp size={26} />
        </span>
        <label htmlFor="file" className="dropzone-title">
          Choose a document
        </label>
        <input
          ref={inputRef}
          id="file"
          name="file"
          type="file"
          accept=".pdf,.epub,.mobi,.fb2,.xps,.txt,application/pdf,application/epub+zip,text/plain"
          aria-describedby={describedBy}
          aria-invalid={error ? true : undefined}
          onChange={(e) => choose(e.target.files?.[0] ?? null)}
        />
        <p id="file-hint" className="hint">
          PDF, EPUB, MOBI, FB2, XPS or plain text, up to {maxMb} MB. You can also drop a file
          here.
        </p>
        {file && (
          <p className="selected-file">
            Selected: {file.name} ({formatSize(file.size)})
          </p>
        )}
      </div>

      {config?.ai_available && (
        <div className="choice">
          <input
            type="checkbox"
            id="use-ai"
            checked={useAi}
            onChange={(e) => setUseAi(e.target.checked)}
            aria-describedby="use-ai-hint"
          />
          <div>
            <label htmlFor="use-ai">Describe figures and equations with AI</label>
            <p id="use-ai-hint" className="hint">
              Figure and equation images, with nearby text, are sent to {config.ai_provider}.
              Descriptions are labeled as AI-written and can contain mistakes. Off unless you
              turn it on.
            </p>
          </div>
        </div>
      )}

      <div className="upload-actions">
        <button type="submit" aria-disabled={uploading}>
          {uploading ? "Uploading…" : "Open in AccessLayer"}
        </button>
      </div>

      <div aria-live="assertive">
        {error && (
          <p id="file-error" className="message message-error">
            {error}
          </p>
        )}
      </div>
      <p role="status" className="visually-hidden">
        {uploading ? "Uploading your document." : ""}
      </p>
    </form>
  );
}

function formatSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
