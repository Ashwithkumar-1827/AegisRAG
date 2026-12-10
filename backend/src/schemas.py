"""Pydantic v2 API and SSE telemetry contracts shared with the Next.js frontend."""

from typing import Any, Literal
from pydantic import BaseModel, Field

RouteType = Literal["SQL", "VECTOR", "HYBRID", "FALLBACK"]
CacheStatus = Literal["EXACT_HIT", "SEMANTIC_HIT", "MISS"]
StepStatus = Literal["running", "completed", "failed", "skipped"]


class QueryRequest(BaseModel):
    """Incoming user query payload for POST /api/v1/query."""

    query: str = Field(..., min_length=1, max_length=2000)
    stream: bool = True
    session_id: str | None = None


class RouterDecision(BaseModel):
    """Structured output returned by the Intent & Confidence Router."""

    route: RouteType
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str
    is_malicious: bool = False


class SqlTrace(BaseModel):
    """Telemetry for SQL generation, AST validation, retries, and rows."""

    sql: str | None = None
    validated_sql: str | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0
    retry_count: int = 0
    error: str | None = None


class VectorChunk(BaseModel):
    """Retrieved Qdrant hybrid chunk with RRF fusion score and source metadata."""

    id: str
    content: str
    source: str
    chunk_index: int = 0
    score: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class LatencyBreakdown(BaseModel):
    """Stage-by-stage millisecond timings for the LatencyWaterfall UI."""

    cache_lookup_ms: float = 0.0
    routing_ms: float = 0.0
    retrieval_parallel_ms: float = 0.0
    synthesis_ms: float = 0.0
    total_ms: float = 0.0


class ExecutionTrace(BaseModel):
    """Complete Glass-Box observability payload emitted via SSE `event: trace`."""

    route: RouteType
    confidence: float = Field(..., ge=0.0, le=1.0)
    cache_status: CacheStatus = "MISS"
    cache_similarity: float | None = None
    sql_trace: SqlTrace | None = None
    vector_chunks: list[VectorChunk] = Field(default_factory=list)
    latency: LatencyBreakdown = Field(default_factory=LatencyBreakdown)
    citations: list[str] = Field(default_factory=list)


class QueryResponse(BaseModel):
    """Non-streaming JSON response for POST /api/v1/query when stream=false."""

    answer: str
    trace: ExecutionTrace


class StepEvent(BaseModel):
    """SSE `event: step` payload for live progress pills in ChatPane."""

    node: str
    status: StepStatus
    label: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class TokenEvent(BaseModel):
    """SSE `event: token` payload for streaming markdown answer chunks."""

    content: str


class ErrorEvent(BaseModel):
    """SSE `event: error` payload for guardrail rejections or runtime errors."""

    code: str
    message: str
    detail: str | None = None


class HealthResponse(BaseModel):
    """Live dependency health response for GET /health."""

    status: Literal["healthy", "degraded"]
    services: dict[str, str]


class IngestResponse(BaseModel):
    """Response for POST /api/v1/ingest async Celery enqueue."""

    job_id: str
    filename: str
    status: str = "accepted"


class JobStatusResponse(BaseModel):
    """Progress response for GET /api/v1/ingest/{job_id}."""

    job_id: str
    state: str
    progress: int = Field(default=0, ge=0, le=100)
    chunks_indexed: int = 0
    error: str | None = None
