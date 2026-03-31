# 規則約束面板 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在護理長排班頁（schedule.html）最上方新增可摺疊的規則約束面板，讓護理長能查看、調整勞基法規則並新增自訂規則，所有規則存 DB 並傳入 solver 執行。

**Architecture:** 採 DB 驅動（方案 A）。新增 `constraints` 資料表存放所有規則（內建 + 自訂），系統啟動時 seed 內建規則。`solve()` 函式改為接受 `constraints` 參數，從 DB 讀取後傳入，取代 hardcode 數值。前端透過 REST API 讀寫規則，並在 schedule.html 上方渲染面板。

**Tech Stack:** FastAPI、SQLite（sqlite3）、OR-Tools CP-SAT、Gemini API（google-genai）、原生 HTML/JS

---

## 檔案地圖

| 檔案 | 動作 | 負責內容 |
|------|------|---------|
| `backend/database.py` | 修改 | 新增 constraints 表、seed、CRUD 函式 |
| `backend/models.py` | 修改 | 新增 ConstraintUpdate、ConstraintCreate、ConstraintParseRequest/Response |
| `backend/solver.py` | 修改 | `solve()` 新增 `constraints` 參數，取代 hardcode 數值 |
| `backend/main.py` | 修改 | 新增 5 個 constraint 端點，更新 /solve 呼叫 |
| `frontend/schedule.html` | 修改 | 在最上方插入規則約束面板 HTML |
| `frontend/app.js` | 修改 | 新增 constraint 面板渲染與互動邏輯 |
| `tests/test_constraints.py` | 新增 | 規則約束 API 測試 |
| `tests/test_solver.py` | 修改 | 新增 constraints 參數相關測試 |

---

## Task 1：DB — constraints 表 + seed + CRUD

**Files:**
- Modify: `backend/database.py`

- [ ] **Step 1：在 `init_db()` 中新增 constraints 表建立語句**

找到 `backend/database.py` 中 `init_db()` 的 `cur.executescript(...)` 區塊，在現有 SQL 後面加上：

```python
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
            );
```

- [ ] **Step 2：新增 `BUILTIN_CONSTRAINTS` 常數與 `seed_constraints()` 函式**

在 `backend/database.py` 末尾加入：

```python
import json as _json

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
```

- [ ] **Step 3：在 `init_db()` 結尾呼叫 `seed_constraints()`**

找到 `init_db()` 的最後一行（`conn.close()`），在它之前加入：

```python
    seed_constraints()
```

完整的 `init_db()` 結尾應為：

```python
    conn.commit()
    seed_constraints()
    conn.close()
```

- [ ] **Step 4：新增 CRUD 函式**

在 `seed_constraints()` 函式之後加入：

```python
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
            "params": _json.loads(r["params"]),
            "default_params": _json.loads(r["default_params"]),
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
        cur.execute("UPDATE constraints SET params = ? WHERE id = ?", (_json.dumps(params), constraint_id))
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
        "params": _json.loads(updated["params"]),
        "default_params": _json.loads(updated["default_params"]),
        "enabled": bool(updated["enabled"]),
        "is_builtin": bool(updated["is_builtin"]),
        "note": updated["note"],
    }


def create_constraint(key: str, label: str, params: dict, note: str | None) -> dict:
    """新增自訂規則（is_builtin=0, enabled=0 預設停用）"""
    conn = get_conn()
    cur = conn.cursor()
    params_str = _json.dumps(params)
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
        "params": _json.loads(row["params"]),
        "default_params": _json.loads(row["default_params"]),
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
```

- [ ] **Step 5：確認 DB 正常初始化**

```bash
cd /Users/user/Downloads/scheduling
rm -f scheduling.db
uv run python -c "from backend.database import init_db; init_db(); from backend.database import get_constraints; cs = get_constraints(); print(f'seeded {len(cs)} constraints'); [print(c['key'], c['group_type']) for c in cs]"
```

預期輸出：
```
seeded 8 constraints
shift_transition mandatory
max_consecutive_work adjustable
max_consecutive_night adjustable
max_consecutive_off adjustable
min_weekly_off adjustable
max_weekly_night adjustable
min_staff adjustable
soft_weekly_off soft
```

- [ ] **Step 6：Commit**

```bash
git checkout -b feat/constraint-panel
git add backend/database.py
git commit -m "feat: 新增 constraints 資料表、seed 內建規則與 CRUD 函式"
```

---

## Task 2：Models — Pydantic 模型

**Files:**
- Modify: `backend/models.py`

- [ ] **Step 1：在 `backend/models.py` 末尾新增 Constraint 相關模型**

```python
# ---------- 規則約束相關 ----------

class ConstraintUpdate(BaseModel):
    params: Optional[dict] = None
    enabled: Optional[bool] = None
    note: Optional[str] = None


class ConstraintCreate(BaseModel):
    key: str       # 自訂規則的唯一鍵，e.g. "max_monthly_night" 或 "custom_001"
    label: str     # 顯示名稱
    params: dict   # 參數 JSON
    note: Optional[str] = None


class ConstraintParseRequest(BaseModel):
    text: str      # 護理長輸入的自然語言，e.g. "每個人每月夜班不超過10次"


class ConstraintParseResponse(BaseModel):
    key: str          # 識別到的規則類型，"unknown" 表示無法識別
    label: str        # 建議的顯示名稱
    params: dict      # 識別到的參數
    note: str         # 原始文字（供備忘）
    recognized: bool  # True = solver 可執行；False = 僅備忘
```

- [ ] **Step 2：Commit**

```bash
git add backend/models.py
git commit -m "feat: 新增 Constraint 相關 Pydantic 模型"
```

---

## Task 3：Solver — 接受 constraints 參數

**Files:**
- Modify: `backend/solver.py`

- [ ] **Step 1：修改 `solve()` 函式簽章，新增 `constraints` 參數**

將函式定義第一行改為：

```python
def solve(period: str, preferences: list[dict], constraints: list[dict] | None = None) -> dict:
```

- [ ] **Step 2：在函式開頭（緊接 `num_days` 計算之後）建立 constraints lookup**

