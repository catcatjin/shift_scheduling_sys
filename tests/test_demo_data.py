# tests/test_demo_data.py
# demo_data.py 的驗證測試

def test_demo_data_uses_calendar_day_index():
    """demo_data 所有 day 值應為 calendar day index（不使用 weekday index 0-6）

    以 2026-03-01 為 day 0，有效範圍為 0-30。
    但特別注意：nurse_03/04/07/09/11 的具體日期應展開為多個項目，
    不應使用單一的 weekday index (如 0,1,2,4,5,6 對應週一~週日)。
    """
    from backend.demo_data import DEMO_PREFERENCES

    # 需展開的護理師與其最小項目數（已從 weekday 展開為 calendar day）
    expected_min_counts = {
        "nurse_03": {"hard": 4, "soft": 0},   # 週五×4 = 4 筆
        "nurse_04": {"hard": 0, "soft": 4},   # 週六×4 = 4 筆
        "nurse_07": {"hard": 9, "soft": 0},   # 週六×4 + 週日×5 = 9 筆
        "nurse_09": {"hard": 4, "soft": 0},   # 週三×4 = 4 筆
        "nurse_11": {"hard": 10, "soft": 0},  # 週一×5 + 週二×5 = 10 筆
    }

    for pref in DEMO_PREFERENCES:
        emp = pref["employee_id"]

        # 驗證 hard constraints 的 day 範圍
        for h in pref.get("hard", []):
            day = h.get("day")
            if day is not None:
                assert 0 <= day <= 30, (
                    f"{emp} hard day={day} 超出 31 天範圍（應為 0-30）"
                )

        # 驗證 soft constraints 的 day 範圍
        for s in pref.get("soft", []):
            day = s.get("day")
            if day is not None:
                assert 0 <= day <= 30, (
                    f"{emp} soft day={day} 超出 31 天範圍（應為 0-30）"
                )

        # 驗證需展開護理師的項目數量
        if emp in expected_min_counts:
            expected = expected_min_counts[emp]
            actual_hard = len(pref.get("hard", []))
            actual_soft = len(pref.get("soft", []))
            assert actual_hard >= expected["hard"], (
                f"{emp} hard 項目數 {actual_hard} < 預期最少 {expected['hard']}，"
                f"應已展開為 calendar day index"
            )
            assert actual_soft >= expected["soft"], (
                f"{emp} soft 項目數 {actual_soft} < 預期最少 {expected['soft']}，"
                f"應已展開為 calendar day index"
            )
