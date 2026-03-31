from datetime import date, timedelta
from backend.solver import solve


def _period(start_date: str, days: int) -> str:
    """建立 period 字串的輔助函式"""
    start = date.fromisoformat(start_date)
    end = start + timedelta(days=days - 1)
    return f"{start}_{end}"


def test_solve_returns_valid_schedule():
    """基本求解：12 人 7 天，無特殊偏好，應回傳 optimal 或 feasible"""
    period = _period("2026-03-02", 7)  # 週一起算，剛好 1 週
    result = solve(period=period, preferences=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 12
    for entry in result["schedule"]:
        assert len(entry["days"]) == 7
        assert all(d in ("O", "M", "A", "N") for d in entry["days"])


def test_solve_28_days():
    """28 天（4 週）排班應回傳 optimal 或 feasible，且每人 28 天班表"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 12
    for entry in result["schedule"]:
        assert len(entry["days"]) == 28


def test_no_consecutive_night_then_morning():
    """夜班後不能排早班（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for i in range(27):
            assert not (days[i] == "N" and days[i+1] == "M"), \
                f"{entry['employee_id']}: 夜班後接早班違規 day {i}"


def test_at_least_one_day_off_per_week():
    """每 7 天 block 至少 1 天休（28 天 = 4 個 block）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for w in range(4):
            block = days[w*7:(w+1)*7]
            assert block.count("O") >= 1, \
                f"{entry['employee_id']}: 第 {w+1} 週缺少休假日"


def test_max_4_nights_per_week():
    """每 7 天 block 夜班不超過 4 天（28 天 = 4 個 block）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for w in range(4):
            block = days[w*7:(w+1)*7]
            assert block.count("N") <= 4, \
                f"{entry['employee_id']}: 第 {w+1} 週夜班超過 4 天"


def test_max_6_consecutive_working_days():
    """連續工作不超過 6 天（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d != "O":
                consecutive += 1
                assert consecutive <= 6, f"{entry['employee_id']}: 連續工作超過 6 天"
            else:
                consecutive = 0


def test_max_consecutive_nights():
    """連續夜班不超過 4 天（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d == "N":
                consecutive += 1
                assert consecutive <= 4, f"{entry['employee_id']}: 連續夜班超過 4 天"
            else:
                consecutive = 0


def test_max_consecutive_off():
    """連續休假不超過 2 天（28 天）"""
    period = _period("2026-03-02", 28)
    result = solve(period=period, preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d == "O":
                consecutive += 1
                assert consecutive <= 2, f"{entry['employee_id']}: 連續休假超過 2 天"
            else:
                consecutive = 0


def test_solve_31_days():
    """31 天（4 週 + 3 天尾巴）排班應回傳 optimal 或 feasible（尾巴不強制休假）"""
    period = "2026-03-01_2026-03-31"  # 3/1=週日，4完整週+3天尾巴
    result = solve(period=period, preferences=[])
    assert result["status"] in ("optimal", "feasible"), \
        f"31天排班不應無解（status={result['status']}）"
    assert len(result["schedule"]) == 12
    for entry in result["schedule"]:
        assert len(entry["days"]) == 31


def test_hard_constraint_respected():
    """硬約束應被遵守：nurse_01 整週請假 → 全排休"""
    period = _period("2026-03-02", 7)
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": None, "shift": None, "type": "unavailable", "note": "請假"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    if result["status"] in ("optimal", "feasible"):
        nurse01 = next(e for e in result["schedule"] if e["employee_id"] == "nurse_01")
        assert all(d == "O" for d in nurse01["days"]), "nurse_01 應全部排休"


def test_calendar_day_hard_constraint():
    """calendar day index 硬約束：nurse_01 第 0 天整天不可 → 排休"""
    period = _period("2026-03-02", 7)  # day 0 = 3/2（週一）
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": 0, "shift": None, "type": "unavailable", "note": "3/2 不能上班"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    if result["status"] in ("optimal", "feasible"):
        nurse01 = next(e for e in result["schedule"] if e["employee_id"] == "nurse_01")
        assert nurse01["days"][0] == "O", "nurse_01 第 0 天應為休假"


def test_calendar_day_out_of_range_ignored():
    """超出 period 範圍的 day 值應自動忽略，不報錯"""
    period = _period("2026-03-02", 7)
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": 999, "shift": None, "type": "unavailable", "note": "超出範圍"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    assert result["status"] in ("optimal", "feasible"), "超出範圍的 day 不應導致錯誤"


def test_day_null_applies_to_all_days():
    """day: null 應套用至全部天數"""
    period = _period("2026-03-02", 7)
    prefs = [{
        "employee_id": "nurse_01",
        "hard": [{"day": None, "shift": "N", "type": "unavailable", "note": "整週不排夜班"}],
        "soft": [],
    }]
    result = solve(period=period, preferences=prefs)
    if result["status"] in ("optimal", "feasible"):
        nurse01 = next(e for e in result["schedule"] if e["employee_id"] == "nurse_01")
        assert all(d != "N" for d in nurse01["days"]), "nurse_01 整週不應有夜班"


def test_solve_with_constraints_empty_list():
    """傳入空 constraints list，行為應與不傳相同（使用預設值）"""
    period = _period("2026-03-02", 7)
    result = solve(period=period, preferences=[], constraints=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 12


def test_solve_with_constraints_disabled_min_staff():
    """停用 min_staff 約束後仍可解（夜班最低 0 人）"""
    period = _period("2026-03-02", 7)
    constraints = [
        {"key": "min_staff", "enabled": False, "params": {"morning": 4, "afternoon": 3, "night": 2}, "group_type": "adjustable"},
    ]
    result = solve(period=period, preferences=[], constraints=constraints)
    assert result["status"] in ("optimal", "feasible")


def test_solve_with_constraints_strict_night_limit():
    """每7天夜班上限設為 2，solver 應仍可解且每人夜班不超過 2"""
    period = _period("2026-03-02", 7)
    constraints = [
        {"key": "max_weekly_night", "enabled": True, "params": {"value": 2}, "group_type": "adjustable"},
    ]
    result = solve(period=period, preferences=[], constraints=constraints)
    assert result["status"] in ("optimal", "feasible")
    # 驗證每人 7 天內夜班 ≤ 2
    for entry in result["schedule"]:
        night_count = sum(1 for d in entry["days"] if d == "N")
        assert night_count <= 2, f"{entry['employee_id']} 夜班 {night_count} 天，超過上限 2"


def test_solve_with_max_monthly_night():
    """自訂規則 max_monthly_night=2，整期夜班不超過 2 次"""
    period = _period("2026-03-02", 7)
    constraints = [
        {"key": "max_monthly_night", "enabled": True, "params": {"value": 2}, "group_type": "custom"},
    ]
    result = solve(period=period, preferences=[], constraints=constraints)
    assert result["status"] in ("optimal", "feasible")
    for entry in result["schedule"]:
        night_count = sum(1 for d in entry["days"] if d == "N")
        assert night_count <= 2, f"{entry['employee_id']} 夜班 {night_count} 天，超過上限 2"