在 `num_days = (end - start).days + 1` 之後、`model = cp_model.CpModel()` 之前插入：

```python
    # 建立 constraints 查找表（key → constraint）
    # constraints=None 時使用 hardcode 預設值（向後相容）
    cmap: dict = {}
    if constraints:
        for c in constraints:
            cmap[c["key"]] = c

    def _val(key: str, param: str, default):
        """從 cmap 取得參數值；若 key 不存在或停用則回傳 default"""
        c = cmap.get(key)
        if c and c.get("enabled"):
            return c["params"].get(param, default)
        return default

    def _enabled(key: str) -> bool:
        """回傳規則是否啟用（cmap 不存在時視為啟用，保持預設行為）"""
        c = cmap.get(key)
        if c is None:
            return True   # 未傳入 constraints 時，預設全部啟用
        return bool(c.get("enabled"))
```

- [ ] **Step 3：更新「每班最低人力需求」區塊**

找到：
```python
    # 每班最低人力需求
    for s, min_count in MIN_STAFF.items():
        for d in range(num_days):
            model.add(
                sum(work[e, s, d] for e in range(num_employees)) >= min_count
            )
```

改為：
```python
    # 每班最低人力需求
    if _enabled("min_staff"):
        morning_min = _val("min_staff", "morning", MIN_STAFF[SHIFT_MORNING])
        afternoon_min = _val("min_staff", "afternoon", MIN_STAFF[SHIFT_AFTERNOON])
        night_min = _val("min_staff", "night", MIN_STAFF[SHIFT_NIGHT])
        staff_mins = {SHIFT_MORNING: morning_min, SHIFT_AFTERNOON: afternoon_min, SHIFT_NIGHT: night_min}
        for s, min_count in staff_mins.items():
            for d in range(num_days):
                model.add(sum(work[e, s, d] for e in range(num_employees)) >= min_count)
```

- [ ] **Step 4：更新「換班間隔禁止」區塊（mandatory，永遠套用）**

找到：
```python
    # 換班間隔禁止（勞基法第 34 條）：夜班後不能接早班或午班；午班後不能接夜班
    for e in range(num_employees):
        for d in range(num_days - 1):
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)
```

加上注解，內容不變（mandatory 規則永遠套用，不受 enabled 控制）：

```python
    # 換班間隔禁止（勞基法第 34 條）：mandatory，永遠套用，不可停用
    for e in range(num_employees):
        for d in range(num_days - 1):
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)
```

- [ ] **Step 5：更新「連續工作上限 6 天」區塊**

找到：
```python
    # 連續工作上限 6 天（滑動視窗，自動延伸至 num_days）
    for e in range(num_employees):
        for start_d in range(num_days - 6):
            model.add(
                sum(
                    work[e, s, start_d + d]
                    for d in range(7)
                    for s in range(1, NUM_SHIFTS)
                ) <= 6
            )
```

改為：
```python
    # 連續工作上限（滑動視窗）
    if _enabled("max_consecutive_work"):
        max_work = _val("max_consecutive_work", "value", 6)
        window = max_work + 1
        for e in range(num_employees):
            for start_d in range(num_days - max_work):
                model.add(
                    sum(
                        work[e, s, start_d + d]
                        for d in range(window)
                        for s in range(1, NUM_SHIFTS)
                    ) <= max_work
                )
```

- [ ] **Step 6：更新「連續夜班上限 4 天」區塊**

找到：
```python
    # 連續夜班上限 4 天（滑動視窗）
    for e in range(num_employees):
        for start_d in range(num_days - 4):
            model.add(
                sum(work[e, SHIFT_NIGHT, start_d + d] for d in range(5)) <= 4
            )
```

改為：
```python
    # 連續夜班上限（滑動視窗）
    if _enabled("max_consecutive_night"):
        max_night = _val("max_consecutive_night", "value", 4)
        for e in range(num_employees):
            for start_d in range(num_days - max_night):
                model.add(
                    sum(work[e, SHIFT_NIGHT, start_d + d] for d in range(max_night + 1)) <= max_night
                )
```

- [ ] **Step 7：更新「連續休假上限 2 天」區塊**

找到：
```python
    # 連續休假上限 2 天（滑動視窗）
    for e in range(num_employees):
        for start_d in range(num_days - 2):
            model.add(
                sum(work[e, SHIFT_OFF, start_d + d] for d in range(3)) <= 2
            )
```

改為：
```python
    # 連續休假上限（滑動視窗）
    if _enabled("max_consecutive_off"):
        max_off = _val("max_consecutive_off", "value", 2)
        window_off = max_off + 1
        for e in range(num_employees):
            for start_d in range(num_days - max_off):
                model.add(
                    sum(work[e, SHIFT_OFF, start_d + d] for d in range(window_off)) <= max_off
                )
```

- [ ] **Step 8：更新「每7天區塊」週約束**

找到整個「每 7 天 block 的週約束（勞基法）」區段（含尾巴 block），改為：

```python
    # 每 7 天 block 的週約束
    num_weeks = num_days // 7
    remainder = num_days % 7

    for w in range(num_weeks):
        block = range(w * 7, (w + 1) * 7)
        for e in range(num_employees):
            # 每週至少休假
            if _enabled("min_weekly_off"):
                min_off = _val("min_weekly_off", "value", 1)
                model.add(sum(work[e, SHIFT_OFF, d] for d in block) >= min_off)
            # 每週夜班上限
            if _enabled("max_weekly_night"):
                max_wn = _val("max_weekly_night", "value", 4)
                model.add(sum(work[e, SHIFT_NIGHT, d] for d in block) <= max_wn)

    # 尾巴 block（不足 7 天，比例縮放）
    if remainder >= 2:
        tail_start = num_weeks * 7
        tail_days = range(tail_start, num_days)
        if _enabled("max_weekly_night"):
            max_wn = _val("max_weekly_night", "value", 4)
            tail_night_max = max(1, round(max_wn * remainder / 7))
            for e in range(num_employees):
                model.add(sum(work[e, SHIFT_NIGHT, d] for d in tail_days) <= tail_night_max)
```

- [ ] **Step 9：更新「軟約束懲罰」區段**

