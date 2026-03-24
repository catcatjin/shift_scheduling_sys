# 護理排班 MVP 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立一個護理排班 MVP，讓護理師用自然語言輸入偏好，AI 解析後視覺化確認，護理長觸發 OR-Tools 求解產生合法班表。

**Architecture:** FastAPI 後端提供 4 個 API 端點，整合 Claude API 做語意解析與 OR-Tools CP-SAT 做排班求解，資料存於 SQLite。前端為純 HTML + Vanilla JS，三欄式佈局（輸入 / 解析結果 / 日曆）。

**Tech Stack:** Python 3.11+, FastAPI, OR-Tools, Anthropic SDK, SQLite, HTML/CSS/JS

---

## 檔案結構

```
scheduling/
├── backend/
│   ├── config.py          # 環境變數設定（CLAUDE_MODEL、DB_PATH）
│   ├── models.py          # Pydantic 資料模型（Request/Response schema）
│   ├── database.py        # SQLite CRUD 操作
│   ├── parser.py          # Claude API 語意解析
│   ├── solver.py          # OR-Tools CP-SAT 排班求解
│   └── main.py            # FastAPI app + 路由
├── frontend/
│   ├── index.html         # 護理師偏好輸入頁面
│   ├── schedule.html      # 班表顯示頁面
│   ├── style.css          # CSS Grid 日曆樣式
│   └── app.js             # Vanilla JS 互動邏輯
├── tests/
│   ├── test_parser.py     # 語意解析 unit tests
│   └── test_solver.py     # OR-Tools 約束 unit tests
├── requirements.txt
└── .env.example
```

---

## Task 1：專案初始化

**Files:**
- Create: `scheduling/requirements.txt`
- Create: `scheduling/.env.example`
- Create: `scheduling/backend/config.py`

- [ ] **Step 1：建立 requirements.txt**

```
fastapi==0.115.0
uvicorn==0.30.0
anthropic==0.34.0
ortools==9.10.4067
pydantic==2.8.0
python-dotenv==1.0.1
```

- [ ] **Step 2：建立 .env.example**

```
ANTHROPIC_API_KEY=your_key_here
CLAUDE_MODEL=claude-sonnet-4-6
DB_PATH=scheduling.db
```

- [ ] **Step 3：建立 backend/config.py**

```python
import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
DB_PATH = os.getenv("DB_PATH", "scheduling.db")
LLM_TIMEOUT = 30  # 秒
SOLVER_TIMEOUT = 30  # 秒

# 班別索引定義（全系統一致）
SHIFT_NAMES = ["O", "M", "A", "N"]  # O=0, M=1, A=2, N=3
SHIFT_OFF = 0
SHIFT_MORNING = 1
SHIFT_AFTERNOON = 2
SHIFT_NIGHT = 3

# MVP 固定人力需求（每班最低人數）
MIN_STAFF = {
    SHIFT_MORNING: 3,
    SHIFT_AFTERNOON: 2,
    SHIFT_NIGHT: 1,
}

# MVP 固定測試員工
EMPLOYEES = ["nurse_01", "nurse_02", "nurse_03", "nurse_04", "nurse_05"]
```

- [ ] **Step 4：安裝依賴**

```bash
cd /Users/user/Downloads/scheduling
pip install -r requirements.txt
```

預期：所有套件安裝成功，無錯誤

- [ ] **Step 5：Commit**

```bash
git add requirements.txt .env.example backend/config.py
git commit -m "feat: 初始化專案設定與環境變數"
```

---

## Task 2：Pydantic 資料模型

**Files:**
- Create: `scheduling/backend/models.py`

- [ ] **Step 1：建立 models.py**

