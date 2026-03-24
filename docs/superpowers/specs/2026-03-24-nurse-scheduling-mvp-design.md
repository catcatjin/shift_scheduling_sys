# 護理排班 MVP 設計規格

**日期**：2026-03-24
**版本**：v1.1
**範圍**：最小可驗證原型（MVP）

---

## 一、背景與目標

### 問題
台灣醫院護理長目前以 Excel 手動排班，最大痛點是確保班表符合勞基法規定，同時兼顧護理師的生活節奏與公平分配。

### 核心假設（待驗證）
- 護理師可以用自然語言快速表達偏好
- 視覺化確認機制能有效降低「AI 解析錯誤」的風險
- OR-Tools CP-SAT 能在合理時間內求解真實規模的排班問題

### MVP 目標
驗證「語意輸入 → 約束解析 → 視覺確認 → 排班求解」的核心流程是否可行。

---

## 二、範圍限制（MVP）

| 項目 | MVP 設定 |
|------|---------|
| 人數 | 5-8 人（固定假資料） |
| 班別 | 早(M) / 午(A) / 夜(N) / 休(O) |
| 排班週期 | 1 週 |
| 人力需求 | Hardcode（每班固定人數）|
| 固定排班 | Hardcode（不開放 UI 設定）|
| 修改偏好 | 不支援（已確認送出即覆蓋舊資料）|

---

## 三、系統架構

```
瀏覽器
  ├── 左側：自然語言輸入框 + 發送按鈕
  ├── 中間：解析結果（硬/軟約束列表 + uncertain 標記）
  └── 右側：日曆格子（視覺化確認）

        ↕ HTTP API

FastAPI 後端
  ├── POST /parse          → 呼叫 Claude API 解析語意，回傳結構化約束（不儲存）
  ├── POST /confirm        → 儲存護理師偏好（覆蓋同一護理師的舊資料）
  ├── POST /solve          → 護理長觸發，同步執行 OR-Tools，直接回傳班表 JSON
  └── GET  /schedule       → 取得最新一次的排班結果

        ↕

Claude API（語意解析，timeout=30s）
OR-Tools CP-SAT（排班求解）
SQLite（儲存偏好與排班結果）
```

### 觸發流程說明

```
1. 護理師各自登入 → 輸入偏好 → 確認 → 送出（/confirm）
2. 護理長確認所有人都已送出後，按「開始排班」按鈕 → 觸發 /solve
3. /solve 同步執行（MVP 不做非同步），設定 solver.parameters.max_time_in_seconds = 30
   - OPTIMAL  → status="optimal"，回傳最優班表
   - FEASIBLE → status="feasible"，回傳目前最佳可行解
   - INFEASIBLE → status="infeasible"，回傳衝突清單，不回傳班表
4. 完成後前端跳轉到班表頁面（讀取 /schedule）
```

---

## 四、資料模型

### 4.1 解析結果格式（LLM 輸出，POST /parse 回傳）

```json
{
  "employee_id": "nurse_01",
  "week": "2026-W14",
  "hard": [
    {
      "day": 2,
      "shift": null,
      "type": "unavailable",
      "note": "週三不能上班"
    }
  ],
  "soft": [
    {
      "day": null,
      "shift": "M",
      "weight": 2,
      "note": "盡量排早班"
    }
  ],
  "uncertain": [
    {
      "raw": "如果可以的話週五休",
      "reason": "語意模糊，需護理長確認"
    }
  ]
}
```

### 4.2 欄位定義

**`day`**：整數，0-indexed，0=週一，1=週二，…，6=週日（ISO 週一為起始）

**班別索引**（OR-Tools 內部整數映射，全系統一致）：O=0, M=1, A=2, N=3

**`week`**：ISO 8601 週格式，`YYYY-Www`。後端展開規則：W14 = 週一 2026-03-30 至 週日 2026-04-05

**`soft.weight`**：正整數，代表「希望滿足此偏好」的強度（值越大越重要）。
最終進入 OR-Tools 時取負值作為 reward（最小化目標），不違反時得 -weight 分。
範圍：1（輕微偏好）到 5（強烈偏好）

