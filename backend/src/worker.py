"""Celery background worker for decoupled document chunking, embedding, and Qdrant upsert."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable

from celery import Celery
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from config.settings import get_settings
from src.llm_factory import embed_texts_batched
from src.retriever import encode_sparse_texts, hybrid_retriever

settings = get_settings()

celery_app = Celery(
    "enterprise_rag_worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    result_expires=3600,
)


def extract_text_from_file(path: Path) -> str:
    """Read UTF-8 text from Markdown/TXT or extract pages from PDF files."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages).strip()
    return path.read_text(encoding="utf-8", errors="replace").strip()


def infer_category(filename: str) -> str:
    """Assign a clean metadata category based on filename conventions."""
    lower = filename.lower()
    if "sla" in lower or "refund" in lower:
        return "sla_policy"
    if "billing" in lower or "invoice" in lower:
        return "billing_policy"
    if "security" in lower or "governance" in lower:
        return "security_policy"
    return "uploaded_document"


async def ingest_file_async(
    file_path: str | Path,
    source_name: str | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Chunk a document, generate dense + sparse embeddings in batches of 64, and upsert to Qdrant."""
    cfg = get_settings()
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Staging file not found: {path}")

    source = source_name or path.name
    raw_text = extract_text_from_file(path)
    if not raw_text:
        return {"source": source, "chunks_indexed": 0, "status": "empty"}

    if progress_callback:
        progress_callback(15, 0)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=cfg.chunk_size,
        chunk_overlap=cfg.chunk_overlap,
        separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
    )
    texts = splitter.split_text(raw_text)
    category = infer_category(source)

    chunks = [
        {
            "content": chunk_text,
            "source": source,
            "chunk_index": idx,
            "category": category,
            "metadata": {"char_count": len(chunk_text)},
        }
        for idx, chunk_text in enumerate(texts)
    ]

    if progress_callback:
        progress_callback(35, 0)

    batch_size = cfg.embedding_batch_size
    total_indexed = 0

    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        batch_texts = [c["content"] for c in batch]

        dense_vecs, sparse_vecs = await asyncio.gather(
            embed_texts_batched(batch_texts, batch_size=batch_size),
            asyncio.to_thread(encode_sparse_texts, batch_texts),
        )
        indexed = await hybrid_retriever.upsert_chunks(batch, dense_vecs, sparse_vecs)
        total_indexed += indexed

        if progress_callback:
            pct = min(95, 35 + int(60 * (total_indexed / len(chunks))))
            progress_callback(pct, total_indexed)

    if progress_callback:
        progress_callback(100, total_indexed)

    return {"source": source, "chunks_indexed": total_indexed, "status": "completed"}


@celery_app.task(bind=True, name="ingest_document_task")
def ingest_document_task(self: Any, file_path: str, source_name: str) -> dict[str, Any]:
    """Celery task wrapping async document chunking, batched embedding, and Qdrant upsert."""

    def _update(progress: int, chunks_indexed: int) -> None:
        self.update_state(
            state="PROGRESS",
            meta={"progress": progress, "chunks_indexed": chunks_indexed},
        )

    return asyncio.run(
        ingest_file_async(
            file_path=file_path,
            source_name=source_name,
            progress_callback=_update,
        )
    )
