# tests/test_api.py
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from backend.main import app
from backend.database import init_db

client = TestClient(app)

PERIOD = "2026-03-01_2026-03-31"

@pytest.fixture
def fresh_client():
    """每個測試前重置 DB，回傳乾淨的 TestClient"""
    init_db()
    return TestClient(app)

def setup_function():
    init_db()

def test_parse_returns_structure():
    """/parse 應回傳包含 hard/soft/uncertain 的 JSON"""
    mock_result = {
        "employee_id": "nurse_01", "period": PERIOD,
        "hard": [], "soft": [], "uncertain": []
    }
    with patch("backend.main.parse_preference", return_value=mock_result):
        res = client.post("/parse", json={
            "employee_id": "nurse_01",
            "period": PERIOD,
            "text": "我週三不能上班",
        })
    assert res.status_code == 200
    data = res.json()
    assert "hard" in data and "soft" in data and "uncertain" in data

def test_confirm_returns_ok():
    """/confirm 應儲存成功並回傳 status ok"""
    res = client.post("/confirm", json={
        "employee_id": "nurse_01",
        "period": PERIOD,
        "hard": [],
        "soft": [],
        "original_text": "我週三不能上班",
    })
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

def test_schedule_not_found_returns_404():
    """/schedule 在無排班結果時應回傳 404"""
    res = client.get("/schedule?period=9999-01-01_9999-01-31")
    assert res.status_code == 404

def test_seed_demo_loads_12_preferences():
    """/seed-demo 應載入 12 筆示範偏好並回傳 seeded=12"""
    res = client.post(f"/seed-demo?period={PERIOD}")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["seeded"] == 12

def test_employees_returns_12():
    """/employees 應回傳 12 名護理師"""
    res = client.get("/employees")
    assert res.status_code == 200
    employees = res.json()["employees"]
    assert len(employees) == 12
    assert "nurse_01" in employees
    assert "nurse_12" in employees

def test_get_preferences_returns_all_employees(fresh_client):
    """GET /preferences 應回傳所有 12 位員工（含無偏好者）"""
    r = fresh_client.get("/preferences?period=2026-03-01_2026-03-31")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 12
    for entry in data:
        assert "employee_id" in entry
        assert "hard" in entry
        assert "soft" in entry

def test_clear_deletes_preferences_and_schedules(fresh_client):
    """POST /clear 應清除偏好與班表"""
    # 先植入資料
    period = "2026-03-01_2026-03-31"
    fresh_client.post(f"/seed-demo?period={period}")
    # 清除
    r = fresh_client.post(f"/clear?period={period}")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["cleared_preferences"] == 12   # seed-demo 載入 12 筆偏好
    assert "cleared_schedules" in data          # 必須有此欄位
    assert data["cleared_schedules"] == 0       # 未排班，schedules 應為 0
    # 清除後 preferences 應為空（每人 hard/soft 都空）
    prefs = fresh_client.get(f"/preferences?period={period}").json()
    assert all(len(e["hard"]) == 0 and len(e["soft"]) == 0 for e in prefs)
