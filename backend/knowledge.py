import os
from typing import Dict

from .knowledge_core.langchain_retriever import KnowledgeRetriever, documents_to_results
from .knowledge_core.context import (
    build_context,
    make_preview,
)
from .knowledge_core.retriever import retrieve
from .knowledge_core.store import knowledge_store


DEFAULT_TOP_K = 4
MIN_TOP_K = 1
MAX_TOP_K = 8

DEFAULT_MAX_CONTEXT_CHARS = 6000
MIN_CONTEXT_CHARS = 800
MAX_CONTEXT_CHARS = 12000

DEFAULT_PREVIEW_CHARS = 160
MIN_PREVIEW_CHARS = 60
MAX_PREVIEW_CHARS = 400


def clamp_int(value, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default

    return max(minimum, min(maximum, value))


def retriever_backend() -> str:
    """默认用 LangChain Retriever；``EDUAGENT_RETRIEVER_BACKEND=legacy`` 回退旧实现。"""
    return os.getenv("EDUAGENT_RETRIEVER_BACKEND", "langchain").strip().lower()


def _select_chunks(query: str, chunks, top_k: int):
    if retriever_backend() == "legacy":
        return retrieve(query=query, chunks=chunks, top_k=top_k)

    documents, keywords, matched_chunks = KnowledgeRetriever(top_k=top_k).retrieve_with_stats(query)
    return documents_to_results(documents), keywords, matched_chunks


def retrieve_knowledge(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
    preview_chars: int = DEFAULT_PREVIEW_CHARS,
) -> Dict:

    top_k = clamp_int(
        top_k,
        DEFAULT_TOP_K,
        MIN_TOP_K,
        MAX_TOP_K,
    )

    max_context_chars = clamp_int(
        max_context_chars,
        DEFAULT_MAX_CONTEXT_CHARS,
        MIN_CONTEXT_CHARS,
        MAX_CONTEXT_CHARS,
    )

    preview_chars = clamp_int(
        preview_chars,
        DEFAULT_PREVIEW_CHARS,
        MIN_PREVIEW_CHARS,
        MAX_PREVIEW_CHARS,
    )

    chunks = knowledge_store.get_chunks()

    if not chunks:

        return {
            "query": query,
            "top_k": top_k,
            "keywords": [],
            "sources": [],
            "context": "当前未找到课程知识库文件，请检查 backend/knowledge_base 目录。",
            "context_length": 0,
            "truncated": False,
            "total_chunks": 0,
            "matched_chunks": 0,
        }

    selected, keywords, matched_chunks = _select_chunks(query, chunks, top_k)

    if selected:

        context, truncated = build_context(
            selected,
            max_context_chars,
        )

    else:

        context = ""

    truncated = False

    return {

        "query": query,

        "top_k": top_k,

        "keywords": keywords,

        "sources": [

            {

                "filename": result.chunk.filename,

                "chunk_id": result.chunk.id,

                "title": result.chunk.title,

                "score": result.score,

                "matched_keywords": result.matched_keywords,

                "preview": make_preview(

                    result.chunk.content,

                    preview_chars,

                ),

            }

            for result in selected

        ],

        "context": context,

        "context_length": len(context),

        "truncated": truncated,

        "total_chunks": len(chunks),

        "matched_chunks": matched_chunks,

    }
