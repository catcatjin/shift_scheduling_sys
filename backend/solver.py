from ortools.sat.python import cp_model
from datetime import date, datetime
from backend.config import (
    SHIFT_NAMES, SHIFT_OFF, SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT,
    MIN_STAFF, EMPLOYEES, SOLVER_TIMEOUT
)

NUM_SHIFTS = 4


def solve(period: str, preferences: list[dict]) -> dict:
    """
    執行排班求解。
    period: "YYYY-MM-DD_YYYY-MM-DD"（含頭含尾）
    preferences: list of { employee_id, hard: [...], soft: [...] }
    回傳 ScheduleResponse-compatible dict
    """
    # 解析排班區間
    start_str, end_str = period.split("_")
    start = date.fromisoformat(start_str)
    end = date.fromisoformat(end_str)
    num_days = (end - start).days + 1
    start_weekday = start.weekday()  # 0=週一 ... 6=週日

    model = cp_model.CpModel()
    employees = EMPLOYEES
    num_employees = len(employees)
    emp_index = {e: i for i, e in enumerate(employees)}

    # 決策變數：work[e, s, d] = 1 表示員工 e 在第 d 天（0-indexed）排 s 班
    work = {}
    for e in range(num_employees):
        for s in range(NUM_SHIFTS):
            for d in range(num_days):
                work[e, s, d] = model.new_bool_var(f"work_{e}_{s}_{d}")

    # 每人每天只能排一個班
    for e in range(num_employees):
        for d in range(num_days):
            model.add_exactly_one(work[e, s, d] for s in range(NUM_SHIFTS))

    # 每班最低人力需求
    for s, min_count in MIN_STAFF.items():
        for d in range(num_days):
            model.add(
                sum(work[e, s, d] for e in range(num_employees)) >= min_count
            )

    # 換班間隔禁止（勞基法第 34 條）：夜班後不能接早班或午班；午班後不能接夜班
    for e in range(num_employees):
        for d in range(num_days - 1):
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)

    # 連續工作上限 6 天（滑動視窗，自動延伸至 num_days）
    for e in range(num_employees):
        for start_d in range(num_days - 6):
            model.add(
                sum(
                    work[e, s, start_d + d]
                    for d in range(7)
                    for s in range(1, NUM_SHIFTS)  # s=1,2,3 為有工作的班別
                ) <= 6
            )

    # 連續夜班上限 4 天（滑動視窗）
    for e in range(num_employees):
        for start_d in range(num_days - 4):
            model.add(
                sum(work[e, SHIFT_NIGHT, start_d + d] for d in range(5)) <= 4
            )

    # 連續休假上限 2 天（滑動視窗）
    for e in range(num_employees):
        for start_d in range(num_days - 2):
            model.add(
                sum(work[e, SHIFT_OFF, start_d + d] for d in range(3)) <= 2
            )

    # 每 7 天 block 的週約束（勞基法）
    num_weeks = num_days // 7
    remainder = num_days % 7

    for w in range(num_weeks):
        block = range(w * 7, (w + 1) * 7)
        for e in range(num_employees):
            # 每週至少 1 天休假
            model.add(sum(work[e, SHIFT_OFF, d] for d in block) >= 1)
            # 每週夜班最多 4 天
            model.add(sum(work[e, SHIFT_NIGHT, d] for d in block) <= 4)

    # 尾巴 block（不足 7 天，比例縮放）
    if remainder >= 2:
        tail_start = num_weeks * 7
        tail_days = range(tail_start, num_days)
        tail_night_max = max(1, round(4 * remainder / 7))
        for e in range(num_employees):
            # 尾巴不加休假下限（MIN_STAFF 限制 + 天數不足會導致無解）
            # 休假需求已由 sliding window 連續工作≤6天 涵蓋
            model.add(sum(work[e, SHIFT_NIGHT, d] for d in tail_days) <= tail_night_max)

    # 偏好約束
    # day 欄位為 weekday（0=週一 ... 6=週日），需映射至 calendar day indices
    def weekday_to_calendar_days(weekday_idx: int) -> list[int]:
        """找出 period 內所有符合指定 weekday 的 calendar day indices"""
        return [
            d for d in range(num_days)
            if (start_weekday + d) % 7 == weekday_idx
        ]

    obj_terms = []

    for pref in preferences:
        emp_id = pref.get("employee_id")
        if emp_id not in emp_index:
            continue
        e = emp_index[emp_id]

        # 軟約束
        for soft in pref.get("soft", []):
            shift_char = soft.get("shift")
            day = soft.get("day")
            weight = soft.get("weight", 1)
            if shift_char is None or shift_char not in SHIFT_NAMES:
                continue
            s = SHIFT_NAMES.index(shift_char)
            days_to_apply = (
                weekday_to_calendar_days(day) if day is not None
                else list(range(num_days))
            )
            for d in days_to_apply:
                obj_terms.append(work[e, s, d] * (-weight))

        # 硬約束
        for hard in pref.get("hard", []):
            if hard.get("type") != "unavailable":
                continue
            day = hard.get("day")
            shift_char = hard.get("shift")
            days_to_apply = (
                weekday_to_calendar_days(day) if day is not None
                else list(range(num_days))
            )
            for d in days_to_apply:
                if shift_char and shift_char in SHIFT_NAMES:
                    s = SHIFT_NAMES.index(shift_char)
                    model.add(work[e, s, d] == 0)
                else:
                    # 整天不可用，強制排休
                    model.add(work[e, SHIFT_OFF, d] == 1)

    # 系統 soft：每 7 天 block 休假少於 2 天加懲罰，鼓勵至少 2 天休假
    for w in range(num_weeks):
        block = range(w * 7, (w + 1) * 7)
        for e in range(num_employees):
            rest_count = sum(work[e, SHIFT_OFF, d] for d in block)
            under_rest = model.new_int_var(0, 2, f"under_rest_{e}_{w}")
            diff = model.new_int_var(-7, 2, f"diff_{e}_{w}")
            model.add(diff == 2 - rest_count)
            model.add_max_equality(under_rest, [diff, model.new_constant(0)])
            obj_terms.append(under_rest * 3)

    if obj_terms:
        model.minimize(sum(obj_terms))

    # 求解
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = SOLVER_TIMEOUT
    status_code = solver.solve(model)

    status_map = {
        cp_model.OPTIMAL: "optimal",
        cp_model.FEASIBLE: "feasible",
        cp_model.INFEASIBLE: "infeasible",
        cp_model.MODEL_INVALID: "infeasible",
        cp_model.UNKNOWN: "infeasible",
    }
    status = status_map.get(status_code, "infeasible")

    if status == "infeasible":
        return {
            "period": period,
            "solved_at": datetime.now().isoformat(),
            "status": "infeasible",
            "schedule": [],
            "violations": [],
            "conflicts": ["無法在現有約束下找到可行解，請護理長放寬硬性限制"],
        }

    # 從求解結果提取排班
    schedule = []
    for e, emp_id in enumerate(employees):
        days = []
        for d in range(num_days):
            for s in range(NUM_SHIFTS):
                if solver.boolean_value(work[e, s, d]):
                    days.append(SHIFT_NAMES[s])
                    break
        schedule.append({"employee_id": emp_id, "days": days})

    return {
        "period": period,
        "solved_at": datetime.now().isoformat(),
        "status": status,
        "schedule": schedule,
        "violations": [],
        "conflicts": [],
    }
