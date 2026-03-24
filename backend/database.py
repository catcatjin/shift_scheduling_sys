import sqlite3
import json
from backend.config import DB_PATH


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建立資料表（若不存在）"""
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS preferences (
                employee_id TEXT NOT NULL,
                week        TEXT NOT NULL,
                hard        TEXT NOT NULL,
                soft        TEXT NOT NULL,
                original_text TEXT NOT NULL,
                updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (employee_id, week)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schedules (
                week       TEXT PRIMARY KEY,
                status     TEXT NOT NULL,
                result     TEXT NOT NULL,
                solved_at  TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)


def save_preference(employee_id: str, week: str, hard: list, soft: list, original_text: str):
    """儲存或覆蓋護理師偏好"""
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO preferences
                (employee_id, week, hard, soft, original_text, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'))
        """, (employee_id, week, json.dumps(hard), json.dumps(soft), original_text))


def get_preferences(week: str) -> list[dict]:
    """取得指定週所有護理師的偏好"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM preferences WHERE week = ?", (week,)
        ).fetchall()
    return [dict(r) for r in rows]


def save_schedule(week: str, status: str, result: dict):
    """儲存排班結果"""
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO schedules (week, status, result, solved_at)
            VALUES (?, ?, ?, datetime('now'))
        """, (week, status, json.dumps(result)))


def get_schedule(week: str) -> dict | None:
    """取得指定週的排班結果"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM schedules WHERE week = ?", (week,)
        ).fetchone()
    if row is None:
        return None
    return json.loads(dict(row)["result"])
