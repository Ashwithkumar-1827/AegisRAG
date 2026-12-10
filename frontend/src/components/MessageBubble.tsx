"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AlertTriangle, Database, FileText } from "lucide-react";
import type { ChatMessage } from "@/lib/types";
import { useAgentStore } from "@/store/useAgentStore";
import { RouteBadge } from "./RouteBadge";

function linkifyCitations(markdown: string): string {
  return markdown
    .replace(/\[SQL:\s*([^\]]+)\]/g, (_, target: string) => {
      const clean = target.trim();
      return `[SQL: ${clean}](#cite-sql-${encodeURIComponent(clean)})`;
    })
    .replace(/\[Doc:\s*([^\]]+)\]/g, (_, target: string) => {
      const clean = target.trim();
      return `[Doc: ${clean}](#cite-doc-${encodeURIComponent(clean)})`;
    });
}

export function MessageBubble({ message }: { message: ChatMessage }) {
  const selectedMessageId = useAgentStore((s) => s.selectedMessageId);
  const selectMessage = useAgentStore((s) => s.selectMessage);
  const openCitation = useAgentStore((s) => s.openCitation);

  const isSelected = selectedMessageId === message.id;

  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-[15px] rounded-tr-[4px] border border-hairline bg-surface-2 px-4 py-3 text-[15px] leading-[1.35] tracking-[-0.15px] text-ink">
          {message.content}
        </div>
      </div>
    );
  }

  const formattedContent = linkifyCitations(message.content);

  return (
    <div
      onClick={() => selectMessage(message.id)}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") selectMessage(message.id);
      }}
      className={`cursor-pointer rounded-[20px] border p-5 text-left transition ${
        isSelected
          ? "border-accent-blue/60 bg-surface-2 shadow-focus-ring"
          : "border-hairline bg-surface-1 hover:border-neutral-700 hover:bg-surface-2/70"
      }`}
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              isSelected ? "bg-accent-blue" : "bg-ink-muted"
            }`}
          />
          <span className="text-[13px] font-medium tracking-[-0.13px] text-ink">
            Agent Response
          </span>
          {isSelected && (
            <span className="rounded-[4px] border border-accent-blue/40 bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-accent-blue">
              INSPECTING
            </span>
          )}
        </div>

        {message.trace && (
          <RouteBadge
            route={message.trace.route}
            confidence={message.trace.confidence}
            cacheStatus={message.trace.cache_status}
            cacheSimilarity={message.trace.cache_similarity}
          />
        )}
      </div>

      {message.error && (
        <div className="mb-3.5 flex items-start gap-2.5 rounded-[10px] border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-[13px] text-red-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <div>
            <div className="font-medium text-red-300">
              {message.error.code}: {message.error.message}
            </div>
            {message.error.detail && (
              <div className="mt-0.5 text-[12px] text-red-300/80">{message.error.detail}</div>
            )}
          </div>
        </div>
      )}

      <div className="prose max-w-none">
        {formattedContent ? (
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
              a: ({ href, children }) => {
                if (href?.startsWith("#cite-sql-")) {
                  return (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        openCitation(message.id, "sql");
                      }}
                      className="mx-0.5 inline-flex items-center gap-1 rounded-[6px] border border-accent-blue/40 bg-canvas px-2 py-0.5 font-mono text-[11px] font-medium text-accent-blue transition hover:border-accent-blue hover:bg-surface-1"
                    >
                      <Database className="h-3 w-3" />
                      {children}
                    </button>
                  );
                }
                if (href?.startsWith("#cite-doc-")) {
                  return (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        openCitation(message.id, "vector");
                      }}
                      className="mx-0.5 inline-flex items-center gap-1 rounded-[6px] border border-accent-blue/40 bg-canvas px-2 py-0.5 font-mono text-[11px] font-medium text-accent-blue transition hover:border-accent-blue hover:bg-surface-1"
                    >
                      <FileText className="h-3 w-3" />
                      {children}
                    </button>
                  );
                }
                return (
                  <a
                    href={href}
                    target="_blank"
                    rel="noreferrer"
                    className="text-accent-blue underline underline-offset-2"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {children}
                  </a>
                );
              },
            }}
          >
            {formattedContent}
          </ReactMarkdown>
        ) : message.isStreaming ? (
          <span className="inline-flex items-center gap-2 text-[13px] text-ink-muted">
            <span className="h-2 w-2 animate-pulse rounded-full bg-accent-blue" />
            Streaming grounded response...
          </span>
        ) : null}
      </div>

      {message.trace && (
        <div className="mt-4 flex items-center justify-between border-t border-hairline-soft pt-3 text-[12px] text-ink-muted">
          <span>Click card or blue citations to inspect telemetry</span>
          <span className="tabular-nums-clean font-mono text-ink">
            {message.trace.latency.total_ms.toFixed(1)} ms
          </span>
        </div>
      )}
    </div>
  );
}
