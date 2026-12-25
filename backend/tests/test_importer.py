import datetime

from fastapi.testclient import TestClient
import pytest

import app.main as main_module
from app import database, security
from app.importer import mark_duplicates, parse_statement, suggest_category
from app.main import app

client = TestClient(app)
TODAY = datetime.date(2026, 6, 30)


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(security, "SECRET_KEY", "test-secret-key-for-tests-only-0123456789")
    database.init_db()


def headers():
    token = client.post("/demo-login").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def parse(text):
    return parse_statement(text, today=TODAY)


def test_signed_amount_layout():
    r = parse("Date,Description,Amount\n2026-06-01,Zomato order,-450.50\n2026-06-02,Salary June,60000\n")
    assert [(x["kind"], x["amount"], x["category"]) for x in r["rows"]] == [
        ("expense", 450.5, "Dining"), ("income", 60000.0, "Salary"),
    ]


def test_debit_credit_layout_with_bank_preamble_and_indian_dates():
    text = (
        "Account Statement\nCustomer: Test\n\n"
        "Txn Date,Value Date,Description,Debit,Credit,Balance\n"
        '05/06/2026,05/06/2026,UPI/123/UBER TRIP,"1,250.00",,10000\n'
        "06/06/2026,06/06/2026,NEFT salary,,50000.00,60000\n"
        "Total,,,1250,50000,\n"
    )
    r = parse(text)
    assert len(r["rows"]) == 2
    assert r["rows"][0]["date"] == "2026-06-05" and r["rows"][0]["amount"] == 1250
    assert r["rows"][0]["category"] == "Transport"
    assert r["rows"][1]["kind"] == "income"


def test_type_column_and_dr_cr_suffix():
    r = parse("Date;Details;Amount;Type\n01-06-2026;Rent;15000;DR\n02-06-2026;Refund;200 Cr;\n")
    assert [x["kind"] for x in r["rows"]] == ["expense", "income"]


def test_rupee_symbols_and_brackets():
    r = parse("Date,Description,Amount\n2026-06-01,A,₹1,200\n2026-06-02,B,(300)\n")
    assert r["rows"][1]["kind"] == "expense" and r["rows"][1]["amount"] == 300


def test_bad_rows_are_reported_not_crashing():
    r = parse("Date,Description,Amount\nnot a date,X,100\n2026-06-01,Y,abc\n2031-01-01,Z,5\n2026-06-03,ok,10\n")
    assert len(r["rows"]) == 1
    assert r["errors"] and r["skipped"] == 3


def test_missing_columns_message():
    r = parse("Name,Colour\nA,red\n")
    assert r["rows"] == [] and "Could not find" in r["errors"][0]


def test_row_limit():
    lines = "\n".join("2026-06-01,Item,-1" for _ in range(600))
    r = parse("Date,Description,Amount\n" + lines)
    assert len(r["rows"]) == 500 and r["truncated"]


def test_categories_use_whole_words():
    assert suggest_category("Coca Cola shop", "expense") == "Other"
    assert suggest_category("OLA CABS", "expense") == "Transport"
    assert suggest_category("Jiomart", "expense") == "Groceries"
    assert suggest_category("Random", "income") == "Income"


def test_duplicates_are_matched_one_to_one():
    rows = [{"date": "2026-06-01", "kind": "expense", "amount": 5.0} for _ in range(2)]
    existing = [{"date": "2026-06-01", "kind": "expense", "amount": 5.0}]
    assert [r["duplicate"] for r in mark_duplicates(rows, existing)] == [True, False]


def test_endpoints_need_login():
    assert client.post("/import/preview", json={"csv_text": "x"}).status_code == 401
    assert client.post("/transactions/bulk", json={"rows": []}).status_code == 401


def test_preview_then_import_then_duplicate_flag():
    h = headers()
    csv_text = "Date,Description,Amount\n2026-06-01,Netflix,-199\n"
    first = client.post("/import/preview", headers=h, json={"csv_text": csv_text}).json()
    assert first["rows"][0]["category"] == "Entertainment" and first["rows"][0]["duplicate"] is False
    row = first["rows"][0]
    body = {"rows": [{"date": row["date"], "category": row["category"], "kind": row["kind"], "amount": row["amount"]}]}
    assert client.post("/transactions/bulk", headers=h, json=body).json() == {"imported": 1}
    again = client.post("/import/preview", headers=h, json={"csv_text": csv_text}).json()
    assert again["rows"][0]["duplicate"] is True


def test_bulk_validation_and_cap(monkeypatch):
    h = headers()
    bad = {"rows": [{"date": "2026-06-01", "category": "   ", "kind": "expense", "amount": 5}]}
    assert client.post("/transactions/bulk", headers=h, json=bad).status_code == 400
    zero = {"rows": [{"date": "2026-06-01", "category": "X", "kind": "expense", "amount": 0}]}
    assert client.post("/transactions/bulk", headers=h, json=zero).status_code == 422
    monkeypatch.setattr(main_module, "MAX_TRANSACTIONS", 25)
    ok = {"rows": [{"date": "2026-06-01", "category": "X", "kind": "expense", "amount": 5}] * 5}
    assert client.post("/transactions/bulk", headers=h, json=ok).status_code == 201
    assert client.post("/transactions/bulk", headers=h, json=ok).status_code == 400