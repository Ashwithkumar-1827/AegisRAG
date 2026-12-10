"""FastAPI Async Gateway with SSE Observability Streaming, Rate Limiting & Async Ingestion."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from config.settings import get_settings
from src.cache import two_tier_cache
from src.database import db_manager
from src.graph import hybrid_parallel_node, sql_pipeline_node, vector_pipeline_node
from src.nodes import AgentState, extract_citations, router_node, stream_synthesized_answer
from src.retriever import hybrid_retriever
from src.schemas import (
    ErrorEvent,
    ExecutionTrace,
    HealthResponse,
    IngestResponse,
    JobStatusResponse,
    LatencyBreakdown,
    QueryRequest,
    QueryResponse,
    SqlTrace,
    StepEvent,
    TokenEvent,
    VectorChunk,
)
from src.worker import celery_app, ingest_document_task

ALLOWED_UPLOAD_EXTENSIONS = {".md", ".txt", ".pdf"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize asyncpg PgBouncer pool on boot and close all clients cleanly on shutdown."""
    try:
        await db_manager.init_pool()
    except Exception:
        # Allow API boot even if DB is temporarily unreachable; /health reports exact state
        pass
    yield
    await asyncio.gather(
        db_manager.close_pool(),
        hybrid_retriever.close(),
        two_tier_cache.close(),
        return_exceptions=True,
    )