找到「系統 soft：每 7 天 block 休假少於 2 天加懲罰」區段，改為：

```python
    # 系統 soft：每 7 天 block 休假少於 target 天加懲罰，鼓勵足夠休假
    if _enabled("soft_weekly_off"):
        soft_target = _val("soft_weekly_off", "target", 2)
        soft_penalty = _val("soft_weekly_off", "penalty", 3)
        for w in range(num_weeks):
            block = range(w * 7, (w + 1) * 7)
            for e in range(num_employees):
                rest_count = sum(work[e, SHIFT_OFF, d] for d in block)
                under_rest = model.new_int_var(0, soft_target, f"under_rest_{e}_{w}")
                diff = model.new_int_var(-7, soft_target, f"diff_{e}_{w}")
                model.add(diff == soft_target - rest_count)
                model.add_max_equality(under_rest, [diff, model.new_constant(0)])
                obj_terms.append(under_rest * soft_penalty)
```

- [ ] **Step 10：新增自訂規則 `max_monthly_night` 的 solver 邏輯**

在 `# 偏好約束` 區段之前插入：

```python
    # 自訂規則：整期夜班上限（max_monthly_night）
    for c in (constraints or []):
        if c["key"] == "max_monthly_night" and c.get("enabled"):
            max_mn = c["params"].get("value", 31)
            for e in range(num_employees):
                model.add(sum(work[e, SHIFT_NIGHT, d] for d in range(num_days)) <= max_mn)
```

- [ ] **Step 11：Commit**

```bash
git add backend/solver.py
git commit -m "refactor: solver 改由 constraints 參數驅動，取代 hardcode 數值"
```

---

## Task 4：Tests — solver constraints 參數

**Files:**
- Modify: `tests/test_solver.py`

- [ ] **Step 1：在 `tests/test_solver.py` 末尾新增測試**

```python
def test_solve_with_constraints_empty_list():
    """傳入空 constraints list，行為應與不傳相同（使用預設值）"""
    period = _period("2026-03-02", 7)
    result = solve(period=period, preferences=[], constraints=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 12


def test_solve_with_constraints_disabled_min_staff():
    """停用 min_staff 約束後仍可解（夜班最低 0 人）"""
    period = _period("2026-03-02", 7)
    constraints = [
        {"key": "min_staff", "enabled": False, "params": {"morning": 4, "afternoon": 3, "night": 2}, "group_type": "adjustable"},
    ]
    result = solve(period=period, preferences=[], constraints=constraints)
    assert result["status"] in ("optimal", "feasible")


def test_solve_with_constraints_strict_night_limit():
    """每7天夜班上限設為 1，solver 應仍可解"""
    period = _period("2026-03-02", 7)
    constraints = [
        {"key": "max_weekly_night", "enabled": True, "params": {"value": 1}, "group_type": "adjustable"},
    ]
    result = solve(period=period, preferences=[], constraints=constraints)
    assert result["status"] in ("optimal", "feasible")
    # 驗證每人 7 天內夜班 ≤ 1
    for entry in result["schedule"]:
        night_count = sum(1 for d in entry["days"] if d == "N")
        assert night_count <= 1, f"{entry['employee_id']} 夜班 {night_count} 天，超過上限 1"


def test_solve_with_max_monthly_night():
    """自訂規則 max_monthly_night=2，整期夜班不超過 2 次"""
    period = _period("2026-03-02", 7)
    constraints = [
        {"key": "max_monthly_night", "enabled": True, "params": {"value": 2}, "group_type": "custom"},
    ]
    result = solve(period=period, preferences=[], constraints=constraints)
    assert result["status"] in ("optimal", "feasible")
    for entry in result["schedule"]:
        night_count = sum(1 for d in entry["days"] if d == "N")
        assert night_count <= 2, f"{entry['employee_id']} 夜班 {night_count} 天，超過上限 2"
```

- [ ] **Step 2：執行測試確認全部通過**

```bash
uv run pytest tests/test_solver.py -v
```

預期：所有測試（含既有的）全部 PASS

- [ ] **Step 3：Commit**

```bash
git add tests/test_solver.py
git commit -m "test: 新增 solver constraints 參數測試"
```

---

## Task 5：API — constraint 端點

**Files:**
- Modify: `backend/main.py`

- [ ] **Step 1：更新 import，加入新 DB 函式與新模型**

找到目前的 import 行：
```python
from backend.database import init_db, save_preference, get_preferences, get_all_preferences, clear_period, save_schedule, get_schedule
```
改為：
```python
from backend.database import (
    init_db, save_preference, get_preferences, get_all_preferences,
    clear_period, save_schedule, get_schedule,
    get_constraints, update_constraint, create_constraint, delete_constraint,
    seed_constraints,
)
```

以及在 models import 末尾加入新模型：
```python
from backend.models import (
    ParseRequest, ParseResponse, ConfirmRequest,
    ConstraintUpdate, ConstraintCreate, ConstraintParseRequest, ConstraintParseResponse,
)
```

- [ ] **Step 2：在 `startup()` 中確保 seed_constraints 被呼叫**

找到：
```python
@app.on_event("startup")
def startup():
    init_db()
```

`init_db()` 內部已呼叫 `seed_constraints()`，不需額外改動。確認一下即可。

- [ ] **Step 3：更新 `/solve` 端點，從 DB 讀取 constraints 傳入 solver**

找到：
```python
@app.post("/solve")
def solve_schedule(period: str):
    ...
    result = solve(period=period, preferences=preferences)
```

改為：
```python
@app.post("/solve")
def solve_schedule(period: str):
    _validate_period(period)
    prefs_rows = get_preferences(period)
    preferences = []
    for row in prefs_rows:
        preferences.append({
            "employee_id": row["employee_id"],
            "hard": row["hard"],
            "soft": row["soft"],
        })
    all_constraints = get_constraints()
    result = solve(period=period, preferences=preferences, constraints=all_constraints)
    if result["status"] != "infeasible":
        save_schedule(period, result["status"], result)
    return result
```

- [ ] **Step 4：新增 `GET /constraints` 端點**

