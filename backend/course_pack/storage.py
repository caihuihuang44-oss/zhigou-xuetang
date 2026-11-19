"""Persistence for course packs.

All writes go to newly created tables. The only change to an existing table is
a nullable ``learning_plans.course_id`` column, added with the same guarded
``ALTER TABLE`` pattern that ``backend/database.py`` already uses. Rows created
before this feature keep ``NULL`` and therefore still mean "the built-in
data-structures course".
"""
import json
from contextlib import closing
from typing import Any, Dict, List, Optional

from .. import database as db


_READY_PATHS = set()

_TABLES = (
    """CREATE TABLE IF NOT EXISTS courses(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        filename TEXT,
        status TEXT NOT NULL DEFAULT 'ready',
        stage TEXT,
        percent INTEGER DEFAULT 0,
        error TEXT,
        char_count INTEGER DEFAULT 0,
        chunk_count INTEGER DEFAULT 0,
        profile_source TEXT,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS course_chunks(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        seq INTEGER NOT NULL,
        title TEXT,
        chapter TEXT,
        content TEXT NOT NULL,
        FOREIGN KEY(course_id) REFERENCES courses(id) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS course_profiles(
        course_id INTEGER PRIMARY KEY,
        profile_json TEXT NOT NULL,
        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(course_id) REFERENCES courses(id) ON DELETE CASCADE
    )""",
    """CREATE INDEX IF NOT EXISTS course_chunks_course
        ON course_chunks(course_id, seq)""",
)


def ensure_schema() -> None:
    """Create the course tables once per database file. Safe to call often."""
    key = str(db.DB_PATH)
    if key in _READY_PATHS:
        return

    with closing(db.get_connection()) as conn, conn:
        for statement in _TABLES:
            conn.execute(statement)
        columns = {row['name'] for row in conn.execute('PRAGMA table_info(learning_plans)')}
        if columns and 'course_id' not in columns:
            conn.execute('ALTER TABLE learning_plans ADD COLUMN course_id INTEGER')
        # 老库没有进度字段时补上，保证 P2 的进度接口可用。
        course_columns = {row['name'] for row in conn.execute('PRAGMA table_info(courses)')}
        for name, definition in (('stage', 'TEXT'),
                                 ('percent', 'INTEGER DEFAULT 0'),
                                 ('update_time', 'TIMESTAMP')):
            if name not in course_columns:
                conn.execute(f'ALTER TABLE courses ADD COLUMN {name} {definition}')

    _READY_PATHS.add(key)


def _row(row) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def create_course(user_id: str, name: str, filename: str, char_count: int,
                  chunk_count: int, status: str = 'building') -> int:
    ensure_schema()
    stage = 'parsing' if status == 'processing' else status
    with closing(db.get_connection()) as conn, conn:
        cursor = conn.execute(
            'INSERT INTO courses(user_id, name, filename, status, stage, percent,'
            ' char_count, chunk_count) VALUES(?,?,?,?,?,?,?,?)',
            (int(user_id), name, filename, status, stage,
             5 if status == 'processing' else 100, char_count, chunk_count))
        return int(cursor.lastrowid)


def set_progress(course_id: int, stage: str, percent: int) -> None:
    """Persist background progress so polling survives a browser refresh."""
    ensure_schema()
    with closing(db.get_connection()) as conn, conn:
        conn.execute(
            'UPDATE courses SET stage = ?, percent = ?, update_time = CURRENT_TIMESTAMP'
            ' WHERE id = ?', (stage, max(0, min(100, int(percent))), int(course_id)))


def set_course_stats(course_id: int, char_count: Optional[int] = None,
                     chunk_count: Optional[int] = None) -> None:
    ensure_schema()
    with closing(db.get_connection()) as conn, conn:
        conn.execute(
            'UPDATE courses SET char_count = COALESCE(?, char_count),'
            ' chunk_count = COALESCE(?, chunk_count) WHERE id = ?',
            (char_count, chunk_count, int(course_id)))


def finish_course(course_id: int, status: str, chunk_count: Optional[int] = None,
                  profile_source: Optional[str] = None, error: Optional[str] = None) -> None:
    ensure_schema()
    stage = 'ready' if status == 'ready' else ('failed' if status == 'failed' else status)
    with closing(db.get_connection()) as conn, conn:
        conn.execute(
            'UPDATE courses SET status = ?, stage = ?, percent = 100, error = ?,'
            ' profile_source = ?, chunk_count = COALESCE(?, chunk_count),'
            ' update_time = CURRENT_TIMESTAMP WHERE id = ?',
            (status, stage, error, profile_source, chunk_count, int(course_id)))