```python
from pydantic import BaseModel
from typing import Optional

# ---------- 解析相關 ----------

class HardConstraint(BaseModel):
    day: Optional[int] = None        # 0=週一 ... 6=週日，None=全週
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
    week: str                        # ISO 週，e.g. "2026-W14"
    text: str                        # 護理師輸入的自然語言

class ParseResponse(BaseModel):
    employee_id: str
    week: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    uncertain: list[UncertainItem]

# ---------- 確認送出 ----------

class ConfirmRequest(BaseModel):
    employee_id: str
    week: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    original_text: str               # 保留原文，護理長可對照

# ---------- 班表輸出 ----------

class ScheduleEntry(BaseModel):
    employee_id: str
    days: list[str]                  # 長度 7，每元素為 "O"/"M"/"A"/"N"

class Violation(BaseModel):
    type: str                        # "soft_constraint"
    employee_id: str
    description: str
    penalty: int

class ScheduleResponse(BaseModel):
    week: str
    solved_at: str
    status: str                      # "optimal" / "feasible" / "infeasible"
    schedule: list[ScheduleEntry]
    violations: list[Violation]
    conflicts: list[str]             # infeasible 時列出衝突說明
```

- [ ] **Step 2：確認語法正確**

```bash
cd /Users/user/Downloads/scheduling
python -c "from backend.models import ParseResponse; print('OK')"
```

預期輸出：`OK`

- [ ] **Step 3：Commit**

```bash
git add backend/models.py
git commit -m "feat: 新增 Pydantic 資料模型"
```

---

## Task 3：SQLite 資料庫層

**Files:**
- Create: `scheduling/backend/database.py`

- [ ] **Step 1：建立 database.py**

```python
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
                hard        TEXT NOT NULL,  -- JSON
                soft        TEXT NOT NULL,  -- JSON
                original_text TEXT NOT NULL,
                updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (employee_id, week)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schedules (
                week       TEXT PRIMARY KEY,
                status     TEXT NOT NULL,
                result     TEXT NOT NULL,  -- JSON（完整 ScheduleResponse）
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
```

- [ ] **Step 2：驗證資料庫初始化**

```bash
python -c "
from backend.database import init_db, save_preference, get_preferences
init_db()
save_preference('nurse_01', '2026-W14', [], [], '我下週都排早班')
prefs = get_preferences('2026-W14')
print(prefs[0]['employee_id'])
"
```

預期輸出：`nurse_01`

- [ ] **Step 3：Commit**

```bash
git add backend/database.py
git commit -m "feat: 新增 SQLite 資料庫層（偏好與班表儲存）"
```

---

## Task 4：OR-Tools 排班求解器

**Files:**
- Create: `scheduling/backend/solver.py`
- Create: `scheduling/tests/test_solver.py`

- [ ] **Step 1：先寫失敗測試**

```python
# tests/test_solver.py
from backend.solver import solve

def test_solve_returns_valid_schedule():
    """基本求解：5 人 1 週，無特殊偏好，應回傳 optimal 或 feasible"""
    result = solve(week="2026-W14", preferences=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 5
    for entry in result["schedule"]:
        assert len(entry["days"]) == 7
        assert all(d in ("O", "M", "A", "N") for d in entry["days"])

def test_no_consecutive_night_then_morning():
    """夜班後不能排早班"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for i in range(6):
            assert not (days[i] == "N" and days[i+1] == "M"), \
                f"{entry['employee_id']}: 夜班後接早班違規 day {i}"

def test_at_least_one_day_off_per_week():
    """每週至少 1 天休假"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        assert entry["days"].count("O") >= 1, \
            f"{entry['employee_id']}: 缺少休假日"

def test_max_6_consecutive_working_days():
    """連續工作不超過 6 天"""
    result = solve(week="2026-W14", preferences=[])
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
    """連續夜班不超過 4 天"""
    result = solve(week="2026-W14", preferences=[])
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
    """連續休假不超過 2 天"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d == "O":
                consecutive += 1
                assert consecutive <= 2, f"{entry['employee_id']}: 連續休假超過 2 天"
            else:
                consecutive = 0

def test_max_nights_per_week():
    """每週夜班不超過 4 天"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        night_count = entry["days"].count("N")
        assert night_count <= 4, f"{entry['employee_id']}: 夜班超過 4 天"
```

