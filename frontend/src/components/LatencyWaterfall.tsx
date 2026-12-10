"use client";

import { Clock } from "lucide-react";
import type { LatencyBreakdown } from "@/lib/types";

interface StageBar {
  label: string;
  key: keyof LatencyBreakdown;
  barClass: string;
  description: string;
}

const STAGES: StageBar[] = [
  {
    label: "Cache Lookup",
    key: "cache_lookup_ms",
    barClass: "bg-white",
    description: "Tier-1 Redis SHA-256 + Tier-2 Qdrant semantic check",
  },
  {
    label: "Intent Routing",
    key: "routing_ms",
    barClass: "bg-ink-muted",
    description: "Structured LLM classification & security guardrail check",
  },
  {
    label: "Retrieval (Parallel)",
    key: "retrieval_parallel_ms",
    barClass: "bg-accent-blue",
    description: "sqlglot + PgBouncer SQL and/or Qdrant Hybrid RRF",
  },
  {
    label: "Response Synthesis",
    key: "synthesis_ms",
    barClass: "bg-white",
    description: "Grounded streaming markdown generation with citations",
  },
];

export function LatencyWaterfall({ latency }: { latency: LatencyBreakdown }) {
  const total = Math.max(latency.total_ms, 0.1);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between rounded-[15px] border border-hairline bg-surface-1 p-4">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-accent-blue" />
          <span className="text-[14px] font-medium tracking-[-0.14px] text-ink">
            End-to-End Tail Latency
          </span>
        </div>
        <span className="tabular-nums-clean font-mono text-[18px] font-medium text-ink">
          {latency.total_ms.toFixed(2)} ms
        </span>
      </div>

      <div className="space-y-4 rounded-[15px] border border-hairline bg-surface-1 p-4">
        {STAGES.map((stage) => {
          const val = latency[stage.key] ?? 0;
          const pct = Math.min(100, Math.max(val > 0 ? 3 : 0, (val / total) * 100));
          const sharePct = ((val / total) * 100).toFixed(1);

          return (
            <div key={stage.key} className="space-y-1.5">
              <div className="flex items-baseline justify-between gap-2 text-[13px]">
                <div className="min-w-0">
                  <span className="font-medium text-ink">{stage.label}</span>
                  <span className="ml-2 hidden text-[12px] text-ink-muted sm:inline">
                    {stage.description}
                  </span>
                </div>
                <span className="tabular-nums-clean shrink-0 font-mono text-[12px] text-ink">
                  {val.toFixed(2)} ms{" "}
                  <span className="text-ink-muted">({sharePct}%)</span>
                </span>
              </div>

              <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${stage.barClass}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
