# tests/test_api.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from backend.main import app
from backend.database import init_db

client = TestClient(app)

def setup_function():
    init_db()

def test_parse_returns_structure():
    """/parse 應回傳包含 hard/soft/uncertain 的 JSON"""
    mock_result = {
        "employee_id": "nurse_01", "week": "2026-W14",
        "hard": [], "soft": [], "uncertain": []
    }
    with patch("backend.main.parse_preference", return_value=mock_result):
        res = client.post("/parse", json={
            "employee_id": "nurse_01",
            "week": "2026-W14",
            "text": "我週三不能上班"
        })
    assert res.status_code == 200
    data = res.json()
    assert "hard" in data and "soft" in data and "uncertain" in data

def test_confirm_returns_ok():
    """/confirm 應儲存成功並回傳 status ok"""
    res = client.post("/confirm", json={
        "employee_id": "nurse_01",
        "week": "2026-W14",
        "hard": [],
        "soft": [],
        "original_text": "我週三不能上班"
    })
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

def test_schedule_not_found_returns_404():
    """/schedule 在無排班結果時應回傳 404"""
    res = client.get("/schedule?week=2099-W99")
    assert res.status_code == 404
