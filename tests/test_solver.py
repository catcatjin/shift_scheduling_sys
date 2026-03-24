from backend.solver import solve


def test_solve_returns_valid_schedule():
    """基本求解：5 人 1 週，無特殊偏好，應回傳 optimal 或 feasible"""
    result = solve(week="2026-W14", preferences=[])
    assert result["status"] in ("optimal", "feasible")
    assert len(result["schedule"]) == 5
    for entry in result["schedule"]:
        assert len(entry["days"]) == 7
        assert all(d in ("O", "M", "A", "N") for d in entry["days"])


def test_no_consecutive_night_then_morning():
    """夜班後不能排早班"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        for i in range(6):
            assert not (days[i] == "N" and days[i+1] == "M"), \
                f"{entry['employee_id']}: 夜班後接早班違規 day {i}"


def test_at_least_one_day_off_per_week():
    """每週至少 1 天休假"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        assert entry["days"].count("O") >= 1, \
            f"{entry['employee_id']}: 缺少休假日"


def test_max_6_consecutive_working_days():
    """連續工作不超過 6 天"""
    result = solve(week="2026-W14", preferences=[])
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
    """連續夜班不超過 4 天"""
    result = solve(week="2026-W14", preferences=[])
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
    """連續休假不超過 2 天"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        days = entry["days"]
        consecutive = 0
        for d in days:
            if d == "O":
                consecutive += 1
                assert consecutive <= 2, f"{entry['employee_id']}: 連續休假超過 2 天"
            else:
                consecutive = 0


def test_max_nights_per_week():
    """每週夜班不超過 4 天"""
    result = solve(week="2026-W14", preferences=[])
    for entry in result["schedule"]:
        night_count = entry["days"].count("N")
        assert night_count <= 4, f"{entry['employee_id']}: 夜班超過 4 天"
