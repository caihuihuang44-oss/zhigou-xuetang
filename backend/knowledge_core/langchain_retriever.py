"""LangChain retriever over the built-in Markdown knowledge base.

Ranking stays in ``knowledge_core.retriever`` (keyword/IDF scoring tuned for the
small Chinese corpus), so results are identical to the previous implementation.
This adapter exposes that ranking through LangChain's ``BaseRetriever`` and
``Document`` objects, which is the path used when
``EDUAGENT_RETRIEVER_BACKEND`` is ``langchain`` (default).
"""
from typing import List, Tuple

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from .models import KnowledgeChunk, RetrievedChunk
from .retriever import retrieve
from .store import knowledge_store


def _to_document(result: RetrievedChunk, keywords: List[str]) -> Document:
    chunk = result.chunk
    return Document(
        page_content=chunk.content,
        metadata={
            'chunk_id': chunk.id,
            'filename': chunk.filename,
            'title': chunk.title,
            'source': chunk.source,
            'course': chunk.course,
            'chapter': chunk.chapter,
            'order': chunk.order,
            'score': result.score,
            'matched_keywords': list(result.matched_keywords),
            'keywords': list(keywords),
        },
    )


def documents_to_results(documents: List[Document]) -> List[RetrievedChunk]:
    """把 LangChain Document 转回内部检索结果，保持上下文构造逻辑不变。"""
    results = []
    for document in documents:
        metadata = document.metadata or {}
        chunk = KnowledgeChunk(
            id=str(metadata.get('chunk_id', '')),
            filename=str(metadata.get('filename', '')),
            title=str(metadata.get('title', '')),
            content=document.page_content,
            source=str(metadata.get('source', '')),
            course=str(metadata.get('course', '')),
            chapter=str(metadata.get('chapter', '')),
            order=int(metadata.get('order') or 0),
        )
        results.append(RetrievedChunk(
            chunk=chunk,
            score=int(metadata.get('score') or 0),
            matched_keywords=list(metadata.get('matched_keywords') or []),
        ))
    return results


class KnowledgeRetriever(BaseRetriever):
    """Built-in knowledge base retriever exposed through LangChain."""

    top_k: int = Field(default=4, ge=1, le=8)

    def retrieve_with_stats(self, query: str) -> Tuple[List[Document], List[str], int]:
        """返回文档与统计信息；``/api/rag/query`` 需要 keywords/matched_chunks。"""
        chunks = knowledge_store.get_chunks()
        selected, keywords, matched_chunks = retrieve(
            query=query,
            chunks=chunks,
            top_k=self.top_k,
        )
        return [_to_document(item, keywords) for item in selected], keywords, matched_chunks

    def _get_relevant_documents(self, query: str,
                                *, run_manager: CallbackManagerForRetrieverRun) -> List[Document]:
        return self.retrieve_with_stats(query)[0]
