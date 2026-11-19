"""Turn an uploaded textbook into normalised text.

Supported now: Markdown / plain text, PDF (text layer, no OCR), DOCX.
Binary formats arrive as base64 so the API stays JSON-only and the backend does
not need ``python-multipart``.
"""
import base64
import binascii
import io
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from pypdf import PdfReader


TEXT_SUFFIXES = {'.md', '.markdown', '.txt'}
BINARY_SUFFIXES = {'.pdf', '.docx'}
SUPPORTED_SUFFIXES = TEXT_SUFFIXES | BINARY_SUFFIXES

MIN_TEXT_CHARS = 200
MAX_TEXT_CHARS = 2_000_000
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_PAGES = 800
MIN_CHARS_PER_PAGE = 50

_BOM = '\ufeff'
_ZERO_WIDTH = '\u200b\u200c\u200d\u2060'
_CHAPTER_LINE = re.compile(
    r'^(第[一二三四五六七八九十百0-9]{1,4}[章节篇]\s*\S.{0,40}'
    r'|Chapter\s+\d{1,3}[.:]?\s*\S.{0,40}'
    r'|\d{1,2}\.\d{1,2}\s+\S.{0,40})$',
    re.IGNORECASE,
)


class UnsupportedFormat(ValueError):
    """Raised when the uploaded file is not a supported format."""


@dataclass
class ParsedDocument:
    text: str
    format: str
    pages: int = 0


def detect_title(content: str, filename: str = '') -> str:
    """Use the first Markdown heading, then the file name, as the course title."""
    for line in str(content or '').splitlines():
        match = re.match(r'^#{1,6}\s+(.+?)\s*$', line.strip())
        if match:
            return match.group(1).strip()[:80]

    stem = Path(str(filename or '')).stem.strip()
    return (stem or '未命名课程')[:80]


def _normalize(text: str) -> str:
    text = str(text or '')
    if text.startswith(_BOM):
        text = text[len(_BOM):]
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = text.translate({ord(char): None for char in _ZERO_WIDTH})
    text = text.replace('\xa0', ' ').replace('\u3000', ' ')

    lines = [line.rstrip() for line in text.split('\n')]
    text = '\n'.join(lines)
    return re.sub(r'\n{4,}', '\n\n\n', text).strip()


def _check_size(text: str) -> str:
    if len(text) < MIN_TEXT_CHARS:
        raise ValueError(f'教材内容过短（至少需要 {MIN_TEXT_CHARS} 个字符）。')
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError(f'教材内容过长（最多 {MAX_TEXT_CHARS} 个字符）。')
    return text


def parse_upload(filename: str, content: str) -> str:
    """Validate and normalise a plain-text upload."""
    suffix = Path(str(filename or '')).suffix.lower()
    if suffix not in TEXT_SUFFIXES:
        raise UnsupportedFormat('文本教材仅支持 .md / .markdown / .txt。')
    return _check_size(_normalize(content))


def parse_payload(filename: str, content: str = '', content_base64: str = '',
                  progress=None) -> ParsedDocument:
    """Dispatch by file extension and return normalised text plus metadata.

    ``progress(done, total)`` is called while a PDF is being read, so the
    background job can report page-level progress.
    """
    suffix = Path(str(filename or '')).suffix.lower()

    if suffix in TEXT_SUFFIXES:
        return ParsedDocument(parse_upload(filename, content), suffix.lstrip('.'))

    if suffix == '.pdf':
        data = _decode(content_base64)
        text, pages = _pdf_text(data, progress)
        if pages and len(text) / pages < MIN_CHARS_PER_PAGE:
            raise ValueError(
                '该 PDF 疑似扫描件（几乎不含可提取文字）。当前版本不支持 OCR，请上传带文字层的 PDF 或转成文本。')
        return ParsedDocument(_check_size(_normalize(text)), 'pdf', pages)

    if suffix == '.docx':
        data = _decode(content_base64)
        return ParsedDocument(_check_size(_normalize(_docx_text(data))), 'docx')

    raise UnsupportedFormat('仅支持 .md / .markdown / .txt / .pdf / .docx 教材。')


def _decode(content_base64: str) -> bytes:
    value = str(content_base64 or '').strip()
    if not value:
        raise ValueError('缺少文件内容：二进制教材需要通过 content_base64 提交。')
    try:
        data = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError('文件内容不是合法的 base64 编码。') from None
    if not data:
        raise ValueError('文件内容为空。')
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f'文件过大，上限为 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB。')
    return data


def _outline_titles(reader) -> dict:
    """Map page index to bookmark title so PDFs with a real TOC keep their structure."""
    titles = {}

    def walk(items):
        for item in items or []:
            if isinstance(item, list):
                walk(item)
                continue
            title = getattr(item, 'title', None)
            if title is None and isinstance(item, dict):
                title = item.get('/Title')
            try:
                page_index = reader.get_destination_page_number(item)
            except Exception:
                page_index = None
            if title and isinstance(page_index, int) and page_index >= 0:
                titles.setdefault(page_index, str(title).strip()[:60])

    try:
        walk(reader.outline)
    except Exception:
        return {}
    return titles


def _promote_headings(page_text: str) -> str:
    """Without a bookmark tree, promote chapter-like lines to Markdown headings."""
    promoted = 0
    lines = []
    for line in page_text.splitlines():
        stripped = line.strip()
        if promoted < 3 and 3 <= len(stripped) <= 60 and _CHAPTER_LINE.match(stripped) \
                and not stripped.startswith('#'):
            lines.append('## ' + stripped)
            promoted += 1
        else:
            lines.append(line)
    return '\n'.join(lines)


def _pdf_text(data: bytes, progress=None):
    reader = PdfReader(io.BytesIO(data))
    pages = list(reader.pages)
    if len(pages) > MAX_PAGES:
        raise ValueError(f'PDF 页数过多（{len(pages)} 页，上限 {MAX_PAGES} 页）。')

    outline = _outline_titles(reader)
    total = len(pages)
    parts = []
    for index, page in enumerate(pages):
        title = outline.get(index)
        if title:
            parts.append(f'\n## {title}\n')
        try:
            page_text = page.extract_text() or ''
        except Exception:
            page_text = ''
        parts.append(page_text if title else _promote_headings(page_text))

        if progress and (index % 10 == 9 or index == total - 1):
            try:
                progress(index + 1, total)
            except Exception:
                pass

    return '\n'.join(parts), total


def _docx_text(data: bytes) -> str:
    document = Document(io.BytesIO(data))
    lines = []

    for paragraph in document.paragraphs:
        text = (paragraph.text or '').strip()
        if not text:
            continue
        style = str(getattr(paragraph.style, 'name', '') or '').strip()
        if style.lower().startswith('heading') or style.startswith('标题'):
            digits = ''.join(char for char in style if char.isdigit())
            try:
                level = min(max(int(digits), 1), 6) if digits else 2
            except ValueError:
                level = 2
            lines.append('#' * level + ' ' + text)
        else:
            lines.append(text)

    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                lines.append(' | '.join(cells))

    return '\n\n'.join(lines)

