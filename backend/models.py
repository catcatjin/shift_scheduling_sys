from pydantic import BaseModel
from typing import Optional


# ---------- 解析相關 ----------

class HardConstraint(BaseModel):
    day: Optional[int] = None        # 0=週一 ... 6=週日，None=整週每天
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
    period: str                      # 日期範圍，e.g. "2026-03-01_2026-03-31"
    text: str                        # 護理師輸入的自然語言


class ParseResponse(BaseModel):
    employee_id: str
    period: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    uncertain: list[UncertainItem]


# ---------- 確認送出 ----------

class ConfirmRequest(BaseModel):
    employee_id: str
    period: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    original_text: str               # 保留原文，護理長可對照


# ---------- 班表輸出 ----------

class ScheduleEntry(BaseModel):
    employee_id: str
    days: list[str]                  # 長度 = num_days，每元素為 "O"/"M"/"A"/"N"


class Violation(BaseModel):
    type: str                        # "soft_constraint"
    employee_id: str
    description: str
    penalty: int


class ScheduleResponse(BaseModel):
    period: str
    solved_at: str
    status: str                      # "optimal" / "feasible" / "infeasible"
    schedule: list[ScheduleEntry]
    violations: list[Violation]
    conflicts: list[str]             # infeasible 時列出衝突說明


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
    note: str         # 原始輸入文字（供備忘）
    recognized: bool  # True = solver 可執行；False = 僅備忘