- [ ] **Step 2：執行測試，確認失敗**

```bash
pytest tests/test_solver.py -v
```

預期：FAIL（solver.py 尚未建立）

- [ ] **Step 3：建立 solver.py**

```python
from ortools.sat.python import cp_model
from datetime import datetime
from backend.config import (
    SHIFT_NAMES, SHIFT_OFF, SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT,
    MIN_STAFF, EMPLOYEES, SOLVER_TIMEOUT
)

NUM_DAYS = 7
NUM_SHIFTS = 4

def solve(week: str, preferences: list[dict]) -> dict:
    """
    執行排班求解。
    preferences: list of { employee_id, hard: [...], soft: [...] }
    回傳 ScheduleResponse-compatible dict
    """
    model = cp_model.CpModel()
    employees = EMPLOYEES
    num_employees = len(employees)
    emp_index = {e: i for i, e in enumerate(employees)}

    # 決策變數：work[e, s, d] = 1 表示員工 e 在第 d 天排 s 班
    work = {}
    for e in range(num_employees):
        for s in range(NUM_SHIFTS):
            for d in range(NUM_DAYS):
                work[e, s, d] = model.new_bool_var(f"work_{e}_{s}_{d}")

    # 每人每天只能排一個班
    for e in range(num_employees):
        for d in range(NUM_DAYS):
            model.add_exactly_one(work[e, s, d] for s in range(NUM_SHIFTS))

    # 每班最低人力需求
    for s, min_count in MIN_STAFF.items():
        for d in range(NUM_DAYS):
            model.add(
                sum(work[e, s, d] for e in range(num_employees)) >= min_count
            )

    # 換班間隔禁止（勞基法第 34 條）
    for e in range(num_employees):
        for d in range(NUM_DAYS - 1):
            # 夜班→早班
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            # 午班→夜班
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            # 夜班→午班
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)

    # 連續工作上限 6 天（勞基法第 36 條）
    for e in range(num_employees):
        for start in range(NUM_DAYS - 6):
            model.add(
                sum(
                    work[e, s, start + d]
                    for d in range(7)
                    for s in range(1, NUM_SHIFTS)  # 排除 O 班（index 0）
                ) <= 6
            )

    # 每週至少 1 天休假（hard）
    for e in range(num_employees):
        model.add(sum(work[e, SHIFT_OFF, d] for d in range(NUM_DAYS)) >= 1)

    # 每週夜班最多 4 天（hard）
    for e in range(num_employees):
        model.add(sum(work[e, SHIFT_NIGHT, d] for d in range(NUM_DAYS)) <= 4)

    # 連續休假上限 2 天（hard）
    for e in range(num_employees):
        for start in range(NUM_DAYS - 2):
            model.add(
                sum(work[e, SHIFT_OFF, start + d] for d in range(3)) <= 2
            )

    # 連續夜班上限 4 天（hard）
    for e in range(num_employees):
        for start in range(NUM_DAYS - 4):
            model.add(
                sum(work[e, SHIFT_NIGHT, start + d] for d in range(5)) <= 4
            )

    # 軟約束（目標函式）
    obj_terms = []
    for pref in preferences:
        emp_id = pref.get("employee_id")
        if emp_id not in emp_index:
            continue
        e = emp_index[emp_id]
        for soft in pref.get("soft", []):
            shift_char = soft.get("shift")
            day = soft.get("day")
            weight = soft.get("weight", 1)
            if shift_char is None or shift_char not in SHIFT_NAMES:
                continue
            s = SHIFT_NAMES.index(shift_char)
            days_to_apply = [day] if day is not None else list(range(NUM_DAYS))
            for d in days_to_apply:
                if 0 <= d < NUM_DAYS:
                    obj_terms.append(work[e, s, d] * (-weight))

        for hard in pref.get("hard", []):
            if hard.get("type") == "unavailable":
                day = hard.get("day")
                shift_char = hard.get("shift")
                days_to_apply = [day] if day is not None else list(range(NUM_DAYS))
                for d in days_to_apply:
                    if 0 <= d < NUM_DAYS:
                        if shift_char and shift_char in SHIFT_NAMES:
                            # 禁止排特定班別（如「週三不排夜班」）
                            s = SHIFT_NAMES.index(shift_char)
                            model.add(work[e, s, d] == 0)
                        else:
                            # shift=None 代表整天不能上班，強制休假
                            model.add(work[e, SHIFT_OFF, d] == 1)

    # 系統 soft 約束：連續夜班超過 3 天加懲罰
    for e in range(num_employees):
        for start in range(NUM_DAYS - 3):
            over_night = model.new_bool_var(f"over_night_{e}_{start}")
            model.add(
                sum(work[e, SHIFT_NIGHT, start + d] for d in range(4)) >= 4
            ).only_enforce_if(over_night)
            model.add(
                sum(work[e, SHIFT_NIGHT, start + d] for d in range(4)) < 4
            ).only_enforce_if(over_night.Not())
            obj_terms.append(over_night * 5)  # 違反軟建議罰 5 分

    # 系統 soft 約束：每週休假少於 2 天加懲罰
    for e in range(num_employees):
        rest_count = sum(work[e, SHIFT_OFF, d] for d in range(NUM_DAYS))
        under_rest = model.new_int_var(0, 1, f"under_rest_{e}")
        model.add_max_equality(under_rest, [2 - rest_count, 0])
        obj_terms.append(under_rest * 3)  # 不足 2 天休假罰 3 分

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
            "week": week,
            "solved_at": datetime.now().isoformat(),
            "status": "infeasible",
            "schedule": [],
            "violations": [],
            "conflicts": ["無法在現有約束下找到可行解，請護理長放寬硬性限制"],
        }

    schedule = []
    for e, emp_id in enumerate(employees):
        days = []
        for d in range(NUM_DAYS):
            for s in range(NUM_SHIFTS):
                if solver.boolean_value(work[e, s, d]):
                    days.append(SHIFT_NAMES[s])
                    break
        schedule.append({"employee_id": emp_id, "days": days})

    return {
        "week": week,
        "solved_at": datetime.now().isoformat(),
        "status": status,
        "schedule": schedule,
        "violations": [],
        "conflicts": [],
    }
```

