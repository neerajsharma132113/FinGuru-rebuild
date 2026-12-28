import os

import pytest

from app import database

TEST_URL = os.getenv("TEST_DATABASE_URL")


@pytest.fixture(autouse=True)
def database_backend(monkeypatch):
    """Tests use SQLite by default. Set TEST_DATABASE_URL to run them on PostgreSQL instead.

    DATABASE_URL (your real database) is always ignored while tests run.
    """
    database._initialized.clear()
    for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    from app import llm
    llm.reset_limits()
    if not TEST_URL:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        yield
        return

    name = TEST_URL.split("?")[0].rsplit("/", 1)[-1]
    assert "test" in name, "TEST_DATABASE_URL must point to a database with 'test' in its name"
    monkeypatch.setenv("DATABASE_URL", TEST_URL)

    import psycopg

    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    yield