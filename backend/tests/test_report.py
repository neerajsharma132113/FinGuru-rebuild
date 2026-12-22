from fastapi.testclient import TestClient
import pytest

from app import database, security
from app.main import app
from app.report import build_report, month_csv

client = TestClient(app)

DATA = [
    {"id": 1, "date": "2026-03-01", "category": "Salary", "kind": "income", "amount": 1000},
    {"id": 2, "date": "2026-03-05", "category": "Food", "kind": "expense", "amount": 300},
    {"id": 3, "date": "2026-03-09", "category": "food", "kind": "expense", "amount": 100},
    {"id": 4, "date": "2026-03-10", "category": "Rent", "kind": "expense", "amount": 100},
    {"id": 5, "date": "2026-02-10", "category": "Food", "kind": "expense", "amount": 999},
]


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(security, "SECRET_KEY", "test-secret-key-for-tests-only-0123456789")
    database.init_db()


def headers():
    token = client.post("/demo-login").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def test_report_numbers():
    r = build_report(DATA, "2026-03")
    assert r["income"] == 1000 and r["expenses"] == 500 and r["savings"] == 500
    assert r["savings_rate"] == 50 and r["transaction_count"] == 4
    assert r["top_categories"][0] == {"category": "Food", "amount": 400, "percent": 80}


def test_empty_month_has_no_rate():
    r = build_report(DATA, "2030-01")
    assert r["savings_rate"] is None and r["top_categories"] == []


def test_csv_blocks_formulas():
    rows = [{"id": 1, "date": "2026-03-01", "category": "=1+1", "kind": "expense", "amount": 5}]
    assert "'=1+1" in month_csv(rows, "2026-03")


def test_report_needs_login():
    assert client.get("/report").status_code == 401
    assert client.get("/report/csv").status_code == 401


def test_report_endpoint_for_demo():
    r = client.get("/report", headers=headers()).json()
    assert r["transaction_count"] > 0 and "budgets" in r


def test_csv_endpoint_downloads():
    response = client.get("/report/csv", headers=headers())
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.text.startswith("Date,Category,Type,Amount (INR)")


def test_bad_month_rejected():
    assert client.get("/report?month=2026-13", headers=headers()).status_code == 422