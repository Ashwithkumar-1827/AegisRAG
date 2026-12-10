"use client";

import { Activity, Clock, Database, Eye, Layers } from "lucide-react";
import type { InspectorTab } from "@/lib/types";
import { useAgentStore } from "@/store/useAgentStore";
import { LatencyWaterfall } from "./LatencyWaterfall";
import { RouteBadge } from "./RouteBadge";
import { SqlInspector } from "./SqlInspector";
import { VectorInspector } from "./VectorInspector";

export function InspectorPane() {
  const messages = useAgentStore((s) => s.messages);
  const selectedMessageId = useAgentStore((s) => s.selectedMessageId);
  const activeTab = useAgentStore((s) => s.activeTab);
  const setActiveTab = useAgentStore((s) => s.setActiveTab);

  const assistantMessages = messages.filter((m) => m.role === "assistant");
  const selectedMsg =
    assistantMessages.find((m) => m.id === selectedMessageId) ??
    assistantMessages[assistantMessages.length - 1];

  const trace = selectedMsg?.trace;

  const tabs: { id: InspectorTab; label: string; icon: typeof Database; count?: number }[] = [
    {
      id: "sql",
      label: "SQL & Data",
      icon: Database,
      count: trace?.sql_trace ? trace.sql_trace.row_count : undefined,
    },
    {
      id: "vector",
      label: "Vector Context",
      icon: Layers,
      count: trace?.vector_chunks.length ? trace.vector_chunks.length : undefined,
    },
    {
      id: "latency",
      label: "Latency Waterfall",
      icon: Clock,
    },
  ];

  return (
    <aside className="flex h-full min-h-0 flex-col rounded-[20px] border border-hairline bg-canvas">
      {/* Inspector Header Telemetry */}
      <div className="border-b border-hairline-soft px-5 py-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Eye className="h-4 w-4 text-accent-blue" />
            <h2 className="text-[13px] font-medium uppercase tracking-wider text-ink">
              X-Ray Inspector
            </h2>
          </div>
          {trace && (
            <span className="tabular-nums-clean font-mono text-[12px] text-ink-muted">
              Confidence:{" "}
              <strong className="font-medium text-ink">
                {Math.round(trace.confidence * 100)}%
              </strong>
            </span>
          )}
        </div>

        {trace ? (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <RouteBadge
              route={trace.route}
              confidence={trace.confidence}
              cacheStatus={trace.cache_status}
              cacheSimilarity={trace.cache_similarity}
            />
            <span className="tabular-nums-clean font-mono text-[12px] text-ink-muted">
              Total: {trace.latency.total_ms.toFixed(1)} ms
            </span>
          </div>
        ) : (
          <p className="mt-1.5 text-[13px] tracking-[-0.13px] text-ink-muted">
            Select or run any query to inspect routing, SQL AST, RRF chunks &amp; latency.
          </p>
        )}
      </div>

      {/* DESIGN.md Pill Tab Switcher (Surface Lift = Active) */}
      <div className="flex flex-wrap gap-1.5 border-b border-hairline-soft bg-canvas px-4 py-2.5">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[13px] font-medium tracking-[-0.13px] transition ${
                isActive
                  ? "bg-surface-2 text-ink"
                  : "bg-transparent text-ink-muted hover:text-ink"
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${isActive ? "text-accent-blue" : "text-ink-muted"}`} />
              <span>{tab.label}</span>
              {tab.count !== undefined && (
                <span className="tabular-nums-clean rounded-full border border-hairline bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                  {tab.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto p-5">
        {!trace ? (
          <div className="flex h-full min-h-[260px] flex-col items-center justify-center rounded-[15px] border border-hairline bg-surface-1 p-6 text-center">
            <Activity className="mb-3 h-6 w-6 text-ink-muted" />
            <p className="text-[14px] font-medium text-ink">
              Awaiting Agent Telemetry
            </p>
            <p className="mt-1.5 max-w-xs text-[13px] leading-[1.4] text-ink-muted">
              Click any starter query on the left to inspect every SQL AST check, policy chunk,
              and millisecond timing.
            </p>
          </div>
        ) : activeTab === "sql" ? (
          <SqlInspector sqlTrace={trace.sql_trace} />
        ) : activeTab === "vector" ? (
          <VectorInspector chunks={trace.vector_chunks} />
        ) : (
          <LatencyWaterfall latency={trace.latency} />
        )}
      </div>
    </aside>
  );
}
