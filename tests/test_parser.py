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
