from typing import List

from .chunker import build_chunks
from .loader import load_markdown_files
from .models import KnowledgeChunk


class KnowledgeStore:
    """
    全局知识仓库

    FastAPI 启动时初始化一次，
    后续所有检索直接使用内存中的 Chunk。
    """

    def __init__(self):
        self._chunks: List[KnowledgeChunk] = []
        self._loaded = False

    def initialize(self) -> None:
        """
        初始化知识库（启动时调用）
        """

        documents = load_markdown_files()

        self._chunks = build_chunks(documents)

        self._loaded = True

        print(
            f"[KnowledgeStore] Loaded {len(self._chunks)} chunks."
        )

    def reload(self) -> None:
        """
        重新加载知识库
        """

        self.initialize()

    def get_chunks(self) -> List[KnowledgeChunk]:
        """
        获取全部 Chunk
        """

        if not self._loaded:
            self.initialize()

        return self._chunks

    def count(self) -> int:
        """
        返回 Chunk 数量
        """

        return len(self._chunks)


knowledge_store = KnowledgeStore()