- [ ] **Step 4：執行測試，確認通過**

```bash
pytest tests/test_solver.py -v
```

預期：所有測試 PASS

- [ ] **Step 5：Commit**

```bash
git add backend/solver.py tests/test_solver.py
git commit -m "feat: 新增 OR-Tools 排班求解器與勞基法約束測試"
```

---

## Task 5：Claude API 語意解析器

**Files:**
- Create: `scheduling/backend/parser.py`
- Create: `scheduling/tests/test_parser.py`

- [ ] **Step 1：先寫失敗測試**

```python
# tests/test_parser.py
import pytest
from unittest.mock import patch, MagicMock
from backend.parser import parse_preference

MOCK_RESPONSE = {
    "employee_id": "nurse_01",
    "week": "2026-W14",
    "hard": [{"day": 2, "shift": None, "type": "unavailable", "note": "週三不能上班"}],
    "soft": [{"day": None, "shift": "M", "weight": 2, "note": "盡量排早班"}],
    "uncertain": []
}

def test_parse_returns_correct_structure():
    """解析結果應包含 hard/soft/uncertain 三個欄位"""
    with patch("backend.parser._call_llm", return_value=MOCK_RESPONSE):
        result = parse_preference(
            employee_id="nurse_01",
            week="2026-W14",
            text="我週三不能上班，其他時間盡量排早班"
        )
    assert "hard" in result
    assert "soft" in result
    assert "uncertain" in result

def test_parse_hard_constraint():
    """硬約束應正確解析 day 與 type"""
    with patch("backend.parser._call_llm", return_value=MOCK_RESPONSE):
        result = parse_preference("nurse_01", "2026-W14", "週三不能上班")
    assert result["hard"][0]["day"] == 2
    assert result["hard"][0]["type"] == "unavailable"

def test_parse_llm_failure_returns_uncertain():
    """LLM 失敗時應回傳 uncertain，不拋出例外"""
    with patch("backend.parser._call_llm", side_effect=Exception("timeout")):
        result = parse_preference("nurse_01", "2026-W14", "週三不能上班")
    assert result["hard"] == []
    assert result["soft"] == []
    assert len(result["uncertain"]) == 1
    assert "timeout" in result["uncertain"][0]["reason"].lower() or \
           result["uncertain"][0]["raw"] == "週三不能上班"
```

