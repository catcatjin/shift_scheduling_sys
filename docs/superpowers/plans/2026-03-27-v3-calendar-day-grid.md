# v3：Calendar-Day 精度 + 偏好格子編輯器 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 將偏好的 `day` 欄位從 weekday index 改為 calendar day index，並在護理長排班頁新增偏好格子編輯器。

**Architecture:** Solver 移除 weekday 映射、直接使用 calendar day index；Parser prompt 改為輸出具體天數索引；前端護理師輸入頁日曆顯示完整 N 天，護理長排班頁上方顯示可編輯偏好格子。

**Tech Stack:** FastAPI, OR-Tools CP-SAT, SQLite, 純 HTML/JS（無框架）

---

## 檔案異動總覽

| 檔案 | 異動類型 | 說明 |
|------|----------|------|
| `backend/solver.py` | 修改 | 移除 `weekday_to_calendar_days()`，day 直接用作 calendar index |
| `backend/parser.py` | 修改 | System prompt 改為 calendar day index；period context 加入完整日期對照 |
| `backend/demo_data.py` | 修改 | weekday-based day 值改為具體 calendar day indices |
| `backend/database.py` | 修改 | 新增 `get_all_preferences()`、`clear_period()` |
| `backend/main.py` | 修改 | 新增 `GET /preferences`、`POST /clear` 端點 |
| `frontend/index.html` | 修改 | 移除固定 weekday 標題，日曆改由 JS 動態產生 |
| `frontend/schedule.html` | 修改 | 加入偏好格子區域、清除按鈕 |
| `frontend/app.js` | 修改 | renderCalendar 改為 N 天；新增偏好格子、彈出選單、清除功能 |
| `tests/test_solver.py` | 修改 | 偏好測試改用 calendar day index |
| `tests/test_api.py` | 修改 | 新增 GET /preferences、POST /clear 測試 |

---

## 重要背景：2026-03-01 的 calendar day 對照

Period 2026-03-01（週日）起算，各 weekday 對應的 calendar day indices：

| 星期 | Calendar day indices（0-based） |
|------|--------------------------------|
| 週一 | 1, 8, 15, 22, 29 |
| 週二 | 2, 9, 16, 23, 30 |
| 週三 | 3, 10, 17, 24 |
| 週四 | 4, 11, 18, 25 |
| 週五 | 5, 12, 19, 26 |
| 週六 | 6, 13, 20, 27 |
| 週日 | 0, 7, 14, 21, 28 |

---

## Task 1：Solver 改用 calendar day index

**Files:**
- Modify: `backend/solver.py`（偏好處理區塊，約第 104-150 行）
- Modify: `tests/test_solver.py`

### 步驟

- [ ] **Step 1：更新 test_solver.py，新增 calendar day 相關測試**

在 `tests/test_solver.py` 最後新增：

```python
def test_calendar_day_hard_constraint():
    """calendar day index 硬約束：nurse_01 第 0 天整天不可 → 排休"""
    period = _period("2026-03-02", 7)  # day 0 = 3/2（週一）
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": 0, "shift": None, "type": "unavailable", "note": "3/2 不能上班"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    if result["status"] in ("optimal", "feasible"):
        nurse01 = next(e for e in result["schedule"] if e["employee_id"] == "nurse_01")
        assert nurse01["days"][0] == "O", "nurse_01 第 0 天應為休假"


def test_calendar_day_out_of_range_ignored():
    """超出 period 範圍的 day 值應自動忽略，不報錯"""
    period = _period("2026-03-02", 7)
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": 999, "shift": None, "type": "unavailable", "note": "超出範圍"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    assert result["status"] in ("optimal", "feasible"), "超出範圍的 day 不應導致錯誤"


def test_day_null_applies_to_all_days():
    """day: null 應套用至全部天數"""
    period = _period("2026-03-02", 7)
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": None, "shift": "N", "type": "unavailable", "note": "整週不排夜班"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    if result["status"] in ("optimal", "feasible"):
        nurse01 = next(e for e in result["schedule"] if e["employee_id"] == "nurse_01")
        assert all(d != "N" for d in nurse01["days"]), "nurse_01 整週不應有夜班"
```

- [ ] **Step 2：執行新測試，確認失敗（因為還沒改 solver）**

```bash
source .venv/bin/activate
python -m pytest tests/test_solver.py::test_calendar_day_hard_constraint tests/test_solver.py::test_calendar_day_out_of_range_ignored tests/test_solver.py::test_day_null_applies_to_all_days -v
```

預期：3 個測試通過（這些測試本來就相容，因為 day=0 在舊 solver 走 weekday_to_calendar_days 也有結果）。這步確認測試語意正確。

- [ ] **Step 3：修改 solver.py 移除 weekday_to_calendar_days**

找到 `backend/solver.py` 第 103-109 行（`def weekday_to_calendar_days` 函式），整段替換：

```python
    # 將偏好的 day（calendar day index，0-based）直接套用
    # day=None 代表整個 period 都套用
    def apply_days(day) -> list[int]:
        """回傳要套用的天數列表：指定 day 或全部天數"""
        if day is None:
            return list(range(num_days))
        if isinstance(day, int) and 0 <= day < num_days:
            return [day]
        return []  # 超出範圍，忽略
```

然後將偏好處理區塊中所有呼叫 `weekday_to_calendar_days(day)` 的地方改為 `apply_days(day)`：