app = FastAPI(
    title="Enterprise Hybrid Agentic RAG API",
    version="1.0.0",
    description="High-scale Hybrid Agentic RAG with Glass-Box SSE observability and Zero-Trust SQL.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _sse_format(event: str, data: dict) -> str:
    """Format a structured Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Check live health of Postgres (via PgBouncer), Qdrant, and Redis concurrently."""
    pg_ok, qdrant_ok, redis_ok = await asyncio.gather(
        db_manager.health_check(),
        hybrid_retriever.health_check(),
        two_tier_cache.health_check(),
    )
    services = {
        "postgres": "healthy" if pg_ok else "unhealthy",
        "qdrant": "healthy" if qdrant_ok else "unhealthy",
        "redis": "healthy" if redis_ok else "unhealthy",
    }
    overall = "healthy" if all([pg_ok, qdrant_ok, redis_ok]) else "degraded"
    return HealthResponse(status=overall, services=services)


@app.post(
    "/api/v1/ingest",
    response_model=IngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def ingest_document(file: UploadFile = File(...)) -> IngestResponse:
    """Accept chunked document upload, stage to shared volume, and enqueue Celery ingestion."""
    settings = get_settings()
    original_name = Path(file.filename or "document.txt").name
    suffix = Path(original_name).suffix.lower()

    if suffix not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{suffix}'. Allowed: {sorted(ALLOWED_UPLOAD_EXTENSIONS)}",
        )

    staging_dir = Path(settings.staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    staged_path = staging_dir / f"{uuid.uuid4().hex}_{original_name}"

    total_bytes = 0
    try:
        with staged_path.open("wb") as out:
            while chunk := await file.read(65536):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Uploaded file exceeds 25 MB limit.",
                    )
                out.write(chunk)
    except HTTPException:
        staged_path.unlink(missing_ok=True)
        raise

    task = ingest_document_task.delay(str(staged_path), original_name)
    return IngestResponse(job_id=task.id, filename=original_name, status="accepted")


@app.get("/api/v1/ingest/{job_id}", response_model=JobStatusResponse)
async def get_ingest_status(job_id: str) -> JobStatusResponse:
    """Poll Celery task state and indexing progress for IngestModal."""
    result = celery_app.AsyncResult(job_id)
    state = result.state
    progress = 0
    chunks_indexed = 0
    error: str | None = None

    if state == "PENDING":
        progress = 5
    elif state == "STARTED":
        progress = 10
    elif state == "PROGRESS" and isinstance(result.info, dict):
        progress = int(result.info.get("progress", 25))
        chunks_indexed = int(result.info.get("chunks_indexed", 0))
    elif state == "SUCCESS":
        progress = 100
        if isinstance(result.result, dict):
            chunks_indexed = int(result.result.get("chunks_indexed", 0))
    elif state == "FAILURE":
        progress = 0
        error = str(result.info)

    return JobStatusResponse(
        job_id=job_id,
        state=state,
        progress=progress,
        chunks_indexed=chunks_indexed,
        error=error,
    )


async def _execute_query_stream(query: str) -> AsyncGenerator[str, None]:
    """Run Cache -> Router -> Parallel Retrieval -> Streaming Synthesis and emit SSE frames."""
    total_start = time.perf_counter()

    # 1. Two-Tier Cache Lookup
    yield _sse_format(
        "step",
        StepEvent(
            node="cache",
            status="running",
            label="Checking Exact & Semantic Cache...",
        ).model_dump(),
    )
    cache_start = time.perf_counter()
    cached = await two_tier_cache.lookup(query)
    cache_ms = round((time.perf_counter() - cache_start) * 1000, 2)

    if cached is not None:
        hit_type = cached["cache_status"]
        sim = cached.get("cache_similarity")
        yield _sse_format(
            "step",
            StepEvent(
                node="cache",
                status="completed",
                label=f"{hit_type} ({cache_ms}ms)",
                metadata={"cache_status": hit_type, "similarity": sim},
            ).model_dump(),
        )

        raw_trace = dict(cached["trace"])
        raw_trace["cache_status"] = hit_type
        raw_trace["cache_similarity"] = sim
        raw_trace["latency"] = {
            "cache_lookup_ms": cache_ms,
            "routing_ms": 0.0,
            "retrieval_parallel_ms": 0.0,
            "synthesis_ms": 0.0,
            "total_ms": round((time.perf_counter() - total_start) * 1000, 2),
        }
        trace = ExecutionTrace.model_validate(raw_trace)
        yield _sse_format("trace", trace.model_dump())

        answer = str(cached["answer"])
        for idx in range(0, len(answer), 48):
            yield _sse_format("token", TokenEvent(content=answer[idx : idx + 48]).model_dump())
            await asyncio.sleep(0.005)
        yield _sse_format("done", {"status": "completed"})
        return

    yield _sse_format(
        "step",
        StepEvent(
            node="cache",
            status="completed",
            label="Cache Miss — Running Agentic Pipeline",
            metadata={"cache_status": "MISS"},
        ).model_dump(),
    )

    # 2. Intent & Confidence Routing
    yield _sse_format(
        "step",
        StepEvent(
            node="router",
            status="running",
            label="Routing Intent & Guardrails...",
        ).model_dump(),
    )
    state: AgentState = {"query": query}
    router_out = await router_node(state)
    state.update(router_out)

    route = state["route"]
    confidence = float(state["confidence"])
    conf_pct = round(confidence * 100)
    yield _sse_format(
        "step",
        StepEvent(
            node="router",
            status="completed",
            label=f"Routing Intent ({route}, {conf_pct}%)",
            metadata={
                "route": route,
                "confidence": confidence,
                "reasoning": state.get("routing_reasoning", ""),
            },
        ).model_dump(),
    )

    # Guardrail Rejection / Fallback short-circuit
    if route == "FALLBACK":
        if state.get("is_malicious"):
            yield _sse_format(
                "error",
                ErrorEvent(
                    code="SECURITY_GUARDRAIL_BLOCKED",
                    message="Blocked by Zero-Trust SQL & Prompt Injection Guardrail.",
                    detail=state.get("routing_reasoning"),
                ).model_dump(),
            )
        fallback_trace = ExecutionTrace(
            route="FALLBACK",
            confidence=confidence,
            cache_status="MISS",
            latency=LatencyBreakdown(
                cache_lookup_ms=cache_ms,
                routing_ms=float(state.get("routing_ms", 0.0)),
                total_ms=round((time.perf_counter() - total_start) * 1000, 2),
            ),
        )
        yield _sse_format("trace", fallback_trace.model_dump())
        async for token in stream_synthesized_answer(state):
            yield _sse_format("token", TokenEvent(content=token).model_dump())
        yield _sse_format("done", {"status": "completed"})
        return

    # 3. Retrieval Execution (SQL / Vector / Parallel Hybrid)
    retrieval_labels = {
        "SQL": "Validating SQL AST & Querying PgBouncer...",
        "VECTOR": "Executing Qdrant Hybrid Dense + BM25 Search...",
        "HYBRID": "Executing Parallel SQL & Vector Search...",
    }
    yield _sse_format(
        "step",
        StepEvent(
            node="retrieval",
            status="running",
            label=retrieval_labels[route],
        ).model_dump(),
    )

    try:
        if route == "SQL":
            ret_out = await sql_pipeline_node(state)
        elif route == "VECTOR":
            ret_out = await vector_pipeline_node(state)
        else:
            ret_out = await hybrid_parallel_node(state)
        state.update(ret_out)
    except Exception as exc:
        yield _sse_format(
            "error",
            ErrorEvent(
                code="RETRIEVAL_ERROR",
                message="Retrieval stage failed.",
                detail=str(exc),
            ).model_dump(),
        )
        yield _sse_format("done", {"status": "failed"})
        return

    sql_trace: SqlTrace | None = state.get("sql_trace")
    vector_chunks: list[VectorChunk] = state.get("vector_chunks", [])

    if sql_trace and sql_trace.error and "AST Security Violation" in sql_trace.error:
        yield _sse_format(
            "error",
            ErrorEvent(
                code="SQL_AST_BLOCKED",
                message="Generated SQL violated Zero-Trust AST policy.",
                detail=sql_trace.error,
            ).model_dump(),
        )

    yield _sse_format(
        "step",
        StepEvent(
            node="retrieval",
            status="completed",
            label=(
                f"Retrieved "
                f"{f'{sql_trace.row_count} SQL rows' if sql_trace else ''}"
                f"{' & ' if sql_trace and vector_chunks else ''}"
                f"{f'{len(vector_chunks)} policy chunks' if vector_chunks else ''}"
            ).strip(),
            metadata={
                "sql_rows": sql_trace.row_count if sql_trace else 0,
                "sql_retries": sql_trace.retry_count if sql_trace else 0,
                "vector_chunks": len(vector_chunks),
            },
        ).model_dump(),
    )

    # 4. Grounded Streaming Synthesis
    yield _sse_format(
        "step",
        StepEvent(
            node="synthesizer",
            status="running",
            label="Synthesizing Grounded Answer...",
        ).model_dump(),
    )

    # Emit preliminary trace so InspectorPane populates immediately while answer streams
    prelim_trace = ExecutionTrace(
        route=route,
        confidence=confidence,
        cache_status="MISS",
        sql_trace=sql_trace,
        vector_chunks=vector_chunks,
        latency=LatencyBreakdown(
            cache_lookup_ms=cache_ms,
            routing_ms=float(state.get("routing_ms", 0.0)),
            retrieval_parallel_ms=float(state.get("retrieval_parallel_ms", 0.0)),
            synthesis_ms=0.0,
            total_ms=round((time.perf_counter() - total_start) * 1000, 2),
        ),
    )
    yield _sse_format("trace", prelim_trace.model_dump())

    synth_start = time.perf_counter()
    answer_parts: list[str] = []
    try:
        async for token in stream_synthesized_answer(state):
            answer_parts.append(token)
            yield _sse_format("token", TokenEvent(content=token).model_dump())
    except Exception as exc:
        yield _sse_format(
            "error",
            ErrorEvent(
                code="LLM_SYNTHESIS_ERROR",
                message="Failed to generate synthesized response. Check your LLM provider configuration.",
                detail=str(exc),
            ).model_dump(),
        )
        yield _sse_format("done", {"status": "failed"})
        return

    synthesis_ms = round((time.perf_counter() - synth_start) * 1000, 2)
    total_ms = round((time.perf_counter() - total_start) * 1000, 2)
    full_answer = "".join(answer_parts).strip()

    final_trace = ExecutionTrace(
        route=route,
        confidence=confidence,
        cache_status="MISS",
        sql_trace=sql_trace,
        vector_chunks=vector_chunks,
        latency=LatencyBreakdown(
            cache_lookup_ms=cache_ms,
            routing_ms=float(state.get("routing_ms", 0.0)),
            retrieval_parallel_ms=float(state.get("retrieval_parallel_ms", 0.0)),
            synthesis_ms=synthesis_ms,
            total_ms=total_ms,
        ),
        citations=extract_citations(full_answer),
    )

    yield _sse_format("trace", final_trace.model_dump())
    yield _sse_format(
        "step",
        StepEvent(
            node="synthesizer",
            status="completed",
            label=f"Completed in {total_ms}ms",
        ).model_dump(),
    )
    yield _sse_format("done", {"status": "completed"})

    # Persist to Tier-1 Redis & Tier-2 Qdrant Cache (only when retrieval succeeded cleanly)
    if not (sql_trace and sql_trace.error):
        await two_tier_cache.store(query, full_answer, final_trace)


@app.post("/api/v1/query")
async def query_agent(payload: QueryRequest, request: Request):
    """Query the Hybrid Agentic RAG pipeline via SSE stream or single JSON response."""
    client_ip = request.client.host if request.client else "anonymous"
    allowed, _ = await two_tier_cache.check_rate_limit(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a minute before retrying.",
        )

    if payload.stream:
        return StreamingResponse(
            _execute_query_stream(payload.query),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Non-streaming JSON mode (used by evals & Locust load tests)
    total_start = time.perf_counter()
    cache_start = time.perf_counter()
    cached = await two_tier_cache.lookup(payload.query)
    cache_ms = round((time.perf_counter() - cache_start) * 1000, 2)

    if cached is not None:
        raw_trace = dict(cached["trace"])
        raw_trace["cache_status"] = cached["cache_status"]
        raw_trace["cache_similarity"] = cached.get("cache_similarity")
        raw_trace["latency"] = {
            "cache_lookup_ms": cache_ms,
            "routing_ms": 0.0,
            "retrieval_parallel_ms": 0.0,
            "synthesis_ms": 0.0,
            "total_ms": round((time.perf_counter() - total_start) * 1000, 2),
        }
        return QueryResponse(
            answer=str(cached["answer"]),
            trace=ExecutionTrace.model_validate(raw_trace),
        )

    from src.graph import agent_graph

    result = await agent_graph.ainvoke({"query": payload.query})
    total_ms = round((time.perf_counter() - total_start) * 1000, 2)

    sql_trace = result.get("sql_trace")
    trace = ExecutionTrace(
        route=result.get("route", "FALLBACK"),
        confidence=float(result.get("confidence", 0.0)),
        cache_status="MISS",
        sql_trace=sql_trace,
        vector_chunks=result.get("vector_chunks", []),
        latency=LatencyBreakdown(
            cache_lookup_ms=cache_ms,
            routing_ms=float(result.get("routing_ms", 0.0)),
            retrieval_parallel_ms=float(result.get("retrieval_parallel_ms", 0.0)),
            synthesis_ms=float(result.get("synthesis_ms", 0.0)),
            total_ms=total_ms,
        ),
        citations=result.get("citations", []),
    )
    answer = str(result.get("answer", ""))
    if not (sql_trace and sql_trace.error):
        await two_tier_cache.store(payload.query, answer, trace)

    return QueryResponse(answer=answer, trace=trace)
