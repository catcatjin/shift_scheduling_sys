import sqlite3
import json
from backend.config import DB_PATH, EMPLOYEES


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建立資料表（DROP & RECREATE，MVP 無生產資料）"""
    with get_conn() as conn:
        conn.execute("DROP TABLE IF EXISTS preferences")
        conn.execute("DROP TABLE IF EXISTS schedules")
        conn.execute("""
            CREATE TABLE preferences (
                employee_id   TEXT NOT NULL,
                period        TEXT NOT NULL,
                hard          TEXT NOT NULL,
                soft          TEXT NOT NULL,
                original_text TEXT NOT NULL,
                updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (employee_id, period)
            )
        """)
        conn.execute("""
            CREATE TABLE schedules (
                period     TEXT PRIMARY KEY,
                status     TEXT NOT NULL,
                result     TEXT NOT NULL,
                solved_at  TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)


def save_preference(employee_id: str, period: str, hard: list, soft: list, original_text: str):
    """儲存或覆蓋護理師偏好"""
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO preferences
                (employee_id, period, hard, soft, original_text, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'))
        """, (employee_id, period, json.dumps(hard), json.dumps(soft), original_text))


def get_preferences(period: str) -> list[dict]:
    """取得指定排班週期所有護理師的偏好"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM preferences WHERE period = ?", (period,)
        ).fetchall()
    return [dict(r) for r in rows]


def save_schedule(period: str, status: str, result: dict):
    """儲存排班結果"""
    with get_conn() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO schedules (period, status, result, solved_at)
            VALUES (?, ?, ?, datetime('now'))
        """, (period, status, json.dumps(result)))


def get_all_preferences(period: str) -> list[dict]:
    """取得指定期間所有員工的偏好，無偏好者回傳空陣列"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM preferences WHERE period = ?", (period,)
        ).fetchall()
    # 建立員工 ID 到偏好的映射
    pref_map = {}
    for row in rows:
        r = dict(row)
        pref_map[r["employee_id"]] = {
            "employee_id": r["employee_id"],
            "period": r["period"],
            "hard": json.loads(r["hard"]),
            "soft": json.loads(r["soft"]),
            "original_text": r["original_text"],
        }
    # 依照 EMPLOYEES 順序回傳，無偏好者補空陣列
    result = []
    for emp_id in EMPLOYEES:
        if emp_id in pref_map:
            result.append(pref_map[emp_id])
        else:
            result.append({
                "employee_id": emp_id,
                "period": period,
                "hard": [],
                "soft": [],
                "original_text": "",
            })
    return result


def clear_period(period: str) -> dict:
    """清除指定期間的所有偏好與班表資料"""
    with get_conn() as conn:
        cur_pref = conn.execute(
            "DELETE FROM preferences WHERE period = ?", (period,)
        )
        cleared_preferences = cur_pref.rowcount
        cur_sched = conn.execute(
            "DELETE FROM schedules WHERE period = ?", (period,)
        )
        cleared_schedules = cur_sched.rowcount
    return {
        "cleared_preferences": cleared_preferences,
        "cleared_schedules": cleared_schedules,
    }


def get_schedule(period: str) -> dict | None:
    """取得指定排班週期的排班結果"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM schedules WHERE period = ?", (period,)
        ).fetchone()
    if row is None:
        return None
    return json.loads(dict(row)["result"])