```python
        # 軟約束
        for soft in pref.get("soft", []):
            shift_char = soft.get("shift")
            day = soft.get("day")
            weight = soft.get("weight", 1)
            if shift_char is None or shift_char not in SHIFT_NAMES:
                continue
            s = SHIFT_NAMES.index(shift_char)
            days_to_apply = apply_days(day)
            for d in days_to_apply:
                obj_terms.append(work[e, s, d] * (-weight))

        # 硬約束
        for hard in pref.get("hard", []):
            if hard.get("type") != "unavailable":
                continue
            day = hard.get("day")
            shift_char = hard.get("shift")
            days_to_apply = apply_days(day)
            for d in days_to_apply:
                if shift_char and shift_char in SHIFT_NAMES:
                    s = SHIFT_NAMES.index(shift_char)
                    model.add(work[e, s, d] == 0)
                else:
                    model.add(work[e, SHIFT_OFF, d] == 1)
```

- [ ] **Step 4：執行全部 solver 測試**

```bash
python -m pytest tests/test_solver.py -v
```

預期：全部通過（12 個測試）。

- [ ] **Step 5：Commit**

```bash
git add backend/solver.py tests/test_solver.py
git commit -m "feat: solver 改用 calendar day index，移除 weekday_to_calendar_days"
```

---

## Task 2：Parser 改為輸出 calendar day index

**Files:**
- Modify: `backend/parser.py`
- Modify: `tests/test_parser.py`

### 背景

Parser 的 system prompt 現在說 `day` 是 weekday index（0=週一...6=週日），需要改為 calendar day index（0=period 第1天）。

### 步驟

- [ ] **Step 1：更新 test_parser.py 中的斷言**

在 `tests/test_parser.py` 中，找到所有 `mock_call_llm` 的回傳值，確認它們使用 `day` 的測試語意是 calendar day。大多數測試用 `day: null` 或不含 day 的約束，無需修改。

若有測試預期 `day` 為 weekday（如 `day: 2` 代表週三），改為 calendar day 語意（任意合法整數即可）。

新增一個測試確認星期敘述列為 uncertain：

```python
def test_weekday_reference_returns_uncertain(monkeypatch):
    """星期敘述（週三）應列為 uncertain，請改用具體日期"""
    uncertain_result = {
        "hard": [],
        "soft": [],
        "uncertain": [{"raw": "週三不能上班", "reason": "請改用具體日期，例如「3月4日不能上班」"}],
    }
    monkeypatch.setattr("backend.parser._call_llm", lambda text, ctx: uncertain_result)
    result = parse_preference("nurse_01", "2026-03-01_2026-03-31", "週三不能上班")
    assert len(result["uncertain"]) > 0
    assert result["hard"] == []
```

- [ ] **Step 2：執行測試確認目前狀態**

```bash
python -m pytest tests/test_parser.py -v
```

- [ ] **Step 3：修改 `_period_to_date_context()` 加入完整日期對照**

```python
def _period_to_date_context(period: str) -> str:
    """將 period 字串展開為含完整 calendar day 索引的上下文"""
    from datetime import datetime, timedelta
    start_str, end_str = period.split("_")
    start = datetime.strptime(start_str, "%Y-%m-%d")
    end = datetime.strptime(end_str, "%Y-%m-%d")
    num_days = (end - start).days + 1
    weekday_names = ['週一', '週二', '週三', '週四', '週五', '週六', '週日']

    # 完整 calendar day 對照表
    day_table_lines = []
    for i in range(num_days):
        d = start + timedelta(days=i)
        wday = weekday_names[d.weekday()]
        day_table_lines.append(f"  day {i} = {d.strftime('%Y-%m-%d')}（{wday}）")
    day_table = "\n".join(day_table_lines)

    return (
        f"排班期間：{period}（共 {num_days} 天）\n"
        f"開始日期：{start.strftime('%Y年%m月%d日')}（{weekday_names[start.weekday()]}）\n"
        f"結束日期：{end.strftime('%Y年%m月%d日')}（{weekday_names[end.weekday()]}）\n"
        f"calendar day 索引對照（完整列表）：\n{day_table}"
    )
```

- [ ] **Step 4：修改 SYSTEM_PROMPT**

將 `SYSTEM_PROMPT` 替換為以下內容（注意：只回傳 JSON，移除 weekday 規則，加入 calendar day 規則）：

```python
SYSTEM_PROMPT = """你是護理排班助理，負責解析護理師的排班偏好。

班別代碼：M=早班、A=午班、N=夜班、O=休假
day 為 calendar day index（0=排班第1天、1=第2天，以此類推）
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
- 護理師說具體日期（如「3月5日」、「3/5」）→ 查對照表找對應的 day index
- 「整個排班期間」、「每天」→ day: null
- 護理師說「週三」、「週五」等星期敘述 → 列為 uncertain，reason 說明請改用具體日期
- 如「X號到Y號」代表連續多天，產生多個條目（每天一個）

範例 1
輸入：「3月5日不能上班，3月8日希望排早班」
（假設對照表：day 4 = 2026-03-05，day 7 = 2026-03-08）
輸出：{"hard": [{"day": 4, "shift": null, "type": "unavailable", "note": "3/5 不能上班"}], "soft": [{"day": 7, "shift": "M", "weight": 2, "note": "3/8 偏好早班"}], "uncertain": []}

範例 2
輸入：「週三不能上班」
輸出：{"hard": [], "soft": [], "uncertain": [{"raw": "週三不能上班", "reason": "請改用具體日期，例如「3月4日不能上班」"}]}

範例 3
輸入：「整個月盡量排早班」
輸出：{"hard": [], "soft": [{"day": null, "shift": "M", "weight": 2, "note": "整個期間偏好早班"}], "uncertain": []}

範例 4
輸入：「3月5日到3月7日請假」
（假設對照表：day 4 = 2026-03-05，day 5 = 2026-03-06，day 6 = 2026-03-07）
輸出：{"hard": [{"day": 4, "shift": null, "type": "unavailable", "note": "3/5 請假"}, {"day": 5, "shift": null, "type": "unavailable", "note": "3/6 請假"}, {"day": 6, "shift": null, "type": "unavailable", "note": "3/7 請假"}], "soft": [], "uncertain": []}"""
```

