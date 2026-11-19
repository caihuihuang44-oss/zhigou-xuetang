"""Course-scoped retrieval.

The response shape is identical to ``backend.knowledge.retrieve_knowledge`` so
the agent can swap the retrieval function without changing any downstream code.
Scoring is a small IDF-weighted term match with CJK bigrams, which works without
adding a tokenizer or embedding dependency.
"""
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from ..knowledge_core.context import build_context, make_preview
from ..knowledge_core.models import KnowledgeChunk, RetrievedChunk
from . import storage


DEFAULT_TOP_K = 4
MIN_TOP_K, MAX_TOP_K = 1, 8
DEFAULT_MAX_CONTEXT_CHARS = 6000
MIN_CONTEXT_CHARS, MAX_CONTEXT_CHARS = 800, 12000
DEFAULT_PREVIEW_CHARS = 160
MIN_PREVIEW_CHARS, MAX_PREVIEW_CHARS = 60, 400

# 大教材会有上万知识块，先用章节聚合定位，再在章节内排序，避免召回漂移。
DEFAULT_CHAPTER_FOCUS = 4
MAX_PER_SECTION = 2
MIN_SCORE_RATIO = 0.35

# 查询项过少时覆盖度没有统计意义；低于阈值的召回不喂给模型，避免硬编答案。
MIN_CONFIDENCE = 0.2
MIN_TERMS_FOR_REFUSAL = 6

# 没有 embedding 服务时的轻量语义增强：同义词双向扩展。
_SYNONYM_GROUPS = (
    ('删除', '移除', '删去', '删掉'),
    ('插入', '添加', '新增', '加入'),
    ('查找', '检索', '搜索', '查询'),
    ('节点', '结点'),
    ('队列', 'queue'),
    ('栈', 'stack'),
    ('遍历', 'traverse'),
    ('排序', 'sort', '排序算法'),
    ('进程', 'process', '进程管理'),
    ('线程', 'thread'),
    ('死锁', 'deadlock'),
    ('内存', 'memory', '存储器'),
    ('页表', '页目', 'page table'),
    ('指针', 'pointer', '地址引用'),
    ('复杂度', '时间复杂度', '空间复杂度'),
    ('缓存', 'cache'),
    ('索引', 'index'),
    ('事务', 'transaction'),
    ('锁', 'lock', '互斥锁', '信号量'),
)

_CACHE: Dict[int, Dict[str, Any]] = {}
_CJK = re.compile(r'[\u4e00-\u9fff]+')
_ASCII = re.compile(r'[A-Za-z][A-Za-z0-9_+#.]{1,}')

# 查询里的虚词会抬高中文里到处出现的章节，过滤掉能明显提升精度。
_CJK_STOP = {
    '什么', '怎么', '怎样', '如何', '哪些', '哪个', '是否', '可以', '需要', '应该',
    '这个', '那个', '这些', '那些', '我们', '你们', '他们', '以及', '还有', '一下',
    '一些', '为什', '是什', '么是', '的是', '了吗', '一个', '进行', '关于',
}


