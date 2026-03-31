# tests/test_constraints.py
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.database import init_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db():
    """每個測試前重置 DB（含重新 seed constraints）"""
    # 先完整清除 constraints 表，確保測試隔離（init_db 只用 IF NOT EXISTS，不清 constraints）
    from backend.database import get_conn
    with get_conn() as conn:
        conn.execute("DROP TABLE IF EXISTS constraints")
    init_db()
    yield


def test_get_constraints_returns_9_builtins():
    """GET /constraints 應回傳 9 條內建規則"""
    res = client.get("/constraints")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 9
    keys = [c["key"] for c in data]
    assert "shift_transition" in keys
    assert "min_staff" in keys
    assert "soft_shift_continuity" in keys
    assert "soft_weekly_off" in keys


def test_get_constraints_order():
    """mandatory 規則應排在最前面"""
    res = client.get("/constraints")
    data = res.json()
    assert data[0]["group_type"] == "mandatory"


def test_patch_constraint_enabled():
    """PATCH /constraints/{id} 可更新 enabled"""
    res = client.get("/constraints")
    c = next(c for c in res.json() if c["key"] == "max_consecutive_work")
    patch_res = client.patch(f"/constraints/{c['id']}", json={"enabled": False})
    assert patch_res.status_code == 200
    assert patch_res.json()["enabled"] is False


def test_patch_constraint_params():
    """PATCH /constraints/{id} 可更新 params"""
    res = client.get("/constraints")
    c = next(c for c in res.json() if c["key"] == "max_weekly_night")
    patch_res = client.patch(f"/constraints/{c['id']}", json={"params": {"value": 3}})
    assert patch_res.status_code == 200
    assert patch_res.json()["params"]["value"] == 3


def test_patch_nonexistent_constraint_returns_404():
    """PATCH 不存在的 id 應回傳 404"""
    res = client.patch("/constraints/9999", json={"enabled": False})
    assert res.status_code == 404


def test_post_constraint_creates_custom():
    """POST /constraints 應新增自訂規則（is_builtin=False, enabled=False）"""
    body = {"key": "max_monthly_night", "label": "整期夜班上限", "params": {"value": 8}}
    res = client.post("/constraints", json=body)
    assert res.status_code == 201
    data = res.json()
    assert data["key"] == "max_monthly_night"
    assert data["is_builtin"] is False
    assert data["enabled"] is False


def test_delete_custom_constraint():
    """DELETE /constraints/{id} 可刪除自訂規則"""
    body = {"key": "max_monthly_night_2", "label": "測試規則", "params": {"value": 5}}
    create_res = client.post("/constraints", json=body)
    new_id = create_res.json()["id"]
    del_res = client.delete(f"/constraints/{new_id}")
    assert del_res.status_code == 204
    # 確認已刪除
    all_res = client.get("/constraints")
    ids = [c["id"] for c in all_res.json()]
    assert new_id not in ids


def test_delete_builtin_constraint_returns_403():
    """DELETE 內建規則應回傳 403"""
    res = client.get("/constraints")
    builtin = next(c for c in res.json() if c["is_builtin"])
    del_res = client.delete(f"/constraints/{builtin['id']}")
    assert del_res.status_code == 403


def test_solve_uses_constraints_from_db():
    """開始排班後應使用 DB 中的規則（停用 min_staff 後仍可解）"""
    res = client.get("/constraints")
    c = next(c for c in res.json() if c["key"] == "min_staff")
    client.patch(f"/constraints/{c['id']}", json={"enabled": False})
    solve_res = client.post("/solve", params={"period": "2026-03-02_2026-03-08"})
    assert solve_res.status_code == 200
    assert solve_res.json()["status"] in ("optimal", "feasible")