- [ ] **Step 5：執行 parser 測試**

```bash
python -m pytest tests/test_parser.py -v
```

預期：全部通過。

- [ ] **Step 6：Commit**

```bash
git add backend/parser.py tests/test_parser.py
git commit -m "feat: parser 改為輸出 calendar day index，星期敘述列為 uncertain"
```

---

## Task 3：更新 demo_data.py 為 calendar day index

**Files:**
- Modify: `backend/demo_data.py`

### 背景

`demo_data.py` 中的 `day` 值目前是 weekday index（0~6）。以 2026-03-01（週日）為 period 起始日，需展開為具體 calendar day indices。

### 步驟

- [ ] **Step 1：確認對照表（Period 2026-03-01 起算）**

| 星期 | Calendar days |
|------|--------------|
| 週日（day=6 舊） | 0, 7, 14, 21, 28 |
| 週五（day=4 舊，nurse_03 夜班不可） | 5, 12, 19, 26 |
| 週六（day=5 舊，nurse_07 整天不可） | 6, 13, 20, 27 |
| 週三（day=2 舊，nurse_09 整天不可） | 3, 10, 17, 24 |
| 週一（day=0 舊，nurse_11 夜班不可） | 1, 8, 15, 22, 29 |
| 週二（day=1 舊，nurse_11 夜班不可） | 2, 9, 16, 23, 30 |
| 週六（day=5 舊，nurse_04 軟偏好休） | 6, 13, 20, 27 |

- [ ] **Step 2：修改 demo_data.py**

將 `DEMO_PREFERENCES` 中的 hard/soft 改為展開後的 calendar day 版本：

