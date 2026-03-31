import re
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import json
import os

from backend.config import EMPLOYEES
from backend.models import (
    ParseRequest, ParseResponse, ConfirmRequest,
    ConstraintUpdate, ConstraintCreate, ConstraintParseRequest, ConstraintParseResponse,
)
from backend.parser import parse_preference
from backend.solver import solve
from backend.database import (
    init_db, save_preference, get_preferences, get_all_preferences,
    clear_period, save_schedule, get_schedule,
    get_constraints, update_constraint, create_constraint, delete_constraint,
)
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

_PERIOD_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}-\d{2}-\d{2}$")

def _validate_period(period: str):
    if not _PERIOD_RE.match(period):
        raise HTTPException(status_code=422, detail="period 格式錯誤，應為 YYYY-MM-DD_YYYY-MM-DD")

@app.post("/solve")
def solve_schedule(period: str):
    """護理長觸發排班求解（同步，最多 60 秒）"""
    _validate_period(period)
    prefs_rows = get_preferences(period)
    preferences = []
    for row in prefs_rows:
        preferences.append({
            "employee_id": row["employee_id"],
            "hard": json.loads(row["hard"]),
            "soft": json.loads(row["soft"]),
        })
    all_constraints = get_constraints()
    result = solve(period=period, preferences=preferences, constraints=all_constraints)
    # 只在求解成功時才儲存，避免 infeasible 結果覆蓋既有班表
    if result["status"] in ("optimal", "feasible"):
        save_schedule(period, result["status"], result)
    return result

@app.get("/schedule")
def get_latest_schedule(period: str):
    """取得指定排班週期的班表結果"""
    _validate_period(period)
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
    _validate_period(period)
    for pref in DEMO_PREFERENCES:
        save_preference(
            employee_id=pref["employee_id"],
            period=period,
            hard=pref["hard"],
            soft=pref["soft"],
            original_text=pref["original_text"],
        )
    return {"status": "ok", "seeded": len(DEMO_PREFERENCES)}

@app.get("/preferences")
def get_preferences_endpoint(period: str):
    """取得指定期間所有員工偏好（含無偏好者，回傳空陣列）"""
    _validate_period(period)
    return get_all_preferences(period)

@app.post("/clear")
def clear_endpoint(period: str):
    """清除指定期間的所有偏好與班表"""
    _validate_period(period)
    result = clear_period(period)
    return {"status": "ok", **result}

@app.get("/constraints")
def list_constraints():
    """取得所有規則（含停用），依分組排序"""
    return get_constraints()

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
        import json as _json
        parsed = _json.loads(response.text)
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

@app.post("/constraints", status_code=201)
def add_constraint(body: ConstraintCreate):
    """新增自訂規則（預設停用）"""
    try:
        return create_constraint(body.key, body.label, body.params, body.note)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

@app.patch("/constraints/{constraint_id}")
def patch_constraint(constraint_id: int, body: ConstraintUpdate):
    """更新規則的 params / enabled / note"""
    result = update_constraint(constraint_id, body.params, body.enabled, body.note)
    if result is None:
        raise HTTPException(status_code=404, detail="規則不存在")
    return result

@app.delete("/constraints/{constraint_id}", status_code=204)
def remove_constraint(constraint_id: int):
    """刪除自訂規則（內建規則不可刪除）"""
    ok = delete_constraint(constraint_id)
    if not ok:
        raise HTTPException(status_code=403, detail="內建規則不可刪除，或規則不存在")