在 `/solve` 端點之後加入：

```python
@app.get("/constraints")
def list_constraints():
    """取得所有規則（含停用），依分組排序"""
    return get_constraints()
```

- [ ] **Step 5：新增 `PATCH /constraints/{constraint_id}` 端點**

```python
@app.patch("/constraints/{constraint_id}")
def patch_constraint(constraint_id: int, body: ConstraintUpdate):
    """更新規則的 params / enabled / note"""
    result = update_constraint(constraint_id, body.params, body.enabled, body.note)
    if result is None:
        raise HTTPException(status_code=404, detail="規則不存在")
    return result
```

- [ ] **Step 6：新增 `POST /constraints` 端點**

```python
@app.post("/constraints", status_code=201)
def add_constraint(body: ConstraintCreate):
    """新增自訂規則（預設停用）"""
    return create_constraint(body.key, body.label, body.params, body.note)
```

- [ ] **Step 7：新增 `DELETE /constraints/{constraint_id}` 端點**

```python
@app.delete("/constraints/{constraint_id}", status_code=204)
def remove_constraint(constraint_id: int):
    """刪除自訂規則（內建規則不可刪除）"""
    ok = delete_constraint(constraint_id)
    if not ok:
        raise HTTPException(status_code=403, detail="內建規則不可刪除，或規則不存在")
```

- [ ] **Step 8：新增 `POST /constraints/parse` 端點（AI 解析自由文字）**

```python
@app.post("/constraints/parse", response_model=ConstraintParseResponse)
def parse_constraint_text(body: ConstraintParseRequest):
    """將自然語言解析為結構化規則（預覽，不存 DB）"""
    from google import genai
    from google.genai import types as genai_types
    from backend.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_TIMEOUT

    system_prompt = """你是護理排班系統的約束解析器。使用者輸入自然語言描述的排班規則，你要判斷它屬於哪種類型並提取參數。

支援的規則類型：
- max_monthly_night：整個排班期間每人夜班上限（params: {"value": N}）
  例：「每人每月夜班不超過10次」→ {"key":"max_monthly_night","params":{"value":10}}

如果無法識別為以上類型，回傳 key="unknown"，recognized=false。

回傳格式（JSON）：
{
  "key": "max_monthly_night" 或 "unknown",
  "label": "簡短的規則名稱（繁體中文）",
  "params": {},
  "note": "原始輸入文字",
  "recognized": true 或 false
}
僅回傳 JSON，不加其他說明。"""

    client = genai.Client(api_key=GEMINI_API_KEY)
    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=body.text,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                http_options=genai_types.HttpOptions(timeout=LLM_TIMEOUT * 1000),
            ),
        )
        import json
        parsed = json.loads(response.text)
        return ConstraintParseResponse(
            key=parsed.get("key", "unknown"),
            label=parsed.get("label", body.text[:30]),
            params=parsed.get("params", {}),
            note=body.text,
            recognized=parsed.get("recognized", False),
        )
    except Exception:
        return ConstraintParseResponse(
            key="unknown",
            label=body.text[:30],
            params={},
            note=body.text,
            recognized=False,
        )
```

- [ ] **Step 9：Commit**

```bash
git add backend/main.py
git commit -m "feat: 新增 constraints REST API 端點（GET/PATCH/POST/DELETE/parse）"
```

---

## Task 6：Tests — constraint API

**Files:**
- Create: `tests/test_constraints.py`

- [ ] **Step 1：建立測試檔**

```python
# tests/test_constraints.py
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.database import init_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db():
    """每個測試前重置 DB（含重新 seed constraints）"""
    init_db()
    yield


def test_get_constraints_returns_8_builtins():
    """GET /constraints 應回傳 8 條內建規則"""
    res = client.get("/constraints")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 8
    keys = [c["key"] for c in data]
    assert "shift_transition" in keys
    assert "min_staff" in keys
    assert "soft_weekly_off" in keys


def test_get_constraints_order():
    """mandatory 規則應排在最前面"""
    res = client.get("/constraints")
    data = res.json()
    assert data[0]["group_type"] == "mandatory"


def test_patch_constraint_enabled():
    """PATCH /constraints/{id} 可更新 enabled"""
    res = client.get("/constraints")
    c = next(c for c in res.json() if c["key"] == "max_consecutive_work")
    patch_res = client.patch(f"/constraints/{c['id']}", json={"enabled": False})
    assert patch_res.status_code == 200
    assert patch_res.json()["enabled"] is False


def test_patch_constraint_params():
    """PATCH /constraints/{id} 可更新 params"""
    res = client.get("/constraints")
    c = next(c for c in res.json() if c["key"] == "max_weekly_night")
    patch_res = client.patch(f"/constraints/{c['id']}", json={"params": {"value": 3}})
    assert patch_res.status_code == 200
    assert patch_res.json()["params"]["value"] == 3


def test_patch_nonexistent_constraint_returns_404():
    """PATCH 不存在的 id 應回傳 404"""
    res = client.patch("/constraints/9999", json={"enabled": False})
    assert res.status_code == 404


def test_post_constraint_creates_custom():
    """POST /constraints 應新增自訂規則（is_builtin=False, enabled=False）"""
    body = {"key": "max_monthly_night", "label": "整期夜班上限", "params": {"value": 8}}
    res = client.post("/constraints", json=body)
    assert res.status_code == 201
    data = res.json()
    assert data["key"] == "max_monthly_night"
    assert data["is_builtin"] is False
    assert data["enabled"] is False


def test_delete_custom_constraint():
    """DELETE /constraints/{id} 可刪除自訂規則"""
    body = {"key": "max_monthly_night_2", "label": "測試規則", "params": {"value": 5}}
    create_res = client.post("/constraints", json=body)
    new_id = create_res.json()["id"]
    del_res = client.delete(f"/constraints/{new_id}")
    assert del_res.status_code == 204
    # 確認已刪除
    all_res = client.get("/constraints")
    ids = [c["id"] for c in all_res.json()]
    assert new_id not in ids


def test_delete_builtin_constraint_returns_403():
    """DELETE 內建規則應回傳 403"""
    res = client.get("/constraints")
    builtin = next(c for c in res.json() if c["is_builtin"])
    del_res = client.delete(f"/constraints/{builtin['id']}")
    assert del_res.status_code == 403


def test_solve_uses_constraints_from_db():
    """開始排班後應使用 DB 中的規則（停用 min_staff 後仍可解）"""
    res = client.get("/constraints")
    c = next(c for c in res.json() if c["key"] == "min_staff")
    client.patch(f"/constraints/{c['id']}", json={"enabled": False})
    solve_res = client.post("/solve", params={"period": "2026-03-02_2026-03-08"})
    assert solve_res.status_code == 200
    assert solve_res.json()["status"] in ("optimal", "feasible")
```