```python
DEMO_PREFERENCES = [
    {
        "employee_id": "nurse_01",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 3, "note": "整個期間偏好早班"}],
        "original_text": "整個月盡量排早班",
    },
    {
        "employee_id": "nurse_02",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 2, "note": "整個期間偏好早班"}],
        "original_text": "盡量排早班",
    },
    {
        "employee_id": "nurse_03",
        # 週五（3/6, 3/13, 3/20, 3/27）不排夜班
        "hard": [
            {"day": 5,  "shift": "N", "type": "unavailable", "note": "3/6 不排夜班"},
            {"day": 12, "shift": "N", "type": "unavailable", "note": "3/13 不排夜班"},
            {"day": 19, "shift": "N", "type": "unavailable", "note": "3/20 不排夜班"},
            {"day": 26, "shift": "N", "type": "unavailable", "note": "3/27 不排夜班"},
        ],
        "soft": [],
        "original_text": "週五不排夜班",
    },
    {
        "employee_id": "nurse_04",
        # 週六（3/7, 3/14, 3/21, 3/28）軟偏好休假
        "hard": [],
        "soft": [
            {"day": 6,  "shift": "O", "weight": 2, "note": "3/7 偏好休假"},
            {"day": 13, "shift": "O", "weight": 2, "note": "3/14 偏好休假"},
            {"day": 20, "shift": "O", "weight": 2, "note": "3/21 偏好休假"},
            {"day": 27, "shift": "O", "weight": 2, "note": "3/28 偏好休假"},
        ],
        "original_text": "週六希望休假",
    },
    {
        "employee_id": "nurse_05",
        "hard": [],
        "soft": [{"day": None, "shift": "A", "weight": 2, "note": "整個期間偏好午班"}],
        "original_text": "盡量排午班",
    },
    {
        "employee_id": "nurse_06",
        "hard": [],
        "soft": [{"day": None, "shift": "N", "weight": 3, "note": "整個期間偏好夜班"}],
        "original_text": "喜歡排夜班",
    },
    {
        "employee_id": "nurse_07",
        # 週六（3/7, 3/14, 3/21, 3/28）+ 週日（3/1, 3/8, 3/15, 3/22, 3/29）整天不可
        "hard": [
            {"day": 0,  "shift": None, "type": "unavailable", "note": "3/1 週日不上班"},
            {"day": 6,  "shift": None, "type": "unavailable", "note": "3/7 週六不上班"},
            {"day": 7,  "shift": None, "type": "unavailable", "note": "3/8 週日不上班"},
            {"day": 13, "shift": None, "type": "unavailable", "note": "3/14 週六不上班"},
            {"day": 14, "shift": None, "type": "unavailable", "note": "3/15 週日不上班"},
            {"day": 20, "shift": None, "type": "unavailable", "note": "3/21 週六不上班"},
            {"day": 21, "shift": None, "type": "unavailable", "note": "3/22 週日不上班"},
            {"day": 27, "shift": None, "type": "unavailable", "note": "3/28 週六不上班"},
            {"day": 28, "shift": None, "type": "unavailable", "note": "3/29 週日不上班"},
        ],
        "soft": [],
        "original_text": "週末不上班",
    },
    {
        "employee_id": "nurse_08",
        "hard": [],
        "soft": [{"day": None, "shift": "N", "weight": 2, "note": "整個期間偏好夜班"}],
        "original_text": "喜歡排夜班",
    },
    {
        "employee_id": "nurse_09",
        # 週三（3/4, 3/11, 3/18, 3/25）整天不可
        "hard": [
            {"day": 3,  "shift": None, "type": "unavailable", "note": "3/4 週三不上班"},
            {"day": 10, "shift": None, "type": "unavailable", "note": "3/11 週三不上班"},
            {"day": 17, "shift": None, "type": "unavailable", "note": "3/18 週三不上班"},
            {"day": 24, "shift": None, "type": "unavailable", "note": "3/25 週三不上班"},
        ],
        "soft": [],
        "original_text": "週三不上班",
    },
    {
        "employee_id": "nurse_10",
        "hard": [],
        "soft": [{"day": None, "shift": "A", "weight": 2, "note": "整個期間偏好午班"}],
        "original_text": "盡量排午班",
    },
    {
        "employee_id": "nurse_11",
        # 週一（3/2, 3/9, 3/16, 3/23, 3/30）+ 週二（3/3, 3/10, 3/17, 3/24, 3/31）不排夜班
        "hard": [
            {"day": 1,  "shift": "N", "type": "unavailable", "note": "3/2 週一不排夜班"},
            {"day": 2,  "shift": "N", "type": "unavailable", "note": "3/3 週二不排夜班"},
            {"day": 8,  "shift": "N", "type": "unavailable", "note": "3/9 週一不排夜班"},
            {"day": 9,  "shift": "N", "type": "unavailable", "note": "3/10 週二不排夜班"},
            {"day": 15, "shift": "N", "type": "unavailable", "note": "3/16 週一不排夜班"},
            {"day": 16, "shift": "N", "type": "unavailable", "note": "3/17 週二不排夜班"},
            {"day": 22, "shift": "N", "type": "unavailable", "note": "3/23 週一不排夜班"},
            {"day": 23, "shift": "N", "type": "unavailable", "note": "3/24 週二不排夜班"},
            {"day": 29, "shift": "N", "type": "unavailable", "note": "3/30 週一不排夜班"},
            {"day": 30, "shift": "N", "type": "unavailable", "note": "3/31 週二不排夜班"},
        ],
        "soft": [],
        "original_text": "週一週二不排夜班",
    },
    {
        "employee_id": "nurse_12",
        "hard": [],
        "soft": [],
        "original_text": "",
    },
]
```

- [ ] **Step 3：執行完整測試確認無破壞**

```bash
python -m pytest tests/ -v
```

預期：全部通過。

- [ ] **Step 4：Commit**

```bash
git add backend/demo_data.py
git commit -m "feat: demo_data.py 改用 calendar day index（展開 weekday 至具體日期）"
```

---

## Task 4：新增 DB 函式與 API 端點

**Files:**
- Modify: `backend/database.py`
- Modify: `backend/main.py`
- Modify: `tests/test_api.py`

### 步驟

- [ ] **Step 1：在 test_api.py 新增測試**

```python
def test_get_preferences_returns_all_employees():
    """GET /preferences 應回傳所有 12 位護理師（含無偏好者）"""
    period = "2026-03-01_2026-03-31"
    resp = client.get(f"/preferences?period={period}")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 12
    ids = [e["employee_id"] for e in data]
    assert "nurse_01" in ids
    assert "nurse_12" in ids
    # 無偏好者 hard/soft 應為空陣列
    nurse12 = next(e for e in data if e["employee_id"] == "nurse_12")
    assert nurse12["hard"] == []
    assert nurse12["soft"] == []


def test_clear_removes_preferences_and_schedule():
    """POST /clear 應清除 preferences 和 schedules"""
    period = "2026-03-01_2026-03-31"
    # 先 seed 資料
    client.post(f"/seed-demo?period={period}")
    # 清除
    resp = client.post(f"/clear?period={period}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["cleared_preferences"] == 12
    # 確認偏好已清除
    prefs = client.get(f"/preferences?period={period}").json()
    assert all(len(e["hard"]) == 0 and len(e["soft"]) == 0 for e in prefs)
    # 確認班表已清除
    sched_resp = client.get(f"/schedule?period={period}")
    assert sched_resp.status_code == 404
```

- [ ] **Step 2：執行新測試確認失敗**

```bash
python -m pytest tests/test_api.py::test_get_preferences_returns_all_employees tests/test_api.py::test_clear_removes_preferences_and_schedule -v
```

預期：FAIL（端點不存在）

- [ ] **Step 3：在 database.py 新增函式**

在 `get_preferences()` 函式後新增：

