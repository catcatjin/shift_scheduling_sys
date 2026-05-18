# 彈性排班週期 + 12 人護理師 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 將排班週期從固定 7 天（ISO 週）改為自由日期範圍，員工擴充至 12 人，新增示範資料與護理師×天數二維班表格式。

**Architecture:** 後端以 `period="YYYY-MM-DD_YYYY-MM-DD"` 字串取代 `week` 欄位，DB DROP & RECREATE（無生產資料需保留）。Solver 動態計算 `num_days` 並以每 7 天為 block 套用週約束。前端改為 date picker，班表改為護理師縱軸 × 日期橫軸的二維表格，左欄固定（sticky）。

**Tech Stack:** Python 3.11、FastAPI、OR-Tools CP-SAT、SQLite、Vanilla JS

---

## 檔案異動總覽

| 動作 | 檔案 | 說明 |
|------|------|------|
| 修改 | `backend/config.py` | 12 員工、MIN_STAFF 4/3/2、SOLVER_TIMEOUT 60 |
| 新增 | `backend/demo_data.py` | 12 人示範偏好資料 |
| 修改 | `backend/database.py` | week → period 欄位名稱 |
| 修改 | `backend/models.py` | week → period 所有 Pydantic 模型 |
| 修改 | `backend/solver.py` | 彈性 num_days、週 block 約束、weekday 映射 |
| 修改 | `backend/parser.py` | period 格式的日期上下文 |
| 修改 | `backend/main.py` | 所有 week → period、新增 /seed-demo |
| 修改 | `tests/test_solver.py` | period 格式、新增 28 天測試 |
| 修改 | `tests/test_api.py` | period 格式、新增 seed-demo 測試 |
| 修改 | `frontend/index.html` | week input → 兩個 date picker |
| 修改 | `frontend/schedule.html` | week input → date picker + 示範資料按鈕 |
| 修改 | `frontend/app.js` | getPeriod()、seedDemo()、護理師×日期二維表格 |

---

## Task 1：設定與示範資料

**Files:**
- Modify: `backend/config.py`
- Create: `backend/demo_data.py`

- [ ] **Step 1：修改 config.py**

完整替換 `backend/config.py`：

```python
import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
DB_PATH = os.getenv("DB_PATH", "scheduling.db")
LLM_TIMEOUT = 30  # 秒
SOLVER_TIMEOUT = 60  # 秒（v2 提升至 60 秒）

# 班別索引定義（全系統一致）
SHIFT_NAMES = ["O", "M", "A", "N"]  # O=0, M=1, A=2, N=3
SHIFT_OFF = 0
SHIFT_MORNING = 1
SHIFT_AFTERNOON = 2
SHIFT_NIGHT = 3

# v2: 12 名護理師
EMPLOYEES = [
    "nurse_01", "nurse_02", "nurse_03", "nurse_04",
    "nurse_05", "nurse_06", "nurse_07", "nurse_08",
    "nurse_09", "nurse_10", "nurse_11", "nurse_12",
]

# v2: 對應 12 人規模的最低人力需求（每班）
# M:4 + A:3 + N:2 = 9 人工作，3 人可休假
MIN_STAFF = {
    SHIFT_MORNING:   4,
    SHIFT_AFTERNOON: 3,
    SHIFT_NIGHT:     2,
}
```

- [ ] **Step 2：建立 demo_data.py**

建立 `backend/demo_data.py`（格式與 `/confirm` API 相容）：

```python
# backend/demo_data.py
# 12 名護理師示範偏好資料
# hard/soft 格式與 /confirm ConfirmRequest 相同：
#   hard: [{"day": 0-6|null, "shift": "M/A/N"|null, "type": "unavailable", "note": "..."}]
#   soft: [{"day": 0-6|null, "shift": "M/A/N/O"|null, "weight": 1-5, "note": "..."}]
# day: 0=週一 ... 6=週日，null=整週每天

DEMO_PREFERENCES = [
    {
        "employee_id": "nurse_01",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 3, "note": "偏好早班"}],
        "original_text": "我比較喜歡早班",
    },
    {
        "employee_id": "nurse_02",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 2, "note": "偏好早班"}],
        "original_text": "盡量排早班",
    },
    {
        "employee_id": "nurse_03",
        "hard": [{"day": 4, "shift": "N", "type": "unavailable", "note": "週五不排夜班"}],
        "soft": [],
        "original_text": "週五不能上夜班",
    },
    {
        "employee_id": "nurse_04",
        "hard": [],
        "soft": [{"day": 5, "shift": "O", "weight": 2, "note": "希望週六休"}],
        "original_text": "週六希望休息",
    },
    {
        "employee_id": "nurse_05",
        "hard": [],
        "soft": [{"day": None, "shift": "A", "weight": 2, "note": "偏好午班"}],
        "original_text": "我偏好午班",
    },
    {
        "employee_id": "nurse_06",
        "hard": [],
        "soft": [{"day": None, "shift": "N", "weight": 3, "note": "偏好夜班"}],
        "original_text": "我習慣上夜班",
    },
    {
        "employee_id": "nurse_07",
        "hard": [
            {"day": 5, "shift": None, "type": "unavailable", "note": "週六不上班"},
            {"day": 6, "shift": None, "type": "unavailable", "note": "週日不上班"},
        ],
        "soft": [],
        "original_text": "週末不能上班",
    },
    {
        "employee_id": "nurse_08",
        "hard": [],
        "soft": [{"day": None, "shift": "N", "weight": 2, "note": "偏好夜班"}],
        "original_text": "我喜歡上夜班",
    },
    {
        "employee_id": "nurse_09",
        "hard": [{"day": 2, "shift": None, "type": "unavailable", "note": "週三不上班"}],
        "soft": [],
        "original_text": "週三不能上班",
    },
    {
        "employee_id": "nurse_10",
        "hard": [],
        "soft": [{"day": None, "shift": "A", "weight": 2, "note": "偏好午班"}],
        "original_text": "我偏好午班",
    },
    {
        "employee_id": "nurse_11",
        "hard": [
            {"day": 0, "shift": "N", "type": "unavailable", "note": "週一不排夜班"},
            {"day": 1, "shift": "N", "type": "unavailable", "note": "週二不排夜班"},
        ],
        "soft": [],
        "original_text": "週一週二不要排夜班",
    },
    {
        "employee_id": "nurse_12",
        "hard": [],
        "soft": [],
        "original_text": "我都可以",
    },
]
```

