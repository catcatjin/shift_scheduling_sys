import re
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import json
import os

from backend.config import EMPLOYEES
from backend.models import ParseRequest, ParseResponse, ConfirmRequest
from backend.parser import parse_preference
from backend.solver import solve
from backend.database import init_db, save_preference, get_preferences, get_all_preferences, clear_period, save_schedule, get_schedule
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
    result = solve(period=period, preferences=preferences)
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