### 4.3 約束強度定義

| 類型 | 意義 | 對應 OR-Tools |
|------|------|--------------|
| `hard` | 絕對不能違反（請假、看診等）| 對該 (employee, shift, day) 加入 `model.Add(work[e,s,d] == 0)` |
| `soft` | 盡量滿足，可違反 | `requests` 加入目標函式，weight 轉為 penalty |
| `uncertain` | AI 不確定，交護理長判斷 | 不進模型，顯示於護理長審核介面 |

### 4.4 班表輸出格式（POST /solve 回傳 & GET /schedule）

```json
{
  "week": "2026-W14",
  "solved_at": "2026-03-24T10:30:00",
  "status": "optimal",
  "schedule": [
    {
      "employee_id": "nurse_01",
      "days": ["M", "M", "O", "A", "M", "O", "N"]
    },
    {
      "employee_id": "nurse_02",
      "days": ["N", "N", "M", "O", "A", "M", "O"]
    }
  ],
  "violations": [
    {
      "type": "soft_constraint",
      "employee_id": "nurse_01",
      "description": "週四未能排早班（偏好未滿足）",
      "penalty": 2
    }
  ],
  "conflicts": []
}
```

`status` 可能值：`optimal`（最優解）、`feasible`（可行解）、`infeasible`（無解）

---

## 五、勞基法約束（OR-Tools 層）

### 5.1 每日基本約束

- 每人每天只能排一個班（`AddExactlyOne`）
- 每班最低人力需求（hard constraint）：
  ```
  早班：至少 3 人
  午班：至少 2 人
  夜班：至少 1 人
  （MVP hardcode，後續改為可設定）
  ```

### 5.2 繼承原有序列與週間約束

- 連續休假上限：2 天（hard_max=2），最少 1 天（hard_min=1）
- 連續夜班：最少 1 天，建議 2-3 天，上限 4 天（超過軟懲罰）
- 每週休假：至少 1 天（hard），建議 2 天（soft）
- 每週夜班：最多 4 天（hard）

### 5.3 換班間隔（勞基法第 34 條：換班至少間隔 11 小時）

以下班別轉換視為換班間隔不足，需設為禁止：

```python
# 實作方式：使用 BoolVar + model.Add() 硬性禁止，而非 penalized_transitions
# penalized_transitions 的 cost=0 語意為「允許且無懲罰」，不是禁止

# 禁止：夜班→早班（夜班約 23:00-07:00，早班約 07:00，間隔 0 小時）
for e in range(num_employees):
    for d in range(num_days - 1):
        model.Add(work[e, N, d] + work[e, M, d+1] <= 1)

# 禁止：午班→夜班（午班約 15:00-23:00，夜班約 23:00，間隔 0 小時）
for e in range(num_employees):
    for d in range(num_days - 1):
        model.Add(work[e, A, d] + work[e, N, d+1] <= 1)

# 禁止：夜班→午班（夜班約 23:00-07:00，午班約 15:00，間隔 8 小時，不足 11 小時）
for e in range(num_employees):
    for d in range(num_days - 1):
        model.Add(work[e, N, d] + work[e, A, d+1] <= 1)
```

### 5.4 連續工作天數上限（勞基法第 36 條：每 7 日至少 1 日例假）

```python
# 任意連續 7 天中，至少 1 天為休假（O 班）
# 等價於：工作天（非 O 班）連續最多 6 天
# 實作：對每位員工加入長度 7 的滑動視窗約束
for e in range(num_employees):
    for start in range(num_days - 6):
        model.Add(
            sum(work[e, s, start + d]
                for d in range(7)
                for s in range(1, num_shifts))  # 排除 O 班
            <= 6
        )
```

---

## 六、LLM 解析 Prompt 設計原則

- 明確告知輸出格式（JSON Schema），要求嚴格遵守
- 要求 AI「不確定就放進 uncertain，不要猜測」
- 提供班別代碼對照表：M=早班、A=午班、N=夜班、O=休假
- 提供星期對照表：0=週一、1=週二、…、6=週日
- weight 說明：1=輕微偏好，5=強烈偏好
- Few-shot 範例：至少 3 個典型輸入輸出對（含日期範圍輸入）
- Claude API timeout：30 秒，逾時返回錯誤

