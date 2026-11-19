
import sqlite3
import os
from .passwords import hash_password, SCHEME
from pathlib import Path


# ==========================
# 数据库路径
# ==========================

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "eduagent.db"
SQLITE_TIMEOUT_SECONDS = 30


# ==========================
# 数据库连接
# ==========================

def get_connection():
    """
    获取数据库连接
    """
    conn = sqlite3.connect(
        DB_PATH,
        timeout=SQLITE_TIMEOUT_SECONDS,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row

    # Wait for short-lived writers instead of immediately returning "database is locked".
    conn.execute(f"PRAGMA busy_timeout = {SQLITE_TIMEOUT_SECONDS * 1000}")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA synchronous = NORMAL")

    return conn


# ==========================
# 初始化数据库
# ==========================

def init_database():
    """
    初始化数据库
    """

    conn = get_connection()
    cursor = conn.cursor()

    # WAL allows readers and a writer to work concurrently and persists for the DB file.
    cursor.execute("PRAGMA journal_mode = WAL")

    # =====================================================
    # 用户表
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        nickname TEXT,
        role TEXT DEFAULT 'student',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # =====================================================
    # 学习画像（兼容 profile_service.py）
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS student_profile(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER UNIQUE NOT NULL,
        profile_json TEXT NOT NULL,
        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 上传教材课程各自保存一份画像，避免不同课程的薄弱点互相污染。
    # 老表（student_profile）继续承载内置《数据结构》课程。
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS student_course_profile(
        student_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        profile_json TEXT NOT NULL,
        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(student_id, course_id),
        FOREIGN KEY(student_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """)

    # =====================================================
    # 学习计划
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS learning_tasks(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        status TEXT DEFAULT 'todo',
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY(student_id)
            REFERENCES users(id)
            ON DELETE CASCADE
    )
    """)

    # =====================================================
    # AI聊天会话
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tutor_conversations(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        title TEXT,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY(student_id)
            REFERENCES users(id)
            ON DELETE CASCADE
    )
    """)

    # =====================================================
    # AI聊天消息
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tutor_messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id INTEGER NOT NULL,
        sender TEXT NOT NULL,
        message TEXT NOT NULL,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(conversation_id)
            REFERENCES tutor_conversations(id)
            ON DELETE CASCADE
    )
    """)

    message_columns = {row["name"] for row in cursor.execute("PRAGMA table_info(tutor_messages)")}
    if "metadata_json" not in message_columns:
        cursor.execute("ALTER TABLE tutor_messages ADD COLUMN metadata_json TEXT")
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tutor_requests(
        student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        request_id TEXT NOT NULL,
        request_hash TEXT NOT NULL,
        conversation_id INTEGER NOT NULL REFERENCES tutor_conversations(id) ON DELETE CASCADE,
        response_json TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(student_id, request_id)
    )
    """)

    # =====================================================
    # 测试成绩
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS quiz_attempts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        knowledge_point TEXT,
        score INTEGER,
        total_score INTEGER,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY(student_id)
            REFERENCES users(id)
            ON DELETE CASCADE
    )
    """)

    # =====================================================
    # 测试答案记录
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS quiz_answers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        attempt_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,          
        question TEXT NOT NULL,
        student_answer TEXT,
        correct_answer TEXT,
        is_correct INTEGER DEFAULT 0,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY(attempt_id) REFERENCES quiz_attempts(id) ON DELETE CASCADE,
        FOREIGN KEY(student_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)

    # =====================================================
    # 学习进度
    # =====================================================

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS resource_progress(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        resource_name TEXT,
        progress INTEGER DEFAULT 0,
        completed INTEGER DEFAULT 0,
        update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY(student_id)
            REFERENCES users(id)
            ON DELETE CASCADE
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS generated_resources(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        resource_type TEXT NOT NULL,
        title TEXT NOT NULL,
        file_path TEXT NOT NULL,
        status TEXT DEFAULT 'ready',
        error_message TEXT,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        FOREIGN KEY(student_id)
            REFERENCES users(id)
            ON DELETE CASCADE
    )
    """)

    columns = {row["name"] for row in cursor.execute("PRAGMA table_info(users)")}
    if "password_scheme" not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN password_scheme TEXT NOT NULL DEFAULT 'legacy'")
    if os.getenv('EDUAGENT_DEMO_MODE') == '1':
        for index in range(1, 10):
            if not cursor.execute('SELECT 1 FROM users WHERE username=?', (f'student{index}',)).fetchone():
                cursor.execute('INSERT INTO users(username,password,nickname,role,password_scheme) VALUES (?,?,?,?,?)',
                               (f'student{index}', hash_password(str(index)*6), f'Student {index}', 'student', SCHEME))
    # Upgrade all existing plaintext passwords once, without changing users' passwords.
    for user in cursor.execute("SELECT id,password FROM users WHERE password_scheme='legacy'").fetchall():
        cursor.execute('UPDATE users SET password=?,password_scheme=? WHERE id=?',
                       (hash_password(user['password']), SCHEME, user['id']))
    cursor.execute("""CREATE TABLE IF NOT EXISTS auth_attempt_limits(
        bucket TEXT PRIMARY KEY, attempts INTEGER NOT NULL, reset_at REAL NOT NULL
    )""")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS auth_sessions(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token_hash TEXT UNIQUE NOT NULL,
        expires_at TIMESTAMP NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS learning_plans(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        user_input TEXT NOT NULL,
        result_json TEXT NOT NULL,
        create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS learning_plans_student ON learning_plans(student_id, id DESC)")
    cursor.execute("""CREATE TABLE IF NOT EXISTS practice_sessions(
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES users(id),
        plan_id INTEGER NOT NULL REFERENCES learning_plans(id), source_attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id),
        question_index INTEGER NOT NULL, reason TEXT NOT NULL, kind TEXT NOT NULL, question_json TEXT NOT NULL,
        result_json TEXT, due_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, completed_at TEXT
    )""")
    practice_columns = {row["name"] for row in cursor.execute("PRAGMA table_info(practice_sessions)")}
    for name, definition in {"purpose": "TEXT NOT NULL DEFAULT 'practice'", "review_due_at": "TEXT", "hint_level": "INTEGER NOT NULL DEFAULT 0"}.items():
        if name not in practice_columns:
            cursor.execute(f"ALTER TABLE practice_sessions ADD COLUMN {name} {definition}")
    cursor.execute("""CREATE TABLE IF NOT EXISTS daily_learning(
        student_id INTEGER NOT NULL REFERENCES users(id), day TEXT NOT NULL, data_json TEXT NOT NULL,
        PRIMARY KEY(student_id,day)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS animation_predictions(
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES users(id),
        topic TEXT NOT NULL, checkpoint TEXT NOT NULL, answer TEXT NOT NULL, is_correct INTEGER NOT NULL,
        submission_key TEXT NOT NULL, result_json TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(student_id,submission_key)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS question_feedback(
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES users(id),
        plan_id INTEGER NOT NULL REFERENCES learning_plans(id), practice_id INTEGER NOT NULL DEFAULT 0,
        question_index INTEGER NOT NULL, category TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending', updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(student_id,plan_id,practice_id,question_index)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS programming_attempts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES users(id),
        question_id TEXT NOT NULL, submission_key TEXT NOT NULL, request_hash TEXT NOT NULL,
        code TEXT NOT NULL, question_json TEXT NOT NULL, review TEXT, reviewed_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(student_id,submission_key)
    )""")
    cursor.execute('CREATE INDEX IF NOT EXISTS programming_history ON programming_attempts(student_id,id)')
    cursor.execute('CREATE INDEX IF NOT EXISTS programming_question_history ON programming_attempts(student_id,question_id,id)')
    programming_columns = {row['name'] for row in cursor.execute('PRAGMA table_info(programming_attempts)')}
    if 'review_json' not in programming_columns:
        cursor.execute('ALTER TABLE programming_attempts ADD COLUMN review_json TEXT')
    cursor.execute('''CREATE TABLE IF NOT EXISTS programming_runs(
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES users(id),
        attempt_id INTEGER NOT NULL REFERENCES programming_attempts(id),
        suite_version TEXT NOT NULL, result_json TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(student_id,attempt_id,suite_version)
    )''')
    attempt_columns = {row["name"] for row in cursor.execute("PRAGMA table_info(quiz_attempts)")}
    for column, definition in {
        "plan_id": "INTEGER REFERENCES learning_plans(id)",
        "submission_key": "TEXT", "request_hash": "TEXT", "result_json": "TEXT",
        "practice_id": "INTEGER REFERENCES practice_sessions(id)",
    }.items():
        if column not in attempt_columns:
            cursor.execute(f"ALTER TABLE quiz_attempts ADD COLUMN {column} {definition}")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS quiz_submission_unique ON quiz_attempts(student_id, submission_key)")
    # Older installations stored ownership only on quiz_attempts.
    answer_columns = {row["name"] for row in cursor.execute("PRAGMA table_info(quiz_answers)")}
    if "student_id" not in answer_columns:
        cursor.execute("ALTER TABLE quiz_answers ADD COLUMN student_id INTEGER REFERENCES users(id)")
        cursor.execute("""UPDATE quiz_answers SET student_id = (
            SELECT student_id FROM quiz_attempts WHERE quiz_attempts.id = quiz_answers.attempt_id
        )""")
    # Additive migration: keep existing records as unassociated legacy data.
    for table in ("resource_progress", "generated_resources"):
        columns = {row["name"] for row in cursor.execute(f"PRAGMA table_info({table})")}
        if "plan_id" not in columns:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN plan_id INTEGER REFERENCES learning_plans(id)")
    conn.commit()
    conn.close()



# =====================================================
# Users 表 CRUD
# =====================================================

def create_user(username: str, password: str, nickname: str = "", role: str = "student"):
    from contextlib import closing
    with closing(get_connection()) as conn, conn:
        cursor = conn.execute(
            'INSERT INTO users(username,password,nickname,role,password_scheme) VALUES (?,?,?,?,?)',
            (username, hash_password(password), nickname, role, SCHEME))
        return cursor.lastrowid


def get_user_by_username(username: str):
    """
    根据用户名查询用户
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM users
        WHERE username = ?
    """, (username,))

    row = cursor.fetchone()

    conn.close()

    return row


def verify_user(username: str, password: str):
    from .auth_service import login_user
    return login_user(username, password)


def update_password(username: str, new_password: str):
    from contextlib import closing
    if not 8 <= len(new_password) <= 128 or not new_password.strip():
        raise ValueError('Password must contain 8 to 128 characters')
    with closing(get_connection()) as conn, conn:
        conn.execute('UPDATE users SET password=?,password_scheme=? WHERE username=?',
                     (hash_password(new_password), SCHEME, username))
        conn.execute('DELETE FROM auth_sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)', (username,))


def delete_user(username: str):
    """
    删除用户
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM users
        WHERE username = ?
    """, (username,))

    conn.commit()
    conn.close()


import json

# =====================================================
# Student Profile CRUD
# =====================================================

def save_profile(student_id: str,
                 profile: dict):
    """
    保存学生画像
    """

    conn = get_connection()
    cursor = conn.cursor()

    profile_json = json.dumps(
        profile,
        ensure_ascii=False
    )

    cursor.execute("""
        INSERT INTO student_profile(
            student_id,
            profile_json
        )
        VALUES (?, ?)

        ON CONFLICT(student_id)
        DO UPDATE SET
            profile_json = excluded.profile_json,
            update_time = CURRENT_TIMESTAMP
    """, (student_id, profile_json))

    conn.commit()
    conn.close()


def load_profile(student_id: str):
    """
    读取学生画像
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT profile_json
        FROM student_profile
        WHERE student_id = ?
    """, (student_id,))

    row = cursor.fetchone()

    conn.close()

    if row is None:
        return {}

    return json.loads(row["profile_json"])


def delete_profile(student_id: str):
    """
    删除学生画像
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM student_profile
        WHERE student_id = ?
    """, (student_id,))

    conn.commit()
    conn.close()


# =====================================================
# Learning Tasks CRUD
# =====================================================

def create_task(student_id: str,
                title: str,
                description: str = ""):
    """
    创建学习任务
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO learning_tasks(
            student_id,
            title,
            description
        )
        VALUES (?, ?, ?)
    """, (student_id, title, description))

    conn.commit()
    task_id = cursor.lastrowid
    conn.close()

    return task_id


def get_tasks(student_id: str):
    """
    获取学生所有学习任务
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM learning_tasks
        WHERE student_id = ?
        ORDER BY create_time DESC
    """, (student_id,))

    rows = cursor.fetchall()

    conn.close()

    return rows


def update_task_status(task_id: int,
                       status: str):
    """
    更新学习任务状态
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE learning_tasks
        SET status = ?
        WHERE id = ?
    """, (status, task_id))

    conn.commit()
    conn.close()


def delete_task(task_id: int):
    """
    删除学习任务
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM learning_tasks
        WHERE id = ?
    """, (task_id,))

    conn.commit()
    conn.close()


# =====================================================
# Tutor Conversations CRUD
# =====================================================


def create_conversation(student_id: str,
                        title: str = "AI学习助手"):
    """
    创建AI聊天会话
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO tutor_conversations(
            student_id,
            title
        )
        VALUES (?, ?)
    """,
    (
        student_id,
        title
    ))

    conn.commit()

    conversation_id = cursor.lastrowid

    conn.close()

    return conversation_id



def get_conversations(student_id: str):
    """
    获取学生所有聊天会话
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM tutor_conversations
        WHERE student_id = ?
        ORDER BY create_time DESC
    """,
    (
        student_id,
    ))

    rows = cursor.fetchall()

    conn.close()

    return rows



def get_conversation(conversation_id: int):
    """
    根据ID获取聊天会话
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM tutor_conversations
        WHERE id = ?
    """,
    (
        conversation_id,
    ))

    row = cursor.fetchone()

    conn.close()

    return row



def delete_conversation(conversation_id: int):
    """
    删除聊天会话
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM tutor_conversations
        WHERE id = ?
    """,
    (
        conversation_id,
    ))

    conn.commit()

    conn.close()


# =====================================================
# Tutor Messages CRUD
# =====================================================


def save_message(conversation_id: int,
                 sender: str,
                 message: str):
    """
    保存聊天消息

    sender:
        user  学生
        ai    AI
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        INSERT INTO tutor_messages(
            conversation_id,
            sender,
            message
        )
        VALUES (?, ?, ?)
    """,
    (
        conversation_id,
        sender,
        message
    ))


    conn.commit()

    conn.close()



def get_messages(conversation_id: int):
    """
    获取某次聊天全部记录
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        SELECT *
        FROM tutor_messages
        WHERE conversation_id = ?
        ORDER BY create_time ASC
    """,
    (
        conversation_id,
    ))


    rows = cursor.fetchall()

    conn.close()

    return rows



def delete_message(message_id: int):
    """
    删除一条消息
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        DELETE FROM tutor_messages
        WHERE id = ?
    """,
    (
        message_id,
    ))


    conn.commit()

    conn.close()

# =====================================================
# Quiz Attempts CRUD
# =====================================================


def save_quiz_attempt(student_id: str,
                      knowledge_point: str,
                      score: int,
                      total_score: int):
    """
    保存一次测试成绩
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        INSERT INTO quiz_attempts(
            student_id,
            knowledge_point,
            score,
            total_score
        )
        VALUES (?, ?, ?, ?)
    """,
    (
        student_id,
        knowledge_point,
        score,
        total_score
    ))


    conn.commit()
    attempt_id = cursor.lastrowid

    conn.close()

    return attempt_id


def get_quiz_attempt(attempt_id: int):
    """根据 ID 获取一次测试，用于校验记录归属。"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM quiz_attempts WHERE id = ?",
        (attempt_id,),
    )
    row = cursor.fetchone()
    conn.close()
    return row



def get_quiz_history(student_id: str):
    """
    查询学生测试历史
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        SELECT *
        FROM quiz_attempts
        WHERE student_id = ?
        ORDER BY create_time DESC
    """,
    (
        student_id,
    ))


    rows = cursor.fetchall()

    conn.close()

    return rows



def get_average_score(student_id: str):
    """
    获取平均成绩
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        SELECT AVG(
            score * 100.0 / total_score
        )
        AS avg_score

        FROM quiz_attempts

        WHERE student_id = ?
    """,
    (
        student_id,
    ))


    result = cursor.fetchone()

    conn.close()


    if result["avg_score"] is None:
        return 0


    return round(
        result["avg_score"],
        2
    )