- [ ] **Step 3：執行現有測試確認 config 不破壞任何東西**

```bash
cd /Users/user/Downloads/scheduling
source .venv/bin/activate
pytest tests/ -x -q 2>&1 | head -30
```

預期：solver 相關測試可能因人數/MIN_STAFF 變更而失敗（稍後修復），其他測試通過。

- [ ] **Step 4：Commit**

```bash
git add backend/config.py backend/demo_data.py
git commit -m "feat: 擴充至 12 名護理師，新增示範偏好資料"
```

---

## Task 2：資料庫遷移（week → period）

**Files:**
- Modify: `backend/database.py`

**注意**：MVP 階段直接 DROP & RECREATE，舊資料不需保留。

**注意**：`tests/test_api.py` 的測試更新在 Task 4 進行（完整替換），此 Task 只更新 DB 與 models。

- [ ] **Step 1：更新 database.py**

完整替換 `backend/database.py`：

```python
import sqlite3
import json
from backend.config import DB_PATH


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


def get_schedule(period: str) -> dict | None:
    """取得指定排班週期的排班結果"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM schedules WHERE period = ?", (period,)
        ).fetchone()
    if row is None:
        return None
    return json.loads(dict(row)["result"])
```

- [ ] **Step 2：更新 models.py**

完整替換 `backend/models.py`：

```python
from pydantic import BaseModel
from typing import Optional


# ---------- 解析相關 ----------

class HardConstraint(BaseModel):
    day: Optional[int] = None        # 0=週一 ... 6=週日，None=整週每天
    shift: Optional[str] = None      # "M"/"A"/"N"/"O"，None=全班別
    type: str                        # "unavailable"
    note: str


class SoftConstraint(BaseModel):
    day: Optional[int] = None
    shift: Optional[str] = None
    weight: int                      # 1-5，值越大偏好越強
    note: str


class UncertainItem(BaseModel):
    raw: str
    reason: str


class ParseRequest(BaseModel):
    employee_id: str
    period: str                      # 日期範圍，e.g. "2026-03-01_2026-03-31"
    text: str                        # 護理師輸入的自然語言


class ParseResponse(BaseModel):
    employee_id: str
    period: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    uncertain: list[UncertainItem]


# ---------- 確認送出 ----------

class ConfirmRequest(BaseModel):
    employee_id: str
    period: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    original_text: str               # 保留原文，護理長可對照


# ---------- 班表輸出 ----------

class ScheduleEntry(BaseModel):
    employee_id: str
    days: list[str]                  # 長度 = num_days，每元素為 "O"/"M"/"A"/"N"


class Violation(BaseModel):
    type: str                        # "soft_constraint"
    employee_id: str
    description: str
    penalty: int


class ScheduleResponse(BaseModel):
    period: str
    solved_at: str
    status: str                      # "optimal" / "feasible" / "infeasible"
    schedule: list[ScheduleEntry]
    violations: list[Violation]
    conflicts: list[str]             # infeasible 時列出衝突說明
```

- [ ] **Step 3：執行現有 API 測試確認 DB 連線正常**

```bash
pytest tests/test_api.py::test_confirm_returns_ok -v
```

預期：可能 FAIL（因為 models 現在用 `period` 但 test_api.py 還用 `week`）— 這是預期行為，Task 4 會修正。

- [ ] **Step 4：Commit**

```bash
git add backend/database.py backend/models.py
git commit -m "feat: DB 遷移 week→period，更新 Pydantic 模型"
```

---

## Task 3：求解器支援彈性排班週期

**Files:**
- Modify: `backend/solver.py`
- Modify: `tests/test_solver.py`

**關鍵設計：**
- `period` 字串解析為 `start`, `end` 日期，計算 `num_days`
- `day` 欄位（偏好中的 0-6 weekday）映射到實際 calendar day indices
- 每 7 天 block 各自套用「至少 1 天休」「夜班 ≤ 4」約束
- 滑動視窗約束（連續工作、連續夜班、連續休假）自動擴展

- [ ] **Step 1：更新 test_solver.py**

完整替換 `tests/test_solver.py`：

```python
from datetime import date, timedelta
from backend.solver import solve


def _period(start_date: str, days: int) -> str:
    """建立 period 字串的輔助函式"""
    start = date.fromisoformat(start_date)
    end = start + timedelta(days=days - 1)
    return f"{start}_{end}"


def test_solve_returns_valid_schedule():
    """基本求解：12 人 7 天，無特殊偏好，應回傳 optimal 或 feasible"""
    period = _period("2026-03-02", 7)  # 週一起算，剛好 1 週
    result = solve(period=period, preferences=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 12
    for entry in result["schedule"]:
        assert len(entry["days"]) == 7
        assert all(d in ("O", "M", "A", "N") for d in entry["days"])


def test_solve_28_days():
    """28 天（4 週）排班應回傳 optimal 或 feasible，且每人 28 天班表"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 12
    for entry in result["schedule"]:
        assert len(entry["days"]) == 28


def test_no_consecutive_night_then_morning():
    """夜班後不能排早班（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for i in range(27):
            assert not (days[i] == "N" and days[i+1] == "M"), \
                f"{entry['employee_id']}: 夜班後接早班違規 day {i}"


def test_at_least_one_day_off_per_week():
    """每 7 天 block 至少 1 天休（28 天 = 4 個 block）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for w in range(4):
            block = days[w*7:(w+1)*7]
            assert block.count("O") >= 1, \
                f"{entry['employee_id']}: 第 {w+1} 週缺少休假日"


def test_max_4_nights_per_week():
    """每 7 天 block 夜班不超過 4 天（28 天 = 4 個 block）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for w in range(4):
            block = days[w*7:(w+1)*7]
            assert block.count("N") <= 4, \
                f"{entry['employee_id']}: 第 {w+1} 週夜班超過 4 天"


def test_max_6_consecutive_working_days():
    """連續工作不超過 6 天（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d != "O":
                consecutive += 1
                assert consecutive <= 6, f"{entry['employee_id']}: 連續工作超過 6 天"
            else:
                consecutive = 0


def test_max_consecutive_nights():
    """連續夜班不超過 4 天（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d == "N":
                consecutive += 1
                assert consecutive <= 4, f"{entry['employee_id']}: 連續夜班超過 4 天"
            else:
                consecutive = 0


def test_max_consecutive_off():
    """連續休假不超過 2 天（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d == "O":
                consecutive += 1
                assert consecutive <= 2, f"{entry['employee_id']}: 連續休假超過 2 天"
            else:
                consecutive = 0


def test_hard_constraint_respected():
    """硬約束應被遵守：nurse_01 整週請假 → 全排休"""
    period = _period("2026-03-02", 7)
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": None, "shift": None, "type": "unavailable", "note": "請假"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    if result["status"] in ("optimal", "feasible"):
        nurse01 = next(e for e in result["schedule"] if e["employee_id"] == "nurse_01")
        assert all(d == "O" for d in nurse01["days"]), "nurse_01 應全部排休"
```

