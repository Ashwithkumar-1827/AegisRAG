"""Provider-agnostic async LLM and batched embedding factory (OpenAI & Ollama)."""

from __future__ import annotations

import asyncio
from typing import Sequence

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from config.settings import get_settings


class LLMConfigurationError(RuntimeError):
    """Raised when the configured LLM provider is missing required credentials."""


def _validate_api_key(api_key: str, env_name: str, placeholder_prefix: str) -> None:
    """Reject empty or template placeholder API keys with an actionable error."""
    if not api_key or api_key.startswith(placeholder_prefix):
        raise LLMConfigurationError(
            f"{env_name} is not configured in .env. "
            "Set a valid API key or switch LLM_PROVIDER."
        )


def get_chat_llm(temperature: float = 0.0, streaming: bool = False) -> BaseChatModel:
    """Return a configured async-capable chat model for the active provider."""
    settings = get_settings()

    if settings.llm_provider == "openai":
        _validate_api_key(settings.openai_api_key, "OPENAI_API_KEY", "sk-your-")
        return ChatOpenAI(
            api_key=settings.openai_api_key,
            model=settings.llm_model,
            temperature=temperature,
            streaming=streaming,
            timeout=30.0,
            max_retries=2,
        )

    if settings.llm_provider == "gemini":
        _validate_api_key(settings.gemini_api_key, "GEMINI_API_KEY", "AIza-your-")
        return ChatOpenAI(
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            model=settings.gemini_chat_model,
            temperature=temperature,
            streaming=streaming,
            timeout=30.0,
            max_retries=2,
        )

    return ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.ollama_chat_model,
        temperature=temperature,
    )


def get_embeddings_model() -> Embeddings:
    """Return a configured async-capable dense embeddings client."""
    settings = get_settings()

    if settings.llm_provider == "openai":
        _validate_api_key(settings.openai_api_key, "OPENAI_API_KEY", "sk-your-")
        return OpenAIEmbeddings(
            api_key=settings.openai_api_key,
            model=settings.embedding_model,
        )

    if settings.llm_provider == "gemini":
        _validate_api_key(settings.gemini_api_key, "GEMINI_API_KEY", "AIza-your-")
        return OpenAIEmbeddings(
            api_key=settings.gemini_api_key,
            base_url=settings.gemini_base_url,
            model=settings.gemini_embed_model,
            dimensions=settings.embedding_dim,
            check_embedding_ctx_length=False,
        )

    return OllamaEmbeddings(
        base_url=settings.ollama_base_url,
        model=settings.ollama_embed_model,
    )


async def embed_texts_batched(
    texts: Sequence[str],
    batch_size: int | None = None,
) -> list[list[float]]:
    """Generate dense embeddings in bounded concurrent batches."""
    if not texts:
        return []

    settings = get_settings()
    size = batch_size or settings.embedding_batch_size
    embedder = get_embeddings_model()

    batches = [list(texts[i : i + size]) for i in range(0, len(texts), size)]
    results = await asyncio.gather(*(embedder.aembed_documents(batch) for batch in batches))

    vectors: list[list[float]] = []
    for batch_vectors in results:
        vectors.extend(batch_vectors)
    return vectors


async def embed_query(text: str) -> list[float]:
    """Generate a single dense embedding vector asynchronously."""
    embedder = get_embeddings_model()
    return await embedder.aembed_query(text)
