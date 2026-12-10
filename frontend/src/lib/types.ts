export type RouteType = "SQL" | "VECTOR" | "HYBRID" | "FALLBACK";
export type CacheStatus = "EXACT_HIT" | "SEMANTIC_HIT" | "MISS";
export type StepStatus = "running" | "completed" | "failed" | "skipped";
export type InspectorTab = "sql" | "vector" | "latency";

export interface SqlTrace {
  sql: string | null;
  validated_sql: string | null;
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  retry_count: number;
  error: string | null;
}

export interface VectorChunk {
  id: string;
  content: string;
  source: string;
  chunk_index: number;
  score: number;
  metadata: Record<string, unknown>;
}

export interface LatencyBreakdown {
  cache_lookup_ms: number;
  routing_ms: number;
  retrieval_parallel_ms: number;
  synthesis_ms: number;
  total_ms: number;
}

export interface ExecutionTrace {
  route: RouteType;
  confidence: number;
  cache_status: CacheStatus;
  cache_similarity: number | null;
  sql_trace: SqlTrace | null;
  vector_chunks: VectorChunk[];
  latency: LatencyBreakdown;
  citations: string[];
}

export interface StepEvent {
  node: string;
  status: StepStatus;
  label: string;
  metadata: Record<string, unknown>;
}

export interface TokenEvent {
  content: string;
}

export interface ErrorEvent {
  code: string;
  message: string;
  detail?: string | null;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  services: {
    postgres: string;
    qdrant: string;
    redis: string;
    [key: string]: string;
  };
}

export interface IngestResponse {
  job_id: string;
  filename: string;
  status: string;
}

export interface JobStatusResponse {
  job_id: string;
  state: string;
  progress: number;
  chunks_indexed: number;
  error: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  trace?: ExecutionTrace | null;
  error?: ErrorEvent | null;
  isStreaming?: boolean;
}