- [ ] **Step 2：執行測試確認失敗**

```bash
pytest tests/test_solver.py -v --tb=short
```

預期：多數測試 FAIL（solver 還使用舊 API）

- [ ] **Step 3：更新 solver.py**

完整替換 `backend/solver.py`：

```python
from ortools.sat.python import cp_model
from datetime import date, datetime
from backend.config import (
    SHIFT_NAMES, SHIFT_OFF, SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT,
    MIN_STAFF, EMPLOYEES, SOLVER_TIMEOUT
)

NUM_SHIFTS = 4


def solve(period: str, preferences: list[dict]) -> dict:
    """
    執行排班求解。
    period: "YYYY-MM-DD_YYYY-MM-DD"（含頭含尾）
    preferences: list of { employee_id, hard: [...], soft: [...] }
    回傳 ScheduleResponse-compatible dict
    """
    # 解析排班區間
    start_str, end_str = period.split("_")
    start = date.fromisoformat(start_str)
    end = date.fromisoformat(end_str)
    num_days = (end - start).days + 1
    start_weekday = start.weekday()  # 0=週一 ... 6=週日

    model = cp_model.CpModel()
    employees = EMPLOYEES
    num_employees = len(employees)
    emp_index = {e: i for i, e in enumerate(employees)}

    # 決策變數：work[e, s, d] = 1 表示員工 e 在第 d 天（0-indexed）排 s 班
    work = {}
    for e in range(num_employees):
        for s in range(NUM_SHIFTS):
            for d in range(num_days):
                work[e, s, d] = model.new_bool_var(f"work_{e}_{s}_{d}")

    # 每人每天只能排一個班
    for e in range(num_employees):
        for d in range(num_days):
            model.add_exactly_one(work[e, s, d] for s in range(NUM_SHIFTS))

    # 每班最低人力需求
    for s, min_count in MIN_STAFF.items():
        for d in range(num_days):
            model.add(
                sum(work[e, s, d] for e in range(num_employees)) >= min_count
            )

    # 換班間隔禁止（勞基法第 34 條）：夜班後不能接早班或午班；午班後不能接夜班
    for e in range(num_employees):
        for d in range(num_days - 1):
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)

    # 連續工作上限 6 天（滑動視窗，自動延伸至 num_days）
    for e in range(num_employees):
        for start_d in range(num_days - 6):
            model.add(
                sum(
                    work[e, s, start_d + d]
                    for d in range(7)
                    for s in range(1, NUM_SHIFTS)  # s=1,2,3 為有工作的班別
                ) <= 6
            )

    # 連續夜班上限 4 天（滑動視窗）
    for e in range(num_employees):
        for start_d in range(num_days - 4):
            model.add(
                sum(work[e, SHIFT_NIGHT, start_d + d] for d in range(5)) <= 4
            )

    # 連續休假上限 2 天（滑動視窗）
    for e in range(num_employees):
        for start_d in range(num_days - 2):
            model.add(
                sum(work[e, SHIFT_OFF, start_d + d] for d in range(3)) <= 2
            )

    # 每 7 天 block 的週約束（勞基法）
    num_weeks = num_days // 7
    remainder = num_days % 7

    for w in range(num_weeks):
        block = range(w * 7, (w + 1) * 7)
        for e in range(num_employees):
            # 每週至少 1 天休假
            model.add(sum(work[e, SHIFT_OFF, d] for d in block) >= 1)
            # 每週夜班最多 4 天
            model.add(sum(work[e, SHIFT_NIGHT, d] for d in block) <= 4)

    # 尾巴 block（不足 7 天，比例縮放）
    if remainder >= 2:
        tail_start = num_weeks * 7
        tail_days = range(tail_start, num_days)
        tail_night_max = max(1, round(4 * remainder / 7))
        for e in range(num_employees):
            model.add(sum(work[e, SHIFT_OFF, d] for d in tail_days) >= 1)
            model.add(sum(work[e, SHIFT_NIGHT, d] for d in tail_days) <= tail_night_max)

    # 偏好約束
    # day 欄位為 weekday（0=週一 ... 6=週日），需映射至 calendar day indices
    def weekday_to_calendar_days(weekday_idx: int) -> list[int]:
        """找出 period 內所有符合指定 weekday 的 calendar day indices"""
        return [
            d for d in range(num_days)
            if (start_weekday + d) % 7 == weekday_idx
        ]

    obj_terms = []

    for pref in preferences:
        emp_id = pref.get("employee_id")
        if emp_id not in emp_index:
            continue
        e = emp_index[emp_id]

        # 軟約束
        for soft in pref.get("soft", []):
            shift_char = soft.get("shift")
            day = soft.get("day")
            weight = soft.get("weight", 1)
            if shift_char is None or shift_char not in SHIFT_NAMES:
                continue
            s = SHIFT_NAMES.index(shift_char)
            days_to_apply = (
                weekday_to_calendar_days(day) if day is not None
                else list(range(num_days))
            )
            for d in days_to_apply:
                obj_terms.append(work[e, s, d] * (-weight))

        # 硬約束
        for hard in pref.get("hard", []):
            if hard.get("type") != "unavailable":
                continue
            day = hard.get("day")
            shift_char = hard.get("shift")
            days_to_apply = (
                weekday_to_calendar_days(day) if day is not None
                else list(range(num_days))
            )
            for d in days_to_apply:
                if shift_char and shift_char in SHIFT_NAMES:
                    s = SHIFT_NAMES.index(shift_char)
                    model.add(work[e, s, d] == 0)
                else:
                    # 整天不可用，強制排休
                    model.add(work[e, SHIFT_OFF, d] == 1)

    # 系統 soft：每 7 天 block 休假少於 2 天加懲罰，鼓勵至少 2 天休假
    for w in range(num_weeks):
        block = range(w * 7, (w + 1) * 7)
        for e in range(num_employees):
            rest_count = sum(work[e, SHIFT_OFF, d] for d in block)
            under_rest = model.new_int_var(0, 2, f"under_rest_{e}_{w}")
            model.add_max_equality(under_rest, [2 - rest_count, model.new_constant(0)])
            obj_terms.append(under_rest * 3)

    if obj_terms:
        model.minimize(sum(obj_terms))

    # 求解
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = SOLVER_TIMEOUT
    status_code = solver.solve(model)

    status_map = {
        cp_model.OPTIMAL: "optimal",
        cp_model.FEASIBLE: "feasible",
        cp_model.INFEASIBLE: "infeasible",
        cp_model.MODEL_INVALID: "infeasible",
        cp_model.UNKNOWN: "infeasible",
    }
    status = status_map.get(status_code, "infeasible")

    if status == "infeasible":
        return {
            "period": period,
            "solved_at": datetime.now().isoformat(),
            "status": "infeasible",
            "schedule": [],
            "violations": [],
            "conflicts": ["無法在現有約束下找到可行解，請護理長放寬硬性限制"],
        }

    # 從求解結果提取排班
    schedule = []
    for e, emp_id in enumerate(employees):
        days = []
        for d in range(num_days):
            for s in range(NUM_SHIFTS):
                if solver.boolean_value(work[e, s, d]):
                    days.append(SHIFT_NAMES[s])
                    break
        schedule.append({"employee_id": emp_id, "days": days})

    return {
        "period": period,
        "solved_at": datetime.now().isoformat(),
        "status": status,
        "schedule": schedule,
        "violations": [],
        "conflicts": [],
    }
```