- [ ] **Step 2：執行測試，確認失敗**

```bash
pytest tests/test_parser.py -v
```

預期：FAIL

- [ ] **Step 3：建立 parser.py**

```python
import json
import anthropic
from backend.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, LLM_TIMEOUT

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

範例 1
輸入：「我週三不能上班，其他時間盡量排早班」
輸出：{"hard": [{"day": 2, "shift": null, "type": "unavailable", "note": "週三不能上班"}], "soft": [{"day": null, "shift": "M", "weight": 2, "note": "盡量排早班"}], "uncertain": []}

範例 2
輸入：「週六週日不要排夜班，如果可以週五休」
輸出：{"hard": [{"day": 5, "shift": "N", "type": "unavailable", "note": "週六不排夜班"}, {"day": 6, "shift": "N", "type": "unavailable", "note": "週日不排夜班"}], "soft": [], "uncertain": [{"raw": "如果可以週五休", "reason": "語意模糊，不確定是硬性還是偏好"}]}

範例 3
輸入：「我這週請假」
輸出：{"hard": [{"day": null, "shift": null, "type": "unavailable", "note": "整週請假"}], "soft": [], "uncertain": []}"""

def _week_to_date_range(week: str) -> str:
    """將 ISO 週（如 2026-W14）展開為實際日期範圍字串"""
    from datetime import datetime, timedelta
    year, w = week.split("-W")
    monday = datetime.strptime(f"{year}-W{w}-1", "%Y-W%W-%w")
    sunday = monday + timedelta(days=6)
    today = datetime.now().strftime("%Y年%m月%d日")
    return (
        f"排班週次：{week}\n"
        f"本週日期範圍：{monday.strftime('%Y年%m月%d日')}（週一）"
        f"～ {sunday.strftime('%Y年%m月%d日')}（週日）\n"
        f"今天日期：{today}"
    )

def _call_llm(text: str, week_context: str) -> dict:
    """呼叫 Claude API，回傳解析結果 dict"""
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    user_message = f"{week_context}\n\n護理師輸入：{text}"
    message = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=512,
        timeout=LLM_TIMEOUT,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}]
    )
    raw = message.content[0].text.strip()
    return json.loads(raw)

def parse_preference(employee_id: str, week: str, text: str) -> dict:
    """
    解析護理師自然語言輸入。
    失敗時回傳 uncertain，不拋出例外。
    """
    base = {
        "employee_id": employee_id,
        "week": week,
        "hard": [],
        "soft": [],
        "uncertain": [],
    }
    try:
        week_context = _week_to_date_range(week)
        result = _call_llm(text, week_context)
        base["hard"] = result.get("hard", [])
        base["soft"] = result.get("soft", [])
        base["uncertain"] = result.get("uncertain", [])
    except Exception as e:
        base["uncertain"] = [{"raw": text, "reason": f"解析失敗：{str(e)}"}]
    return base
```

- [ ] **Step 4：執行測試，確認通過**

```bash
pytest tests/test_parser.py -v
```

預期：所有測試 PASS

- [ ] **Step 5：Commit**

```bash
git add backend/parser.py tests/test_parser.py
git commit -m "feat: 新增 Claude API 語意解析器與 unit tests"
```

---

## Task 6：FastAPI 路由

