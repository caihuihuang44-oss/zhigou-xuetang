"""HTTP endpoints for course packs.

Registered from ``backend.main`` with a single ``include_router`` call. The auth
dependency is mirrored locally (a few lines) instead of importing
``backend.main.get_current_user``, because ``backend.main`` imports this module.
Importing it back would create a cycle.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from ..auth_service import get_user_by_session
from . import builder, jobs, parser as text_parser, retrieval, storage
from .models import CourseCreateRequest, CourseProfileRequest, CourseQueryRequest


router = APIRouter(prefix='/api/courses', tags=['课程库'])


def current_user(authorization: Optional[str] = Header(default=None),
                 access_token: Optional[str] = None) -> dict:
    token = access_token
    if authorization:
        scheme, _, credentials = authorization.partition(' ')
        if scheme.lower() == 'bearer' and credentials:
            token = credentials

    user = get_user_by_session(token or '')
    if user is None:
        raise HTTPException(status_code=401, detail='登录已失效，请重新登录')
    return user


def _owned(user: dict, course_id: int) -> dict:
    course = storage.get_course(str(user['id']), course_id)
    if course is None:
        raise HTTPException(status_code=404, detail='课程不存在')
    return course


@router.post('')
def create_course(req: CourseCreateRequest, response: Response,
                  user: dict = Depends(current_user)):
    user_id = str(user['id'])
    filename = req.filename or 'textbook.md'
    name = (req.name or '').strip() or text_parser.detect_title(req.content, filename)

    if req.async_build:
        # 立即返回，解析/切分/画像都在后台线程完成，前端轮询 /status。
        course_id = storage.create_course(user_id, name, filename, 0, 0, status='processing')
        try:
            jobs.submit(course_id, name, filename, req.content or '',
                        req.content_base64 or '', req.build_profile)
        except HTTPException:
            storage.finish_course(course_id, 'failed', error='任务队列已满，请稍后重试')
            raise
        response.status_code = 202
        return {
            'code': 202,
            'message': '课程包正在后台生成',
            'data': {
                'course_id': course_id,
                'name': name,
                'filename': filename,
                'status': 'processing',
                'stage': 'parsing',
                'percent': 5,
            },
        }

    try:
        parsed = text_parser.parse_payload(filename, req.content or '', req.content_base64 or '')
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    text = parsed.text

    chunks = builder.build_chunks(text)
    if not chunks:
        raise HTTPException(status_code=400, detail='教材内容无法切分出有效知识块')

    course_id = storage.create_course(user_id, name, filename, len(text), len(chunks))
    try:
        storage.save_chunks(course_id, chunks)
        profile = (builder.generate_profile(name, chunks) if req.build_profile
                   else builder.fallback_profile(name, chunks))
        storage.save_profile(course_id, profile)
        storage.finish_course(course_id, 'ready', chunk_count=len(chunks),
                              profile_source=profile.get('source'))
    except Exception as exc:
        storage.finish_course(course_id, 'failed', error=str(exc)[:300])
        retrieval.invalidate(course_id)
        raise HTTPException(status_code=502, detail=f'课程包构建失败：{exc}') from None

    retrieval.invalidate(course_id)
    return {
        'code': 200,
        'message': '课程包已生成',
        'data': {
            'course_id': course_id,
            'name': name,
            'filename': filename,
            'status': 'ready',
            'format': parsed.format,
            'pages': parsed.pages,
            'char_count': len(text),
            'chunk_count': len(chunks),
            'profile_source': profile.get('source'),
            'profile': profile,
        },
    }


@router.get('')
def list_courses(user: dict = Depends(current_user)):
    return {'code': 200, 'data': storage.list_courses(str(user['id']))}


@router.get('/{course_id}')
def get_course(course_id: int, user: dict = Depends(current_user)):
    course = _owned(user, course_id)
    course['chunk_count'] = storage.count_chunks(course_id)
    course['profile'] = storage.load_profile(course_id)
    return {'code': 200, 'data': course}


@router.get('/{course_id}/status')
def course_status(course_id: int, user: dict = Depends(current_user)):
    """Lightweight polling endpoint used while the background job runs."""
    course = _owned(user, course_id)
    return {
        'code': 200,
        'data': {
            'course_id': course['id'],
            'status': course['status'],
            'stage': course.get('stage'),
            'percent': int(course.get('percent') or 0),
            'char_count': course.get('char_count') or 0,
            'chunk_count': course.get('chunk_count') or 0,
            'profile_source': course.get('profile_source'),
            'error': course.get('error'),
        },
    }


@router.get('/{course_id}/chunks')
def list_chunks(course_id: int,
                limit: int = Query(default=20, ge=1, le=100),
                offset: int = Query(default=0, ge=0),
                user: dict = Depends(current_user)):
    _owned(user, course_id)
    rows = storage.load_chunks(course_id)
    window = rows[offset:offset + limit]
    return {
        'code': 200,
        'total': len(rows),
        'data': [
            {
                'seq': row['seq'],
                'title': row.get('title', ''),
                'chapter': row.get('chapter', ''),
                'preview': str(row.get('content') or '')[:200],
            }
            for row in window
        ],
    }


@router.post('/{course_id}/profile')
def rebuild_profile(course_id: int, req: CourseProfileRequest,
                    user: dict = Depends(current_user)):
    course = _owned(user, course_id)
    chunks = storage.load_chunks(course_id)
    if not chunks:
        raise HTTPException(status_code=400, detail='课程没有可用的知识块')

    profile = builder.generate_profile(
        course['name'], chunks,
        max_sample_chars=req.sample_chars or builder.DEFAULT_SAMPLE_CHARS)
    storage.save_profile(course_id, profile)
    storage.finish_course(course_id, 'ready', profile_source=profile.get('source'))
    retrieval.invalidate(course_id)
    return {'code': 200, 'message': '课程画像已更新', 'data': profile}


@router.post('/{course_id}/query')
def query_course(course_id: int, req: CourseQueryRequest,
                 user: dict = Depends(current_user)):
    _owned(user, course_id)
    result = retrieval.retrieve_course_knowledge(
        course_id, req.query, top_k=req.top_k, max_context_chars=req.max_context_chars)
    return {'code': 200, 'message': '课程知识检索成功', 'data': result}


@router.delete('/{course_id}')
def delete_course(course_id: int, user: dict = Depends(current_user)):
    _owned(user, course_id)
    storage.delete_course(str(user['id']), course_id)
    retrieval.invalidate(course_id)
    return {'code': 200, 'message': '课程已删除'}
