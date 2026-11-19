from pathlib import Path
from typing import List

from .models import MarkdownDocument

BASE_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = BASE_DIR / "knowledge_base"


def load_markdown_files() -> List[MarkdownDocument]:
    """
    读取 knowledge_base 中所有 Markdown 文件。
    """

    documents: List[MarkdownDocument] = []

    if not KNOWLEDGE_DIR.exists():
        return documents

    for file_path in sorted(KNOWLEDGE_DIR.glob("*.md")):

        content = file_path.read_text(
            encoding="utf-8"
        )

        documents.append(
            MarkdownDocument(
                filename=file_path.name,
                content=content,
                source=str(file_path),
            )
        )

    return documents