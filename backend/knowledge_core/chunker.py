import re
from typing import List

from .models import KnowledgeChunk, MarkdownDocument


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def extract_title(
    content: str,
    fallback: str,
) -> str:

    for line in content.splitlines():

        match = re.match(
            r"^(#{1,6})\s+(.+)$",
            line.strip(),
        )

        if match:
            return match.group(2).strip()

    return fallback


def has_learning_content(
    content: str,
) -> bool:

    body = re.sub(
        r"^#{1,6}\s+.+$",
        "",
        content,
        flags=re.MULTILINE,
    )

    return len(normalize_space(body)) >= 20


def split_markdown_by_heading(
    document: MarkdownDocument,
) -> List[KnowledgeChunk]:

    chunks: List[KnowledgeChunk] = []

    parts = re.split(
        r"\n(?=##\s+)",
        document.content,
    )

    for index, part in enumerate(parts):

        part = part.strip()

        if not part:
            continue

        if len(parts) > 1 and not has_learning_content(part):
            continue

        chunks.append(
            KnowledgeChunk(
                id=f"{document.filename}_chunk_{index}",
                filename=document.filename,
                title=extract_title(
                    part,
                    document.filename,
                ),
                content=part,
                source=document.source,
                course=document.course,
                chapter="",
                order=index,
                tags=[],
            )
        )

    return chunks


def build_chunks(
    documents: List[MarkdownDocument],
) -> List[KnowledgeChunk]:

    chunks: List[KnowledgeChunk] = []

    for document in documents:

        chunks.extend(
            split_markdown_by_heading(
                document
            )
        )

    return chunks