**Files:**
- Create: `scheduling/backend/main.py`

- [ ] **Step 1：先寫 API 測試（失敗）**

```python
# tests/test_api.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from backend.main import app
from backend.database import init_db

client = TestClient(app)

def setup_function():
    init_db()

def test_parse_returns_structure():
    """/parse 應回傳包含 hard/soft/uncertain 的 JSON"""
    mock_result = {
        "employee_id": "nurse_01", "week": "2026-W14",
        "hard": [], "soft": [], "uncertain": []
    }
    with patch("backend.main.parse_preference", return_value=mock_result):
        res = client.post("/parse", json={
            "employee_id": "nurse_01",
            "week": "2026-W14",
            "text": "我週三不能上班"
        })
    assert res.status_code == 200
    data = res.json()
    assert "hard" in data and "soft" in data and "uncertain" in data

def test_confirm_returns_ok():
    """/confirm 應儲存成功並回傳 status ok"""
    res = client.post("/confirm", json={
        "employee_id": "nurse_01",
        "week": "2026-W14",
        "hard": [],
        "soft": [],
        "original_text": "我週三不能上班"
    })
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

def test_schedule_not_found_returns_404():
    """/schedule 在無排班結果時應回傳 404"""
    res = client.get("/schedule?week=2099-W99")
    assert res.status_code == 404
```

- [ ] **Step 2：執行測試，確認失敗**

```bash
pytest tests/test_api.py -v
```

預期：FAIL（main.py 尚未建立）

- [ ] **Step 3：建立 main.py**

```python
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import json

from backend.config import EMPLOYEES
from backend.models import ParseRequest, ParseResponse, ConfirmRequest, ScheduleResponse
from backend.parser import parse_preference
from backend.solver import solve
from backend.database import init_db, save_preference, get_preferences, save_schedule, get_schedule

app = FastAPI(title="護理排班 MVP")

@app.on_event("startup")
def startup():
    init_db()

# --- 靜態檔案（前端） ---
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
    result = parse_preference(req.employee_id, req.week, req.text)
    return result

@app.post("/confirm")
def confirm(req: ConfirmRequest):
    """儲存護理師偏好（覆蓋舊資料）"""
    save_preference(
        employee_id=req.employee_id,
        week=req.week,
        hard=[h.model_dump() for h in req.hard],
        soft=[s.model_dump() for s in req.soft],
        original_text=req.original_text,
    )
    return {"status": "ok"}

@app.post("/solve")
def solve_schedule(week: str):
    """護理長觸發排班求解（同步，最多 30 秒）"""
    prefs_rows = get_preferences(week)
    preferences = []
    for row in prefs_rows:
        preferences.append({
            "employee_id": row["employee_id"],
            "hard": json.loads(row["hard"]),
            "soft": json.loads(row["soft"]),
        })
    result = solve(week=week, preferences=preferences)
    save_schedule(week, result["status"], result)
    return result

@app.get("/schedule")
def get_latest_schedule(week: str):
    """取得指定週的排班結果"""
    result = get_schedule(week)
    if result is None:
        raise HTTPException(status_code=404, detail="尚未排班")
    return result

@app.get("/employees")
def list_employees():
    """回傳 MVP 固定員工列表"""
    return {"employees": EMPLOYEES}
```

- [ ] **Step 4：啟動伺服器確認無錯誤**

```bash
cd /Users/user/Downloads/scheduling
uvicorn backend.main:app --reload --port 8000
```

預期：伺服器啟動，`http://localhost:8000/docs` 可開啟 Swagger UI

- [ ] **Step 5：執行 API 測試，確認通過**

```bash
pytest tests/test_api.py -v
```

預期：所有測試 PASS

- [ ] **Step 6：Commit**

```bash
git add backend/main.py tests/test_api.py
git commit -m "feat: 新增 FastAPI 路由與 API 測試"
```

---

## Task 7：前端頁面