- [ ] **Step 4：執行 solver 測試**

```bash
pytest tests/test_solver.py -v --tb=short
```

預期：全數 PASS（28 天測試可能稍慢，在 60 秒內完成）

- [ ] **Step 5：Commit**

```bash
git add backend/solver.py tests/test_solver.py
git commit -m "feat: solver 支援彈性排班週期（period 格式）"
```

---

## Task 4：Parser + API（week → period）

**Files:**
- Modify: `backend/parser.py`
- Modify: `backend/main.py`
- Modify: `tests/test_api.py`

- [ ] **Step 1：更新 parser.py**

完整替換 `backend/parser.py`（將 `_week_to_date_range` 改為 `_period_to_date_context`，其餘 SYSTEM_PROMPT 與 LLM 呼叫不變）：

```python
import json
from google import genai
from google.genai import types
from backend.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_TIMEOUT

SYSTEM_PROMPT = """你是護理排班助理，負責解析護理師的排班偏好。

班別代碼：M=早班、A=午班、N=夜班、O=休假
星期對應：0=週一、1=週二、2=週三、3=週四、4=週五、5=週六、6=週日
weight 範圍：1（輕微偏好）到 5（強烈偏好）

請將輸入解析為以下 JSON 格式（只回傳 JSON，不要其他文字）：
{
  "hard": [{"day": 整數或null, "shift": 班別代碼或null, "type": "unavailable", "note": "說明"}],
  "soft": [{"day": 整數或null, "shift": 班別代碼或null, "weight": 整數, "note": "說明"}],
  "uncertain": [{"raw": "原文", "reason": "不確定原因"}]
}

規則：
- 「不能上班」、「請假」、「有事」→ hard
- 「盡量」、「希望」、「偏好」→ soft
- 語意不明確 → uncertain（不要猜測）
- 「X後」代表「X的隔天起到週日」：週一後=週二到週日(1~6)、週二後=週三到週日(2~6)、週三後=週四到週日(3~6)、週四後=週五到週日(4~6)、週五後=週六到週日(5~6)
- 「X前」代表「週一到X的前一天」：週三前=週一到週二(0~1)、週五前=週一到週四(0~3)

範例 1
輸入：「我週三不能上班，其他時間盡量排早班」
輸出：{"hard": [{"day": 2, "shift": null, "type": "unavailable", "note": "週三不能上班"}], "soft": [{"day": null, "shift": "M", "weight": 2, "note": "盡量排早班"}], "uncertain": []}

範例 2
輸入：「週六週日不要排夜班，如果可以週五休」
輸出：{"hard": [{"day": 5, "shift": "N", "type": "unavailable", "note": "週六不排夜班"}, {"day": 6, "shift": "N", "type": "unavailable", "note": "週日不排夜班"}], "soft": [], "uncertain": [{"raw": "如果可以週五休", "reason": "語意模糊，不確定是硬性還是偏好"}]}

範例 3
輸入：「我這週請假」
輸出：{"hard": [{"day": null, "shift": null, "type": "unavailable", "note": "整週請假"}], "soft": [], "uncertain": []}

範例 4
輸入：「週三後不上班」
輸出：{"hard": [{"day": 3, "shift": null, "type": "unavailable", "note": "週四不上班"}, {"day": 4, "shift": null, "type": "unavailable", "note": "週五不上班"}, {"day": 5, "shift": null, "type": "unavailable", "note": "週六不上班"}, {"day": 6, "shift": null, "type": "unavailable", "note": "週日不上班"}], "soft": [], "uncertain": []}

範例 5
輸入：「週五前都可以上班，週末不行」
輸出：{"hard": [{"day": 5, "shift": null, "type": "unavailable", "note": "週六不上班"}, {"day": 6, "shift": null, "type": "unavailable", "note": "週日不上班"}], "soft": [], "uncertain": []}"""


def _period_to_date_context(period: str) -> str:
    """將 period 字串展開為護理師友善的日期上下文"""
    from datetime import datetime
    start_str, end_str = period.split("_")
    start = datetime.strptime(start_str, "%Y-%m-%d")
    end = datetime.strptime(end_str, "%Y-%m-%d")
    today = datetime.now().strftime("%Y年%m月%d日")
    return (
        f"排班期間：{period}\n"
        f"開始日期：{start.strftime('%Y年%m月%d日')}（{['週一','週二','週三','週四','週五','週六','週日'][start.weekday()]}）\n"
        f"結束日期：{end.strftime('%Y年%m月%d日')}（{['週一','週二','週三','週四','週五','週六','週日'][end.weekday()]}）\n"
        f"今天日期：{today}"
    )


def _call_llm(text: str, period_context: str) -> dict:
    """呼叫 Gemini API，回傳解析結果 dict"""
    client = genai.Client(api_key=GEMINI_API_KEY)
    user_message = f"{period_context}\n\n護理師輸入：{text}"
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=user_message,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=512,
            http_options=types.HttpOptions(timeout=LLM_TIMEOUT * 1000),
        ),
    )
    raw = response.text.strip()
    # 移除 Gemini 有時回傳的 markdown code block
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw)


def parse_preference(employee_id: str, period: str, text: str) -> dict:
    """
    解析護理師自然語言輸入。
    失敗時回傳 uncertain，不拋出例外。
    """
    base = {
        "employee_id": employee_id,
        "period": period,
        "hard": [],
        "soft": [],
        "uncertain": [],
    }
    try:
        period_context = _period_to_date_context(period)
        result = _call_llm(text, period_context)
        base["hard"] = result.get("hard", [])
        base["soft"] = result.get("soft", [])
        base["uncertain"] = result.get("uncertain", [])
    except Exception as e:
        base["uncertain"] = [{"raw": text, "reason": f"解析失敗：{str(e)}"}]
    return base
```

