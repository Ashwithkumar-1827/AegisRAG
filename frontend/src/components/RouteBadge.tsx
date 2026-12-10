"use client";

import type { CacheStatus, RouteType } from "@/lib/types";

export function RouteBadge({
  route,
  confidence,
  cacheStatus,
  cacheSimilarity,
}: {
  route: RouteType;
  confidence: number;
  cacheStatus: CacheStatus;
  cacheSimilarity?: number | null;
}) {
  const confPct = Math.round(confidence * 100);
  const isCacheHit = cacheStatus === "EXACT_HIT" || cacheStatus === "SEMANTIC_HIT";
  const isFallback = route === "FALLBACK";
  const simText =
    cacheStatus === "SEMANTIC_HIT" && cacheSimilarity != null
      ? ` · ${(cacheSimilarity * 100).toFixed(1)}%`
      : "";

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span
        className={`tabular-nums-clean inline-flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1 font-mono text-[11px] font-medium tracking-wide ${
          isFallback
            ? "border-red-500/40 bg-red-500/10 text-red-400"
            : "border-hairline bg-surface-2 text-ink"
        }`}
      >
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            isFallback ? "bg-red-400" : "bg-accent-blue"
          }`}
        />
        <span>{route}</span>
        <span className="text-ink-muted">{confPct}%</span>
      </span>

      <span
        className={`tabular-nums-clean inline-flex items-center gap-1.5 rounded-[6px] border px-2.5 py-1 font-mono text-[11px] font-medium ${
          isCacheHit
            ? "border-accent-blue/40 bg-surface-2 text-accent-blue"
            : "border-hairline bg-canvas text-ink-muted"
        }`}
      >
        {isCacheHit && <span className="h-1.5 w-1.5 rounded-full bg-semantic-success" />}
        {cacheStatus}
        {simText}
      </span>
    </div>
  );
}
