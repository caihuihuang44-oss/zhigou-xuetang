"""Generate tutor replies before atomically saving messages and retry responses."""
import hashlib
import json
import threading
from contextlib import closing, contextmanager

from fastapi import HTTPException

from .database import get_connection


_processing = set()
_processing_guard = threading.Lock()


@contextmanager
def _request_slot(student_id, request_id):
    # Legacy callers without an ID still get atomic storage, without retry caching.
    key = (str(student_id), request_id) if request_id else None
    if key is not None:
        with _processing_guard:
            if key in _processing:
                raise HTTPException(409, "该问题正在处理中，请稍后使用相同请求重试")
            _processing.add(key)
    try:
        yield
    finally:
        if key is not None:
            with _processing_guard:
                _processing.discard(key)


def _cached_response(conn, student_id, request_id, request_hash):
    if request_id is None:
        return None
    cached = conn.execute(
        "SELECT request_hash,response_json FROM tutor_requests WHERE student_id=? AND request_id=?",
        (student_id, request_id),
    ).fetchone()
    if cached is None:
        return None
    if cached['request_hash'] != request_hash:
        raise HTTPException(409, "该请求编号已用于另一份问题，请使用新的请求编号")
    return json.loads(cached['response_json'])


def _require_conversation(conn, student_id, conversation_id):
    if conversation_id is not None and conn.execute(
        'SELECT 1 FROM tutor_conversations WHERE id=? AND student_id=?',
        (conversation_id, student_id),
    ).fetchone() is None:
        raise HTTPException(403, "无权使用其他账号的聊天会话")


def tutor_chat_atomic(student_id, request, generate):
    """Reuse a completed request; otherwise generate and commit one complete turn.

    The JSON snapshot owns all nested values, so a model adapter cannot mutate the
    request fingerprint. No connection or write transaction spans the model call.
    """
    student_id = str(student_id)
    request_id = str(request.request_id) if request.request_id is not None else None
    frozen_json = json.dumps(request.model_dump(mode='json', exclude={'request_id'}),
                             ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    request_hash = hashlib.sha256(frozen_json.encode('utf-8')).hexdigest()
    frozen = json.loads(frozen_json)
    conversation_id = frozen['conversation_id']
    question = frozen['question']

    with _request_slot(student_id, request_id):
        with closing(get_connection()) as conn:
            cached = _cached_response(conn, student_id, request_id, request_hash)
            if cached is not None:
                return cached
            _require_conversation(conn, student_id, conversation_id)

        result = generate(**{key: frozen[key] for key in (
            'question', 'profile', 'diagnosis', 'quiz_summary', 'chat_history', 'course_id',
        )}, student_id=student_id)
        if not isinstance(result, dict) or not isinstance(result.get('answer'), str) or not result['answer'].strip():
            raise ValueError('The tutor returned an empty or invalid answer')
        # Normalize once so the first response and future cached responses match.
        result = json.loads(json.dumps(result, ensure_ascii=False, allow_nan=False))
        metadata_json = json.dumps({key: value for key, value in result.items() if key != 'answer'},
                                   ensure_ascii=False, allow_nan=False)

        with closing(get_connection()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            # A second worker may have completed this request during generation.
            cached = _cached_response(conn, student_id, request_id, request_hash)
            if cached is not None:
                return cached
            _require_conversation(conn, student_id, conversation_id)
            if conversation_id is None:
                conversation_id = conn.execute(
                    'INSERT INTO tutor_conversations(student_id,title) VALUES (?,?)',
                    (student_id, '智能辅导'),
                ).lastrowid
            conn.execute('INSERT INTO tutor_messages(conversation_id,sender,message) VALUES (?,?,?)',
                         (conversation_id, 'user', question))
            conn.execute(
                'INSERT INTO tutor_messages(conversation_id,sender,message,metadata_json) VALUES (?,?,?,?)',
                (conversation_id, 'ai', result['answer'], metadata_json),
            )
            response = {
                'code': 200, 'message': '智能辅导回答成功', 'student_id': student_id,
                'conversation_id': conversation_id, 'data': result,
            }
            if request_id is not None:
                conn.execute(
                    'INSERT INTO tutor_requests(student_id,request_id,request_hash,conversation_id,response_json) VALUES (?,?,?,?,?)',
                    (student_id, request_id, request_hash, conversation_id,
                     json.dumps(response, ensure_ascii=False, allow_nan=False)),
                )
            return response


def public_tutor_message(message):
    """Restore source cards and suggestions while tolerating pre-migration rows."""
    result = dict(message)
    metadata_json = result.pop('metadata_json', None)
    try:
        metadata = json.loads(metadata_json) if metadata_json else {}
    except (ValueError, TypeError):
        metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    for key in ('sources', 'related_points', 'next_suggestions', 'tool_trace'):
        result[key] = metadata.get(key, []) if isinstance(metadata.get(key, []), list) else []
    return result