def delete_quiz_attempt(attempt_id:int):
    """
    删除测试记录
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        DELETE FROM quiz_attempts
        WHERE id = ?
    """,
    (
        attempt_id,
    ))


    conn.commit()

    conn.close()


# =====================================================
# Quiz Answers CRUD
# =====================================================


def save_quiz_answer(attempt_id: int,
                     question: str,
                     student_answer: str,
                     correct_answer: str,
                     is_correct: int = 0):
    """
    保存一道题的答题记录

    attempt_id:
        对应 quiz_attempts.id

    is_correct:
        1 正确
        0 错误
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO quiz_answers(
            attempt_id,
            question,
            student_answer,
            correct_answer,
            is_correct
        )
        VALUES (?, ?, ?, ?, ?)
    """,
    (
        attempt_id,
        question,
        student_answer,
        correct_answer,
        is_correct
    ))

    conn.commit()

    conn.close()



def get_quiz_answers(attempt_id: int):
    """
    查询某一次测试的所有题目答案
    """

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM quiz_answers
        WHERE attempt_id = ?
        ORDER BY create_time ASC
    """,
    (
        attempt_id,
    ))

    rows = cursor.fetchall()

    conn.close()

    return rows



def get_wrong_answers(student_id: str):
    """
    查询学生所有错题

    通过 quiz_attempts
    关联 quiz_answers
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        SELECT
            quiz_answers.*,
            quiz_attempts.plan_id AS plan_id
        FROM quiz_answers

        JOIN quiz_attempts

        ON quiz_answers.attempt_id = quiz_attempts.id

        WHERE quiz_attempts.student_id = ?

        AND quiz_answers.is_correct = 0

        ORDER BY quiz_answers.create_time DESC
    """,
    (
        student_id,
    ))


    rows = cursor.fetchall()

    conn.close()

    return rows



def update_quiz_answer(answer_id: int,
                       student_answer: str,
                       is_correct: int):
    """
    更新答题记录

    例如：
    AI重新批改答案
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        UPDATE quiz_answers

        SET
            student_answer = ?,
            is_correct = ?

        WHERE id = ?
    """,
    (
        student_answer,
        is_correct,
        answer_id
    ))


    conn.commit()

    conn.close()



def delete_quiz_answer(answer_id: int):
    """
    删除一道答题记录
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        DELETE FROM quiz_answers
        WHERE id = ?
    """,
    (
        answer_id,
    ))


    conn.commit()

    conn.close()



# =====================================================
# Resource Progress CRUD
# =====================================================


def save_progress(student_id: str,
                  resource_name: str,
                  progress: int,
                  completed: int = 0,
                  plan_id: int = None):
    """
    保存学习资源进度
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute(
        """
        SELECT id FROM resource_progress
        WHERE student_id = ? AND resource_name = ? AND plan_id IS ?
        ORDER BY id DESC LIMIT 1
        """,
        (student_id, resource_name, plan_id)
    )
    existing = cursor.fetchone()

    if existing:
        cursor.execute(
            """
            UPDATE resource_progress
            SET progress = ?, completed = ?, update_time = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (progress, completed, existing["id"])
        )
        progress_id = existing["id"]
    else:
        cursor.execute(
            """
            INSERT INTO resource_progress(student_id, resource_name, progress, completed, plan_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (student_id, resource_name, progress, completed, plan_id)
        )
        progress_id = cursor.lastrowid


    conn.commit()

    conn.close()

    return progress_id



def get_progress(student_id: str):
    """
    获取学生所有学习进度
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        SELECT *
        FROM resource_progress
        WHERE student_id = ?
        ORDER BY update_time DESC
    """,
    (
        student_id,
    ))


    rows = cursor.fetchall()

    conn.close()

    return rows



