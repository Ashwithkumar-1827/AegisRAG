"""Two-Tier Distributed Cache (Redis Exact Hash + Qdrant Semantic Vector Cache)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from typing import Any, Sequence

import redis.asyncio as aioredis
from qdrant_client import AsyncQdrantClient, models

from config.settings import get_settings
from src.llm_factory import embed_query
from src.schemas import ExecutionTrace


def normalize_query(query: str) -> str:
    """Normalize whitespace and casing for consistent exact-match hashing."""
    return " ".join(query.strip().lower().split())


def query_sha256(query: str) -> str:
    """Return SHA-256 hex digest of the normalized query string."""
    return hashlib.sha256(normalize_query(query).encode("utf-8")).hexdigest()


class TwoTierCache:
    """Coordinates Tier-1 Redis exact cache, Tier-2 Qdrant semantic cache, and rate limiting."""

    def __init__(self) -> None:
        self._redis: aioredis.Redis | None = None
        self._redis_loop: asyncio.AbstractEventLoop | None = None
        self._qdrant: AsyncQdrantClient | None = None
        self._qdrant_loop: asyncio.AbstractEventLoop | None = None

    def _get_redis(self) -> aioredis.Redis:
        loop = asyncio.get_running_loop()
        if self._redis is None or self._redis_loop is not loop:
            settings = get_settings()
            self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            self._redis_loop = loop
        return self._redis

    def _get_qdrant(self) -> AsyncQdrantClient:
        loop = asyncio.get_running_loop()
        if self._qdrant is None or self._qdrant_loop is not loop:
            settings = get_settings()
            self._qdrant = AsyncQdrantClient(
                url=settings.qdrant_url,
                timeout=10.0,
                check_compatibility=False,
            )
            self._qdrant_loop = loop
        return self._qdrant

    async def close(self) -> None:
        """Close underlying Redis and Qdrant connections."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
            self._redis_loop = None
        if self._qdrant is not None:
            await self._qdrant.close()
            self._qdrant = None
            self._qdrant_loop = None

    async def health_check(self) -> bool:
        """Verify Redis connectivity via PING."""
        try:
            r = self._get_redis()
            return bool(await r.ping())
        except Exception:
            return False

    async def check_rate_limit(self, client_key: str) -> tuple[bool, int]:
        """Fixed-window 60-second Redis rate limiter. Returns (allowed, remaining)."""
        settings = get_settings()
        limit = settings.rate_limit_per_minute
        try:
            r = self._get_redis()
            window_key = f"ratelimit:{client_key}:{int(time.time() // 60)}"
            current = await r.incr(window_key)
            if current == 1:
                await r.expire(window_key, 65)
            allowed = current <= limit
            return allowed, max(0, limit - current)
        except Exception:
            # Fail open on transient Redis error so API remains available
            return True, limit

    async def ensure_semantic_collection(self) -> None:
        """Create Qdrant semantic_cache collection if missing."""
        settings = get_settings()
        client = self._get_qdrant()
        exists = await client.collection_exists(settings.qdrant_cache_collection)
        if not exists:
            await client.create_collection(
                collection_name=settings.qdrant_cache_collection,
                vectors_config=models.VectorParams(
                    size=settings.embedding_dim,
                    distance=models.Distance.COSINE,
                ),
            )

    async def lookup(
        self,
        query: str,
        dense_override: Sequence[float] | None = None,
    ) -> dict[str, Any] | None:
        """Check Tier-1 Redis exact match first, then Tier-2 Qdrant semantic match (>= 0.96)."""
        settings = get_settings()
        key = f"exact:{query_sha256(query)}"

        # --- Tier 1: Exact SHA-256 Hash Lookup in Redis (<5ms) ---
        try:
            r = self._get_redis()
            cached_raw = await r.get(key)
            if cached_raw:
                payload = json.loads(cached_raw)
                payload["cache_status"] = "EXACT_HIT"
                payload["cache_similarity"] = 1.0
                return payload
        except Exception:
            pass

        # --- Tier 2: Semantic Vector Lookup in Qdrant (cosine >= 0.96, 1h TTL) ---
        try:
            await self.ensure_semantic_collection()
            query_vec = (
                list(dense_override) if dense_override is not None else await embed_query(query)
            )
            client = self._get_qdrant()
            result = await client.query_points(
                collection_name=settings.qdrant_cache_collection,
                query=query_vec,
                score_threshold=settings.semantic_cache_threshold,
                limit=1,
                with_payload=True,
            )
            if result.points:
                hit = result.points[0]
                payload = hit.payload or {}
                created_at = float(payload.get("created_at", 0.0))
                if time.time() - created_at <= settings.semantic_cache_ttl_seconds:
                    return {
                        "answer": payload["answer"],
                        "trace": payload["trace"],
                        "cache_status": "SEMANTIC_HIT",
                        "cache_similarity": round(float(hit.score), 4),
                    }
                # Expired semantic entry: evict asynchronously
                await client.delete(
                    collection_name=settings.qdrant_cache_collection,
                    points_selector=models.PointIdsList(points=[hit.id]),
                )
        except Exception:
            pass

        return None

    async def store(
        self,
        query: str,
        answer: str,
        trace: ExecutionTrace,
        dense_override: Sequence[float] | None = None,
    ) -> None:
        """Persist response to both Tier-1 Redis exact cache and Tier-2 Qdrant semantic cache."""
        if trace.route == "FALLBACK":
            return

        settings = get_settings()
        trace_dict = trace.model_dump()
        serialized = json.dumps({"answer": answer, "trace": trace_dict})

        # Write Tier-1 Redis Exact Cache
        try:
            r = self._get_redis()
            key = f"exact:{query_sha256(query)}"
            await r.set(key, serialized, ex=settings.exact_cache_ttl_seconds)
        except Exception:
            pass

        # Write Tier-2 Qdrant Semantic Cache
        try:
            await self.ensure_semantic_collection()
            query_vec = (
                list(dense_override) if dense_override is not None else await embed_query(query)
            )
            point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"cache://{normalize_query(query)}"))
            client = self._get_qdrant()
            await client.upsert(
                collection_name=settings.qdrant_cache_collection,
                points=[
                    models.PointStruct(
                        id=point_id,
                        vector=query_vec,
                        payload={
                            "query": normalize_query(query),
                            "answer": answer,
                            "trace": trace_dict,
                            "created_at": time.time(),
                        },
                    )
                ],
                wait=False,
            )
        except Exception:
            pass


two_tier_cache = TwoTierCache()
