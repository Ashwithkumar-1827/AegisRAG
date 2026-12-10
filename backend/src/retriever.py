"""Qdrant Hybrid Retriever combining Dense Semantic + Sparse BM25 via RRF."""

from __future__ import annotations

import asyncio
import uuid
from functools import lru_cache
from typing import Any, Sequence

from fastembed import SparseTextEmbedding
from qdrant_client import AsyncQdrantClient, models

from config.settings import get_settings
from src.llm_factory import embed_query
from src.schemas import VectorChunk

SPARSE_MODEL_NAME = "Qdrant/bm25"


@lru_cache(maxsize=1)
def _get_sparse_model() -> SparseTextEmbedding:
    """Lazily load and cache the local FastEmbed BM25 sparse encoder."""
    return SparseTextEmbedding(model_name=SPARSE_MODEL_NAME)


def encode_sparse_texts(texts: Sequence[str]) -> list[models.SparseVector]:
    """Generate Qdrant SparseVector objects synchronously (run via asyncio.to_thread)."""
    if not texts:
        return []
    sparse_model = _get_sparse_model()
    embeddings = list(sparse_model.embed(list(texts)))
    return [
        models.SparseVector(
            indices=emb.indices.tolist(),
            values=emb.values.tolist(),
        )
        for emb in embeddings
    ]


def deterministic_chunk_id(source: str, chunk_index: int) -> str:
    """Return a deterministic UUIDv5 so re-ingesting a file is idempotent."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"enterprise-rag://{source}#{chunk_index}"))


class QdrantHybridRetriever:
    """Manages Qdrant collection schema, idempotent upserts, and RRF hybrid search."""

    def __init__(self) -> None:
        self._client: AsyncQdrantClient | None = None
        self._client_loop: asyncio.AbstractEventLoop | None = None

    def _get_client(self) -> AsyncQdrantClient:
        """Return an AsyncQdrantClient bound to the current running event loop."""
        loop = asyncio.get_running_loop()
        if self._client is None or self._client_loop is not loop:
            settings = get_settings()
            self._client = AsyncQdrantClient(
                url=settings.qdrant_url,
                timeout=15.0,
                check_compatibility=False,
            )
            self._client_loop = loop
        return self._client

    async def close(self) -> None:
        """Close the active Qdrant async client."""
        if self._client is not None:
            await self._client.close()
            self._client = None
            self._client_loop = None

    async def health_check(self) -> bool:
        """Verify Qdrant cluster reachability."""
        try:
            client = self._get_client()
            await client.get_collections()
            return True
        except Exception:
            return False

    async def ensure_collection(self) -> None:
        """Create the hybrid dense+sparse collection and payload indexes if absent."""
        settings = get_settings()
        client = self._get_client()

        exists = await client.collection_exists(settings.qdrant_collection)
        if not exists:
            await client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config={
                    "dense": models.VectorParams(
                        size=settings.embedding_dim,
                        distance=models.Distance.COSINE,
                    )
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(
                        modifier=models.Modifier.IDF,
                    )
                },
            )
            await client.create_payload_index(
                collection_name=settings.qdrant_collection,
                field_name="source",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
            await client.create_payload_index(
                collection_name=settings.qdrant_collection,
                field_name="category",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

    async def upsert_chunks(
        self,
        chunks: Sequence[dict[str, Any]],
        dense_vectors: Sequence[Sequence[float]],
        sparse_vectors: Sequence[models.SparseVector],
    ) -> int:
        """Idempotently upsert chunk payloads with named dense and sparse vectors."""
        if not chunks:
            return 0
        await self.ensure_collection()
        settings = get_settings()
        client = self._get_client()

        points = []
        for chunk, dense, sparse in zip(chunks, dense_vectors, sparse_vectors, strict=True):
            source = str(chunk["source"])
            chunk_index = int(chunk["chunk_index"])
            point_id = deterministic_chunk_id(source, chunk_index)
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        "dense": list(dense),
                        "sparse": sparse,
                    },
                    payload={
                        "content": chunk["content"],
                        "source": source,
                        "chunk_index": chunk_index,
                        "category": chunk.get("category", "policy"),
                        "metadata": chunk.get("metadata", {}),
                    },
                )
            )

        await client.upsert(
            collection_name=settings.qdrant_collection,
            points=points,
            wait=True,
        )
        return len(points)

    @staticmethod
    def _build_filter(
        source_filter: str | None = None,
        category_filter: str | None = None,
    ) -> models.Filter | None:
        """Construct optional Qdrant payload pre-filter."""
        conditions: list[models.FieldCondition] = []
        if source_filter:
            conditions.append(
                models.FieldCondition(
                    key="source",
                    match=models.MatchValue(value=source_filter),
                )
            )
        if category_filter:
            conditions.append(
                models.FieldCondition(
                    key="category",
                    match=models.MatchValue(value=category_filter),
                )
            )
        return models.Filter(must=conditions) if conditions else None

    async def hybrid_search(
        self,
        query: str,
        top_k: int = 4,
        source_filter: str | None = None,
        category_filter: str | None = None,
        dense_override: Sequence[float] | None = None,
    ) -> list[VectorChunk]:
        """Run simultaneous Dense + Sparse BM25 search fused with Reciprocal Rank Fusion."""
        await self.ensure_collection()
        settings = get_settings()
        client = self._get_client()

        if dense_override is not None:
            dense_vec = list(dense_override)
            sparse_vecs = await asyncio.to_thread(encode_sparse_texts, [query])
        else:
            dense_vec, sparse_vecs = await asyncio.gather(
                embed_query(query),
                asyncio.to_thread(encode_sparse_texts, [query]),
            )

        sparse_vec = sparse_vecs[0]
        qdrant_filter = self._build_filter(source_filter, category_filter)
        prefetch_limit = max(top_k * 3, 12)

        response = await client.query_points(
            collection_name=settings.qdrant_collection,
            prefetch=[
                models.Prefetch(
                    query=dense_vec,
                    using="dense",
                    limit=prefetch_limit,
                    filter=qdrant_filter,
                ),
                models.Prefetch(
                    query=sparse_vec,
                    using="sparse",
                    limit=prefetch_limit,
                    filter=qdrant_filter,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )

        chunks: list[VectorChunk] = []
        for point in response.points:
            payload = point.payload or {}
            chunks.append(
                VectorChunk(
                    id=str(point.id),
                    content=str(payload.get("content", "")),
                    source=str(payload.get("source", "unknown")),
                    chunk_index=int(payload.get("chunk_index", 0)),
                    score=round(float(point.score or 0.0), 4),
                    metadata={
                        "category": payload.get("category", "policy"),
                        **(payload.get("metadata") or {}),
                    },
                )
            )
        return chunks


hybrid_retriever = QdrantHybridRetriever()