def clamp_int(value, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def tokenize(text: str) -> set:
    """ASCII words + CJK bigrams. Good enough for Chinese without extra deps."""
    lowered = str(text or '').lower()
    terms = set(_ASCII.findall(lowered))
    for run in _CJK.findall(lowered):
        if len(run) == 1:
            terms.add(run)
            continue
        terms.update(term for term in (run[index:index + 2] for index in range(len(run) - 1))
                     if term not in _CJK_STOP)
    return terms


def invalidate(course_id: int) -> None:
    _CACHE.pop(int(course_id), None)


def _build_index(course_id: int) -> Dict[str, Any]:
    rows = storage.load_chunks(course_id)
    profile = storage.load_profile(course_id) or {}
    name = str(profile.get('course_name') or f'课程{course_id}')

    chunks: List[KnowledgeChunk] = []
    postings: List[set] = []
    document_frequency: Dict[str, int] = {}
    for row in rows:
        chunk = KnowledgeChunk(
            id=f'course{course_id}-{row["seq"]}',
            filename=name,
            title=str(row.get('title') or ''),
            content=str(row.get('content') or ''),
            source=f'course:{course_id}',
            course=name,
            chapter=str(row.get('chapter') or ''),
            order=int(row.get('seq') or 0),
            tags=[],
        )
        terms = tokenize(chunk.title + '\n' + chunk.chapter + '\n' + chunk.content)
        chunks.append(chunk)
        postings.append(terms)
        for term in terms:
            document_frequency[term] = document_frequency.get(term, 0) + 1

    index = {'chunks': chunks, 'postings': postings, 'df': document_frequency,
             'profile': profile, 'name': name}
    _CACHE[int(course_id)] = index
    return index


def _index(course_id: int) -> Dict[str, Any]:
    cached = _CACHE.get(int(course_id))
    if cached is not None:
        return cached
    return _build_index(course_id)


def course_profile(course_id: int) -> Optional[Dict[str, Any]]:
    storage.ensure_schema()
    return storage.load_profile(course_id)


def _idf(df: Dict[str, int], total: int, term: str) -> float:
    return math.log((total + 1) / (df.get(term, 0) + 0.5)) + 1.0


def _score(query: str, terms: set, chunk: KnowledgeChunk, chunk_terms: set,
           df: Dict[str, int], total: int, terminology: List[str]) -> Tuple[float, List[str]]:
    score = 0.0
    matched: List[str] = []
    title = chunk.title.lower()
    chapter = chunk.chapter.lower()
    body = chunk.content.lower()

    for term in terms:
        if term not in chunk_terms:
            continue
        weight = _idf(df, total, term)
        # 同分问题：出现 7 次的章节和只出现 1 次的章节不应该一样，做饱和奖励。
        frequency = body.count(term)
        factor = 1.0 + 0.35 * min(max(frequency - 1, 0), 4)
        score += weight * factor
        if term in title:
            score += weight * 2.0
        elif term in chapter:
            score += weight * 0.8
        matched.append(term)

    lowered = query.lower()
    for term in terminology:
        if term and term in lowered and term in chunk_terms:
            score += 2.0
            if term in title or term in chapter:
                score += 1.0
            if term not in matched:
                matched.append(term)

    for phrase in set(_CJK.findall(lowered)) | set(_ASCII.findall(lowered)):
        if len(phrase) >= 3 and phrase in chunk.content.lower():
            score += 1.5
            if phrase not in matched:
                matched.append(phrase)

    return score, matched


def _expand_terms(query: str, terms: set) -> set:
    """Add synonyms (both directions) when the query uses an alias.

    This is the dependency-free stand-in for embeddings: questions often say
    "移除" while the textbook says "删除".
    """
    lowered = str(query or '').lower()
    extra = set()
    for group in _SYNONYM_GROUPS:
        if any(word in lowered for word in group):
            for word in group:
                extra.update(tokenize(word))
    return terms | extra


def _chapter_of(chunk: KnowledgeChunk) -> str:
    return str(chunk.chapter or chunk.title or '未分章').strip() or '未分章'


def _rank_chapters(scored: List[RetrievedChunk], limit: int) -> List[Tuple[str, float]]:
    """Rank chapters by their best chunk, with a small bonus for extra hits.

    A plain sum lets a section full of mediocre matches outrank the one section
    that actually answers the question, which is the failure mode we saw on the
    real 链表 textbook.
    """
    per_chapter: Dict[str, List[float]] = {}
    for item in scored:
        per_chapter.setdefault(_chapter_of(item.chunk), []).append(item.score)

    totals = {}
    for name, scores in per_chapter.items():
        ordered = sorted(scores, reverse=True)
        totals[name] = ordered[0] + 0.15 * sum(ordered[1:3])
    return sorted(totals.items(), key=lambda pair: -pair[1])[:limit]


def _diversify(items: List[RetrievedChunk], top_k: int) -> List[RetrievedChunk]:
    """Limit repeats from one section so the context is not five copies of one page.

    When every hit comes from a single section there is nothing to diversify, so
    the cap is lifted and the caller still gets ``top_k`` chunks.
    """
    sections = {str(item.chunk.title or '') or _chapter_of(item.chunk) for item in items}
    cap = top_k if len(sections) <= 1 else MAX_PER_SECTION

    picked: List[RetrievedChunk] = []
    per_section: Dict[str, int] = {}
    for item in items:
        section = str(item.chunk.title or '') or _chapter_of(item.chunk)
        if per_section.get(section, 0) >= cap:
            continue
        per_section[section] = per_section.get(section, 0) + 1
        picked.append(item)
        if len(picked) >= top_k:
            break

    return picked[:top_k]


def _coverage(item: RetrievedChunk, terms: set) -> float:
    """Share of the query's terms found in this chunk, for a confidence signal."""
    if not terms:
        return 0.0
    matched = {term for term in item.matched_keywords if term in terms}
    return round(len(matched) / len(terms), 3)


def retrieve_course_knowledge(course_id: int, query: str,
                              top_k: int = DEFAULT_TOP_K,
                              max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
                              preview_chars: int = DEFAULT_PREVIEW_CHARS,
                              chapter_limit: int = DEFAULT_CHAPTER_FOCUS,
                              confidence_query: Optional[str] = None) -> Dict[str, Any]:
    """Retrieve from one course pack. Same contract as ``retrieve_knowledge``."""
    course_id = int(course_id)
    top_k = clamp_int(top_k, DEFAULT_TOP_K, MIN_TOP_K, MAX_TOP_K)
    max_context_chars = clamp_int(max_context_chars, DEFAULT_MAX_CONTEXT_CHARS,
                                  MIN_CONTEXT_CHARS, MAX_CONTEXT_CHARS)
    preview_chars = clamp_int(preview_chars, DEFAULT_PREVIEW_CHARS,
                              MIN_PREVIEW_CHARS, MAX_PREVIEW_CHARS)
    chapter_limit = clamp_int(chapter_limit, DEFAULT_CHAPTER_FOCUS, 1, 8)

    storage.ensure_schema()
    index = _index(course_id)
    chunks: List[KnowledgeChunk] = index['chunks']
    name = index['name']

    if not chunks:
        return {
            'course_id': course_id,
            'course_name': name,
            'query': query,
            'top_k': top_k,
            'keywords': [],
            'chapters': [],
            'confidence': 0.0,
            'low_confidence': False,
            'sources': [],
            'context': '当前课程知识库为空，请重新上传教材或检查解析结果。',
            'context_length': 0,
            'truncated': False,
            'total_chunks': 0,
            'matched_chunks': 0,
        }

    terms = tokenize(query)
    # 置信度只看用户原问题：拼了画像/诊断的长 query 会稀释覆盖度，导致误拒答。
    confidence_terms = tokenize(confidence_query) if confidence_query else terms
    search_terms = _expand_terms(query, terms)
    terminology = [str(term).strip() for term in (index['profile'].get('terminology') or [])
                   if str(term).strip()]
    total = len(chunks)

    scored: List[RetrievedChunk] = []
    for chunk, chunk_terms in zip(chunks, index['postings']):
        score, matched = _score(query, search_terms, chunk, chunk_terms, index['df'],
                                total, terminology)
        if score > 0:
            scored.append(RetrievedChunk(chunk=chunk, score=round(score, 3),
                                         matched_keywords=matched))

    scored.sort(key=lambda item: (-item.score, item.chunk.order))

    # 两阶段：先按章节聚合定位重点章节，再在重点章节内做多样化选取。
    chapter_rows = _rank_chapters(scored, chapter_limit) if scored else []
    focus = {name for name, _ in chapter_rows}
    floor = (scored[0].score * MIN_SCORE_RATIO) if scored else 0.0
    candidates = [item for item in scored
                  if _chapter_of(item.chunk) in focus and item.score >= floor]
    selected = _diversify(candidates, top_k) if candidates else _diversify(scored, top_k)

    if selected:
        context, truncated = build_context(selected, max_context_chars)
    else:
        context, truncated = '', False

    source_rows = [
        {
            'filename': result.chunk.filename,
            'chunk_id': result.chunk.id,
            'title': result.chunk.title,
            'chapter': result.chunk.chapter,
            'score': result.score,
            'coverage': _coverage(result, confidence_terms),
            'matched_keywords': result.matched_keywords[:8],
            'preview': make_preview(result.chunk.content, preview_chars),
        }
        for result in selected
    ]

    confidence = source_rows[0]['coverage'] if source_rows else 0.0
    low_confidence = (bool(source_rows) and len(confidence_terms) >= MIN_TERMS_FOR_REFUSAL
                      and confidence < MIN_CONFIDENCE)
    if low_confidence:
        # 弱相关内容不喂给模型，避免把“查找操作”硬讲成“冒泡排序”。
        source_rows = []
        chapter_rows = []
        context, truncated = '', False

    return {
        'course_id': course_id,
        'course_name': name,
        'query': query,
        'top_k': top_k,
        'keywords': sorted(terms)[:12],
        'chapters': [
            {
                'chapter': chapter,
                'score': round(score, 3),
                'chunks': sum(1 for item in scored if _chapter_of(item.chunk) == chapter),
            }
            for chapter, score in chapter_rows
        ],
        'confidence': confidence,
        'low_confidence': low_confidence,
        'sources': source_rows,
        'context': context,
        'context_length': len(context),
        'truncated': truncated,
        'total_chunks': total,
        'matched_chunks': len(scored),
    }

