# 規則約束面板設計文件

**日期：** 2026-03-31
**功能：** 在護理長排班頁（schedule.html）新增規則約束面板

---

## 目標

讓護理長在排班頁能：
1. **查看**所有現行排班約束（勞基法規則 + 鼓勵性規則）
2. **調整**可修改規則的數值（修改後顯示 ⚠️ 警告與「還原」按鈕）
3. **新增自訂規則**（結構化表單 或 自由文字 AI 解析）
4. **啟用 / 停用**每條規則（停用的規則 solver 不執行，僅作備忘）

---

## 版面配置

schedule.html 由上到下分三區：

```
┌─────────────────────────────────────┐
│  📋 規則約束（新增）                │
├─────────────────────────────────────┤
│  偏好與備註（現有，不動）           │
├─────────────────────────────────────┤
│  班表（現有，不動）                 │
└─────────────────────────────────────┘
```

規則約束區塊預設展開，可摺疊。

---

## 規則分組

### 🔒 強制規則（checkbox 停用，不可停用）
- 換班間隔（勞基法§34）：夜班後不得接早班或午班；午班後不得接夜班

### ⚙️ 可調整規則（有預設值，可改數值，可停用）
| 規則 | 預設值 |
|------|--------|
| 連續工作上限（滑動視窗） | ≤ 6 天 |
| 連續夜班上限（滑動視窗） | ≤ 4 天 |
| 連續休假上限（任意3天內）| ≤ 2 天 |
| 每7天至少休假 | ≥ 1 天 |
| 每7天夜班上限 | ≤ 4 天 |
| 每班最低人力 | 早≥4、午≥3、夜≥2 |

修改數值後，該規則顯示橘色邊框 + `⚠️ 已修改（預設：X）` + 「還原」按鈕。

### 💡 鼓勵性規則（軟約束，可調整懲罰觸發門檻，可停用）
| 規則 | 預設值 |
|------|--------|
| 每7天建議休假（未達加懲罰分） | ≥ 2 天 |

### ✏️ 自訂規則
- 護理長可新增，預設停用（需手動啟用才影響 solver）
- 兩種新增方式：
  - **結構化表單**：選規則類型 + 填數值
  - **AI 解析**：自由文字輸入，呼叫 Gemini API 解析成結構化規則（複用現有 parser 架構）
- 每條自訂規則可刪除

---

## 資料架構

### DB：新增 `constraints` 資料表

```sql
CREATE TABLE constraints (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key         TEXT NOT NULL UNIQUE,   -- 內建規則的唯一鍵（e.g. "max_consecutive_work"）
    label       TEXT NOT NULL,          -- 顯示名稱
    group_type  TEXT NOT NULL,          -- "mandatory" / "adjustable" / "soft" / "custom"
    params      TEXT NOT NULL,          -- JSON，存數值（e.g. {"value": 6}）
    default_params TEXT NOT NULL,       -- JSON，預設值（供「還原」使用）
    enabled     INTEGER NOT NULL DEFAULT 1,  -- 0=停用, 1=啟用
    is_builtin  INTEGER NOT NULL DEFAULT 1,  -- 0=自訂, 1=內建
    note        TEXT DEFAULT NULL       -- 自訂規則的備忘說明
);
```

- 系統啟動時（或第一次開啟排班頁時）自動 seed 內建規則（若已存在則跳過）
- `key` 對應 solver 中的約束邏輯

### Solver 改動

`solve()` 函式新增 `constraints: list[dict]` 參數，每次排班前從 DB 讀取啟用的規則，傳入 solver 取代 hardcode 數值。

各 `key` 對應的 solver 邏輯：

| key | solver 邏輯 |
|-----|-------------|
| `shift_transition` | 強制：夜班後不接早/午班（不可停用）|
| `max_consecutive_work` | 滑動視窗連續工作上限 |
| `max_consecutive_night` | 滑動視窗連續夜班上限 |
| `max_consecutive_off` | 滑動視窗連續休假上限 |
| `min_weekly_off` | 每7天至少休假 |
| `max_weekly_night` | 每7天夜班上限 |
| `min_staff` | 每班最低人力（params 含 morning/afternoon/night）|
| `soft_weekly_off` | 軟約束每7天建議休假（params 含 target + penalty）|

---

## API 端點

| 方法 | 路徑 | 說明 |
|------|------|------|
| `GET` | `/constraints` | 取得所有規則 |
| `PATCH` | `/constraints/{id}` | 更新規則（params / enabled）|
| `POST` | `/constraints` | 新增自訂規則 |
| `DELETE` | `/constraints/{id}` | 刪除自訂規則（僅限 is_builtin=0）|
| `POST` | `/constraints/parse` | 自由文字 AI 解析為結構化規則（預覽，不存 DB）|

---

## 前端互動

1. 頁面載入時呼叫 `GET /constraints`，渲染規則面板
2. 數值修改時即時比對 `default_params`，若不同則標記 ⚠️
3. 按「儲存」後呼叫 `PATCH /constraints/{id}`
4. 「還原」按鈕：將 `params` 重設為 `default_params` 並存回
5. 啟用/停用 checkbox：即時呼叫 `PATCH /constraints/{id}` 更新 `enabled`
6. 「＋ 結構化新增」：展開表單，填完送 `POST /constraints`
7. 「✨ AI 解析新增」：輸入文字 → `POST /constraints/parse` 預覽 → 確認後 `POST /constraints`
8. 「開始排班」：solver 從 DB 讀取規則，不再使用前端傳入

---

## 無障礙（Accessibility）

- 所有文字顏色對比比率 ≥ 4.5:1（WCAG AA）
- 停用規則用刪除線 + 深灰，不用透明度淡化
- 警告狀態用橘色邊框（不只靠顏色，同時有文字說明）
- 每個 checkbox 有對應 label

---

## 不在本次範圍

- 不改動偏好與備註區塊
- 不改動班表區塊
- 不支援「每位護理師個別規則」（已由護理師偏好機制處理）
- 不做規則版本歷史紀錄