```python
def get_all_preferences(period: str) -> list[dict]:
    """取得指定 period 所有有偏好記錄的護理師資料"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT employee_id, hard, soft, original_text FROM preferences WHERE period = ?",
            (period,)
        ).fetchall()
    return [dict(r) for r in rows]


def clear_period(period: str) -> dict:
    """清除指定 period 的所有偏好與班表"""
    with get_conn() as conn:
        pref_count = conn.execute(
            "DELETE FROM preferences WHERE period = ?", (period,)
        ).rowcount
        sched_count = conn.execute(
            "DELETE FROM schedules WHERE period = ?", (period,)
        ).rowcount
    return {"cleared_preferences": pref_count, "cleared_schedules": sched_count}
```

- [ ] **Step 4：在 main.py 新增端點**

在 import 行加入 `get_all_preferences, clear_period`：

```python
from backend.database import init_db, save_preference, get_preferences, get_all_preferences, save_schedule, get_schedule, clear_period
```

在 `/seed-demo` 端點後新增：

```python
@app.get("/preferences")
def get_all_prefs(period: str):
    """取得指定 period 所有護理師的偏好（含無偏好者）"""
    _validate_period(period)
    rows = get_all_preferences(period)
    pref_map = {r["employee_id"]: r for r in rows}
    result = []
    for emp_id in EMPLOYEES:
        if emp_id in pref_map:
            r = pref_map[emp_id]
            result.append({
                "employee_id": emp_id,
                "period": period,
                "hard": json.loads(r["hard"]),
                "soft": json.loads(r["soft"]),
                "original_text": r["original_text"],
            })
        else:
            result.append({
                "employee_id": emp_id,
                "period": period,
                "hard": [],
                "soft": [],
                "original_text": "",
            })
    return result


@app.post("/clear")
def clear_all_data(period: str):
    """清除指定 period 的所有偏好與班表"""
    _validate_period(period)
    counts = clear_period(period)
    return {"status": "ok", **counts}
```

- [ ] **Step 5：執行 API 測試**

```bash
python -m pytest tests/test_api.py -v
```

預期：全部通過（7 個測試）。

- [ ] **Step 6：Commit**

```bash
git add backend/database.py backend/main.py tests/test_api.py
git commit -m "feat: 新增 GET /preferences 與 POST /clear 端點"
```

---

## Task 5：前端 — 偏好輸入頁日曆改為 N 天

**Files:**
- Modify: `frontend/index.html`
- Modify: `frontend/app.js`

### 步驟

- [ ] **Step 1：修改 index.html 移除固定 weekday 標題**

將日曆區塊從：

```html
<div class="panel">
  <h2>日曆預覽（星期偏好）</h2>
  <div class="calendar" id="calendar">
    <div class="day-header">一</div>
    ...（7 個固定標題）
    <!-- 格子由 JS 動態產生 -->
  </div>
</div>
```

改為：

```html
<div class="panel">
  <h2>日曆預覽</h2>
  <div id="calendar-wrapper" style="overflow-x:auto;max-width:100%">
    <div id="calendar" style="display:flex;flex-wrap:wrap;gap:4px;min-width:max-content"></div>
  </div>
</div>
```

同時修改 `<textarea>` 的 placeholder，移除星期相關範例文字：

```html
<textarea id="text-input" placeholder="例：3月5日不能上班，3月8日希望排早班"></textarea>
```

- [ ] **Step 2：修改 app.js 的 renderCalendar 為 N 天版**

將舊的 `renderCalendar` 和 `applyConstraintsToCalendar` 函式替換為：

```javascript
// ---- 日曆渲染（偏好輸入頁，N 天版）----
function renderCalendar(hardDays, softMap) {
  // hardDays: array of calendar day indices with hard constraints
  // softMap: { dayIndex: shiftChar } for soft preferences
  const cal = document.getElementById('calendar');
  if (!cal) return;
  cal.innerHTML = '';

  const s = document.getElementById('start-date').value;
  const e = document.getElementById('end-date').value;
  if (!s || !e) return;

  const start = new Date(s + 'T00:00:00');
  const end   = new Date(e + 'T00:00:00');
  const numDays = Math.round((end - start) / 86400000) + 1;
  if (numDays <= 0) return;

  for (let d = 0; d < numDays; d++) {
    const date = new Date(start.getTime() + d * 86400000);
    const month = date.getMonth() + 1;
    const day   = date.getDate();
    const wday  = WEEKDAY_LABELS[date.getDay() === 0 ? 6 : date.getDay() - 1];

    const cell = document.createElement('div');
    cell.style.cssText = 'display:flex;flex-direction:column;align-items:center;width:40px;border:1px solid #ccc;border-radius:4px;padding:2px;font-size:0.75rem';

    const dateLabel = document.createElement('div');
    dateLabel.textContent = `${month}/${day}`;
    dateLabel.style.cssText = 'color:#555;font-size:0.7rem';

    const wdayLabel = document.createElement('div');
    wdayLabel.textContent = wday;
    wdayLabel.style.cssText = 'color:#888;font-size:0.65rem';

    const shiftCell = document.createElement('div');
    shiftCell.style.cssText = 'margin-top:2px;width:32px;text-align:center;border-radius:3px;padding:2px 0';

    if (hardDays.includes(d)) {
      shiftCell.className = 'day-cell shift-O';
      shiftCell.textContent = '✕';
      shiftCell.style.opacity = '0.5';
      shiftCell.title = '硬約束：不可上班';
    } else if (softMap && softMap[d]) {
      shiftCell.className = `day-cell shift-${softMap[d]}`;
      shiftCell.textContent = SHIFT_LABELS[softMap[d]];
    } else {
      shiftCell.className = 'day-cell shift-O';
      shiftCell.textContent = '-';
    }

    cell.appendChild(dateLabel);
    cell.appendChild(wdayLabel);
    cell.appendChild(shiftCell);
    cal.appendChild(cell);
  }
}

function applyConstraintsToCalendar(result) {
  const s = document.getElementById('start-date').value;
  const e = document.getElementById('end-date').value;
  if (!s || !e) return;
  const start = new Date(s + 'T00:00:00');
  const end   = new Date(e + 'T00:00:00');
  const numDays = Math.round((end - start) / 86400000) + 1;

  const hardDays = result.hard
    .filter(h => h.day !== null)
    .map(h => h.day);

  // day: null 的硬約束 → 所有天都是硬約束
  if (result.hard.some(h => h.day === null)) {
    for (let d = 0; d < numDays; d++) hardDays.push(d);
  }

  // 建立 softMap: dayIndex → shiftChar（最高 weight 優先）
  const softMap = {};
  result.soft.forEach(s => {
    if (!s.shift) return;
    const days = s.day !== null ? [s.day] : Array.from({length: numDays}, (_, i) => i);
    days.forEach(d => {
      if (hardDays.includes(d)) return;
      if (!softMap[d] || s.weight > (softMap[d].weight || 0)) {
        softMap[d] = s.shift;
      }
    });
  });

  renderCalendar(hardDays, softMap);
}
```

