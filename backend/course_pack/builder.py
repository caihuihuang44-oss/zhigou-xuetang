"""Split uploaded text into retrieval chunks and derive a course profile.

The profile is produced by the model when possible and by a deterministic local
fallback otherwise, so uploading a book never fails just because the model
endpoint is unavailable.
"""
import json
import re
from collections import Counter
from typing import Any, Callable, Dict, List, Optional

from ..llm import call_llm
from .prompts import profile_prompt


MAX_CHUNK_CHARS = 1200
MIN_CHUNK_CHARS = 120
MAX_CHAPTERS = 60
DEFAULT_SAMPLE_CHARS = 7000

_HEADING = re.compile(r'^(#{1,6})\s+(.+?)\s*$', re.MULTILINE)
_BLANK_LINE = re.compile(r'\n\s*\n')
_CJK_RUN = re.compile(r'[\u4e00-\u9fff]{2,}')
_ASCII_WORD = re.compile(r'[A-Za-z][A-Za-z0-9_+#.]{1,}')
_EDGE_STOP = set('的了是在和与中为以及或个这那有对把被从到而也都就还如果因为所以一个')


def _sections(text: str) -> List[tuple]:
    matches = list(_HEADING.finditer(text))
    if not matches:
        return [(0, '', text.strip())]

    sections = []
    lead = text[:matches[0].start()].strip()
    if lead:
        sections.append((0, '', lead))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append((len(match.group(1)), match.group(2).strip(), text[match.start():end].strip()))
    return sections


def _pack(body: str) -> List[str]:
    """Split an oversized section on paragraph boundaries near MAX_CHUNK_CHARS."""
    if len(body) <= MAX_CHUNK_CHARS:
        return [body]

    pieces: List[str] = []
    current: List[str] = []
    size = 0
    for paragraph in _BLANK_LINE.split(body):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        while len(paragraph) > MAX_CHUNK_CHARS:
            head, paragraph = paragraph[:MAX_CHUNK_CHARS], paragraph[MAX_CHUNK_CHARS:]
            if current:
                pieces.append('\n\n'.join(current))
                current, size = [], 0
            pieces.append(head)
        if current and size + len(paragraph) + 2 > MAX_CHUNK_CHARS:
            pieces.append('\n\n'.join(current))
            current, size = [], 0
        current.append(paragraph)
        size += len(paragraph) + 2
    if current:
        pieces.append('\n\n'.join(current))
    return pieces


def build_chunks(text: str) -> List[Dict[str, Any]]:
    """Heading-aware chunking. Mirrors the shape used by ``course_chunks``."""
    chunks: List[Dict[str, Any]] = []
    chapter = ''
    for level, title, body in _sections(text):
        if level and level <= 2 and title:
            chapter = title
        if not body.strip():
            continue
        has_heading = bool(level and title)
        for piece in _pack(body):
            piece = piece.strip()
            # Short untitled fragments are noise; a short *titled* section
            # (小结、习题、定义) is real course content and must be kept.
            if len(piece) < MIN_CHUNK_CHARS and chunks and not has_heading:
                continue
            chunks.append({
                'title': title or chapter or '正文',
                'chapter': chapter or title or '',
                'content': piece,
            })
    return chunks


def chapter_titles(chunks: List[Dict[str, Any]]) -> List[str]:
    titles: List[str] = []
    for chunk in chunks:
        title = str(chunk.get('chapter') or chunk.get('title') or '').strip()
        if title and title not in titles:
            titles.append(title)
    return titles[:MAX_CHAPTERS]


def _top_terms(chunks: List[Dict[str, Any]], limit: int = 30) -> List[str]:
    counter: Counter = Counter()
    text = '\n'.join(str(chunk.get('content') or '') for chunk in chunks[:400])
    for run in _CJK_RUN.findall(text):
        for size in (2, 3, 4):
            for start in range(0, len(run) - size + 1):
                counter[run[start:start + size]] += 1
    for word in _ASCII_WORD.findall(text):
        counter[word.lower()] += 1

    ranked = []
    for term, freq in counter.items():
        if freq < 5 or len(term) < 2:
            continue
        if term[0] in _EDGE_STOP or term[-1] in _EDGE_STOP:
            continue
        ranked.append((freq * len(term), freq, term))
    ranked.sort(reverse=True)
    return [term for _, _, term in ranked[:limit]]