- [ ] **Step 2：更新 main.py**

完整替換 `backend/main.py`：

```python
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import json
import os

from backend.config import EMPLOYEES
from backend.models import ParseRequest, ParseResponse, ConfirmRequest, ScheduleResponse
from backend.parser import parse_preference
from backend.solver import solve
from backend.database import init_db, save_preference, get_preferences, save_schedule, get_schedule
from backend.demo_data import DEMO_PREFERENCES

app = FastAPI(title="護理排班 MVP")

@app.on_event("startup")
def startup():
    init_db()

# --- 靜態檔案（前端）--- 只在 frontend 目錄存在時掛載
if os.path.isdir("frontend"):
    app.mount("/static", StaticFiles(directory="frontend"), name="static")

    @app.get("/")
    def root():
        return FileResponse("frontend/index.html")

    @app.get("/schedule-page")
    def schedule_page():
        return FileResponse("frontend/schedule.html")

# --- API ---

@app.post("/parse", response_model=ParseResponse)
def parse(req: ParseRequest):
    """解析護理師自然語言輸入，回傳結構化約束（不儲存）"""
    result = parse_preference(req.employee_id, req.period, req.text)
    return result

@app.post("/confirm")
def confirm(req: ConfirmRequest):
    """儲存護理師偏好（覆蓋舊資料）"""
    save_preference(
        employee_id=req.employee_id,
        period=req.period,
        hard=[h.model_dump() for h in req.hard],
        soft=[s.model_dump() for s in req.soft],
        original_text=req.original_text,
    )
    return {"status": "ok"}

@app.post("/solve")
def solve_schedule(period: str):
    """護理長觸發排班求解（同步，最多 60 秒）"""
    prefs_rows = get_preferences(period)
    preferences = []
    for row in prefs_rows:
        preferences.append({
            "employee_id": row["employee_id"],
            "hard": json.loads(row["hard"]),
            "soft": json.loads(row["soft"]),
        })
    result = solve(period=period, preferences=preferences)
    # 只在求解成功時才儲存，避免 infeasible 結果覆蓋既有班表
    if result["status"] in ("optimal", "feasible"):
        save_schedule(period, result["status"], result)
    return result

@app.get("/schedule")
def get_latest_schedule(period: str):
    """取得指定排班週期的班表結果"""
    result = get_schedule(period)
    if result is None:
        raise HTTPException(status_code=404, detail="尚未排班")
    return result

@app.get("/employees")
def list_employees():
    """回傳員工列表"""
    return {"employees": EMPLOYEES}

@app.post("/seed-demo")
def seed_demo(period: str):
    """載入示範偏好資料至 DB（覆蓋同 period 舊資料）"""
    for pref in DEMO_PREFERENCES:
        save_preference(
            employee_id=pref["employee_id"],
            period=period,
            hard=pref["hard"],
            soft=pref["soft"],
            original_text=pref["original_text"],
        )
    return {"status": "ok", "seeded": len(DEMO_PREFERENCES)}
```

- [ ] **Step 3：更新 test_api.py**

完整替換 `tests/test_api.py`：

