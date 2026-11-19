import re
from typing import List, Tuple

from .models import KnowledgeChunk, RetrievedChunk


KEYWORD_MAP = [
    "链表", "单链表", "头结点", "指针", "插入", "删除", "查找", "反转",
    "栈", "队列", "顺序栈", "循环队列", "入栈", "出栈", "入队", "出队",
    "二叉树", "树", "递归", "前序", "中序", "后序", "层序", "遍历",
    "排序", "冒泡排序", "选择排序", "插入排序", "快速排序", "归并排序", "堆排序",
    "复杂度", "稳定性", "C语言", "代码", "练习题", "图解", "思维导图"
]


FILENAME_BOOSTS = [
    (("链表", "单链表", "指针", "插入", "删除", "反转"), "链表"),
    (("栈", "队列", "入栈", "出栈", "入队", "出队"), "栈和队列"),
    (("二叉树", "递归", "前序", "中序", "后序", "层序", "遍历"), "二叉树"),
    (("排序", "冒泡排序", "选择排序", "插入排序", "快速排序", "归并排序", "堆排序"), "排序"),
]


def extract_keywords(query: str) -> List[str]:

    query = str(query or "")

    keywords = []

    for word in KEYWORD_MAP:
        if word in query:
            keywords.append(word)

    if not keywords:
        keywords = re.findall(
            r"[\u4e00-\u9fa5A-Za-z0-9_]{2,}",
            query,
        )

    seen = set()

    result = []

    for word in keywords:
        if word not in seen:
            seen.add(word)
            result.append(word)

    return result


def score_chunk(
    query: str,
    chunk: KnowledgeChunk,
    keywords: List[str],
) -> Tuple[int, List[str]]:

    score = 0

    matched_keywords: List[str] = []

    for keyword in keywords:

        matched = False

        if keyword in chunk.content:
            score += 3
            matched = True

        if keyword in chunk.title:
            score += 4
            matched = True

        if keyword in chunk.filename:
            score += 5
            matched = True

        if matched:
            matched_keywords.append(keyword)

    for query_words, filename_hint in FILENAME_BOOSTS:

        if (
            any(word in query for word in query_words)
            and filename_hint in chunk.filename
        ):
            score += 10

    return score, matched_keywords


def retrieve(
    query: str,
    chunks: List[KnowledgeChunk],
    top_k: int,
) -> Tuple[List[RetrievedChunk], List[str], int]:

    keywords = extract_keywords(query)

    scored_chunks: List[RetrievedChunk] = []

    for chunk in chunks:

        score, matched = score_chunk(
            query,
            chunk,
            keywords,
        )

        if score > 0:
            scored_chunks.append(
                RetrievedChunk(
                    chunk=chunk,
                    score=score,
                    matched_keywords=matched,
                )
            )

    scored_chunks.sort(
        key=lambda item: (
            -item.score,
            item.chunk.filename,
            item.chunk.id,
        )
    )

    matched_chunks = len(scored_chunks)

    selected = scored_chunks[:top_k]

    if not selected:
        return [], keywords, 0

    return selected, keywords, matched_chunks