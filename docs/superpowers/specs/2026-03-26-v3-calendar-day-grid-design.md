# v3：Calendar-Day 精度 + 偏好格子編輯器 設計規格

**日期**：2026-03-26
**版本**：v1.0
**範圍**：MVP v3 功能擴充

---

## 一、背景與目標

### 問題
1. 偏好的 `day` 欄位使用 weekday index（0=週一...6=週日），護理師無法指定具體某天
2. 偏好輸入頁日曆固定顯示 7 格（週一到週日），不反映實際排班天數
3. 護理長排班頁無法查看/修改護理師偏好，必須重新輸入
4. 無法清除舊資料重新排班

### 目標
1. `day` 欄位改為 calendar day index（period 內 0-based），支援具體日期約束
2. 偏好輸入頁日曆顯示完整排班天數（N 天）
3. 護理長排班頁上半部顯示所有護理師偏好格子，可直接點格子修改
4. 新增清除資料功能

---

## 二、資料層

### 2.1 `day` 欄位語意變更

| 版本 | 語意 | 範例 |
|------|------|------|
| v2 | weekday index（0=週一...6=週日） | `day: 2` = 每週三 |
| v3 | calendar day index（0=period 第1天） | `day: 4` = period 第5天（如 3/5） |

`day: null` 保留，代表整個 period 都套用。

DB schema 不變（`day` 欄位本來就是 integer），只有語意改變。

### 2.2 新增 API 端點

#### `GET /preferences?period=...`
取得該 period 所有護理師的偏好，供排班頁顯示格子。

```
回應：[
  {
    "employee_id": "nurse_01",
    "hard": [...],
    "soft": [...],
    "original_text": "..."
  },
  ...
]
```

若護理師無偏好資料，仍回傳該護理師條目（hard/soft 為空陣列）。

#### `POST /clear?period=...`
清除該 period 的所有偏好與班表。

```
回應：{"status": "ok", "cleared_preferences": 12, "cleared_schedules": 1}
```

---

## 三、Parser 改動

### 3.1 System prompt 規則異動

- **移除**：星期對應（0=週一...6=週日）
- **新增**：`day` 為 calendar day index，由 period 起始日計算（0-based）
- **新增規則**：護理師若說「週三」、「週五」等星期敘述 → 列為 `uncertain`，請改說具體日期（如「3月5日」）
- `day: null` 保留語意

### 3.2 Period context 提供日期對照表

`_period_to_date_context()` 額外輸出前幾天的對照，幫助 Gemini 計算索引：

```
排班期間：2026-03-01_2026-03-31（共 31 天）
day 索引對照：
  day 0 = 2026-03-01（週日）
  day 1 = 2026-03-02（週一）
  ...
  day 30 = 2026-03-31（週二）
```

### 3.3 新範例

```
輸入：「3月5日不能上班，3月8日希望排早班」
輸出：{
  "hard": [{"day": 4, "shift": null, "type": "unavailable", "note": "3/5 不能上班"}],
  "soft": [{"day": 7, "shift": "M", "weight": 2, "note": "3/8 偏好早班"}],
  "uncertain": []
}
```

```
輸入：「週三不能上班」
輸出：{
  "hard": [],
  "soft": [],
  "uncertain": [{"raw": "週三不能上班", "reason": "請改用具體日期，例如「3月4日不能上班」"}]
}
```

---

## 四、Solver 改動

移除 `weekday_to_calendar_days()`，`day` 直接作為 calendar day index：

```python
# Before
days_to_apply = (
    weekday_to_calendar_days(day) if day is not None
    else list(range(num_days))
)

# After
days_to_apply = (
    [day] if day is not None and 0 <= day < num_days
    else list(range(num_days))
)
```

超出 period 範圍的 `day` 值自動忽略（防呆）。

---

## 五、前端

### 5.1 偏好輸入頁日曆（index.html）

日曆從固定 7 格改為完整 N 天，每格顯示日期與星期：

```
3/1  3/2  3/3  3/4  ...  3/31
日   一   二   三   ...  二
休   休   休   休   ...  休
```

- 當 start-date / end-date 改變時重新渲染日曆
- 解析後套用偏好到對應格子（硬約束半透明、軟偏好顯示班別色）
- `day: null` 的偏好套用至所有格子

### 5.2 護理長排班頁（schedule.html）

頁面結構：
```
[按鈕列：開始日期、結束日期、載入示範資料、清除所有資料、開始排班、載入班表]
[偏好格子區（上半部）]
[班表區（下半部）]
```

#### 偏好格子

一列一位護理師，與班表格式一致：

```
         3/1  3/2  3/3  ...  3/31
nurse_01  -    早①  -   ...  ✕
nurse_02  夜②  -    -   ...  -
```

格子顯示規則：
- 空白（`-`）：無偏好
- 班別 + 圈數（`早①`...`早⑤`）：軟偏好，圈數代表強度
- `✕`：硬約束（整天不可上班，或該班不可上班）
- 若同一天有多個約束，優先顯示硬約束；若多個軟偏好，顯示最高強度

#### 點擊格子 → 彈出選單

點擊任意格子，在格子附近顯示浮動選單：

```
3/5  nurse_03
● 無偏好
○ 偏好早班  強度 [▾ 1~5]
○ 偏好午班  強度 [▾ 1~5]
○ 偏好夜班  強度 [▾ 1~5]
○ 整天不可上班
[儲存]  [取消]
```

儲存時呼叫 `/confirm` 覆蓋該護理師偏好，格子即時更新。

#### 清除所有資料

按「清除所有資料」→ 確認對話框 → 呼叫 `POST /clear?period=...` → 偏好格子清空、班表清空。

### 5.3 app.js 結構

新增函式：
- `loadPreferences()` - 呼叫 `GET /preferences`，渲染偏好格子
- `renderPreferenceGrid(allPrefs, period)` - 繪製偏好格子
- `openCellEditor(employeeId, dayIndex, currentPref)` - 開啟浮動選單
- `saveCellPref(employeeId, dayIndex, pref)` - 儲存單格修改
- `clearAll()` - 清除所有資料

schedule.html 載入時同時呼叫 `loadPreferences()` 與 `loadSchedule()`。

---

## 六、測試策略

1. **Parser tests**：新增測試驗證 calendar day index 輸出；驗證星期敘述列為 uncertain
2. **Solver tests**：更新現有測試，偏好改用 calendar day index；移除 weekday 相關斷言
3. **API tests**：新增 `GET /preferences` 與 `POST /clear` 測試

---

## 七、已知限制（v3 不處理）

- `day: null` 的偏好在格子上顯示為「所有格子」，護理長無法從格子上直接看出這是「全 period 套用」還是「每格個別設定」
- 護理師文字輸入後的 demo_data.py 示範資料仍為 weekday-based（day 0~6），需在 v3 啟動後手動更新或重新設計