```python
# tests/test_api.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from backend.main import app
from backend.database import init_db

client = TestClient(app)

PERIOD = "2026-03-01_2026-03-31"

def setup_function():
    init_db()

def test_parse_returns_structure():
    """/parse 應回傳包含 hard/soft/uncertain 的 JSON"""
    mock_result = {
        "employee_id": "nurse_01", "period": PERIOD,
        "hard": [], "soft": [], "uncertain": []
    }
    with patch("backend.main.parse_preference", return_value=mock_result):
        res = client.post("/parse", json={
            "employee_id": "nurse_01",
            "period": PERIOD,
            "text": "我週三不能上班",
        })
    assert res.status_code == 200
    data = res.json()
    assert "hard" in data and "soft" in data and "uncertain" in data

def test_confirm_returns_ok():
    """/confirm 應儲存成功並回傳 status ok"""
    res = client.post("/confirm", json={
        "employee_id": "nurse_01",
        "period": PERIOD,
        "hard": [],
        "soft": [],
        "original_text": "我週三不能上班",
    })
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

def test_schedule_not_found_returns_404():
    """/schedule 在無排班結果時應回傳 404"""
    res = client.get("/schedule?period=9999-01-01_9999-01-31")
    assert res.status_code == 404

def test_seed_demo_loads_12_preferences():
    """/seed-demo 應載入 12 筆示範偏好並回傳 seeded=12"""
    res = client.post(f"/seed-demo?period={PERIOD}")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["seeded"] == 12

def test_employees_returns_12():
    """/employees 應回傳 12 名護理師"""
    res = client.get("/employees")
    assert res.status_code == 200
    employees = res.json()["employees"]
    assert len(employees) == 12
    assert "nurse_01" in employees
    assert "nurse_12" in employees
```

- [ ] **Step 4：執行 API 測試**

```bash
pytest tests/test_api.py -v --tb=short
```

預期：全數 PASS

- [ ] **Step 5：執行所有測試**

```bash
pytest tests/ -v --tb=short
```

預期：全數 PASS（solver 測試較慢，等待即可）

- [ ] **Step 6：Commit**

```bash
git add backend/parser.py backend/main.py tests/test_api.py
git commit -m "feat: API 全面改用 period 格式，新增 /seed-demo 端點"
```

---

## Task 5：前端更新（日期選擇器 + 護理師×日期二維表格）

**Files:**
- Modify: `frontend/index.html`
- Modify: `frontend/schedule.html`
- Modify: `frontend/app.js`

- [ ] **Step 1：更新 index.html**

完整替換 `frontend/index.html`：

```html
<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <title>護理排班 - 偏好輸入</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
    <h1 style="margin:0">護理排班系統 — 偏好輸入</h1>
    <a href="/schedule-page" class="btn-success" style="padding:8px 16px;border-radius:4px;text-decoration:none;font-size:0.9rem">📋 護理長排班頁面 →</a>
  </div>
  <div style="margin-bottom:12px">
    <label>護理師：
      <select id="employee-select"></select>
    </label>
    <label style="margin-left:16px">開始日期：
      <input type="date" id="start-date" value="2026-03-01">
    </label>
    <label style="margin-left:8px">結束日期：
      <input type="date" id="end-date" value="2026-03-31">
    </label>
  </div>

  <div class="layout">
    <!-- 左：輸入 -->
    <div class="panel">
      <h2>輸入備註</h2>
      <textarea id="text-input" placeholder="例：我週三不能上班，其他時間盡量排早班"></textarea>
      <button class="btn-primary" onclick="handleParse()">解析</button>
      <div id="parse-status" style="margin-top:8px;font-size:0.85rem;color:#666"></div>
    </div>

    <!-- 中：解析結果 -->
    <div class="panel">
      <h2>解析結果</h2>
      <div id="constraints-list"><p style="color:#999;font-size:0.85rem">解析後顯示於此</p></div>
      <div id="uncertain-list"></div>
      <button class="btn-success" style="margin-top:16px;display:none" id="confirm-btn" onclick="handleConfirm()">確認送出</button>
    </div>

    <!-- 右：日曆 -->
    <div class="panel">
      <h2>日曆預覽（星期偏好）</h2>
      <div class="calendar" id="calendar">
        <div class="day-header">一</div>
        <div class="day-header">二</div>
        <div class="day-header">三</div>
        <div class="day-header">四</div>
        <div class="day-header">五</div>
        <div class="day-header">六</div>
        <div class="day-header">日</div>
        <!-- 格子由 JS 動態產生 -->
      </div>
    </div>
  </div>

  <script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 2：更新 schedule.html**

完整替換 `frontend/schedule.html`：

```html
<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <title>護理排班 - 班表</title>
  <link rel="stylesheet" href="/static/style.css">
  <style>
    /* 班表橫向捲動容器 */
    #schedule-table-wrapper {
      overflow-x: auto;
      max-width: 100%;
    }
    /* 護理師名稱欄固定在左側 */
    #schedule-table-wrapper table td:first-child,
    #schedule-table-wrapper table th:first-child {
      position: sticky;
      left: 0;
      background: #fff;
      z-index: 1;
      border-right: 2px solid #ccc;
    }
    #schedule-table-wrapper table th:first-child {
      background: #f0f0f0;
    }
  </style>
</head>
<body>
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
    <h1 style="margin:0">班表結果</h1>
    <a href="/" style="font-size:0.9rem;color:#2563eb">← 返回偏好輸入</a>
  </div>
  <div style="margin-bottom:12px;display:flex;align-items:center;flex-wrap:wrap;gap:8px">
    <label>開始日期：<input type="date" id="start-date" value="2026-03-01"></label>
    <label>結束日期：<input type="date" id="end-date" value="2026-03-31"></label>
    <button class="btn-primary" onclick="seedDemo()">載入示範資料</button>
    <button class="btn-success" onclick="triggerSolve()">開始排班</button>
    <button onclick="loadSchedule()">載入班表</button>
    <span id="status-badge" style="font-size:0.85rem"></span>
  </div>
  <div id="schedule-table"></div>
  <script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 3：更新 app.js**

完整替換 `frontend/app.js`：

