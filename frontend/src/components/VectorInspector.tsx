"use client";

import { FileText, Layers } from "lucide-react";
import type { VectorChunk } from "@/lib/types";

export function VectorInspector({ chunks }: { chunks: VectorChunk[] }) {
  if (!chunks || chunks.length === 0) {
    return (
      <div className="flex h-60 flex-col items-center justify-center rounded-[15px] border border-hairline bg-surface-1 p-6 text-center">
        <Layers className="mb-2.5 h-5 w-5 text-ink-muted" />
        <p className="text-[14px] font-medium text-ink">
          No vector chunks retrieved for this response.
        </p>
        <p className="mt-1 max-w-xs text-[13px] text-ink-muted">
          Ask a policy or Hybrid question to inspect Qdrant Dense + BM25 RRF results.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between text-[13px]">
        <span className="font-medium tracking-[-0.13px] text-ink">
          Qdrant Hybrid Chunks (Dense + BM25 RRF)
        </span>
        <span className="tabular-nums-clean font-mono text-[12px] text-ink-muted">
          Top-{chunks.length}
        </span>
      </div>

      {chunks.map((chunk, idx) => {
        const category =
          typeof chunk.metadata?.category === "string" ? chunk.metadata.category : "policy";
        return (
          <div
            key={chunk.id}
            className="rounded-[15px] border border-hairline bg-surface-1 p-4 transition hover:border-accent-blue/50 hover:bg-surface-2/60"
          >
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="tabular-nums-clean flex h-5 w-5 items-center justify-center rounded-[4px] border border-hairline bg-surface-2 font-mono text-[11px] font-medium text-ink">
                  {idx + 1}
                </span>
                <span className="inline-flex items-center gap-1.5 font-mono text-[12px] font-medium text-ink">
                  <FileText className="h-3.5 w-3.5 text-accent-blue" />
                  {chunk.source}
                </span>
                <span className="rounded-[4px] border border-hairline bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                  chunk {chunk.chunk_index}
                </span>
              </div>

              <div className="flex items-center gap-1.5">
                <span className="rounded-[4px] border border-hairline bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                  {category}
                </span>
                <span className="tabular-nums-clean rounded-[6px] border border-accent-blue/40 bg-canvas px-2 py-0.5 font-mono text-[11px] font-medium text-accent-blue">
                  RRF {chunk.score.toFixed(4)}
                </span>
              </div>
            </div>

            <p className="whitespace-pre-wrap text-[13px] leading-[1.45] tracking-[-0.13px] text-ink-muted">
              {chunk.content}
            </p>
          </div>
        );
      })}
    </div>
  );
}
