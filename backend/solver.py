from ortools.sat.python import cp_model
from datetime import date, datetime
from backend.config import (
    SHIFT_NAMES, SHIFT_OFF, SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT,
    MIN_STAFF, EMPLOYEES, SOLVER_TIMEOUT
)

NUM_SHIFTS = 4


def solve(period: str, preferences: list[dict], constraints: list[dict] | None = None) -> dict:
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
    # start_weekday 已移除（v3 改用 calendar day index）

    # 建立 constraints 查找表（key → constraint）
    # constraints=None 時使用 hardcode 預設值（向後相容）
    cmap: dict = {}
    if constraints:
        for c in constraints:
            cmap[c["key"]] = c

    def _val(key: str, param: str, default):
        """從 cmap 取得參數值；若 key 不存在或停用則回傳 default"""
        c = cmap.get(key)
        if c and c.get("enabled"):
            return c["params"].get(param, default)
        return default

    def _enabled(key: str) -> bool:
        """回傳規則是否啟用（cmap 不存在時視為啟用，保持預設行為）"""
        c = cmap.get(key)
        if c is None:
            return True   # 未傳入 constraints 時，預設全部啟用
        return bool(c.get("enabled"))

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
    if _enabled("min_staff"):
        morning_min = _val("min_staff", "morning", MIN_STAFF[SHIFT_MORNING])
        afternoon_min = _val("min_staff", "afternoon", MIN_STAFF[SHIFT_AFTERNOON])
        night_min = _val("min_staff", "night", MIN_STAFF[SHIFT_NIGHT])
        staff_mins = {SHIFT_MORNING: morning_min, SHIFT_AFTERNOON: afternoon_min, SHIFT_NIGHT: night_min}
        for s, min_count in staff_mins.items():
            for d in range(num_days):
                model.add(sum(work[e, s, d] for e in range(num_employees)) >= min_count)

    # 換班間隔禁止（勞基法第 34 條）：mandatory，永遠套用，不可停用
    for e in range(num_employees):
        for d in range(num_days - 1):
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_MORNING, d+1] <= 1)
            model.add(work[e, SHIFT_AFTERNOON, d] + work[e, SHIFT_NIGHT, d+1] <= 1)
            model.add(work[e, SHIFT_NIGHT, d] + work[e, SHIFT_AFTERNOON, d+1] <= 1)

    # 連續工作上限（滑動視窗）
    if _enabled("max_consecutive_work"):
        max_work = _val("max_consecutive_work", "value", 6)
        window = max_work + 1
        for e in range(num_employees):
            for start_d in range(num_days - max_work):
                model.add(
                    sum(
                        work[e, s, start_d + d]
                        for d in range(window)
                        for s in range(1, NUM_SHIFTS)
                    ) <= max_work
                )

    # 連續夜班上限（滑動視窗）
    if _enabled("max_consecutive_night"):
        max_night = _val("max_consecutive_night", "value", 4)
        for e in range(num_employees):
            for start_d in range(num_days - max_night):
                model.add(
                    sum(work[e, SHIFT_NIGHT, start_d + d] for d in range(max_night + 1)) <= max_night
                )

    # 連續休假上限（滑動視窗）
    if _enabled("max_consecutive_off"):
        max_off = _val("max_consecutive_off", "value", 2)
        window_off = max_off + 1
        for e in range(num_employees):
            for start_d in range(num_days - max_off):
                model.add(
                    sum(work[e, SHIFT_OFF, start_d + d] for d in range(window_off)) <= max_off
                )

    # 每 7 天 block 的週約束
    num_weeks = num_days // 7
    remainder = num_days % 7

    for w in range(num_weeks):
        block = range(w * 7, (w + 1) * 7)
        for e in range(num_employees):
            # 每週至少休假
            if _enabled("min_weekly_off"):
                min_off = _val("min_weekly_off", "value", 1)
                model.add(sum(work[e, SHIFT_OFF, d] for d in block) >= min_off)
            # 每週夜班上限
            if _enabled("max_weekly_night"):
                max_wn = _val("max_weekly_night", "value", 4)
                model.add(sum(work[e, SHIFT_NIGHT, d] for d in block) <= max_wn)

    # 尾巴 block（不足 7 天，比例縮放）
    if remainder >= 2:
        tail_start = num_weeks * 7
        tail_days = range(tail_start, num_days)
        if _enabled("max_weekly_night"):
            max_wn = _val("max_weekly_night", "value", 4)
            tail_night_max = max(1, round(max_wn * remainder / 7))
            for e in range(num_employees):
                model.add(sum(work[e, SHIFT_NIGHT, d] for d in tail_days) <= tail_night_max)

    # 自訂規則：整期夜班上限（max_monthly_night）
    for c in (constraints or []):
        if c["key"] == "max_monthly_night" and c.get("enabled"):
            max_mn = c["params"].get("value", 31)
            for e in range(num_employees):
                model.add(sum(work[e, SHIFT_NIGHT, d] for d in range(num_days)) <= max_mn)

    # 偏好約束
    # day 欄位為 calendar day index（0=period 第 1 天），None 表示套用全部天數
    def apply_days(day) -> list[int]:
        """回傳要套用的天數列表：指定 calendar day index 或全部天數"""
        if day is None:
            return list(range(num_days))
        if isinstance(day, int) and 0 <= day < num_days:
            return [day]
        return []  # 超出範圍，忽略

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
            days_to_apply = apply_days(day)
            for d in days_to_apply:
                obj_terms.append(work[e, s, d] * (-weight))

        # 硬約束
        for hard in pref.get("hard", []):
            if hard.get("type") != "unavailable":
                continue
            day = hard.get("day")
            shift_char = hard.get("shift")
            days_to_apply = apply_days(day)
            for d in days_to_apply:
                if shift_char and shift_char in SHIFT_NAMES:
                    s = SHIFT_NAMES.index(shift_char)
                    model.add(work[e, s, d] == 0)
                else:
                    # 整天不可用，強制排休
                    model.add(work[e, SHIFT_OFF, d] == 1)

    # 系統 soft：每 7 天 block 休假少於 target 天加懲罰，鼓勵足夠休假
    if _enabled("soft_weekly_off"):
        soft_target = _val("soft_weekly_off", "target", 2)
        soft_penalty = _val("soft_weekly_off", "penalty", 3)
        for w in range(num_weeks):
            block = range(w * 7, (w + 1) * 7)
            for e in range(num_employees):
                rest_count = sum(work[e, SHIFT_OFF, d] for d in block)
                under_rest = model.new_int_var(0, soft_target, f"under_rest_{e}_{w}")
                diff = model.new_int_var(-7, soft_target, f"diff_{e}_{w}")
                model.add(diff == soft_target - rest_count)
                model.add_max_equality(under_rest, [diff, model.new_constant(0)])
                obj_terms.append(under_rest * soft_penalty)

    # 系統 soft：班別連續性，非主力班別天數加懲罰
    if _enabled("soft_shift_continuity"):
        continuity_penalty = _val("soft_shift_continuity", "penalty", 3)
        WORK_SHIFTS = [SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT]  # 排除休假
        for e in range(num_employees):
            # 各班別累計天數
            counts = [
                model.new_int_var(0, num_days, f"cnt_{e}_{s}")
                for s in WORK_SHIFTS
            ]
            for i, s in enumerate(WORK_SHIFTS):
                model.add(counts[i] == sum(work[e, s, d] for d in range(num_days)))
            # 主力班別天數 = 三者最大值
            max_count = model.new_int_var(0, num_days, f"max_cnt_{e}")
            model.add_max_equality(max_count, counts)
            # 總上班天數
            total_work = model.new_int_var(0, num_days, f"total_work_{e}")
            model.add(total_work == sum(counts))
            # 非主力班別天數 = 總上班天數 - 主力天數
            non_dominant = model.new_int_var(0, num_days, f"non_dom_{e}")
            model.add(non_dominant == total_work - max_count)
            obj_terms.append(non_dominant * continuity_penalty)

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
