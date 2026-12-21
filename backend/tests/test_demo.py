from fastapi.testclient import TestClient
import pytest

from app import database, security
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(security, "SECRET_KEY", "test-secret-key-for-tests-only-0123456789")
    database.init_db()


def demo_headers():
    token = client.post("/demo-login").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def test_demo_login_gives_sample_data():
    rows = client.get("/transactions", headers=demo_headers()).json()
    assert len(rows) == 18


def test_demo_data_is_reset_not_duplicated():
    headers = demo_headers()
    client.post("/transactions", headers=headers, json={
        "date": "2026-01-01", "category": "Junk", "kind": "expense", "amount": 1,
    })
    rows = client.get("/transactions", headers=demo_headers()).json()
    assert len(rows) == 18
    assert database.count_users() == 1


def test_demo_email_cannot_be_registered():
    response = client.post("/register", json={"email": "demo@local", "password": "password123"})
    assert response.status_code == 422