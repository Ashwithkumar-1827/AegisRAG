"use client";

import { useState } from "react";
import { AlertCircle, Check, Copy, Database, RefreshCw } from "lucide-react";
import type { SqlTrace } from "@/lib/types";

const SQL_KEYWORDS = new Set([
  "SELECT",
  "FROM",
  "WHERE",
  "JOIN",
  "INNER",
  "LEFT",
  "RIGHT",
  "ON",
  "AND",
  "OR",
  "NOT",
  "IN",
  "IS",
  "NULL",
  "AS",
  "ORDER",
  "BY",
  "GROUP",
  "HAVING",
  "LIMIT",
  "OFFSET",
  "DESC",
  "ASC",
  "ILIKE",
  "LIKE",
  "SUM",
  "COUNT",
  "AVG",
  "MAX",
  "MIN",
  "COALESCE",
  "DISTINCT",
  "WITH",
  "CASE",
  "WHEN",
  "THEN",
  "ELSE",
  "END",
]);

function HighlightedSql({ sql }: { sql: string }) {
  const tokens = sql.split(/(\s+|'[^']*'|\b\d+(?:\.\d+)?\b|[(),.;=<>!]+)/g);

  return (
    <pre className="overflow-x-auto rounded-[15px] border border-hairline bg-canvas p-4 font-mono text-[12px] leading-relaxed">
      <code>
        {tokens.map((tok, i) => {
          if (!tok) return null;
          if (tok.startsWith("'") && tok.endsWith("'")) {
            return (
              <span key={i} className="text-semantic-success">
                {tok}
              </span>
            );
          }
          if (/^\d+(?:\.\d+)?$/.test(tok)) {
            return (
              <span key={i} className="text-semantic-success">
                {tok}
              </span>
            );
          }
          if (SQL_KEYWORDS.has(tok.toUpperCase())) {
            return (
              <span key={i} className="font-medium text-accent-blue">
                {tok.toUpperCase()}
              </span>
            );
          }
          if (/^[(),.;=<>!]+$/.test(tok)) {
            return (
              <span key={i} className="text-ink-muted">
                {tok}
              </span>
            );
          }
          return (
            <span key={i} className="text-ink">
              {tok}
            </span>
          );
        })}
      </code>
    </pre>
  );
}

export function SqlInspector({ sqlTrace }: { sqlTrace?: SqlTrace | null }) {
  const [copied, setCopied] = useState(false);

  if (!sqlTrace) {
    return (
      <div className="flex h-60 flex-col items-center justify-center rounded-[15px] border border-hairline bg-surface-1 p-6 text-center">
        <Database className="mb-2.5 h-5 w-5 text-ink-muted" />
        <p className="text-[14px] font-medium text-ink">No SQL executed for this response.</p>
        <p className="mt-1 max-w-xs text-[13px] text-ink-muted">
          Run a SQL or Hybrid prompt to inspect the sqlglot-validated query and rows.
        </p>
      </div>
    );
  }

  const displaySql = sqlTrace.validated_sql || sqlTrace.sql || "";

  const handleCopy = async () => {
    if (!displaySql) return;
    await navigator.clipboard.writeText(displaySql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[14px] font-medium tracking-[-0.14px] text-ink">
            AST-Validated Query
          </span>
          <span
            className={`tabular-nums-clean inline-flex items-center gap-1 rounded-[6px] border px-2 py-0.5 font-mono text-[11px] ${
              sqlTrace.retry_count > 0
                ? "border-accent-blue/50 bg-surface-2 text-accent-blue"
                : "border-hairline bg-surface-1 text-ink-muted"
            }`}
          >
            <RefreshCw className="h-3 w-3" />
            {sqlTrace.retry_count}/2 Retries
          </span>
        </div>

        {displaySql && (
          <button
            type="button"
            onClick={() => void handleCopy()}
            className="inline-flex items-center gap-1.5 rounded-full border border-hairline bg-surface-1 px-3 py-1 text-[12px] font-medium text-ink transition hover:bg-surface-2"
          >
            {copied ? (
              <>
                <Check className="h-3 w-3 text-semantic-success" />
                Copied
              </>
            ) : (
              <>
                <Copy className="h-3 w-3 text-ink-muted" />
                Copy
              </>
            )}
          </button>
        )}
      </div>

      {displaySql && <HighlightedSql sql={displaySql} />}

      {sqlTrace.error && (
        <div className="flex items-start gap-2 rounded-[10px] border border-red-500/40 bg-red-500/10 p-3 text-[12px] text-red-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
          <div className="font-mono">{sqlTrace.error}</div>
        </div>
      )}

      <div>
        <div className="mb-2 flex items-center justify-between text-[13px]">
          <span className="font-medium text-ink">Returned Rows</span>
          <span className="tabular-nums-clean font-mono text-[12px] text-ink-muted">
            {sqlTrace.row_count} rows (cap 100)
          </span>
        </div>

        {sqlTrace.rows.length === 0 ? (
          <div className="rounded-[15px] border border-hairline bg-surface-1 p-5 text-center text-[13px] text-ink-muted">
            Query returned 0 rows.
          </div>
        ) : (
          <div className="max-h-72 overflow-auto rounded-[15px] border border-hairline bg-surface-1">
            <table className="w-full border-collapse text-left text-[13px]">
              <thead className="sticky top-0 bg-surface-2 text-[11px] uppercase tracking-wider text-ink-muted">
                <tr>
                  {sqlTrace.columns.map((col) => (
                    <th key={col} className="border-b border-hairline px-3.5 py-2.5 font-mono font-medium">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline-soft">
                {sqlTrace.rows.map((row, idx) => (
                  <tr key={idx} className="hover:bg-surface-2/60">
                    {sqlTrace.columns.map((col) => (
                      <td
                        key={col}
                        className="tabular-nums-clean whitespace-nowrap px-3.5 py-2.5 font-mono text-[12px] text-ink"
                      >
                        {row[col] === null || row[col] === undefined ? (
                          <span className="text-ink-muted">NULL</span>
                        ) : (
                          String(row[col])
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
