from ortools.sat.python import cp_model
from datetime import datetime
from backend.config import (
    SHIFT_NAMES, SHIFT_OFF, SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT,
    MIN_STAFF, EMPLOYEES, SOLVER_TIMEOUT
)

NUM_DAYS = 7
NUM_SHIFTS = 4


def solve(week: str, preferences: list[dict]) -> dict:
    """
    執行排班求解。
    preferences: list of { employee_id, hard: [...], soft: [...] }
    回傳 ScheduleResponse-compatible dict
    """
    model = cp_model.CpModel()
    employees = EMPLOYEES
    num_employees = len(employees)
    emp_index = {e: i for i, e in enumerate(employees)}

    # 決策變數：work[e, s, d] = 1 表示員工 e 在第 d 天排 s 班
    work = {}
    for e in range(num_employees):
        for s in range(NUM_SHIFTS):
            for d in range(NUM_DAYS):
                work[e, s, d] = model.new_bool_var(f"work_{e}_{s}_{d}")

    # 每人每天只能排一個班
    for e in range(num_employees):
        for d in range(NUM_DAYS):
            model.add_exactly_one(work[e, s, d] for s in range(NUM_SHIFTS))

    # 每班最低人力需求
    for s, min_count in MIN_STAFF.items():
        for d in range(NUM_DAYS):
            model.add(
                sum(work[e, s, d] for e in range(num_employees)) >= min_count
            )

    # 換班間隔禁止（勞基法第 34 條）：夜班後不能接早班或下午班
    for e in range(num_employees):
        for d in range(NUM_DAYS - 1):
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)

    # 連續工作上限 6 天（勞基法第 36 條）
    # 對任意連續 7 天，工作天數不超過 6
    for e in range(num_employees):
        for start in range(NUM_DAYS - 6):
            model.add(
                sum(
                    work[e, s, start + d]
                    for d in range(7)
                    for s in range(1, NUM_SHIFTS)  # s=1,2,3 為有工作的班別
                ) <= 6
            )

    # 每週至少 1 天休假（hard）
    for e in range(num_employees):
        model.add(sum(work[e, SHIFT_OFF, d] for d in range(NUM_DAYS)) >= 1)

    # 每週夜班最多 4 天（hard）
    for e in range(num_employees):
        model.add(sum(work[e, SHIFT_NIGHT, d] for d in range(NUM_DAYS)) <= 4)

    # 連續休假上限 2 天（hard）：任意連續 3 天，休假不超過 2 天
    for e in range(num_employees):
        for start in range(NUM_DAYS - 2):
            model.add(
                sum(work[e, SHIFT_OFF, start + d] for d in range(3)) <= 2
            )

    # 連續夜班上限 4 天（hard）：任意連續 5 天，夜班不超過 4 天
    for e in range(num_employees):
        for start in range(NUM_DAYS - 4):
            model.add(
                sum(work[e, SHIFT_NIGHT, start + d] for d in range(5)) <= 4
            )

    # 軟約束（護理師偏好 + 系統建議）
    obj_terms = []

    for pref in preferences:
        emp_id = pref.get("employee_id")
        if emp_id not in emp_index:
            continue
        e = emp_index[emp_id]

        for soft in pref.get("soft", []):
            shift_char = soft.get("shift")
            day = soft.get("day")
            weight = soft.get("weight", 1)
            if shift_char is None or shift_char not in SHIFT_NAMES:
                continue
            s = SHIFT_NAMES.index(shift_char)
            days_to_apply = [day] if day is not None else list(range(NUM_DAYS))
            for d in days_to_apply:
                if 0 <= d < NUM_DAYS:
                    # 負號表示「希望排到此班」，最小化負值即最大化滿足度
                    obj_terms.append(work[e, s, d] * (-weight))

        for hard in pref.get("hard", []):
            if hard.get("type") == "unavailable":
                day = hard.get("day")
                shift_char = hard.get("shift")
                days_to_apply = [day] if day is not None else list(range(NUM_DAYS))
                for d in days_to_apply:
                    if 0 <= d < NUM_DAYS:
                        if shift_char and shift_char in SHIFT_NAMES:
                            s = SHIFT_NAMES.index(shift_char)
                            model.add(work[e, s, d] == 0)
                        else:
                            # 整天不可用，強制排休
                            model.add(work[e, SHIFT_OFF, d] == 1)

    # 系統 soft：每週休假少於 2 天加懲罰，鼓勵至少 2 天休假
    for e in range(num_employees):
        rest_count = sum(work[e, SHIFT_OFF, d] for d in range(NUM_DAYS))
        under_rest = model.new_int_var(0, 2, f"under_rest_{e}")
        # under_rest = max(0, 2 - rest_count)
        model.add_max_equality(under_rest, [2 - rest_count, model.new_constant(0)])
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
            "week": week,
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
        for d in range(NUM_DAYS):
            for s in range(NUM_SHIFTS):
                if solver.boolean_value(work[e, s, d]):
                    days.append(SHIFT_NAMES[s])
                    break
        schedule.append({"employee_id": emp_id, "days": days})

    return {
        "week": week,
        "solved_at": datetime.now().isoformat(),
        "status": status,
        "schedule": schedule,
        "violations": [],
        "conflicts": [],
    }