- [ ] **Step 2：執行測試確認全部通過**

```bash
uv run pytest tests/test_constraints.py -v
```

預期：9 個測試全部 PASS

- [ ] **Step 3：執行全部測試確認無迴歸**

```bash
uv run pytest -v
```

預期：全部 PASS

- [ ] **Step 4：Commit**

```bash
git add tests/test_constraints.py
git commit -m "test: 新增 constraints API 測試"
```

---

## Task 7：Frontend HTML — 規則約束面板

**Files:**
- Modify: `frontend/schedule.html`

- [ ] **Step 1：在 `<section>` 偏好與備註之前插入規則約束面板 HTML**

找到：
```html
  <!-- 偏好格子區 -->
  <section style="margin-bottom:16px">
    <h2 style="font-size:1rem;margin-bottom:8px">偏好與備註</h2>
```

在它之前插入：

```html
  <!-- 規則約束面板 -->
  <section style="margin-bottom:16px">
    <div id="constraint-panel" style="border:2px solid #adb5bd;border-radius:8px;overflow:hidden">
      <!-- 標題列（點擊摺疊） -->
      <div id="constraint-header"
           style="background:#e9ecef;padding:10px 14px;display:flex;align-items:center;justify-content:space-between;cursor:pointer;border-bottom:2px solid #adb5bd"
           onclick="toggleConstraintPanel()">
        <span style="font-weight:700;font-size:1rem;color:#212529">📋 規則約束</span>
        <span id="constraint-summary" style="font-size:0.82rem;color:#495057;font-weight:500">載入中… ▼</span>
      </div>
      <!-- 內容區（可摺疊） -->
      <div id="constraint-body" style="padding:14px 16px;background:#fff">
        <p style="color:#999;font-size:0.9rem">載入中…</p>
      </div>
    </div>
  </section>
```

- [ ] **Step 2：Commit**

```bash
git add frontend/schedule.html
git commit -m "feat: 在 schedule.html 加入規則約束面板 HTML 骨架"
```

---

## Task 8：Frontend JS — 面板渲染與互動邏輯

**Files:**
- Modify: `frontend/app.js`

- [ ] **Step 1：在 `app.js` 末尾加入規則約束面板的所有 JS 函式**