**Files:**
- Create: `scheduling/frontend/index.html`
- Create: `scheduling/frontend/schedule.html`
- Create: `scheduling/frontend/style.css`
- Create: `scheduling/frontend/app.js`

- [ ] **Step 1：建立 style.css**

```css
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: sans-serif; padding: 16px; background: #f5f5f5; }
h1 { margin-bottom: 16px; font-size: 1.2rem; }

.layout {
    display: grid;
    grid-template-columns: 1fr 1fr 1fr;
    gap: 16px;
    height: calc(100vh - 80px);
}

.panel {
    background: white;
    border-radius: 8px;
    padding: 16px;
    overflow-y: auto;
}

.panel h2 { font-size: 1rem; margin-bottom: 12px; color: #333; }

textarea {
    width: 100%;
    height: 120px;
    border: 1px solid #ddd;
    border-radius: 4px;
    padding: 8px;
    font-size: 0.9rem;
    resize: none;
}

button {
    margin-top: 8px;
    padding: 8px 16px;
    border: none;
    border-radius: 4px;
    cursor: pointer;
    font-size: 0.9rem;
}

.btn-primary { background: #2563eb; color: white; }
.btn-success { background: #16a34a; color: white; }

.constraint-item {
    padding: 6px 8px;
    margin: 4px 0;
    border-radius: 4px;
    font-size: 0.85rem;
}
.hard { background: #fee2e2; color: #991b1b; }
.soft { background: #dbeafe; color: #1e40af; }
.uncertain { background: #fef9c3; color: #854d0e; }

/* 日曆格子 */
.calendar { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
.day-header { text-align: center; font-size: 0.75rem; color: #666; padding: 4px; }
.day-cell {
    text-align: center;
    padding: 8px 4px;
    border-radius: 4px;
    font-size: 0.85rem;
    font-weight: bold;
    border: 2px solid transparent;
}
.shift-O { background: #f3f4f6; color: #6b7280; }
.shift-M { background: #dcfce7; color: #166534; }
.shift-A { background: #fef3c7; color: #92400e; }
.shift-N { background: #ede9fe; color: #4c1d95; }
.day-cell.selected { border-color: #2563eb; }
```

- [ ] **Step 2：建立 index.html**

```html
<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <title>護理排班 - 偏好輸入</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <h1>護理排班系統 — 偏好輸入</h1>
  <div style="margin-bottom:12px">
    <label>護理師：
      <select id="employee-select"></select>
    </label>
    <label style="margin-left:16px">週次：
      <input type="week" id="week-input" value="2026-W14">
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
      <h2>日曆預覽</h2>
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

- [ ] **Step 3：建立 schedule.html**

```html
<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8">
  <title>護理排班 - 班表</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <h1>班表結果</h1>
  <div style="margin-bottom:12px">
    <label>週次：<input type="week" id="week-input" value="2026-W14"></label>
    <button class="btn-primary" style="margin-left:8px" onclick="loadSchedule()">載入班表</button>
    <button class="btn-success" style="margin-left:8px" onclick="triggerSolve()">開始排班</button>
    <span id="status-badge" style="margin-left:16px;font-size:0.85rem"></span>
  </div>
  <div id="schedule-table"></div>
  <script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 4：建立 app.js**

