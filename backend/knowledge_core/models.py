from dataclasses import dataclass, field
from typing import List


@dataclass
class MarkdownDocument:
    """
    Loader 读取后的 Markdown 文档对象
    """

    filename: str
    content: str
    source: str = ""
    course: str = ""


@dataclass
class KnowledgeChunk:
    """
    Chunker 切分后的知识块对象
    """

    id: str

    filename: str

    title: str

    content: str

    source: str = ""

    course: str = ""

    chapter: str = ""

    order: int = 0

    tags: List[str] = field(default_factory=list)


@dataclass
class RetrievedChunk:
    """
    Retriever 检索结果
    """

    chunk: KnowledgeChunk

    score: int = 0

    matched_keywords: List[str] = field(default_factory=list)