```javascript
// ========== 規則約束面板 ==========

let _constraintsCache = [];  // 快取，供修改比對用

/** 頁面載入時呼叫：取得規則並渲染面板 */
async function loadConstraints() {
  const res = await fetch('/constraints');
  _constraintsCache = await res.json();
  renderConstraintPanel(_constraintsCache);
}

/** 摺疊/展開面板 */
function toggleConstraintPanel() {
  const body = document.getElementById('constraint-body');
  const arrow = document.getElementById('constraint-summary');
  if (body.style.display === 'none') {
    body.style.display = '';
    arrow.textContent = arrow.textContent.replace('▶', '▼');
  } else {
    body.style.display = 'none';
    arrow.textContent = arrow.textContent.replace('▼', '▶');
  }
}

/** 渲染整個規則面板 */
function renderConstraintPanel(constraints) {
  const body = document.getElementById('constraint-body');
  const summary = document.getElementById('constraint-summary');

  const builtin = constraints.filter(c => c.is_builtin);
  const custom  = constraints.filter(c => !c.is_builtin);
  summary.textContent = `共 ${constraints.length} 條（${builtin.length} 內建 / ${custom.length} 自訂） ▼`;

  const groups = [
    { type: 'mandatory', icon: '🔒', title: '強制規則（不可停用）' },
    { type: 'adjustable', icon: '⚙️', title: '可調整規則（含預設值）' },
    { type: 'soft',       icon: '💡', title: '鼓勵性規則（軟約束）' },
    { type: 'custom',     icon: '✏️', title: '自訂規則' },
  ];

  let html = '';
  for (const g of groups) {
    const items = constraints.filter(c => c.group_type === g.type);
    if (g.type !== 'custom' && items.length === 0) continue;

    html += `<div style="font-size:0.78rem;font-weight:700;color:#495057;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:10px;border-left:3px solid #495057;padding-left:8px">${g.icon} ${g.title}</div>`;
    html += `<div style="display:flex;flex-direction:column;gap:8px;margin-bottom:16px">`;

    if (g.type === 'custom' && items.length === 0) {
      html += `<div style="color:#868e96;font-size:0.85rem;padding:8px 12px;background:#f8f9fa;border-radius:6px;border:1px dashed #ced4da">尚無自訂規則</div>`;
    } else {
      for (const c of items) {
        html += renderConstraintRow(c);
      }
    }
    html += `</div>`;
  }

  // 新增按鈕列
  html += `
    <div style="display:flex;gap:10px;margin-top:4px">
      <button onclick="showAddConstraintForm()" style="font-size:0.85rem;padding:7px 16px;border:2px solid #495057;border-radius:6px;background:white;cursor:pointer;color:#212529;font-weight:600">＋ 結構化新增</button>
      <button onclick="showAiParseForm()" style="font-size:0.85rem;padding:7px 16px;border:2px solid #1971c2;border-radius:6px;background:white;cursor:pointer;color:#1971c2;font-weight:600">✨ AI 解析新增</button>
    </div>
    <div id="add-constraint-form" style="display:none;margin-top:12px"></div>
  `;

  body.innerHTML = html;
}

/** 渲染單條規則列 */
function renderConstraintRow(c) {
  const isMandatory = c.group_type === 'mandatory';
  const isModified = !isMandatory && JSON.stringify(c.params) !== JSON.stringify(c.default_params);
  const isDisabled = !c.enabled;

  const borderStyle = isModified
    ? 'border:2px solid #e8590c;background:#fff4e6'
    : 'border:1px solid #ced4da;background:#f8f9fa';

  const rowStyle = isDisabled
    ? 'border:1px solid #ced4da;background:#f1f3f5'
    : borderStyle;

  const textStyle = isDisabled ? 'text-decoration:line-through;color:#495057' : 'color:#212529';

  let label = buildConstraintLabel(c);
  if (isDisabled) label = `<span style="${textStyle};font-weight:500">${label}</span>`;
  else label = `<span style="color:#212529;font-weight:500">${label}</span>`;

  let warningBadge = '';
  if (isModified) {
    const defaultStr = formatDefaultParams(c);
    warningBadge = `<span style="color:#c92a2a;font-size:0.82rem;font-weight:700;white-space:nowrap">⚠️ 已修改（預設：${defaultStr}）</span>
                    <button onclick="revertConstraint(${c.id})" style="font-size:0.78rem;color:#1971c2;border:1px solid #1971c2;border-radius:4px;cursor:pointer;padding:2px 8px;font-weight:600;background:white;white-space:nowrap">還原</button>`;
  }

  let statusBadge = '';
  if (!c.is_builtin) {
    statusBadge = c.enabled
      ? `<span style="font-size:0.78rem;color:#2b8a3e;background:#d3f9d8;padding:3px 9px;border-radius:4px;font-weight:700;border:1px solid #8ce99a">● 啟用</span>`
      : `<span style="font-size:0.78rem;color:#495057;background:#dee2e6;padding:3px 9px;border-radius:4px;font-weight:700;border:1px solid #adb5bd">停用・備忘</span>`;
  }

  let deleteBtn = '';
  if (!c.is_builtin) {
    deleteBtn = `<button onclick="deleteConstraint(${c.id})" style="font-size:0.82rem;color:#c92a2a;background:none;border:1px solid #c92a2a;border-radius:4px;cursor:pointer;padding:2px 8px">刪除</button>`;
  }

  let mandatoryBadge = '';
  if (isMandatory) {
    mandatoryBadge = `<span style="font-size:0.75rem;color:#1864ab;background:#d0ebff;padding:3px 9px;border-radius:4px;font-weight:600;border:1px solid #74c0fc">勞基法 §34</span>
                      <span style="font-size:0.78rem;color:#495057;font-weight:600">🔒 強制</span>`;
  }

  const checkboxDisabled = isMandatory ? 'disabled' : '';
  const checkboxChecked  = c.enabled ? 'checked' : '';
  const onchange = isMandatory ? '' : `onchange="toggleConstraint(${c.id}, this.checked)"`;

  return `
    <div style="display:flex;align-items:center;gap:10px;padding:9px 12px;${rowStyle};border-radius:6px;font-size:0.88rem">
      <label style="display:flex;align-items:center;gap:6px;cursor:${isMandatory ? 'default' : 'pointer'}">
        <input type="checkbox" ${checkboxChecked} ${checkboxDisabled} ${onchange} style="width:16px;height:16px;accent-color:#1971c2">
      </label>
      <span style="flex:1">${label}</span>
      ${mandatoryBadge}
      ${warningBadge}
      ${statusBadge}
      ${deleteBtn}
    </div>`;
}

/** 根據規則的 key 建立可讀的標籤文字（含 inline input） */
function buildConstraintLabel(c) {
  const p = c.params;
  const id = c.id;
  const disabled = c.group_type === 'mandatory' ? 'disabled' : '';

  const inputStyle = `width:46px;text-align:center;border:2px solid #868e96;border-radius:4px;font-size:0.88rem;color:#212529;padding:2px`;
  const inp = (name, val) =>
    `<input type="number" value="${val}" min="0" max="99" ${disabled}
       style="${inputStyle}"
       onchange="updateConstraintParam(${id}, '${name}', this.value)">`;

  switch (c.key) {
    case 'shift_transition':
      return '換班間隔：夜班後不得接早班或午班；午班後不得接夜班';
    case 'max_consecutive_work':
      return `連續工作上限 ≤ ${inp('value', p.value)} 天（滑動視窗）`;
    case 'max_consecutive_night':
      return `連續夜班上限 ≤ ${inp('value', p.value)} 天（滑動視窗）`;
    case 'max_consecutive_off':
      return `連續休假上限 ≤ ${inp('value', p.value)} 天（任意3天內）`;
    case 'min_weekly_off':
      return `每7天區塊至少休假 ≥ ${inp('value', p.value)} 天`;
    case 'max_weekly_night':
      return `每7天區塊夜班上限 ≤ ${inp('value', p.value)} 天`;
    case 'min_staff': {
      const mBorder = JSON.stringify(p) !== JSON.stringify(c.default_params) && p.morning !== c.default_params.morning
        ? '2px solid #e8590c' : '2px solid #868e96';
      const aBorder = p.afternoon !== c.default_params.afternoon ? '2px solid #e8590c' : '2px solid #868e96';
      const nBorder = p.night !== c.default_params.night ? '2px solid #e8590c' : '2px solid #868e96';
      return `每班最低人力：早班 ≥ <input type="number" value="${p.morning}" min="0" max="12" ${disabled} style="width:46px;text-align:center;border:${mBorder};border-radius:4px;font-size:0.88rem;color:#212529;padding:2px" onchange="updateConstraintParam(${id}, 'morning', this.value)">
              &nbsp;午班 ≥ <input type="number" value="${p.afternoon}" min="0" max="12" ${disabled} style="width:46px;text-align:center;border:${aBorder};border-radius:4px;font-size:0.88rem;color:#212529;padding:2px" onchange="updateConstraintParam(${id}, 'afternoon', this.value)">
              &nbsp;夜班 ≥ <input type="number" value="${p.night}" min="0" max="12" ${disabled} style="width:46px;text-align:center;border:${nBorder};border-radius:4px;font-size:0.88rem;color:#212529;padding:2px" onchange="updateConstraintParam(${id}, 'night', this.value)"> 人`;
    }
    case 'soft_weekly_off':
      return `每7天區塊建議休假 ≥ ${inp('target', p.target)} 天（未達到加 ${inp('penalty', p.penalty)} 懲罰分）`;
    case 'max_monthly_night':
      return `整期每人夜班上限 ≤ ${inp('value', p.value)} 次`;
    default:
      return `${c.label}（${JSON.stringify(p)}）`;
  }
}