```javascript
// 班別顯示設定
const SHIFT_LABELS = { O: '休', M: '早', A: '午', N: '夜' };
const DAY_HEADERS = ['一', '二', '三', '四', '五', '六', '日'];

let parsedResult = null;

// ---- 初始化 ----
async function init() {
  const res = await fetch('/employees');
  const { employees } = await res.json();
  const sel = document.getElementById('employee-select');
  if (sel) {
    employees.forEach(e => {
      const opt = document.createElement('option');
      opt.value = e;
      opt.textContent = e;
      sel.appendChild(opt);
    });
  }
  renderCalendar([]);
  if (document.getElementById('schedule-table')) {
    loadSchedule();
  }
}

// ---- 日曆渲染 ----
function renderCalendar(hardDays) {
  const cal = document.getElementById('calendar');
  if (!cal) return;
  // 清除舊格子（保留 header）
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
  const week = document.getElementById('week-input').value;
  if (!text) return;

  document.getElementById('parse-status').textContent = '解析中…';

  const res = await fetch('/parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ employee_id: employeeId, week, text }),
  });
  parsedResult = await res.json();
  document.getElementById('parse-status').textContent = '解析完成';

  renderConstraints(parsedResult);
  applyConstraintsToCalendar(parsedResult);
  document.getElementById('confirm-btn').style.display = 'inline-block';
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
  const text = document.getElementById('text-input').value.trim();
  await fetch('/confirm', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      employee_id: parsedResult.employee_id,
      week: parsedResult.week,
      hard: parsedResult.hard,
      soft: parsedResult.soft,
      original_text: text,
    }),
  });
  alert('偏好已送出！');
}

// ---- 班表頁 ----
async function loadSchedule() {
  const week = document.getElementById('week-input').value;
  const res = await fetch(`/schedule?week=${week}`);
  if (!res.ok) {
    document.getElementById('schedule-table').innerHTML = '<p>尚未排班</p>';
    return;
  }
  const data = await res.json();
  renderSchedule(data);
}

async function triggerSolve() {
  const week = document.getElementById('week-input').value;
  document.getElementById('status-badge').textContent = '排班中…';
  const res = await fetch(`/solve?week=${week}`, { method: 'POST' });
  const data = await res.json();
  document.getElementById('status-badge').textContent = `狀態：${data.status}`;
  renderSchedule(data);
}

function renderSchedule(data) {
  const table = document.getElementById('schedule-table');
  if (!table) return;
  let html = '<table border="1" style="border-collapse:collapse;width:100%">';
  html += '<tr><th>護理師</th>' + DAY_HEADERS.map(d => `<th>${d}</th>`).join('') + '</tr>';
  data.schedule.forEach(entry => {
    html += `<tr><td style="padding:6px">${entry.employee_id}</td>`;
    entry.days.forEach(shift => {
      const label = SHIFT_LABELS[shift] || shift;
      html += `<td class="day-cell shift-${shift}" style="text-align:center;padding:6px">${label}</td>`;
    });
    html += '</tr>';
  });
  html += '</table>';
  table.innerHTML = html;
}

init();
```

- [ ] **Step 5：開啟瀏覽器確認頁面正常**

```bash
open http://localhost:8000
```

確認：三欄佈局顯示正常，員工下拉選單有資料

- [ ] **Step 6：Commit**

```bash
git add frontend/
git commit -m "feat: 新增前端頁面（輸入 / 解析結果 / 日曆 / 班表）"
```

---

## Task 8：端對端驗證

- [ ] **Step 1：啟動伺服器**

```bash
uvicorn backend.main:app --reload --port 8000
```

- [ ] **Step 2：執行完整流程**

1. 開啟 `http://localhost:8000`
2. 選擇 nurse_01，輸入「我週三不能上班，盡量排早班」→ 按解析
3. 確認日曆顯示週三為休假、其他天顯示早班
4. 按「確認送出」
5. 對 nurse_02 ~ nurse_05 重複（可輸入不同偏好）
6. 開啟 `http://localhost:8000/schedule-page`
7. 按「開始排班」，等待結果
8. 確認班表顯示，且無夜→早、午→夜等違規排班

- [ ] **Step 3：執行所有 unit tests**

```bash
pytest tests/ -v
```

預期：全部 PASS

- [ ] **Step 4：最終 Commit**

```bash
git add .
git commit -m "feat: MVP 完成 — 語意輸入護理排班系統"
```

---

## 已知技術債（MVP 後處理）

- 前端日曆無拖拉互動，大規模使用需引入元件庫
- CLAUDE_MODEL 目前固定，未來升級需調整 prompt 相容性
- `/solve` 為同步，人數增加後需改非同步（WebSocket 或輪詢）
- 無身份驗證，任何人可呼叫 API