### 6.1 日期範圍支援

護理師可能以具體日期（而非星期幾）描述請假，如「三月5～7請假」。

**後端在呼叫 LLM 前**，須將週次展開為實際日期範圍，加入 prompt context：

```python
# 範例 context（動態產生，隨每次呼叫傳入）
"""
排班週次：2026-W14
本週日期範圍：2026年3月30日（週一）～ 2026年4月5日（週日）
今天日期：2026-03-24
"""
```

**LLM 處理規則：**

| 情況 | 處理方式 |
|------|---------|
| 日期在本週範圍內 | 換算為對應 day（0-6），加入 hard 或 soft |
| 日期完全不在本週 | 整條放進 uncertain，說明「超出本週排班範圍」 |
| 日期跨週（部分在本週）| 本週內的天數正常換算，超出部分放進 uncertain |
| 年份未指定 | 推斷為最近符合的年份，若模糊則放進 uncertain |

**Few-shot 範例（含日期）：**

```
輸入：「我三月5～7請假」（本週為 3/30～4/5）
輸出：{
  "hard": [],
  "soft": [],
  "uncertain": [{"raw": "三月5～7請假", "reason": "3月5～7日不在本週排班範圍（3/30～4/5）"}]
}

輸入：「我四月1到3號不能上班」（本週為 3/30～4/5）
輸出：{
  "hard": [
    {"day": 2, "shift": null, "type": "unavailable", "note": "4/1（週三）不能上班"},
    {"day": 3, "shift": null, "type": "unavailable", "note": "4/2（週四）不能上班"},
    {"day": 4, "shift": null, "type": "unavailable", "note": "4/3（週五）不能上班"}
  ],
  "soft": [],
  "uncertain": []
}
```

---

## 七、錯誤處理

| 情況 | 處理方式 |
|------|---------|
| LLM 解析失敗 / 格式錯誤 | 顯示原始備註，提示護理師重新描述或手動填寫 |
| Claude API 超時（>30s）| 顯示「解析服務暫時無法使用，請手動填寫偏好」 |
| OR-Tools 無解（infeasible）| 列出衝突的硬約束，提示護理長放寬條件 |
| OR-Tools 超時（>30s）| 回傳目前最佳可行解，標注 status=feasible |
| 護理師重複送出偏好 | 覆蓋舊資料，以最新一次為準 |
| 護理師不確認送出 | 視為無偏好，不影響排班 |
| uncertain 項目 | 顯示於護理長審核介面，人工決定是否納入 |

---

## 八、測試策略（MVP 階段）

不寫自動化測試，改用人工驗證，但核心解析邏輯例外：

1. **解析邏輯 unit test**（至少 3 個）：驗證「語意輸入 → hard/soft/uncertain 分類」的核心函式
2. **解析測試**：準備 5 組典型語意輸入，人工驗證解析結果正確性
3. **流程測試**：跑一次完整端到端流程（輸入 → 解析 → 確認 → 排班 → 顯示）
4. **用戶測試**：找 1-2 位護理師實際操作，觀察哪裡卡住

---

## 九、技術棧

| 層級 | 技術 |
|------|------|
| 後端 | Python + FastAPI |
| 求解器 | OR-Tools CP-SAT（`pip install ortools`）|
| 語意解析 | Claude API，模型由環境變數 `CLAUDE_MODEL` 設定（預設 claude-sonnet-4-6）|
| 資料庫 | SQLite |
| 前端 | HTML + Vanilla JS（MVP 不引入框架，日曆格子用純 CSS Grid）|

---

## 十、後續優化方向（MVP 之後）

- 人數、班別、人力需求改為可設定
- 護理長端：偏好彙整介面、衝突提示、班表匯出 Excel
- 加入護病比、資深/資淺搭配等醫院特殊約束
- 台灣勞基法變形工時（2/4/8 週）支援
- LINE 通知整合
- 前端日曆改為支援拖拉互動的元件庫
