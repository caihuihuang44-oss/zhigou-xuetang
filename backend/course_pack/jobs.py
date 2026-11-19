"""Background course-pack building with bounded concurrency.

The HTTP request only records the course row and hands the payload to a worker
thread, so a 300-page PDF no longer blocks the browser. Progress is persisted in
the database, which means polling keeps working after a refresh.
"""
import logging
from threading import BoundedSemaphore, Thread

from fastapi import HTTPException

from . import builder, parser, retrieval, storage


CAPACITY = BoundedSemaphore(2)


def submit(course_id: int, name: str, filename: str, content: str,
           content_base64: str, build_profile: bool) -> None:
    if not CAPACITY.acquire(blocking=False):
        raise HTTPException(status_code=429, detail='课程解析任务较多，请稍后重试')

    try:
        Thread(target=_build, args=(course_id, name, filename, content, content_base64,
                                    build_profile), daemon=True).start()
    except Exception:
        CAPACITY.release()
        raise


def _build(course_id: int, name: str, filename: str, content: str,
           content_base64: str, build_profile: bool) -> None:
    try:
        storage.set_progress(course_id, 'parsing', 10)
        parsed = parser.parse_payload(
            filename, content or '', content_base64 or '',
            progress=lambda done, total: storage.set_progress(
                course_id, 'parsing', 10 + (20 * done // max(total, 1))))
        text = parsed.text

        storage.set_progress(course_id, 'chunking', 35)
        chunks = builder.build_chunks(text)
        if not chunks:
            raise ValueError('教材内容无法切分出有效知识块')
        storage.save_chunks(course_id, chunks)
        storage.set_course_stats(course_id, char_count=len(text), chunk_count=len(chunks))

        storage.set_progress(course_id, 'profiling', 60)
        profile = (builder.generate_profile(name, chunks) if build_profile
                   else builder.fallback_profile(name, chunks))
        storage.save_profile(course_id, profile)
        storage.finish_course(course_id, 'ready', chunk_count=len(chunks),
                              profile_source=profile.get('source'))
    except Exception as exc:
        logging.exception('Course pack build failed')
        storage.finish_course(course_id, 'failed', error=str(exc)[:300])
    finally:
        retrieval.invalidate(course_id)
        CAPACITY.release()
