# 彈性排班週期 + 12 人擴充設計規格

**日期**：2026-03-26
**版本**：v1.0
**範圍**：MVP v2 功能擴充

---

## 一、背景與目標

### 問題
現有 MVP 固定以 ISO 週（7 天）為排班單位，員工僅 5 人。實際場景需要：
- 以月為單位排班（薪資計算、護理部管理慣例）
- 支援不同天數的排班週期（28～31 天，或任意起訖日）
- 12 名護理師的規模

### 目標
1. 排班週期由護理長自由選擇起始日與結束日
2. 員工擴充至 12 人，MIN_STAFF 調整至符合 12 人規模
3. 新增示範資料（seed demo），讓護理長一鍵看到有意義的排班結果
4. 班表頁面改為「護理師為縱軸、天數為橫軸」的經典排班表格式

---

## 二、範圍

| 項目 | 現在 | v2 |
|------|------|----|
| 員工人數 | 5 | 12 |
| 排班週期 | 固定 7 天（ISO 週） | 自由選擇起訖日（1～60 天） |
| 班表顯示 | 分週列表 | 護理師×天數 二維表格 |
| MIN_STAFF | M:2 A:1 N:1 | M:4 A:3 N:2 |
| 示範資料 | 無 | 12 人預設偏好 + 一鍵載入 |
| Solver timeout | 30 秒 | 60 秒 |

---

## 三、資料層

### 3.1 Period 格式

Period 字串格式：`"YYYY-MM-DD_YYYY-MM-DD"`

範例：
- `"2026-03-01_2026-03-31"` → 3 月（31 天）
- `"2026-04-01_2026-04-28"` → 4 月前 4 週（28 天）

### 3.2 DB Schema 異動

`week` 欄位改名為 `period`，格式從 ISO 週改為日期範圍字串。

```sql
-- preferences 表
CREATE TABLE IF NOT EXISTS preferences (
    employee_id   TEXT NOT NULL,
    period        TEXT NOT NULL,   -- 原 week，格式: "2026-03-01_2026-03-31"
    hard          TEXT NOT NULL,
    soft          TEXT NOT NULL,
    original_text TEXT NOT NULL,
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (employee_id, period)
);

-- schedules 表
CREATE TABLE IF NOT EXISTS schedules (
    period     TEXT PRIMARY KEY,   -- 原 week
    status     TEXT NOT NULL,
    result     TEXT NOT NULL,
    solved_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
```

**遷移策略**：MVP 階段直接 DROP & RECREATE（無生產資料需保留）。

### 3.3 API 參數異動

所有 API 的 `week` 參數改為 `period`：

| 端點 | 改動 |
|------|------|
| `POST /parse` | request body: `week` → `period` |
| `POST /confirm` | request body: `week` → `period` |
| `POST /solve` | query param: `week` → `period` |
| `GET /schedule` | query param: `week` → `period` |
| `POST /seed-demo` | query param: `period`（新增） |

---

## 四、設定層

### 4.1 config.py 異動

```python
# 員工擴充至 12 人
EMPLOYEES = [
    "nurse_01", "nurse_02", "nurse_03", "nurse_04",
    "nurse_05", "nurse_06", "nurse_07", "nurse_08",
    "nurse_09", "nurse_10", "nurse_11", "nurse_12",
]

# 每班最低人力需求（對應 12 人規模）
MIN_STAFF = {
    SHIFT_MORNING:   4,
    SHIFT_AFTERNOON: 3,
    SHIFT_NIGHT:     2,
}

# Solver timeout 提高至 60 秒
SOLVER_TIMEOUT = 60
```

### 4.2 新增 backend/demo_data.py

`DEMO_PREFERENCES` 為 list of dict，格式與 `/confirm` API 相同：

```python
DEMO_PREFERENCES = [
    {
        "employee_id": "nurse_01",
        "hard": [],
        "soft": [{"day": None, "shift": "M", "weight": 3, "note": "偏好早班"}],
        "original_text": "盡量排早班",
    },
    # ... 其餘 11 人
]
```

各員工偏好（對應上方格式的 `hard`/`soft` 欄位）：

| 員工 | hard | soft | 來源 |
|------|------|------|------|
| nurse_01 | [] | [{day:null, shift:"M", weight:3}] | fixed_assignments 週一早班 |
| nurse_02 | [] | [{day:null, shift:"M", weight:2}] | fixed_assignments 週一早班 |
| nurse_03 | [{day:4, shift:"N", type:"unavailable"}] | [] | requests (2,3,4,4) |
| nurse_04 | [] | [{day:5, shift:"O", weight:2}] | requests (3,0,5,-2) |
| nurse_05 | [] | [{day:null, shift:"A", weight:2}] | 補充 |
| nurse_06 | [] | [{day:null, shift:"N", weight:3}] | requests (5,3,10,-2) |
| nurse_07 | [{day:5, shift:null, type:"unavailable"}, {day:6, shift:null, type:"unavailable"}] | [] | 補充 |
| nurse_08 | [] | [{day:null, shift:"N", weight:2}] | 補充 |
| nurse_09 | [{day:2, shift:null, type:"unavailable"}] | [] | 補充 |
| nurse_10 | [] | [{day:null, shift:"A", weight:2}] | 補充 |
| nurse_11 | [{day:0, shift:"N", type:"unavailable"}, {day:1, shift:"N", type:"unavailable"}] | [] | 補充 |
| nurse_12 | [] | [] | 補充（完全彈性） |

