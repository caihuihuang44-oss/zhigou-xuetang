import json

from .database import get_connection


def merge_profiles(existing: dict, incoming: dict) -> dict:
    """
    以已保存画像为基础合并本次画像。

    - 本次没有返回的字段保留原值；
    - 本次返回且内容相同的字段保持不变；
    - 本次返回且内容不同的字段使用本次结果。
    """
    existing = existing if isinstance(existing, dict) else {}
    incoming = incoming if isinstance(incoming, dict) else {}
    merged = dict(existing)

    for key, value in incoming.items():
        if value in (None, "", [], {}):
            continue
        if merged.get(key) != value:
            merged[key] = value

    return merged


def load_profile(student_id: str, course_id=None):
    """
    根据student_id读取画像；传 course_id 时读取该课程的独立画像。
    如果不存在，则返回空画像。
    """
    conn = get_connection()
    cursor = conn.cursor()

    if course_id:
        cursor.execute(
            """
            SELECT profile_json
            FROM student_course_profile
            WHERE student_id = ? AND course_id = ?
            """,
            (student_id, int(course_id))
        )
    else:
        cursor.execute(
            """
            SELECT profile_json
            FROM student_profile
            WHERE student_id = ?
            """,
            (student_id,)
        )

    row = cursor.fetchone()
    conn.close()

    if row is None:
        return {}

    return json.loads(row["profile_json"])


def save_profile(student_id: str, profile: dict, course_id=None):
    """
    保存学生画像。已存在则更新，不存在则新增。
    course_id 为空时保存内置课程画像，否则保存该课程的独立画像。
    """
    conn = get_connection()
    cursor = conn.cursor()

    profile_json = json.dumps(profile, ensure_ascii=False)

    if course_id:
        cursor.execute(
            """
            INSERT INTO student_course_profile(student_id, course_id, profile_json)
            VALUES (?, ?, ?)
            ON CONFLICT(student_id, course_id)
            DO UPDATE SET
                profile_json = excluded.profile_json,
                update_time = CURRENT_TIMESTAMP
            """,
            (student_id, int(course_id), profile_json)
        )
    else:
        cursor.execute(
            """
            INSERT INTO student_profile(student_id, profile_json)
            VALUES (?, ?)
            ON CONFLICT(student_id)
            DO UPDATE SET
                profile_json = excluded.profile_json,
                update_time = CURRENT_TIMESTAMP
            """,
            (student_id, profile_json)
        )

    conn.commit()
    conn.close()