同時更新 `init()` 中的日曆初始化調用：

```javascript
// 原本：renderCalendar([]);
// 改為：
renderCalendar([], {});

// 切換員工時也更新：
renderCalendar([], {});
```

並在 start-date / end-date 變更時重新渲染：

```javascript
// 在 init() 中，sel.addEventListener 之後新增：
const dateInputs = ['start-date', 'end-date'];
dateInputs.forEach(id => {
  const el = document.getElementById(id);
  if (el) el.addEventListener('change', () => renderCalendar([], {}));
});
```

- [ ] **Step 3：驗證 JS 語法**

```bash
node --check frontend/app.js
```

預期：無錯誤輸出。

- [ ] **Step 4：瀏覽器確認（手動）**

啟動伺服器後開 `http://127.0.0.1:8000/`，確認：
- 日曆顯示 31 格（3/1 到 3/31）
- 每格有日期和星期標籤
- 改變日期範圍後日曆格數更新

- [ ] **Step 5：Commit**

```bash
git add frontend/index.html frontend/app.js
git commit -m "feat: 偏好輸入頁日曆改為 N 天 calendar day 顯示"
```

---

## Task 6：前端 — 護理長排班頁偏好格子

**Files:**
- Modify: `frontend/schedule.html`
- Modify: `frontend/app.js`

### 步驟

- [ ] **Step 1：修改 schedule.html 加入偏好格子區與清除按鈕**

將按鈕列改為：

```html
<div style="margin-bottom:12px;display:flex;align-items:center;flex-wrap:wrap;gap:8px">
  <label>開始日期：<input type="date" id="start-date" value="2026-03-01"></label>
  <label>結束日期：<input type="date" id="end-date" value="2026-03-31"></label>
  <button class="btn-primary" onclick="seedDemo()">載入示範資料</button>
  <button style="background:#dc2626;color:#fff;border:none;padding:6px 12px;border-radius:4px;cursor:pointer" onclick="clearAll()">清除所有資料</button>
  <button class="btn-success" onclick="triggerSolve()">開始排班</button>
  <button onclick="loadSchedule()">載入班表</button>
  <span id="status-badge" style="font-size:0.85rem"></span>
</div>
```

在 `<div id="schedule-table"></div>` 之前新增：

```html
<!-- 偏好格子區 -->
<div id="preference-section" style="margin-bottom:24px">
  <h2 style="margin:0 0 8px">護理師偏好</h2>
  <div id="preference-grid" style="overflow-x:auto"></div>
</div>

<!-- 彈出選單（隱藏，由 JS 控制） -->
<div id="cell-editor" style="display:none;position:fixed;z-index:100;background:#fff;border:1px solid #ccc;border-radius:6px;padding:12px;box-shadow:0 4px 12px rgba(0,0,0,0.15);min-width:200px">
  <div id="cell-editor-title" style="font-weight:bold;margin-bottom:8px"></div>
  <label style="display:block;margin-bottom:4px"><input type="radio" name="pref-type" value="none" checked> 無偏好</label>
  <label style="display:block;margin-bottom:4px"><input type="radio" name="pref-type" value="soft-M"> 偏好早班 強度
    <select id="weight-M"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
  </label>
  <label style="display:block;margin-bottom:4px"><input type="radio" name="pref-type" value="soft-A"> 偏好午班 強度
    <select id="weight-A"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
  </label>
  <label style="display:block;margin-bottom:4px"><input type="radio" name="pref-type" value="soft-N"> 偏好夜班 強度
    <select id="weight-N"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
  </label>
  <label style="display:block;margin-bottom:8px"><input type="radio" name="pref-type" value="hard"> 整天不可上班</label>
  <div style="display:flex;gap:8px">
    <button class="btn-primary" onclick="saveCellPref()">儲存</button>
    <button onclick="closeCellEditor()">取消</button>
  </div>
</div>
```

- [ ] **Step 2：在 app.js 新增偏好格子相關函式**