def fallback_profile(name: str, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    titles = chapter_titles(chunks)
    return {
        'course_name': name,
        'code_language': 'C',
        'summary': f'{name}，共 {len(chunks)} 个知识块、{len(titles)} 个章节。',
        'chapters': [{'title': title, 'knowledge_points': []} for title in titles],
        'terminology': _top_terms(chunks),
        'question_mix': {'choice': 3, 'judge': 1, 'blank': 1, 'coding': 1},
        'supports_animation': False,
        'supports_programming': True,
        'source': 'fallback',
    }


def sample_text(chunks: List[Dict[str, Any]], max_chars: int = DEFAULT_SAMPLE_CHARS) -> str:
    """Spread the sample across the whole book instead of only reading chapter one."""
    if not chunks:
        return ''
    step = max(1, len(chunks) // 12)
    parts = []
    budget = max_chars
    for chunk in chunks[::step]:
        if budget <= 0:
            break
        piece = f"[{chunk.get('chapter') or chunk.get('title') or '正文'}]\n{chunk.get('content') or ''}"
        piece = piece[:900]
        parts.append(piece)
        budget -= len(piece)
    return '\n\n'.join(parts)[:max_chars]


def _extract_json(text: str) -> Dict[str, Any]:
    text = str(text or '').strip()
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {}
    except Exception:
        pass
    match = re.search(r'\{[\s\S]*\}', text)
    if not match:
        return {}
    try:
        value = json.loads(match.group())
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}


def _normalize_profile(data: Dict[str, Any], name: str, chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    base = fallback_profile(name, chunks)

    chapters = []
    for item in data.get('chapters') or []:
        if isinstance(item, dict) and str(item.get('title') or '').strip():
            points = [str(point).strip() for point in (item.get('knowledge_points') or [])
                      if str(point).strip()]
            chapters.append({'title': str(item['title']).strip()[:80], 'knowledge_points': points[:12]})
        elif isinstance(item, str) and item.strip():
            chapters.append({'title': item.strip()[:80], 'knowledge_points': []})

    terminology = [str(term).strip() for term in (data.get('terminology') or [])
                   if isinstance(term, (str, int, float)) and str(term).strip()]

    mix = data.get('question_mix') if isinstance(data.get('question_mix'), dict) else {}
    question_mix = {}
    for key in ('choice', 'judge', 'blank', 'coding'):
        try:
            question_mix[key] = max(0, min(10, int(mix.get(key, base['question_mix'][key]))))
        except (TypeError, ValueError):
            question_mix[key] = base['question_mix'][key]

    return {
        'course_name': str(data.get('course_name') or name).strip()[:80],
        'code_language': str(data.get('code_language') or 'C').strip()[:20],
        'summary': str(data.get('summary') or base['summary']).strip()[:500],
        'chapters': chapters or base['chapters'],
        'terminology': terminology[:60] or base['terminology'],
        'question_mix': question_mix,
        'supports_animation': bool(data.get('supports_animation', False)),
        'supports_programming': bool(data.get('supports_programming', True)),
        'source': 'model',
    }


def generate_profile(name: str, chunks: List[Dict[str, Any]],
                     call: Optional[Callable[[str], str]] = None,
                     max_sample_chars: int = DEFAULT_SAMPLE_CHARS) -> Dict[str, Any]:
    """Ask the model for a course profile; fall back to local heuristics on error."""
    if not chunks:
        return fallback_profile(name, [])

    caller = call or call_llm
    try:
        raw = caller(profile_prompt(name, sample_text(chunks, max_sample_chars)))
        data = _extract_json(raw)
        if not data:
            raise ValueError('model did not return JSON')
        return _normalize_profile(data, name, chunks)
    except Exception:
        return fallback_profile(name, chunks)

