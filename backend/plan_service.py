"""Store complete generation snapshots without changing historical plan contents."""
import json
import sqlite3
from contextlib import closing

from .database import get_connection


def save_learning_plan(student_id: str, user_input: str, result: dict, course_id=None) -> int:
    # Serialize before opening a transaction, so malformed results cannot partly save.
    result_json = json.dumps(result, ensure_ascii=False)
    profile_json = json.dumps(result["profile"], ensure_ascii=False)
    title = next(iter(user_input.splitlines()), "").strip()[:60] or "个性化学习方案"
    with closing(get_connection()) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO learning_plans(student_id, title, user_input, result_json) VALUES (?, ?, ?, ?)",
            (student_id, title, user_input, result_json),
        )
        if course_id:
            # 上传教材课程各自保存画像，避免与内置课程/其它课程互相污染。
            conn.execute(
                """INSERT INTO student_course_profile(student_id, course_id, profile_json)
                   VALUES (?, ?, ?)
                   ON CONFLICT(student_id, course_id) DO UPDATE SET
                   profile_json = excluded.profile_json, update_time = CURRENT_TIMESTAMP""",
                (student_id, int(course_id), profile_json),
            )
            try:
                conn.execute("UPDATE learning_plans SET course_id = ? WHERE id = ?",
                             (int(course_id), cursor.lastrowid))
            except sqlite3.OperationalError:
                # 老库还没执行课程包迁移时没有该列，主流程另有 attach_plan_course 兜底。
                pass
        else:
            conn.execute(
                """INSERT INTO student_profile(student_id, profile_json) VALUES (?, ?)
                   ON CONFLICT(student_id) DO UPDATE SET
                   profile_json = excluded.profile_json, update_time = CURRENT_TIMESTAMP""",
                (student_id, profile_json),
            )
        return cursor.lastrowid


def list_learning_plans(student_id: str) -> list:
    with closing(get_connection()) as conn:
        try:
            rows = conn.execute(
                "SELECT id, title, create_time, course_id FROM learning_plans"
                " WHERE student_id = ? ORDER BY id DESC",
                (student_id,),
            ).fetchall()
        except sqlite3.OperationalError:
            # 旧库尚未执行课程包迁移时没有 course_id 列，回退为内置课程。
            rows = conn.execute(
                "SELECT id, title, create_time, NULL AS course_id FROM learning_plans"
                " WHERE student_id = ? ORDER BY id DESC",
                (student_id,),
            ).fetchall()
    return [dict(row) for row in rows]


def get_learning_plan(student_id: str, plan_id: int):
    with closing(get_connection()) as conn:
        row = conn.execute(
            "SELECT * FROM learning_plans WHERE id = ? AND student_id = ?", (plan_id, student_id)
        ).fetchone()
    if row is None:
        return None
    plan = dict(row)
    plan["data"] = json.loads(plan.pop("result_json"))
    return plan