在 `loadSchedule` 函式前新增以下函式群（加在 `// ---- 班表頁 ----` 區塊前）：

```javascript
// ---- 護理長排班頁：偏好格子 ----

// 目前正在編輯的格子狀態
let _editingEmployee = null;
let _editingDay = null;
let _allPrefs = [];  // 快取最新的 preferences 陣列

async function loadPreferences() {
  const period = getPeriod();
  if (!period) return;
  try {
    const res = await fetch(`/preferences?period=${period}`);
    if (!res.ok) return;
    _allPrefs = await res.json();
    renderPreferenceGrid(_allPrefs, period);
  } catch (err) {
    console.error('loadPreferences error:', err);
  }
}

function renderPreferenceGrid(allPrefs, period) {
  const gridEl = document.getElementById('preference-grid');
  if (!gridEl) return;

  const [startStr, endStr] = period.split('_');
  const start = new Date(startStr + 'T00:00:00');
  const end   = new Date(endStr + 'T00:00:00');
  const numDays = Math.round((end - start) / 86400000) + 1;

  // 日期標題陣列
  const dateHeaders = [];
  for (let i = 0; i < numDays; i++) {
    const d = new Date(start.getTime() + i * 86400000);
    const month = d.getMonth() + 1;
    const day   = d.getDate();
    const wday  = WEEKDAY_LABELS[d.getDay() === 0 ? 6 : d.getDay() - 1];
    dateHeaders.push(`${month}/${day} ${wday}`);
  }

  const wrapper = document.createElement('div');
  wrapper.style.overflowX = 'auto';

  const tbl = document.createElement('table');
  tbl.style.cssText = 'border-collapse:collapse;white-space:nowrap;font-size:0.8rem';

  // 表頭
  const thead = tbl.createTHead();
  const headerRow = thead.insertRow();
  const thName = document.createElement('th');
  thName.textContent = '護理師';
  thName.style.cssText = 'padding:4px 8px;background:#f0f0f0;border:1px solid #ccc;position:sticky;left:0;z-index:2';
  headerRow.appendChild(thName);
  dateHeaders.forEach(label => {
    const th = document.createElement('th');
    th.textContent = label;
    th.style.cssText = 'padding:2px 4px;background:#f0f0f0;border:1px solid #ccc;min-width:44px;font-size:0.7rem';
    headerRow.appendChild(th);
  });

  // 資料列
  const tbody = tbl.createTBody();
  allPrefs.forEach(empPref => {
    const row = tbody.insertRow();
    const tdName = row.insertCell();
    tdName.textContent = empPref.employee_id;
    tdName.style.cssText = 'padding:2px 8px;border:1px solid #ccc;font-weight:bold;background:#fff;position:sticky;left:0;z-index:1';

    for (let d = 0; d < numDays; d++) {
      const cellInfo = _getDayCellInfo(empPref, d);
      const td = row.insertCell();
      td.textContent = cellInfo.label;
      td.style.cssText = `text-align:center;padding:2px 4px;border:1px solid #ccc;cursor:pointer;background:${cellInfo.bg}`;
      td.title = cellInfo.title;
      td.onclick = () => openCellEditor(empPref.employee_id, d, td);
    }
  });

  wrapper.appendChild(tbl);
  gridEl.innerHTML = '';
  gridEl.appendChild(wrapper);
}

function _getDayCellInfo(empPref, dayIndex) {
  // 找硬約束（優先）
  const hardEntry = empPref.hard.find(h =>
    (h.day === dayIndex || h.day === null) && h.type === 'unavailable' && !h.shift
  );
  if (hardEntry) return { label: '✕', bg: '#fee2e2', title: hardEntry.note || '整天不可上班' };

  // 找軟偏好（最高 weight）
  const softCandidates = empPref.soft.filter(s => s.day === dayIndex || s.day === null);
  if (softCandidates.length > 0) {
    const best = softCandidates.reduce((a, b) => (a.weight >= b.weight ? a : b));
    const weights = ['', '①', '②', '③', '④', '⑤'];
    const shiftLabel = SHIFT_LABELS[best.shift] || best.shift;
    const bgMap = { M: '#dcfce7', A: '#fef9c3', N: '#ede9fe', O: '#f3f4f6' };
    return {
      label: `${shiftLabel}${weights[best.weight] || ''}`,
      bg: bgMap[best.shift] || '#fff',
      title: best.note || '',
    };
  }

  return { label: '-', bg: '#fff', title: '無偏好' };
}

function openCellEditor(employeeId, dayIndex, cellEl) {
  _editingEmployee = employeeId;
  _editingDay = dayIndex;

  const editor = document.getElementById('cell-editor');
  const title = document.getElementById('cell-editor-title');

  const period = getPeriod();
  const [startStr] = period.split('_');
  const start = new Date(startStr + 'T00:00:00');
  const date = new Date(start.getTime() + dayIndex * 86400000);
  title.textContent = `${date.getMonth()+1}/${date.getDate()} ${employeeId}`;

  // 預設選「無偏好」
  document.querySelector('input[name="pref-type"][value="none"]').checked = true;

  // 計算格子位置
  const rect = cellEl.getBoundingClientRect();
  editor.style.top = (rect.bottom + window.scrollY + 4) + 'px';
  editor.style.left = Math.min(rect.left, window.innerWidth - 220) + 'px';
  editor.style.display = 'block';
}

