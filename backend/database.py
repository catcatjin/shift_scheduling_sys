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
        conn.execute("""
            CREATE TABLE IF NOT EXISTS constraints (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                key           TEXT    NOT NULL UNIQUE,
                label         TEXT    NOT NULL,
                group_type    TEXT    NOT NULL,
                params        TEXT    NOT NULL,
                default_params TEXT   NOT NULL,
                enabled       INTEGER NOT NULL DEFAULT 1,
                is_builtin    INTEGER NOT NULL DEFAULT 1,
                note          TEXT    DEFAULT NULL
            )
        """)
    seed_constraints()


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


BUILTIN_CONSTRAINTS = [
    {
        "key": "shift_transition",
        "label": "換班間隔：夜班後不得接早班或午班；午班後不得接夜班（勞基法 §34）",
        "group_type": "mandatory",
        "params": "{}",
        "default_params": "{}",
    },
    {
        "key": "max_consecutive_work",
        "label": "連續工作上限（滑動視窗）",
        "group_type": "adjustable",
        "params": '{"value": 6}',
        "default_params": '{"value": 6}',
    },
    {
        "key": "max_consecutive_night",
        "label": "連續夜班上限（滑動視窗）",
        "group_type": "adjustable",
        "params": '{"value": 4}',
        "default_params": '{"value": 4}',
    },
    {
        "key": "max_consecutive_off",
        "label": "連續休假上限（任意3天內）",
        "group_type": "adjustable",
        "params": '{"value": 2}',
        "default_params": '{"value": 2}',
    },
    {
        "key": "min_weekly_off",
        "label": "每7天區塊至少休假",
        "group_type": "adjustable",
        "params": '{"value": 1}',
        "default_params": '{"value": 1}',
    },
    {
        "key": "max_weekly_night",
        "label": "每7天區塊夜班上限",
        "group_type": "adjustable",
        "params": '{"value": 4}',
        "default_params": '{"value": 4}',
    },
    {
        "key": "min_staff",
        "label": "每班最低人力（早班 / 午班 / 夜班）",
        "group_type": "adjustable",
        "params": '{"morning": 4, "afternoon": 3, "night": 2}',
        "default_params": '{"morning": 4, "afternoon": 3, "night": 2}',
    },
    {
        "key": "soft_weekly_off",
        "label": "每7天區塊建議休假（未達到加懲罰分）",
        "group_type": "soft",
        "params": '{"target": 2, "penalty": 3}',
        "default_params": '{"target": 2, "penalty": 3}',
    },
]


def seed_constraints():
    """將內建約束 seed 進 DB（已存在的 key 跳過，不覆蓋使用者修改）"""
    conn = get_conn()
    cur = conn.cursor()
    for c in BUILTIN_CONSTRAINTS:
        cur.execute(
            "INSERT OR IGNORE INTO constraints (key, label, group_type, params, default_params, enabled, is_builtin) "
            "VALUES (?, ?, ?, ?, ?, 1, 1)",
            (c["key"], c["label"], c["group_type"], c["params"], c["default_params"]),
        )
    conn.commit()
    conn.close()


def get_constraints() -> list[dict]:
    """取得所有規則（含停用），依 group_type 排序：mandatory > adjustable > soft > custom"""
    conn = get_conn()
    cur = conn.cursor()
    order = "CASE group_type WHEN 'mandatory' THEN 1 WHEN 'adjustable' THEN 2 WHEN 'soft' THEN 3 ELSE 4 END"
    cur.execute(f"SELECT * FROM constraints ORDER BY {order}, id")
    rows = cur.fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "key": r["key"],
            "label": r["label"],
            "group_type": r["group_type"],
            "params": json.loads(r["params"]),
            "default_params": json.loads(r["default_params"]),
            "enabled": bool(r["enabled"]),
            "is_builtin": bool(r["is_builtin"]),
            "note": r["note"],
        }
        for r in rows
    ]


def update_constraint(constraint_id: int, params: dict | None, enabled: bool | None, note: str | None) -> dict | None:
    """更新規則的 params / enabled / note。回傳更新後的規則，若不存在回傳 None。"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM constraints WHERE id = ?", (constraint_id,))
    row = cur.fetchone()
    if row is None:
        conn.close()
        return None
    if params is not None:
        cur.execute("UPDATE constraints SET params = ? WHERE id = ?", (json.dumps(params), constraint_id))
    if enabled is not None:
        cur.execute("UPDATE constraints SET enabled = ? WHERE id = ?", (int(enabled), constraint_id))
    if note is not None:
        cur.execute("UPDATE constraints SET note = ? WHERE id = ?", (note, constraint_id))
    conn.commit()
    cur.execute("SELECT * FROM constraints WHERE id = ?", (constraint_id,))
    updated = cur.fetchone()
    conn.close()
    return {
        "id": updated["id"],
        "key": updated["key"],
        "label": updated["label"],
        "group_type": updated["group_type"],
        "params": json.loads(updated["params"]),
        "default_params": json.loads(updated["default_params"]),
        "enabled": bool(updated["enabled"]),
        "is_builtin": bool(updated["is_builtin"]),
        "note": updated["note"],
    }


def create_constraint(key: str, label: str, params: dict, note: str | None) -> dict:
    """新增自訂規則（is_builtin=0, enabled=0 預設停用）"""
    conn = get_conn()
    cur = conn.cursor()
    params_str = json.dumps(params)
    cur.execute(
        "INSERT INTO constraints (key, label, group_type, params, default_params, enabled, is_builtin, note) "
        "VALUES (?, ?, 'custom', ?, ?, 0, 0, ?)",
        (key, label, params_str, params_str, note),
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.execute("SELECT * FROM constraints WHERE id = ?", (new_id,))
    row = cur.fetchone()
    conn.close()
    return {
        "id": row["id"],
        "key": row["key"],
        "label": row["label"],
        "group_type": row["group_type"],
        "params": json.loads(row["params"]),
        "default_params": json.loads(row["default_params"]),
        "enabled": bool(row["enabled"]),
        "is_builtin": bool(row["is_builtin"]),
        "note": row["note"],
    }


def delete_constraint(constraint_id: int) -> bool:
    """刪除自訂規則（is_builtin=1 不可刪除）。成功回傳 True，否則回傳 False。"""
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT is_builtin FROM constraints WHERE id = ?", (constraint_id,))
    row = cur.fetchone()
    if row is None or row["is_builtin"]:
        conn.close()
        return False
    cur.execute("DELETE FROM constraints WHERE id = ?", (constraint_id,))
    conn.commit()
    conn.close()
    return True
