import hashlib
import secrets
import time
from contextlib import closing
from fastapi import HTTPException
from .passwords import verify_password, hash_password
from .database import create_user as store_user
from datetime import datetime, timedelta, timezone

from .database import get_connection


SESSION_LIFETIME_DAYS = 7


def create_user(username: str, password: str, nickname: str, role: str = 'student'):
    return store_user(username, password, nickname, role)


def public_user(row):
    return {k: row[k] for k in ('id', 'username', 'nickname', 'role')}


# Equal-cost verification for nonexistent usernames.
DUMMY_PASSWORD = hash_password('invalid-account-placeholder')


def login_user(username: str, password: str):
    with closing(get_connection()) as conn:
        user = conn.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
    valid = verify_password(password, user['password'] if user else DUMMY_PASSWORD)
    return public_user(user) if user and valid else None


def enforce_login_limit(username, address):
    now = time.time()
    buckets = [('user:' + hashlib.sha256(username.encode()).hexdigest(), 10), ('ip:' + address, 60)]
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('DELETE FROM auth_attempt_limits WHERE reset_at<=?', (now,))
        for bucket, limit in buckets:
            row = conn.execute('SELECT attempts FROM auth_attempt_limits WHERE bucket=?', (bucket,)).fetchone()
            if row and row['attempts'] >= limit:
                raise HTTPException(429, '登录尝试过于频繁，请在 15 分钟后重试', headers={'Retry-After':'900'})
        for bucket, _ in buckets:
            conn.execute("""INSERT INTO auth_attempt_limits(bucket,attempts,reset_at) VALUES (?,1,?)
                ON CONFLICT(bucket) DO UPDATE SET attempts=attempts+1""", (bucket, now+900))


def clear_login_failures(username):
    with closing(get_connection()) as conn, conn:
        conn.execute('DELETE FROM auth_attempt_limits WHERE bucket=?',
                     ('user:' + hashlib.sha256(username.encode()).hexdigest(),))


def revoke_session(token):
    with closing(get_connection()) as conn, conn:
        conn.execute('DELETE FROM auth_sessions WHERE token_hash=?', (hashlib.sha256(token.encode()).hexdigest(),))


def create_session(user_id: int) -> str:
    """创建登录会话，仅把令牌哈希保存到数据库。"""
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_LIFETIME_DAYS)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM auth_sessions WHERE expires_at <= CURRENT_TIMESTAMP")
    cursor.execute(
        """
        INSERT INTO auth_sessions(user_id, token_hash, expires_at)
        VALUES (?, ?, ?)
        """,
        (user_id, token_hash, expires_at.strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    conn.close()
    return token


def get_user_by_session(token: str):
    """校验会话令牌并返回其所属用户。"""
    if not token:
        return None

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT users.*
        FROM auth_sessions
        JOIN users ON users.id = auth_sessions.user_id
        WHERE auth_sessions.token_hash = ?
          AND auth_sessions.expires_at > CURRENT_TIMESTAMP
        """,
        (token_hash,),
    )
    user = cursor.fetchone()
    conn.close()
    return public_user(user) if user else None