/** 格式化預設值供 ⚠️ 警告顯示 */
function formatDefaultParams(c) {
  const d = c.default_params;
  switch (c.key) {
    case 'min_staff': return `早${d.morning}/午${d.afternoon}/夜${d.night}`;
    case 'soft_weekly_off': return `目標${d.target}天/懲罰${d.penalty}分`;
    default: return String(d.value);
  }
}

/** 修改單一 param 後立即存回 DB */
async function updateConstraintParam(constraintId, paramName, rawValue) {
  const value = Number(rawValue);
  const c = _constraintsCache.find(x => x.id === constraintId);
  if (!c) return;
  const newParams = { ...c.params, [paramName]: value };
  const res = await fetch(`/constraints/${constraintId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ params: newParams }),
  });
  if (!res.ok) { alert('儲存失敗'); return; }
  const updated = await res.json();
  const idx = _constraintsCache.findIndex(x => x.id === constraintId);
  _constraintsCache[idx] = updated;
  renderConstraintPanel(_constraintsCache);
}

/** 啟用/停用規則 */
async function toggleConstraint(constraintId, enabled) {
  const res = await fetch(`/constraints/${constraintId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
  if (!res.ok) { alert('更新失敗'); return; }
  const updated = await res.json();
  const idx = _constraintsCache.findIndex(x => x.id === constraintId);
  _constraintsCache[idx] = updated;
  renderConstraintPanel(_constraintsCache);
}

/** 還原為預設值 */
async function revertConstraint(constraintId) {
  const c = _constraintsCache.find(x => x.id === constraintId);
  if (!c) return;
  const res = await fetch(`/constraints/${constraintId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ params: c.default_params }),
  });
  if (!res.ok) { alert('還原失敗'); return; }
  const updated = await res.json();
  const idx = _constraintsCache.findIndex(x => x.id === constraintId);
  _constraintsCache[idx] = updated;
  renderConstraintPanel(_constraintsCache);
}

/** 刪除自訂規則 */
async function deleteConstraint(constraintId) {
  if (!confirm('確定要刪除此規則？')) return;
  const res = await fetch(`/constraints/${constraintId}`, { method: 'DELETE' });
  if (res.status === 204) {
    _constraintsCache = _constraintsCache.filter(x => x.id !== constraintId);
    renderConstraintPanel(_constraintsCache);
  } else {
    alert('刪除失敗');
  }
}

/** 顯示結構化新增表單 */
function showAddConstraintForm() {
  const formDiv = document.getElementById('add-constraint-form');
  formDiv.style.display = 'block';
  formDiv.innerHTML = `
    <div style="border:2px solid #adb5bd;border-radius:8px;padding:12px 14px;background:#f8f9fa">
      <div style="font-weight:700;margin-bottom:10px;color:#212529">新增自訂規則</div>
      <label style="font-size:0.88rem;color:#212529">規則類型：
        <select id="new-constraint-key" style="margin-left:6px;border:2px solid #868e96;border-radius:4px;padding:3px 8px;font-size:0.88rem">
          <option value="max_monthly_night">整期每人夜班上限</option>
        </select>
      </label>
      <span style="font-size:0.88rem;color:#212529;margin-left:12px">數值：
        <input type="number" id="new-constraint-value" value="10" min="1" max="99"
          style="width:52px;text-align:center;border:2px solid #868e96;border-radius:4px;font-size:0.88rem;padding:2px">
      </span>
      <span style="font-size:0.88rem;color:#868e96;margin-left:6px">次</span>
      <div style="margin-top:10px;display:flex;gap:8px">
        <button onclick="submitAddConstraint()" style="font-size:0.85rem;padding:6px 16px;border:2px solid #2b8a3e;border-radius:6px;background:#2b8a3e;cursor:pointer;color:white;font-weight:600">新增</button>
        <button onclick="document.getElementById('add-constraint-form').style.display='none'" style="font-size:0.85rem;padding:6px 16px;border:2px solid #adb5bd;border-radius:6px;background:white;cursor:pointer;color:#495057;font-weight:600">取消</button>
      </div>
    </div>`;
}

async function submitAddConstraint() {
  const key   = document.getElementById('new-constraint-key').value;
  const value = Number(document.getElementById('new-constraint-value').value);
  const labels = { max_monthly_night: '整期每人夜班上限' };
  const body = { key, label: labels[key] || key, params: { value } };
  const res = await fetch('/constraints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) { alert('新增失敗'); return; }
  const newC = await res.json();
  _constraintsCache.push(newC);
  document.getElementById('add-constraint-form').style.display = 'none';
  renderConstraintPanel(_constraintsCache);
}

/** 顯示 AI 解析表單 */
function showAiParseForm() {
  const formDiv = document.getElementById('add-constraint-form');
  formDiv.style.display = 'block';
  formDiv.innerHTML = `
    <div style="border:2px solid #1971c2;border-radius:8px;padding:12px 14px;background:#f8f9fa">
      <div style="font-weight:700;margin-bottom:10px;color:#212529">✨ AI 解析新增規則</div>
      <label style="font-size:0.88rem;color:#212529;display:block">描述你的規則：
        <input type="text" id="ai-parse-input" placeholder="例：每人每月夜班不超過10次"
          style="width:100%;margin-top:6px;border:2px solid #868e96;border-radius:4px;font-size:0.88rem;padding:6px;box-sizing:border-box">
      </label>
      <div id="ai-parse-result" style="margin-top:10px"></div>
      <div style="margin-top:10px;display:flex;gap:8px">
        <button onclick="submitAiParse()" style="font-size:0.85rem;padding:6px 16px;border:2px solid #1971c2;border-radius:6px;background:#1971c2;cursor:pointer;color:white;font-weight:600">解析</button>
        <button onclick="document.getElementById('add-constraint-form').style.display='none'" style="font-size:0.85rem;padding:6px 16px;border:2px solid #adb5bd;border-radius:6px;background:white;cursor:pointer;color:#495057;font-weight:600">取消</button>
      </div>
    </div>`;
}

async function submitAiParse() {
  const text = document.getElementById('ai-parse-input').value.trim();
  if (!text) return;
  const resultDiv = document.getElementById('ai-parse-result');
  resultDiv.innerHTML = '<span style="color:#868e96;font-size:0.88rem">解析中…</span>';

  const res = await fetch('/constraints/parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  const parsed = await res.json();

  if (!parsed.recognized) {
    resultDiv.innerHTML = `
      <div style="padding:10px;background:#fff4e6;border:1px solid #ffd43b;border-radius:6px;font-size:0.88rem">
        ⚠️ 無法識別為已支援的規則類型，將儲存為<strong>僅備忘</strong>（不影響排班）。<br>
        <button onclick="confirmAddMemoConstraint('${text.replace(/'/g, "\\'")}')" style="margin-top:8px;font-size:0.82rem;padding:4px 12px;border:2px solid #868e96;border-radius:4px;cursor:pointer;background:white">儲存為備忘</button>
      </div>`;
  } else {
    resultDiv.innerHTML = `
      <div style="padding:10px;background:#d3f9d8;border:1px solid #8ce99a;border-radius:6px;font-size:0.88rem">
        ✅ 識別成功：<strong>${parsed.label}</strong>（${JSON.stringify(parsed.params)}）<br>
        <button onclick="confirmAddParsedConstraint()" style="margin-top:8px;font-size:0.82rem;padding:4px 12px;border:2px solid #2b8a3e;border-radius:4px;cursor:pointer;background:#2b8a3e;color:white;font-weight:600">確認新增</button>
      </div>`;
    resultDiv._parsed = parsed;
  }
}

async function confirmAddParsedConstraint() {
  const resultDiv = document.getElementById('ai-parse-result');
  const parsed = resultDiv._parsed;
  if (!parsed) return;
  const body = { key: parsed.key, label: parsed.label, params: parsed.params, note: parsed.note };
  const res = await fetch('/constraints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) { alert('新增失敗'); return; }
  const newC = await res.json();
  _constraintsCache.push(newC);
  document.getElementById('add-constraint-form').style.display = 'none';
  renderConstraintPanel(_constraintsCache);
}

async function confirmAddMemoConstraint(text) {
  const body = { key: `memo_${Date.now()}`, label: text.slice(0, 30), params: {}, note: text };
  const res = await fetch('/constraints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) { alert('新增失敗'); return; }
  const newC = await res.json();
  _constraintsCache.push(newC);
  document.getElementById('add-constraint-form').style.display = 'none';
  renderConstraintPanel(_constraintsCache);
}
```

- [ ] **Step 2：在頁面初始化時呼叫 `loadConstraints()`**

在 `app.js` 中找到 `window.onload` 或頁面初始化的地方（如 `loadSchedule()`、`loadPreferenceGrid()` 等被呼叫的位置）。

在 `app.js` 最末尾加入（或加入現有的初始化區塊中）：

```javascript
// 頁面載入時初始化規則約束面板
document.addEventListener('DOMContentLoaded', () => {
  loadConstraints();
});
```

- [ ] **Step 3：確認伺服器運作正常、面板可見**

```bash
uv run uvicorn backend.main:app --reload
```

開啟 http://127.0.0.1:8000/schedule-page，確認：
1. 頁面最上方出現「📋 規則約束」面板
2. 顯示 8 條內建規則，分三組
3. 點擊數值可修改，修改後出現 ⚠️ 警告與「還原」按鈕
4. Checkbox 可啟用/停用（強制規則 checkbox 反灰）
5. 「＋ 結構化新增」與「✨ AI 解析新增」按鈕可點擊並展開表單

- [ ] **Step 4：Commit**

```bash
git add frontend/app.js frontend/schedule.html
git commit -m "feat: 規則約束面板前端渲染與互動邏輯"
```

---

## Task 9：合併與收尾

- [ ] **Step 1：執行全部測試，確認無迴歸**

```bash
uv run pytest -v
```

預期：全部 PASS

- [ ] **Step 2：合併分支**

```bash
git checkout main
git merge feat/constraint-panel
git branch -d feat/constraint-panel
```

- [ ] **Step 3：最終驗收**

啟動伺服器：
```bash
uv run uvicorn backend.main:app --reload
```

手動驗收清單：
- [ ] 規則面板在最上方，可摺疊
- [ ] 8 條內建規則正確顯示，分組正確
- [ ] 修改數值後出現 ⚠️ 提示，「還原」可回到預設值
- [ ] 停用規則後，checkbox 取消勾選，文字出現刪除線
- [ ] 「開始排班」後，排班結果確實遵守 DB 中的規則
- [ ] 新增自訂規則（結構化），出現在自訂規則區
- [ ] AI 解析新增，成功識別後可確認儲存
- [ ] 刪除自訂規則，列表更新

---

## 自我審閱

**Spec coverage 檢查：**
- ✅ 查看約束 → Task 1 + Task 5 GET /constraints + Task 7/8
- ✅ 調整數值 + ⚠️ 警告 → Task 8 `updateConstraintParam` + `renderConstraintRow`
- ✅ 新增自訂規則（結構化 + AI）→ Task 8 `showAddConstraintForm` / `showAiParseForm`
- ✅ 啟用/停用 → Task 8 `toggleConstraint`
- ✅ DB 驅動 solver → Task 3 + Task 5 /solve 更新
- ✅ mandatory 規則不可停用 → Task 8 renderConstraintRow + checkbox disabled
- ✅ 無障礙對比度 → Task 7/8 全部使用 #212529 深色文字
- ✅ 自訂規則預設停用 → Task 1 create_constraint enabled=0
- ✅ 內建規則不可刪除 → Task 1 delete_constraint + Task 5 DELETE 403
