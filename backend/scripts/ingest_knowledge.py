"""CLI script to ingest seed policy documents from backend/data/policies/ into Qdrant."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from src.retriever import hybrid_retriever
from src.worker import ingest_document_task, ingest_file_async

POLICIES_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"
SUPPORTED_EXTENSIONS = {".md", ".txt", ".pdf"}


async def ingest_directory_direct(policies_dir: Path) -> None:
    """Ingest all policy documents directly using the async hybrid retriever pipeline."""
    files = sorted(
        p for p in policies_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not files:
        print(f"No policy documents found in {policies_dir}")
        return

    await hybrid_retriever.ensure_collection()
    total_chunks = 0
    for file_path in files:
        result = await ingest_file_async(file_path, source_name=file_path.name)
        total_chunks += result["chunks_indexed"]
        print(f"[INGESTED] {file_path.name} -> {result['chunks_indexed']} chunks")

    await hybrid_retriever.close()
    print(f"Done. Total chunks indexed into Qdrant: {total_chunks}")


def ingest_directory_celery(policies_dir: Path) -> None:
    """Enqueue policy documents onto the Celery/Redis ingestion queue."""
    files = sorted(
        p for p in policies_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    for file_path in files:
        task = ingest_document_task.delay(str(file_path), file_path.name)
        print(f"[ENQUEUED] {file_path.name} -> job_id={task.id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest domain policies into Qdrant.")
    parser.add_argument(
        "--enqueue",
        action="store_true",
        help="Push jobs to Celery/Redis queue instead of running directly.",
    )
    args = parser.parse_args()

    if args.enqueue:
        ingest_directory_celery(POLICIES_DIR)
    else:
        asyncio.run(ingest_directory_direct(POLICIES_DIR))


if __name__ == "__main__":
    main()
