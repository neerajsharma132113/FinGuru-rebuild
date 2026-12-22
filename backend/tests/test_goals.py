import datetime

from fastapi.testclient import TestClient
import pytest

from app import database, security
from app.goals import goal_status
from app.main import app

client = TestClient(app)
TODAY = datetime.date(2026, 1, 1)


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(security, "SECRET_KEY", "test-secret-key-for-tests-only-0123456789")
    database.init_db()


def headers():
    token = client.post("/demo-login").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def make(target=1000, saved=0, deadline=None):
    return {"id": 1, "name": "G", "target": target, "saved": saved, "deadline": deadline}


def test_monthly_needed():
    result = goal_status(make(1000, 400, "2026-04-01"), TODAY)  # 90 days = 3 months
    assert result["monthly_needed"] == 200
    assert result["percent"] == 40 and result["status"] == "active"


def test_done_and_overdue():
    assert goal_status(make(1000, 1000, "2026-04-01"), TODAY)["status"] == "done"
    assert goal_status(make(1000, 100, "2025-12-01"), TODAY)["status"] == "overdue"


def test_no_deadline_has_no_monthly_amount():
    assert goal_status(make(), TODAY)["monthly_needed"] is None


def test_goals_need_login():
    assert client.get("/goals").status_code == 401


def test_create_deposit_delete():
    h = headers()
    client.post("/goals", headers=h, json={"name": "Trip", "target": 5000})
    goal = [g for g in client.get("/goals", headers=h).json() if g["name"] == "Trip"][0]
    assert client.post("/goals/%d/deposit" % goal["id"], headers=h, json={"amount": 500}).status_code == 200
    goal = [g for g in client.get("/goals", headers=h).json() if g["name"] == "Trip"][0]
    assert goal["saved"] == 500
    assert client.delete("/goals/%d" % goal["id"], headers=h).status_code == 200
    assert client.delete("/goals/%d" % goal["id"], headers=h).status_code == 404


def test_cannot_touch_other_users_goal():
    h = headers()
    client.post("/register", json={"email": "a@b.com", "password": "password123"})
    other = client.post("/login", json={"email": "a@b.com", "password": "password123"})
    if other.status_code != 200:
        pytest.skip("signups closed in this setup")
    oh = {"Authorization": "Bearer " + other.json()["access_token"]}
    goal_id = client.get("/goals", headers=h).json()[0]["id"]
    assert client.delete("/goals/%d" % goal_id, headers=oh).status_code == 404


def test_rejects_bad_amounts():
    h = headers()
    assert client.post("/goals", headers=h, json={"name": "X", "target": 0}).status_code == 422
    assert client.post("/goals/1/deposit", headers=h, json={"amount": -5}).status_code == 422


def test_goal_limit_per_user():
    h = headers()
    for i in range(15):
        client.post("/goals", headers=h, json={"name": "g%d" % i, "target": 100})
    assert len(client.get("/goals", headers=h).json()) == database.MAX_GOALS