"""Compiled async cyclic LangGraph workflow with parallel HYBRID fan-out."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from config.settings import get_settings
from src.nodes import (
    AgentState,
    router_node,
    sql_executor_node,
    sql_generator_node,
    synthesizer_node,
    vector_retriever_node,
)


def _should_retry_sql(state: AgentState) -> Literal["sql_generator", "done"]:
    """Cyclic self-healing edge: retry SQL generation on Postgres error up to max_retries."""
    settings = get_settings()
    if state.get("sql_error") and int(state.get("sql_retry_count", 0)) < settings.sql_max_retries:
        return "sql_generator"
    return "done"


def build_sql_subgraph():
    """Compile the cyclic self-healing SQL subgraph (sql_generator <-> sql_executor)."""
    builder = StateGraph(AgentState)
    builder.add_node("sql_generator", sql_generator_node)
    builder.add_node("sql_executor", sql_executor_node)

    builder.add_edge(START, "sql_generator")
    builder.add_edge("sql_generator", "sql_executor")
    builder.add_conditional_edges(
        "sql_executor",
        _should_retry_sql,
        {
            "sql_generator": "sql_generator",
            "done": END,
        },
    )
    return builder.compile()


sql_subgraph = build_sql_subgraph()


async def sql_pipeline_node(state: AgentState) -> dict[str, Any]:
    """Execute the cyclic SQL subgraph and record retrieval latency."""
    t0 = time.perf_counter()
    result = await sql_subgraph.ainvoke(
        {
            "query": state["query"],
            "sql_retry_count": 0,
        }
    )
    return {
        "generated_sql": result.get("generated_sql"),
        "sql_trace": result.get("sql_trace"),
        "sql_error": result.get("sql_error"),
        "sql_retry_count": result.get("sql_retry_count", 0),
        "retrieval_parallel_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


async def vector_pipeline_node(state: AgentState) -> dict[str, Any]:
    """Execute Qdrant Hybrid RRF retrieval and record retrieval latency."""
    t0 = time.perf_counter()
    result = await vector_retriever_node(state)
    return {
        "vector_chunks": result.get("vector_chunks", []),
        "retrieval_parallel_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


async def hybrid_parallel_node(state: AgentState) -> dict[str, Any]:
    """Fan out SQL self-healing pipeline and Vector retrieval concurrently via asyncio.gather()."""
    t0 = time.perf_counter()
    sql_task = sql_subgraph.ainvoke({"query": state["query"], "sql_retry_count": 0})
    vec_task = vector_retriever_node(state)

    sql_result, vec_result = await asyncio.gather(sql_task, vec_task)

    return {
        "generated_sql": sql_result.get("generated_sql"),
        "sql_trace": sql_result.get("sql_trace"),
        "sql_error": sql_result.get("sql_error"),
        "sql_retry_count": sql_result.get("sql_retry_count", 0),
        "vector_chunks": vec_result.get("vector_chunks", []),
        "retrieval_parallel_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def _route_after_classifier(
    state: AgentState,
) -> Literal["sql_pipeline", "vector_pipeline", "hybrid_parallel", "synthesizer"]:
    """Conditional routing edge based on Intent & Confidence Router decision."""
    route = state.get("route", "FALLBACK")
    if route == "SQL":
        return "sql_pipeline"
    if route == "VECTOR":
        return "vector_pipeline"
    if route == "HYBRID":
        return "hybrid_parallel"
    return "synthesizer"


def build_agent_graph():
    """Compile the full async Enterprise Hybrid Agentic RAG LangGraph."""
    builder = StateGraph(AgentState)

    builder.add_node("router", router_node)
    builder.add_node("sql_pipeline", sql_pipeline_node)
    builder.add_node("vector_pipeline", vector_pipeline_node)
    builder.add_node("hybrid_parallel", hybrid_parallel_node)
    builder.add_node("synthesizer", synthesizer_node)

    builder.add_edge(START, "router")
    builder.add_conditional_edges(
        "router",
        _route_after_classifier,
        {
            "sql_pipeline": "sql_pipeline",
            "vector_pipeline": "vector_pipeline",
            "hybrid_parallel": "hybrid_parallel",
            "synthesizer": "synthesizer",
        },
    )
    builder.add_edge("sql_pipeline", "synthesizer")
    builder.add_edge("vector_pipeline", "synthesizer")
    builder.add_edge("hybrid_parallel", "synthesizer")
    builder.add_edge("synthesizer", END)

    return builder.compile()


agent_graph = build_agent_graph()