```javascript
// 班別顯示設定
const SHIFT_LABELS = { O: '休', M: '早', A: '午', N: '夜' };
const SHIFT_COLORS = { O: '#e5e7eb', M: '#bbf7d0', A: '#fef08a', N: '#e9d5ff' };
const WEEKDAY_LABELS = ['一', '二', '三', '四', '五', '六', '日'];
const DAY_HEADERS = ['一', '二', '三', '四', '五', '六', '日']; // 日曆預覽用

let parsedResult = null;

// ---- 工具函式 ----
function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

function getPeriod() {
  const s = document.getElementById('start-date').value;
  const e = document.getElementById('end-date').value;
  return `${s}_${e}`;
}

// ---- 初始化 ----
async function init() {
  // 偏好輸入頁：載入員工列表
  const sel = document.getElementById('employee-select');
  if (sel) {
    try {
      const res = await fetch('/employees');
      if (res.ok) {
        const { employees } = await res.json();
        employees.forEach(e => {
          const opt = document.createElement('option');
          opt.value = e;
          opt.textContent = e;
          sel.appendChild(opt);
        });
      }
    } catch (err) {
      console.error('無法載入員工列表：', err);
    }
    renderCalendar([]);

    // 切換員工時完整清空 UI，避免看到上一人的資料
    sel.addEventListener('change', () => {
      parsedResult = null;
      document.getElementById('text-input').value = '';
      document.getElementById('parse-status').textContent = '';
      document.getElementById('confirm-btn').style.display = 'none';
      document.getElementById('constraints-list').innerHTML = '<p style="color:#999;font-size:0.85rem">解析後顯示於此</p>';
      document.getElementById('uncertain-list').innerHTML = '';
      renderCalendar([]);
    });
  }

  // 班表頁：自動載入班表
  if (document.getElementById('schedule-table')) {
    loadSchedule();
  }
}

// ---- 日曆渲染（偏好輸入頁，固定 7 格）----
function renderCalendar(hardDays) {
  const cal = document.getElementById('calendar');
  if (!cal) return;
  const cells = cal.querySelectorAll('.day-cell');
  cells.forEach(c => c.remove());
  for (let d = 0; d < 7; d++) {
    const cell = document.createElement('div');
    cell.className = 'day-cell shift-O';
    cell.id = `cell-${d}`;
    cell.textContent = '休';
    if (hardDays.includes(d)) {
      cell.style.opacity = '0.5';
      cell.title = '硬約束：不可上班';
    }
    cal.appendChild(cell);
  }
}

function applyConstraintsToCalendar(result) {
  const hardDays = result.hard
    .filter(h => h.day !== null)
    .map(h => h.day);
  renderCalendar(hardDays);

  result.soft.forEach(s => {
    if (s.shift && s.day !== null) {
      const cell = document.getElementById(`cell-${s.day}`);
      if (cell) {
        cell.className = `day-cell shift-${s.shift}`;
        cell.textContent = SHIFT_LABELS[s.shift];
      }
    } else if (s.shift && s.day === null) {
      for (let d = 0; d < 7; d++) {
        const cell = document.getElementById(`cell-${d}`);
        if (cell && !hardDays.includes(d)) {
          cell.className = `day-cell shift-${s.shift}`;
          cell.textContent = SHIFT_LABELS[s.shift];
        }
      }
    }
  });
}

// ---- 解析 ----
async function handleParse() {
  const text = document.getElementById('text-input').value.trim();
  const employeeId = document.getElementById('employee-select').value;
  const period = getPeriod();
  if (!text) return;

  const statusEl = document.getElementById('parse-status');
  statusEl.textContent = '解析中…';

  try {
    const res = await fetch('/parse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ employee_id: employeeId, period, text }),
    });
    if (!res.ok) {
      statusEl.textContent = `解析失敗（HTTP ${res.status}）`;
      return;
    }
    parsedResult = await res.json();
    statusEl.textContent = '解析完成';
    renderConstraints(parsedResult);
    applyConstraintsToCalendar(parsedResult);
    document.getElementById('confirm-btn').style.display = 'inline-block';
  } catch (err) {
    statusEl.textContent = '解析服務暫時無法使用，請稍後再試';
    console.error('parse error:', err);
  }
}

function renderConstraints(result) {
  const list = document.getElementById('constraints-list');
  list.innerHTML = '';

  result.hard.forEach(h => {
    const div = document.createElement('div');
    div.className = 'constraint-item hard';
    div.textContent = `[硬約束] ${h.note}`;
    list.appendChild(div);
  });

  result.soft.forEach(s => {
    const div = document.createElement('div');
    div.className = 'constraint-item soft';
    div.textContent = `[偏好] ${s.note}（強度 ${s.weight}）`;
    list.appendChild(div);
  });

  const uncertainList = document.getElementById('uncertain-list');
  uncertainList.innerHTML = '';
  result.uncertain.forEach(u => {
    const div = document.createElement('div');
    div.className = 'constraint-item uncertain';
    div.textContent = `[待確認] ${u.raw}（${u.reason}）`;
    uncertainList.appendChild(div);
  });
}

// ---- 送出確認 ----
async function handleConfirm() {
  if (!parsedResult) return;
  const employeeId = parsedResult.employee_id;
  const text = document.getElementById('text-input').value.trim();

  try {
    const res = await fetch('/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        employee_id: employeeId,
        period: parsedResult.period,
        hard: parsedResult.hard,
        soft: parsedResult.soft,
        original_text: text,
      }),
    });
    if (!res.ok) {
      alert(`送出失敗（HTTP ${res.status}）`);
      return;
    }
    alert('偏好已送出！');
    document.getElementById('confirm-btn').style.display = 'none';
    document.getElementById('parse-status').textContent = '已送出';
  } catch (err) {
    alert('送出失敗，請稍後再試');
    console.error('confirm error:', err);
  }
}

// ---- 班表頁 ----
async function loadSchedule() {
  const period = getPeriod();
  const tableEl = document.getElementById('schedule-table');
  if (!tableEl) return;

  try {
    const res = await fetch(`/schedule?period=${period}`);
    if (!res.ok) {
      tableEl.innerHTML = '<p>尚未排班，請先載入示範資料並按「開始排班」</p>';
      return;
    }
    const data = await res.json();
    renderSchedule(data);
  } catch (err) {
    tableEl.innerHTML = '<p>無法載入班表，請確認伺服器狀態</p>';
    console.error('loadSchedule error:', err);
  }
}

async function seedDemo() {
  const period = getPeriod();
  try {
    const res = await fetch(`/seed-demo?period=${period}`, { method: 'POST' });
    if (!res.ok) {
      alert(`載入失敗（HTTP ${res.status}）`);
      return;
    }
    alert('示範資料已載入，可按「開始排班」');
  } catch (err) {
    alert('載入失敗，請確認伺服器狀態');
    console.error('seedDemo error:', err);
  }
}

async function triggerSolve() {
  const period = getPeriod();
  const statusBadge = document.getElementById('status-badge');
  statusBadge.textContent = '排班中…';

  try {
    const res = await fetch(`/solve?period=${period}`, { method: 'POST' });
    if (!res.ok) {
      statusBadge.textContent = `排班失敗（HTTP ${res.status}）`;
      return;
    }
    const data = await res.json();
    statusBadge.textContent = `狀態：${data.status}`;

    if (data.status === 'infeasible') {
      const tableEl = document.getElementById('schedule-table');
      const conflicts = data.conflicts && data.conflicts.length > 0
        ? data.conflicts.join('；')
        : '請護理長放寬硬性限制後重試';
      tableEl.innerHTML = `<p style="color:#991b1b">無法排班：${escapeHtml(conflicts)}</p>`;
      return;
    }

    if (data.schedule && data.schedule.length > 0) {
      renderSchedule(data);
    } else {
      document.getElementById('schedule-table').innerHTML = '<p>排班結果為空</p>';
    }
  } catch (err) {
    statusBadge.textContent = '排班失敗';
    console.error('triggerSolve error:', err);
  }
}

// ---- 班表渲染（護理師縱軸 × 日期橫軸）----
function renderSchedule(data) {
  const tableEl = document.getElementById('schedule-table');
  if (!tableEl) return;

  // 解析 period 產生日期標題列
  const period = data.period || getPeriod();
  const [startStr, endStr] = period.split('_');
  const start = new Date(startStr + 'T00:00:00');
  const end = new Date(endStr + 'T00:00:00');
  const numDays = Math.round((end - start) / 86400000) + 1;

  // 建立日期標題陣列：["3/1 一", "3/2 二", ...]
  const dateHeaders = [];
  for (let i = 0; i < numDays; i++) {
    const d = new Date(start.getTime() + i * 86400000);
    const month = d.getMonth() + 1;
    const day = d.getDate();
    const weekday = WEEKDAY_LABELS[d.getDay() === 0 ? 6 : d.getDay() - 1];
    dateHeaders.push(`${month}/${day} ${weekday}`);
  }

  // 外層捲動容器
  const wrapper = document.createElement('div');
  wrapper.id = 'schedule-table-wrapper';
  wrapper.style.overflowX = 'auto';
  wrapper.style.maxWidth = '100%';

  const tbl = document.createElement('table');
  tbl.style.cssText = 'border-collapse:collapse;white-space:nowrap';

  // 表頭
  const thead = tbl.createTHead();
  const headerRow = thead.insertRow();

  const thName = document.createElement('th');
  thName.textContent = '護理師';
  thName.style.cssText = 'padding:6px 10px;background:#f0f0f0;border:1px solid #ccc;position:sticky;left:0;z-index:2';
  headerRow.appendChild(thName);

  dateHeaders.forEach(label => {
    const th = document.createElement('th');
    th.textContent = label;
    th.style.cssText = 'padding:4px 6px;background:#f0f0f0;border:1px solid #ccc;font-size:0.8rem;min-width:48px';
    headerRow.appendChild(th);
  });

  // 資料列
  const tbody = tbl.createTBody();
  (data.schedule || []).forEach(entry => {
    const row = tbody.insertRow();

    const tdName = row.insertCell();
    tdName.textContent = entry.employee_id;  // textContent 自動 escape
    tdName.style.cssText = 'padding:4px 10px;border:1px solid #ccc;font-weight:bold;background:#fff;position:sticky;left:0;z-index:1';

    (entry.days || []).forEach(shift => {
      const td = row.insertCell();
      td.textContent = SHIFT_LABELS[shift] || shift;  // textContent 自動 escape
      td.style.cssText = `text-align:center;padding:4px 6px;border:1px solid #ccc;background:${SHIFT_COLORS[shift] || '#fff'}`;
    });
  });

  wrapper.appendChild(tbl);
  tableEl.innerHTML = '';
  tableEl.appendChild(wrapper);
}

