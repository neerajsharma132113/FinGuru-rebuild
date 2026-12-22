from fastapi.testclient import TestClient
import pytest

from app import database, security
from app.budgets import budget_status
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(security, "SECRET_KEY", "test-secret-key-for-tests-only-0123456789")
    database.init_db()


def headers():
    token = client.post("/demo-login").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def test_status_levels():
    budgets = [
        {"category": "A", "limit": 100},
        {"category": "B", "limit": 100},
        {"category": "C", "limit": 100},
    ]
    result = budget_status(budgets, {"a": 50, "b": 80, "c": 100})
    assert [r["status"] for r in result] == ["ok", "warning", "over"]
    assert result[2]["remaining"] == 0


def test_no_spending_is_ok():
    result = budget_status([{"category": "Food", "limit": 500}], {})
    assert result[0]["spent"] == 0 and result[0]["status"] == "ok"


def test_budgets_need_login():
    assert client.get("/budgets").status_code == 401


def test_set_update_and_delete_budget():
    h = headers()
    client.put("/budgets", headers=h, json={"category": "Travel", "limit": 1000})
    client.put("/budgets", headers=h, json={"category": "travel", "limit": 2000})
    rows = [b for b in client.get("/budgets", headers=h).json() if b["category"].lower() == "travel"]
    assert len(rows) == 1 and rows[0]["limit"] == 2000
    assert client.delete("/budgets/Travel", headers=h).status_code == 200
    assert client.delete("/budgets/Travel", headers=h).status_code == 404


def test_rejects_bad_limit():
    h = headers()
    assert client.put("/budgets", headers=h, json={"category": "X", "limit": 0}).status_code == 422


def test_spending_counts_only_this_month_expenses():
    import datetime
    h = headers()
    today = datetime.date.today()
    client.put("/budgets", headers=h, json={"category": "Gym", "limit": 100})
    for kind, date, amount in [
        ("expense", str(today), 90),
        ("expense", "2020-01-05", 500),  # old month, ignored
        ("income", str(today), 500),     # income, ignored
    ]:
        client.post("/transactions", headers=h, json={"date": date, "category": "Gym", "kind": kind, "amount": amount})
    gym = [b for b in client.get("/budgets", headers=h).json() if b["category"] == "Gym"][0]
    assert gym["spent"] == 90 and gym["status"] == "warning"


def test_budget_limit_per_user():
    h = headers()
    for i in range(30):
        client.put("/budgets", headers=h, json={"category": "cat" + str(i), "limit": 10})
    assert len(client.get("/budgets", headers=h).json()) == database.MAX_BUDGETS