function closeCellEditor() {
  document.getElementById('cell-editor').style.display = 'none';
  _editingEmployee = null;
  _editingDay = null;
}

async function saveCellPref() {
  if (_editingEmployee === null || _editingDay === null) return;

  const selectedType = document.querySelector('input[name="pref-type"]:checked').value;
  const period = getPeriod();
  if (!period) return;

  // 找到該護理師目前的完整偏好
  const empPref = _allPrefs.find(p => p.employee_id === _editingEmployee);
  if (!empPref) return;

  // 複製 hard / soft，移除同 day 的舊條目（單格單約束原則）
  let newHard = empPref.hard.filter(h => h.day !== _editingDay);
  let newSoft = empPref.soft.filter(s => s.day !== _editingDay);

  if (selectedType === 'hard') {
    newHard.push({ day: _editingDay, shift: null, type: 'unavailable', note: '整天不可上班' });
  } else if (selectedType.startsWith('soft-')) {
    const shiftChar = selectedType.replace('soft-', '');
    const weight = parseInt(document.getElementById(`weight-${shiftChar}`).value);
    newSoft.push({ day: _editingDay, shift: shiftChar, weight, note: `偏好${SHIFT_LABELS[shiftChar]}班` });
  }
  // selectedType === 'none'：不新增任何條目

  try {
    const res = await fetch('/confirm', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        employee_id: _editingEmployee,
        period,
        hard: newHard,
        soft: newSoft,
        original_text: empPref.original_text || '',
      }),
    });
    if (res.ok) {
      // 更新本地快取
      empPref.hard = newHard;
      empPref.soft = newSoft;
      renderPreferenceGrid(_allPrefs, period);
    } else {
      alert(`儲存失敗（HTTP ${res.status}）`);
    }
  } catch (err) {
    alert('儲存失敗，請確認伺服器狀態');
    console.error('saveCellPref error:', err);
  }
  closeCellEditor();
}

async function clearAll() {
  const period = getPeriod();
  if (!period) return;
  if (!confirm('確定要清除所有偏好與班表資料嗎？此操作無法復原。')) return;
  try {
    const res = await fetch(`/clear?period=${period}`, { method: 'POST' });
    if (!res.ok) { alert(`清除失敗（HTTP ${res.status}）`); return; }
    _allPrefs = [];
    document.getElementById('preference-grid').innerHTML = '';
    document.getElementById('schedule-table').innerHTML = '';
    document.getElementById('status-badge').textContent = '';
    await loadPreferences();
    alert('資料已清除');
  } catch (err) {
    alert('清除失敗，請確認伺服器狀態');
    console.error('clearAll error:', err);
  }
}
```

- [ ] **Step 3：更新 schedule.html 的 init() 調用**

在 `app.js` 的 `init()` 函式中，找到：

```javascript
  // 班表頁：自動載入班表
  if (document.getElementById('schedule-table')) {
    loadSchedule();
  }
```

改為：

```javascript
  // 班表頁：自動載入偏好格子與班表
  if (document.getElementById('schedule-table')) {
    loadPreferences();
    loadSchedule();
  }
```

並在 `seedDemo()` 成功後更新偏好格子：

```javascript
async function seedDemo() {
  const period = getPeriod();
  if (!period) return;
  try {
    const res = await fetch(`/seed-demo?period=${period}`, { method: 'POST' });
    if (!res.ok) { alert(`載入失敗（HTTP ${res.status}）`); return; }
    await loadPreferences();  // 新增這行
    alert('示範資料已載入，可按「開始排班」');
  } catch (err) {
    alert('載入失敗，請確認伺服器狀態');
    console.error('seedDemo error:', err);
  }
}
```

同樣在 `triggerSolve()` 成功後刷新偏好格子（無需額外改動，班表已自動更新）。

- [ ] **Step 4：在 schedule.html 加入點擊 cell-editor 外部關閉**

在 `schedule.html` 的 `<script src="/static/app.js"></script>` 前新增：

```html
<script>
document.addEventListener('click', e => {
  const editor = document.getElementById('cell-editor');
  if (editor && !editor.contains(e.target) && !e.target.closest('td')) {
    closeCellEditor();
  }
});
</script>
```

- [ ] **Step 5：驗證 JS 語法**

```bash
node --check frontend/app.js
```

- [ ] **Step 6：瀏覽器驗證（手動 smoke test）**

```bash
uv run uvicorn backend.main:app --reload
```

開 `http://127.0.0.1:8000/schedule-page`，確認：
1. 載入示範資料 → 偏好格子顯示 12 列 × 31 欄
2. 點擊格子 → 彈出選單
3. 選「偏好早班 強度3」→ 儲存 → 格子顯示「早③」
4. 再點同格選「無偏好」→ 格子顯示「-」
5. 點「清除所有資料」→ 格子清空 → 班表清空
6. 重新載入示範資料 → 開始排班 → 班表顯示

- [ ] **Step 7：執行完整測試**

```bash
source .venv/bin/activate
python -m pytest tests/ -v
```

預期：全部通過。

- [ ] **Step 8：Commit**

```bash
git add frontend/schedule.html frontend/app.js
git commit -m "feat: 護理長排班頁新增偏好格子編輯器與清除功能"
```

---

## 完成後

執行最終確認：

```bash
python -m pytest tests/ -q
```

預期：全部通過（至少 20 個測試）。
