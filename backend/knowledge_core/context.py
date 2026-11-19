import re
from typing import List, Tuple

from .models import RetrievedChunk


def normalize_space(text: str) -> str:

    return re.sub(
        r"\s+",
        " ",
        str(text or ""),
    ).strip()


def make_preview(
    text: str,
    max_chars: int,
) -> str:

    preview = normalize_space(text)

    if len(preview) <= max_chars:
        return preview

    return preview[:max_chars].rstrip() + "..."


def build_context(
    selected: List[RetrievedChunk],
    max_context_chars: int,
) -> Tuple[str, bool]:

    context_parts = []

    for result in selected:

        chunk = result.chunk

        context_parts.append(
            f"【来源：{chunk.filename} | {chunk.title}】\n"
            f"{chunk.content}"
        )

    context = "\n\n---\n\n".join(
        context_parts
    )

    if len(context) <= max_context_chars:

        return context, False

    marker = "\n\n[context truncated]"

    return (
        context[
            : max_context_chars - len(marker)
        ].rstrip()
        + marker,
        True,
    )