from pydantic import BaseModel
from typing import Optional


# ---------- 解析相關 ----------

class HardConstraint(BaseModel):
    day: Optional[int] = None        # 0=週一 ... 6=週日，None=全週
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
    week: str                        # ISO 週，e.g. "2026-W14"
    text: str                        # 護理師輸入的自然語言


class ParseResponse(BaseModel):
    employee_id: str
    week: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    uncertain: list[UncertainItem]


# ---------- 確認送出 ----------

class ConfirmRequest(BaseModel):
    employee_id: str
    week: str
    hard: list[HardConstraint]
    soft: list[SoftConstraint]
    original_text: str               # 保留原文，護理長可對照


# ---------- 班表輸出 ----------

class ScheduleEntry(BaseModel):
    employee_id: str
    days: list[str]                  # 長度 7，每元素為 "O"/"M"/"A"/"N"


class Violation(BaseModel):
    type: str                        # "soft_constraint"
    employee_id: str
    description: str
    penalty: int


class ScheduleResponse(BaseModel):
    week: str
    solved_at: str
    status: str                      # "optimal" / "feasible" / "infeasible"
    schedule: list[ScheduleEntry]
    violations: list[Violation]
    conflicts: list[str]             # infeasible 時列出衝突說明
