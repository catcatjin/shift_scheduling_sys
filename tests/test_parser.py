# tests/test_parser.py
from unittest.mock import patch
from backend.parser import parse_preference

MOCK_RESPONSE = {
    "hard": [{"day": 2, "shift": None, "type": "unavailable", "note": "週三不能上班"}],
    "soft": [{"day": None, "shift": "M", "weight": 2, "note": "盡量排早班"}],
    "uncertain": []
}

def test_parse_returns_correct_structure():
    """解析結果應包含 hard/soft/uncertain 三個欄位"""
    with patch("backend.parser._call_llm", return_value=MOCK_RESPONSE):
        result = parse_preference(
            employee_id="nurse_01",
            period="2026-03-01_2026-03-31",
            text="我週三不能上班，其他時間盡量排早班"
        )
    assert "hard" in result
    assert "soft" in result
    assert "uncertain" in result

def test_parse_hard_constraint():
    """硬約束應正確解析 day 與 type"""
    with patch("backend.parser._call_llm", return_value=MOCK_RESPONSE):
        result = parse_preference("nurse_01", "2026-03-01_2026-03-31", "週三不能上班")
    assert result["hard"][0]["day"] == 2
    assert result["hard"][0]["type"] == "unavailable"

def test_parse_llm_failure_returns_uncertain():
    """LLM 失敗時應回傳 uncertain，不拋出例外"""
    with patch("backend.parser._call_llm", side_effect=Exception("timeout")):
        result = parse_preference("nurse_01", "2026-03-01_2026-03-31", "週三不能上班")
    assert result["hard"] == []
    assert result["soft"] == []
    assert len(result["uncertain"]) == 1
    assert result["uncertain"][0]["raw"] == "週三不能上班"


def test_period_to_date_context_has_day_index_table():
    """_period_to_date_context 應輸出完整 day 索引對照表"""
    from backend.parser import _period_to_date_context
    ctx = _period_to_date_context("2026-03-01_2026-03-31")
    # 應包含 day 0 和 day 30
    assert "day 0 = 2026-03-01" in ctx
    assert "day 30 = 2026-03-31" in ctx
    # 應包含星期標籤
    assert "週日" in ctx  # 2026-03-01 是週日
    assert "共 31 天" in ctx


def test_weekday_reference_returns_uncertain():
    """週三、週五 等星期敘述 → uncertain（無法確定是哪一天）"""
    # mock LLM 回傳 uncertain（模擬 Gemini 遵守新規則的行為）
    MOCK_UNCERTAIN = {
        "hard": [],
        "soft": [],
        "uncertain": [{"raw": "週三不能上班", "reason": "星期敘述無法確定是第幾天，請提供具體日期"}]
    }
    with patch("backend.parser._call_llm", return_value=MOCK_UNCERTAIN):
        result = parse_preference("nurse_01", "2026-03-01_2026-03-31", "週三不能上班")
    assert result["uncertain"], "星期模糊敘述應回傳 uncertain"
    assert result["hard"] == [], "不應有硬約束"