---

## 五、求解器

### 5.1 solve() 簽名異動

```python
def solve(period: str, preferences: list[dict]) -> dict:
    start_str, end_str = period.split("_")
    start = date.fromisoformat(start_str)
    end   = date.fromisoformat(end_str)
    num_days = (end - start).days + 1  # 含頭含尾
```

### 5.2 勞基法「每週」約束的多週處理

每週約束（每週休假 ≥1 天、每週夜班 ≤4 天）改為對每個 7 天 block 套用：

```python
num_weeks = num_days // 7
remainder = num_days % 7

# 完整週 block
for w in range(num_weeks):
    days_in_block = range(w * 7, (w + 1) * 7)
    # 每週至少 1 天休假（hard）
    # 每週夜班最多 4 天（hard）

# 不足 7 天的尾巴（比例縮放）
# 例如剩 3 天：夜班上限 = round(4 * 3/7) = 2
if remainder > 0:
    tail_start = num_weeks * 7
    tail_night_max = max(1, round(4 * remainder / 7))
    # 套用尾巴的約束
```

### 5.3 滑動視窗約束（不變）

- 連續工作 ≤ 6 天
- 連續夜班 ≤ 4 天
- 連續休假 ≤ 2 天

天數加長後自動生效，無需修改邏輯。

---

## 六、前端

### 6.1 日期選擇器（替換 week input）

`index.html` 與 `schedule.html` 的週次輸入改為：

```html
<label>開始日期：<input type="date" id="start-date" value="2026-03-01"></label>
<label>結束日期：<input type="date" id="end-date"   value="2026-03-31"></label>
```

`app.js` 中 period 字串由 JS 組合：
```javascript
function getPeriod() {
  const s = document.getElementById('start-date').value;
  const e = document.getElementById('end-date').value;
  return `${s}_${e}`;
}
```

### 6.2 班表顯示（新設計）

護理師為縱軸、日期為橫軸的二維表格，在 `schedule.html` 獨立頁面呈現：

```
         3/1  3/2  3/3  ...  3/31
         一   二   三   ...  二
nurse_01 [早] [早] [休] ... [午]
nurse_02 [夜] [夜] [早] ... [早]
...
nurse_12 [休] [早] [夜] ... [休]
```

實作細節：
- 護理師名稱欄（第一欄）固定在左側（CSS `position: sticky; left: 0`）
- 超過畫面寬度時橫向捲動（`overflow-x: auto`）
- 日期標題格式：`M/D 週` （例：`3/1 一`）
- 每格顯示班別色塊：早=綠、午=黃、夜=紫、休=灰

### 6.3 schedule.html 新增按鈕

```
[開始日期] [結束日期]  [載入示範資料]  [開始排班]  狀態：optimal
```

`app.js` 新增 `seedDemo()` 函式：
```javascript
async function seedDemo() {
  const period = getPeriod();
  await fetch(`/seed-demo?period=${period}`, { method: 'POST' });
  alert('示範資料已載入，可按「開始排班」');
}
```

---

## 七、新增 API 端點

### POST /seed-demo?period=...

載入示範偏好資料至 DB（覆蓋同 period 舊資料）：

```
請求：POST /seed-demo?period=2026-03-01_2026-03-31
回應：{"status": "ok", "seeded": 12}
```

實作：逐一呼叫 `save_preference()` 寫入 `demo_data.DEMO_PREFERENCES`。

---

## 八、勞基法約束調整說明

| 約束 | 原實作 | v2 實作 |
|------|--------|---------|
| 每天只能排一班 | 7 天迴圈 | num_days 天迴圈 |
| 換班間隔（N→M、A→N、N→A 禁止） | 6 組 | (num_days-1) 組，自動擴展 |
| 連續工作 ≤ 6 天 | 滑動視窗 | 同上，num_days 天自動擴展 |
| 每週至少 1 天休（hard） | 整週 1 次 | 每 7 天 block 各 1 次 |
| 每週夜班 ≤ 4 天（hard） | 整週 1 次 | 每 7 天 block 各 1 次 |
| 連續休假 ≤ 2 天 | 滑動視窗 | 同上，自動擴展 |
| 連續夜班 ≤ 4 天 | 滑動視窗 | 同上，自動擴展 |

---

## 九、測試策略

1. **solver unit tests**：新增測試案例驗證 28 天排班（4 週）的勞基法約束
2. **API tests**：更新 `test_api.py`，period 格式改為日期範圍字串
3. **smoke test**：啟動伺服器，載入示範資料 → 排 2026-03-01 到 2026-03-31 → 確認 12 人班表顯示正確

---

## 十、已知限制（v2 不處理）

- 跨日光節約時間的邊界（台灣無此問題，可忽略）
- 單次排班天數上限未設硬性限制（建議前端提示：超過 60 天 solver 可能超時）
- 無身份驗證（沿用 MVP 已知限制）
