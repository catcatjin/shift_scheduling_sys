# 護理排班系統

以 AI 輔助的護理師排班系統，支援自然語言偏好輸入、自動最佳化排班，並提供視覺化編輯介面。

## 功能特色

- **自然語言解析**：護理師用中文描述偏好（如「1～5號休假，其他排晚班」），系統自動解析為結構化約束
- **智慧排班求解**：基於 OR-Tools CP-SAT 求解器，在多重勞基法約束下自動產生最佳班表
- **偏好格子編輯**：護理長可在排班頁直接點格子修改個別護理師的偏好
- **完整排班期間日曆**：支援任意天數的排班期間（不限 7 天）
- **清除與重排**：一鍵清除資料、重新排班

## 系統架構

```
FastAPI（後端 API）
├── OR-Tools CP-SAT（排班求解器）
├── Gemini API（自然語言偏好解析）
└── SQLite（資料儲存）

純 HTML / CSS / JavaScript（前端，無框架依賴）
```

## 排班規則（內建約束）

| 規則 | 類型 | 說明 |
|------|------|------|
| 每人每天只排一班 | Hard | O / M / A / N 擇一 |
| 最低人力需求 | Hard | 早班 ≥ 4 人、午班 ≥ 3 人、夜班 ≥ 2 人 |
| 夜班後不接早班或午班 | Hard | 勞基法第 34 條 |
| 連續工作上限 6 天 | Hard | 滑動視窗 |
| 連續夜班上限 4 天 | Hard | 滑動視窗 |
| 每週至少休 1 天 | Hard | 每 7 天 block |
| 每週夜班最多 4 天 | Hard | 每 7 天 block |
| 鼓勵每週休 2 天 | Soft | 不足時加懲罰 |

## 快速開始

### 方法一：Docker（推薦）

```bash
# 1. 複製環境變數範本
cp .env.example .env
# 填入你的 Gemini API Key
vi .env

# 2. 啟動服務
docker compose up -d

# 3. 開啟瀏覽器
open http://localhost:8000
```

### 方法二：本機開發

**環境需求**：Python 3.11+、[uv](https://github.com/astral-sh/uv)

```bash
# 安裝依賴
uv venv
uv pip install -r requirements.txt

# 設定環境變數
cp .env.example .env
# 填入 GEMINI_API_KEY

# 啟動伺服器
uv run uvicorn backend.main:app --reload

# 開啟瀏覽器
open http://localhost:8000
```

## 環境變數

| 變數 | 必填 | 預設值 | 說明 |
|------|------|--------|------|
| `GEMINI_API_KEY` | ✅ | — | Google Gemini API 金鑰（偏好解析功能必要） |
| `GEMINI_MODEL` | ❌ | `gemini-2.0-flash` | 使用的 Gemini 模型 |
| `DB_PATH` | ❌ | `scheduling.db` | SQLite 資料庫路徑 |

> 若未設定 `GEMINI_API_KEY`，排班求解功能仍可使用，但自然語言偏好解析會失敗。

## 頁面說明

| 路徑 | 說明 |
|------|------|
| `/` | 護理師偏好輸入頁 — 輸入自然語言偏好、查看日曆預覽 |
| `/schedule-page` | 護理長排班頁 — 查看偏好格子、執行排班、載入班表 |

## 執行測試

```bash
uv run pytest tests/ -v
```

## 資料持久化（Docker）

資料庫檔案存放於容器內的 `/data/scheduling.db`，已透過 `docker-compose.yml` 掛載至本機 `./data/` 目錄，重啟容器後資料不會遺失。

## 已知限制

- 護理師請假超過連續 2 天會導致排班無解（待優化：引入請假班別）
- 護理師偏好解析需要指定具體日期，不支援「週三」等星期敘述
- 員工名單與人數目前 hardcode 於 `backend/config.py`

## 技術堆疊

- **後端**：[FastAPI](https://fastapi.tiangolo.com/) + [OR-Tools](https://developers.google.com/optimization) + [Google Gemini](https://ai.google.dev/)
- **資料庫**：SQLite（透過 Python 標準函式庫）
- **前端**：Vanilla HTML / CSS / JavaScript
- **容器化**：Docker + Docker Compose