def save_chunks(course_id: int, chunks: List[Dict[str, Any]]) -> None:
    ensure_schema()
    rows = [(int(course_id), index, item.get('title', ''), item.get('chapter', ''),
             item.get('content', '')) for index, item in enumerate(chunks)]
    with closing(db.get_connection()) as conn, conn:
        conn.executemany(
            'INSERT INTO course_chunks(course_id, seq, title, chapter, content)'
            ' VALUES(?,?,?,?,?)', rows)


def load_chunks(course_id: int) -> List[Dict[str, Any]]:
    ensure_schema()
    with closing(db.get_connection()) as conn:
        rows = conn.execute(
            'SELECT seq, title, chapter, content FROM course_chunks'
            ' WHERE course_id = ? ORDER BY seq', (int(course_id),)).fetchall()
    return [dict(row) for row in rows]


def save_profile(course_id: int, profile: Dict[str, Any]) -> None:
    ensure_schema()
    payload = json.dumps(profile, ensure_ascii=False)
    with closing(db.get_connection()) as conn, conn:
        conn.execute(
            'INSERT INTO course_profiles(course_id, profile_json) VALUES(?,?)'
            ' ON CONFLICT(course_id) DO UPDATE SET'
            ' profile_json = excluded.profile_json, update_time = CURRENT_TIMESTAMP',
            (int(course_id), payload))


def load_profile(course_id: int) -> Optional[Dict[str, Any]]:
    ensure_schema()
    with closing(db.get_connection()) as conn:
        row = conn.execute(
            'SELECT profile_json FROM course_profiles WHERE course_id = ?',
            (int(course_id),)).fetchone()
    if row is None:
        return None
    try:
        value = json.loads(row['profile_json'])
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def list_courses(user_id: str) -> List[Dict[str, Any]]:
    ensure_schema()
    with closing(db.get_connection()) as conn:
        rows = conn.execute(
            'SELECT id, name, filename, status, stage, percent, error, char_count,'
            ' chunk_count, profile_source, create_time FROM courses WHERE user_id = ?'
            ' ORDER BY id DESC', (int(user_id),)).fetchall()
    return [dict(row) for row in rows]


def get_course(user_id: str, course_id: int) -> Optional[Dict[str, Any]]:
    ensure_schema()
    with closing(db.get_connection()) as conn:
        row = conn.execute(
            'SELECT id, user_id, name, filename, status, stage, percent, error,'
            ' char_count, chunk_count, profile_source, create_time FROM courses'
            ' WHERE id = ? AND user_id = ?', (int(course_id), int(user_id))).fetchone()
    return _row(row)


def get_course_any(course_id: int) -> Optional[Dict[str, Any]]:
    """Internal lookup used by the agent hook (ownership is checked by the API)."""
    ensure_schema()
    with closing(db.get_connection()) as conn:
        row = conn.execute(
            'SELECT id, user_id, name, filename, status, chunk_count'
            ' FROM courses WHERE id = ?', (int(course_id),)).fetchone()
    return _row(row)


def delete_course(user_id: str, course_id: int) -> bool:
    ensure_schema()
    with closing(db.get_connection()) as conn, conn:
        cursor = conn.execute(
            'DELETE FROM courses WHERE id = ? AND user_id = ?',
            (int(course_id), int(user_id)))
        return cursor.rowcount > 0


def count_chunks(course_id: int) -> int:
    ensure_schema()
    with closing(db.get_connection()) as conn:
        row = conn.execute('SELECT COUNT(*) AS total FROM course_chunks WHERE course_id = ?',
                           (int(course_id),)).fetchone()
    return int(row['total']) if row else 0


def fail_stale_builds(reason: str = '服务重启，课程构建已中断，请重新上传') -> int:
    """Mark leftover ``processing`` rows as failed.

    Background builders live in the API process, so after a restart no thread is
    left to finish them. The sweep runs once at startup and returns how many
    rows were changed.
    """
    ensure_schema()
    with closing(db.get_connection()) as conn, conn:
        cursor = conn.execute(
            "UPDATE courses SET status = 'failed', stage = 'failed', percent = 100,"
            ' error = ?, update_time = CURRENT_TIMESTAMP WHERE status = ?',
            (reason, 'processing'))
        return int(cursor.rowcount)


def attach_plan_course(plan_id: int, course_id: int) -> None:
    """Remember which course a saved plan belongs to (best effort)."""
    try:
        ensure_schema()
        with closing(db.get_connection()) as conn, conn:
            conn.execute('UPDATE learning_plans SET course_id = ? WHERE id = ?',
                         (int(course_id), int(plan_id)))
    except Exception:
        # A legacy database without the column must never fail plan saving.
        pass