def update_progress(progress_id:int,
                    progress:int,
                    completed:int):
    """
    更新学习进度
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        UPDATE resource_progress

        SET
            progress = ?,
            completed = ?,
            update_time = CURRENT_TIMESTAMP

        WHERE id = ?
    """,
    (
        progress,
        completed,
        progress_id
    ))


    conn.commit()

    conn.close()



def delete_progress(progress_id:int):
    """
    删除学习进度
    """

    conn = get_connection()
    cursor = conn.cursor()


    cursor.execute("""
        DELETE FROM resource_progress
        WHERE id = ?
    """,
    (
        progress_id
    ))


    conn.commit()

    conn.close()


def save_generated_resource(student_id: str, resource_type: str, title: str, file_path: str, plan_id: int = None):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO generated_resources(student_id, resource_type, title, file_path, plan_id)
        VALUES (?, ?, ?, ?, ?)
        """,
        (student_id, resource_type, title, file_path, plan_id)
    )
    conn.commit()
    resource_id = cursor.lastrowid
    conn.close()
    return resource_id


def get_generated_resource(resource_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM generated_resources WHERE id = ?", (resource_id,))
    row = cursor.fetchone()
    conn.close()
    return row


def get_generated_resources(student_id: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM generated_resources WHERE student_id = ? ORDER BY create_time DESC",
        (student_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


# ==========================
# 创建数据库
# ==========================

if __name__ == "__main__":

    init_database()

    print("=" * 50)
    print("EduAgent Database Initialized Successfully!")
    print(f"Database Path : {DB_PATH}")
    print("=" * 50)
