"use client";

import { DragEvent, useEffect, useState } from "react";
import { CheckCircle2, FileUp, Loader2, X, XCircle } from "lucide-react";
import { pollIngestJob, uploadKnowledgeFile } from "@/lib/api";
import type { JobStatusResponse } from "@/lib/types";
import { useAgentStore } from "@/store/useAgentStore";

export function IngestModal() {
  const isOpen = useAgentStore((s) => s.isIngestModalOpen);
  const setOpen = useAgentStore((s) => s.setIngestModalOpen);

  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [jobStatus, setJobStatus] = useState<JobStatusResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!jobStatus?.job_id) return;
    if (jobStatus.state === "SUCCESS" || jobStatus.state === "FAILURE") return;

    const timer = setInterval(async () => {
      try {
        const next = await pollIngestJob(jobStatus.job_id);
        setJobStatus(next);
        if (next.state === "FAILURE" && next.error) {
          setErrorMsg(next.error);
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : "Failed to poll Celery job");
        clearInterval(timer);
      }
    }, 800);

    return () => clearInterval(timer);
  }, [jobStatus?.job_id, jobStatus?.state]);

  if (!isOpen) return null;

  const handleFile = async (file: File) => {
    setSelectedFile(file);
    setErrorMsg(null);
    setJobStatus(null);
    setUploading(true);

    try {
      const res = await uploadKnowledgeFile(file);
      setJobStatus({
        job_id: res.job_id,
        state: "PENDING",
        progress: 5,
        chunks_indexed: 0,
        error: null,
      });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleFile(file);
  };

  const closeModal = () => {
    setOpen(false);
    setSelectedFile(null);
    setJobStatus(null);
    setErrorMsg(null);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm">
      <div className="w-full max-w-lg rounded-[20px] border border-hairline bg-surface-1 p-6 shadow-light-edge">
        <div className="mb-5 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-display text-[20px] font-medium tracking-[-0.6px] text-ink">
              Upload Enterprise Knowledge
            </h3>
            <p className="mt-1 text-[13px] tracking-[-0.13px] text-ink-muted">
              Async Celery worker chunks (.md, .txt, .pdf) and upserts Dense + Sparse BM25 to Qdrant
            </p>
          </div>
          <button
            type="button"
            onClick={closeModal}
            aria-label="Close upload dialog"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-hairline bg-surface-2 text-ink-muted transition hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={onDrop}
          className={`flex flex-col items-center justify-center rounded-[15px] border border-dashed p-8 text-center transition ${
            isDragging
              ? "border-accent-blue bg-surface-2 shadow-focus-ring"
              : "border-hairline bg-canvas hover:border-neutral-600"
          }`}
        >
          <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full border border-hairline bg-surface-1 text-ink">
            <FileUp className="h-5 w-5" />
          </div>
          <p className="text-[15px] font-medium tracking-[-0.15px] text-ink">
            Drag &amp; drop a policy document
          </p>
          <p className="mt-1 text-[13px] text-ink-muted">
            Supports Markdown (.md), Text (.txt), and PDF (.pdf) up to 25 MB
          </p>

          <label className="mt-5 inline-flex cursor-pointer items-center rounded-full bg-white px-5 py-2.5 text-[14px] font-medium tracking-[-0.14px] text-black transition hover:bg-neutral-200 active:scale-[0.98]">
            Browse File
            <input
              type="file"
              accept=".md,.txt,.pdf"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void handleFile(file);
              }}
            />
          </label>
        </div>

        {(uploading || jobStatus) && (
          <div className="mt-4 rounded-[15px] border border-hairline bg-canvas p-4">
            <div className="flex items-center justify-between text-[13px]">
              <span className="font-medium text-ink">
                {selectedFile?.name ?? "Document"}
              </span>
              <span className="tabular-nums-clean font-mono text-[12px] text-ink-muted">
                {uploading ? "UPLOADING" : jobStatus?.state} ({jobStatus?.progress ?? 0}%)
              </span>
            </div>

            <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-surface-2">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  jobStatus?.state === "FAILURE"
                    ? "bg-red-500"
                    : jobStatus?.state === "SUCCESS"
                    ? "bg-semantic-success"
                    : "bg-accent-blue"
                }`}
                style={{ width: `${jobStatus?.progress ?? 10}%` }}
              />
            </div>

            <div className="mt-2.5 flex items-center gap-2 text-[13px]">
              {jobStatus?.state === "SUCCESS" ? (
                <span className="inline-flex items-center gap-1.5 text-semantic-success">
                  <CheckCircle2 className="h-4 w-4" />
                  Indexed {jobStatus.chunks_indexed} hybrid chunks into Qdrant.
                </span>
              ) : jobStatus?.state === "FAILURE" ? (
                <span className="inline-flex items-center gap-1.5 text-red-400">
                  <XCircle className="h-4 w-4" />
                  Ingestion failed
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-ink-muted">
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-blue" />
                  Celery job {jobStatus?.job_id.slice(0, 8)}... processing in background
                </span>
              )}
            </div>
          </div>
        )}

        {errorMsg && (
          <div className="mt-3 rounded-[10px] border border-red-500/40 bg-red-500/10 p-3 text-[13px] text-red-200">
            {errorMsg}
          </div>
        )}
      </div>
    </div>
  );
}