init();
```

- [ ] **Step 4：手動 smoke test**

啟動伺服器並確認前端正常：

```bash
cd /Users/user/Downloads/scheduling
source .venv/bin/activate
uvicorn backend.main:app --reload
```

在瀏覽器依序操作：
1. 開啟 `http://localhost:8000/schedule-page`
2. 確認日期選擇器顯示（開始：2026-03-01，結束：2026-03-31）
3. 點擊「載入示範資料」→ 彈窗顯示「示範資料已載入」
4. 點擊「開始排班」→ 等待（最多 60 秒），狀態顯示 `optimal` 或 `feasible`
5. 確認班表以二維表格顯示（護理師縱軸、日期橫軸、左欄固定、可橫向捲動）
6. 開啟 `http://localhost:8000/` 確認偏好輸入頁日期選擇器正常

- [ ] **Step 5：執行全部測試**

```bash
pytest tests/ -v --tb=short
```

預期：全數 PASS

- [ ] **Step 6：Commit**

```bash
git add frontend/index.html frontend/schedule.html frontend/app.js
git commit -m "feat: 前端改用 date picker，班表改為護理師×日期二維表格"
```

---

## 完成後驗證清單

- [ ] `pytest tests/` 全數通過（13+ 個測試）
- [ ] 瀏覽器 smoke test：示範資料載入 → 排班 → 顯示 12 人 31 天班表
- [ ] 班表左欄（護理師名稱）固定，橫向可捲動
- [ ] 早班=綠、午班=黃、夜班=紫、休=灰 色彩正確顯示
- [ ] 偏好輸入頁：切換護理師後 UI 完全清空
