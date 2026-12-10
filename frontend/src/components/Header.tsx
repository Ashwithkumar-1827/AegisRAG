"use client";

import { useEffect } from "react";
import { Activity, Trash2, UploadCloud } from "lucide-react";
import { useAgentStore } from "@/store/useAgentStore";

function StatusPill({ label, state }: { label: string; state?: string }) {
  const isHealthy = state === "healthy";
  const isUnknown = !state;

  return (
    <div
      className="flex items-center gap-2 rounded-full border border-hairline bg-surface-1 px-3 py-1.5 text-[13px] font-medium tracking-[-0.13px] text-ink-muted"
      title={`${label}: ${state ?? "checking..."}`}
    >
      <span
        className={`h-2 w-2 rounded-full ${
          isUnknown
            ? "animate-pulse bg-ink-muted"
            : isHealthy
            ? "bg-semantic-success"
            : "bg-red-500"
        }`}
      />
      <span>{label}</span>
      <span className={isHealthy ? "text-ink" : isUnknown ? "text-ink-muted" : "text-red-400"}>
        {isUnknown ? "Checking" : isHealthy ? "Healthy" : "Down"}
      </span>
    </div>
  );
}

export function Header() {
  const health = useAgentStore((s) => s.health);
  const refreshHealth = useAgentStore((s) => s.refreshHealth);
  const setIngestModalOpen = useAgentStore((s) => s.setIngestModalOpen);
  const clearChat = useAgentStore((s) => s.clearChat);
  const messagesCount = useAgentStore((s) => s.messages.length);

  useEffect(() => {
    void refreshHealth();
    const timer = setInterval(() => {
      void refreshHealth();
    }, 15000);
    return () => clearInterval(timer);
  }, [refreshHealth]);

  return (
    <header className="flex min-h-[60px] flex-wrap items-center justify-between gap-3 border-b border-hairline-soft bg-canvas px-5 py-2.5">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-full border border-hairline bg-surface-1 text-ink">
          <Activity className="h-4 w-4" />
        </div>
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="font-display text-[17px] font-medium tracking-[-0.5px] text-ink">
              AegisRAG
            </h1>
            <span className="hidden rounded-[6px] border border-hairline bg-surface-1 px-2 py-0.5 font-mono text-[11px] text-ink-muted sm:inline-block">
              Enterprise Hybrid Agentic RAG
            </span>
          </div>
          <p className="text-[12px] tracking-[-0.12px] text-ink-muted">
            PgBouncer CQRS &middot; Qdrant Hybrid RRF &middot; Redis Semantic Cache &middot; sqlglot AST
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <div className="hidden items-center gap-2 lg:flex">
          <StatusPill label="Postgres" state={health?.services.postgres} />
          <StatusPill label="Qdrant" state={health?.services.qdrant} />
          <StatusPill label="Redis" state={health?.services.redis} />
        </div>

        <div className="flex items-center gap-2 lg:hidden">
          <StatusPill
            label="Systems"
            state={health?.status === "healthy" ? "healthy" : health ? "degraded" : undefined}
          />
        </div>

        {messagesCount > 0 && (
          <button
            type="button"
            onClick={clearChat}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full bg-surface-1 px-4 py-2 text-[14px] font-medium tracking-[-0.14px] text-ink transition hover:bg-surface-2 active:scale-[0.98]"
          >
            <Trash2 className="h-3.5 w-3.5 text-ink-muted" />
            Clear
          </button>
        )}

        <button
          type="button"
          onClick={() => setIngestModalOpen(true)}
          className="inline-flex min-h-[38px] items-center gap-2 rounded-full bg-white px-4 py-2 text-[14px] font-medium tracking-[-0.14px] text-black transition hover:bg-neutral-200 active:scale-[0.98]"
        >
          <UploadCloud className="h-4 w-4" />
          Upload Knowledge
        </button>
      </div>
    </header>
  );
}
