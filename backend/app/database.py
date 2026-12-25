import os
import sqlite3

from app.config import DB_FILE

try:
    import psycopg
    from psycopg.rows import dict_row
    INTEGRITY_ERRORS = (sqlite3.IntegrityError, psycopg.IntegrityError)
except ImportError:  # SQLite-only setups do not need psycopg
    psycopg = None
    INTEGRITY_ERRORS = (sqlite3.IntegrityError,)

# Tables that were already created for this database (so we do not repeat it on every request)
_initialized = set()


def use_postgres():
    # Set DATABASE_URL to use PostgreSQL. Without it the app uses the SQLite file.
    return bool(os.getenv("DATABASE_URL"))


def _target():
    return os.getenv("DATABASE_URL") or DB_FILE


class _PostgresConnection:
    """Small wrapper so the rest of the code can keep using '?' placeholders."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        return self._conn.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql, rows):
        cursor = self._conn.cursor()
        cursor.executemany(sql.replace("?", "%s"), rows)
        return cursor

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def get_connection():
    if use_postgres():
        if psycopg is None:
            raise RuntimeError("DATABASE_URL is set but psycopg is not installed")
        conn = psycopg.connect(
            os.environ["DATABASE_URL"],
            row_factory=dict_row,  # lets us read columns by name
            connect_timeout=15,
            prepare_threshold=None,
        )
        return _PostgresConnection(conn)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # lets us read columns by name
    return conn


def _id_column():
    return "BIGSERIAL PRIMARY KEY" if use_postgres() else "INTEGER PRIMARY KEY AUTOINCREMENT"


def _big_int():
    return "BIGINT" if use_postgres() else "INTEGER"


def _once(name, create):
    key = (_target(), name)
    if key not in _initialized:
        create()
        _initialized.add(key)


def init_db():
    conn = get_connection()
    conn.execute(
        f"""
            CREATE TABLE IF NOT EXISTS transactions (
            id {_id_column()},
            user_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            kind TEXT NOT NULL,
            amount_paise {_big_int()} NOT NULL
        )
        """
    )
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS users (
            id {_id_column()},
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()
    init_budgets_table()
    init_goals_table()


def add_transaction(user_id, date, category, kind, amount):
    if kind not in ("income", "expense"):
        raise ValueError("kind must be 'income' or 'expense'")
    if amount <= 0:
        raise ValueError("Amount must be greater than 0")

    conn = get_connection()
    conn.execute(
        "INSERT INTO transactions (user_id, date, category, kind, amount_paise) VALUES (?, ?, ?, ?, ?)",
        (user_id, date, category, kind, round(amount * 100)),
    )
    conn.commit()
    conn.close()

def list_transactions(user_id):
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, date, category, kind, amount_paise FROM transactions WHERE user_id = ? ORDER BY id",
        (user_id,),
    ).fetchall()
    conn.close()

    result = []
    for row in rows:
        result.append({
            "id": row["id"],
            "date": row["date"],
            "category": row["category"],
            "kind": row["kind"],
            "amount": row["amount_paise"] / 100,
        })
    return result

def create_user(email, password_hash):
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO users (email, password_hash) VALUES (?, ?)",
            (email.lower(), password_hash),
        )
        conn.commit()
    except INTEGRITY_ERRORS:
        raise ValueError("Email already registered")
    finally:
        conn.close()


def get_user_by_email(email):
    conn = get_connection()
    row = conn.execute(
        "SELECT id, email, password_hash FROM users WHERE email = ?",
        (email.lower(),),
    ).fetchone()
    conn.close()

    if row is None:
        return None
    return {"id": row["id"], "email": row["email"], "password_hash": row["password_hash"]}

def get_user_by_id(user_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT id, email FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    conn.close()

    if row is None:
        return None
    return {"id": row["id"], "email": row["email"]}

def delete_transaction(user_id, transaction_id):
    conn = get_connection()
    cursor = conn.execute(
        "DELETE FROM transactions WHERE id = ? AND user_id = ?",
        (transaction_id, user_id),
    )
    conn.commit()
    deleted = cursor.rowcount > 0  # rowcount = how many rows were removed
    conn.close()
    return deleted

def update_transaction(user_id, transaction_id, date, category, kind, amount):
    if kind not in ("income", "expense"):
        raise ValueError("kind must be 'income' or 'expense'")
    if amount <= 0:
        raise ValueError("Amount must be greater than 0")

    conn = get_connection()
    cursor = conn.execute(
        "UPDATE transactions SET date = ?, category = ?, kind = ?, amount_paise = ? "
        "WHERE id = ? AND user_id = ?",
        (date, category, kind, round(amount * 100), transaction_id, user_id),
    )
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated

def count_users():
    conn = get_connection()
    row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()
    conn.close()
    return row["total"]

def replace_transactions(user_id, rows):
    # Delete and insert in one commit, so the data is never half written
    conn = get_connection()
    conn.execute("DELETE FROM transactions WHERE user_id = ?", (user_id,))
    conn.executemany(
        "INSERT INTO transactions (user_id, date, category, kind, amount_paise) VALUES (?, ?, ?, ?, ?)",
        [(user_id, date, category, kind, round(amount * 100)) for date, category, kind, amount in rows],
    )
    conn.commit()
    conn.close()


MAX_BUDGETS = 20


def _create_budgets_table():
    conn = get_connection()
    if use_postgres():
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                limit_paise BIGINT NOT NULL
            )
            """
        )
        # One budget per category, ignoring upper/lower case
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS budgets_user_category "
            "ON budgets (user_id, LOWER(category))"
        )
    else:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS budgets (
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL COLLATE NOCASE,
                limit_paise INTEGER NOT NULL,
                PRIMARY KEY (user_id, category)
            )
            """
        )
    conn.commit()
    conn.close()


def init_budgets_table():
    _once("budgets", _create_budgets_table)


def set_budget(user_id, category, limit):
    if limit <= 0:
        raise ValueError("Limit must be greater than 0")
    init_budgets_table()
    conn = get_connection()
    try:
        cursor = conn.execute(
            "UPDATE budgets SET limit_paise = ? WHERE user_id = ? AND LOWER(category) = LOWER(?)",
            (round(limit * 100), user_id, category),
        )
        if cursor.rowcount == 0:
            total = conn.execute(
                "SELECT COUNT(*) AS total FROM budgets WHERE user_id = ?", (user_id,)
            ).fetchone()["total"]
            if total >= MAX_BUDGETS:
                raise ValueError("Too many budgets")
            conn.execute(
                "INSERT INTO budgets (user_id, category, limit_paise) VALUES (?, ?, ?)",
                (user_id, category, round(limit * 100)),
            )
        conn.commit()
    except INTEGRITY_ERRORS:
        raise ValueError("Please try again")
    finally:
        conn.close()


def list_budgets(user_id):
    init_budgets_table()
    conn = get_connection()
    rows = conn.execute(
        "SELECT category, limit_paise FROM budgets WHERE user_id = ? ORDER BY category",
        (user_id,),
    ).fetchall()
    conn.close()
    return [{"category": r["category"], "limit": r["limit_paise"] / 100} for r in rows]


def delete_budget(user_id, category):
    init_budgets_table()
    conn = get_connection()
    cursor = conn.execute(
        "DELETE FROM budgets WHERE user_id = ? AND LOWER(category) = LOWER(?)", (user_id, category)
    )
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def replace_budgets(user_id, budgets):
    init_budgets_table()
    conn = get_connection()
    conn.execute("DELETE FROM budgets WHERE user_id = ?", (user_id,))
    conn.executemany(
        "INSERT INTO budgets (user_id, category, limit_paise) VALUES (?, ?, ?)",
        [(user_id, category, round(limit * 100)) for category, limit in budgets],
    )
    conn.commit()
    conn.close()


def month_spending(user_id, month):
    """Expenses per category for one month ('YYYY-MM'), keyed by lowercase category."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT LOWER(category) AS category, CAST(SUM(amount_paise) AS BIGINT) AS total FROM transactions "
        "WHERE user_id = ? AND kind = 'expense' AND date LIKE ? GROUP BY LOWER(category)",
        (user_id, month + "-%"),
    ).fetchall()
    conn.close()
    return {r["category"]: r["total"] / 100 for r in rows}



MAX_GOALS = 10


def _create_goals_table():
    conn = get_connection()
    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS goals (
            id {_id_column()},
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            target_paise {_big_int()} NOT NULL,
            saved_paise {_big_int()} NOT NULL DEFAULT 0,
            deadline TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def init_goals_table():
    _once("goals", _create_goals_table)


def add_goal(user_id, name, target, saved, deadline):
    if target <= 0 or saved < 0:
        raise ValueError("Invalid amounts")
    init_goals_table()
    conn = get_connection()
    total = conn.execute(
        "SELECT COUNT(*) AS total FROM goals WHERE user_id = ?", (user_id,)
    ).fetchone()["total"]
    if total >= MAX_GOALS:
        conn.close()
        raise ValueError("Too many goals")
    conn.execute(
        "INSERT INTO goals (user_id, name, target_paise, saved_paise, deadline) VALUES (?, ?, ?, ?, ?)",
        (user_id, name, round(target * 100), round(saved * 100), deadline),
    )
    conn.commit()
    conn.close()


def list_goals(user_id):
    init_goals_table()
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, name, target_paise, saved_paise, deadline FROM goals WHERE user_id = ? ORDER BY id",
        (user_id,),
    ).fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "target": r["target_paise"] / 100,
            "saved": r["saved_paise"] / 100,
            "deadline": r["deadline"],
        }
        for r in rows
    ]


def deposit_to_goal(user_id, goal_id, amount):
    if amount <= 0:
        raise ValueError("Amount must be greater than 0")
    init_goals_table()
    conn = get_connection()
    cursor = conn.execute(
        "UPDATE goals SET saved_paise = saved_paise + ? WHERE id = ? AND user_id = ?",
        (round(amount * 100), goal_id, user_id),
    )
    conn.commit()
    updated = cursor.rowcount > 0
    conn.close()
    return updated


def delete_goal(user_id, goal_id):
    init_goals_table()
    conn = get_connection()
    cursor = conn.execute(
        "DELETE FROM goals WHERE id = ? AND user_id = ?", (goal_id, user_id)
    )
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def replace_goals(user_id, goals):
    init_goals_table()
    conn = get_connection()
    conn.execute("DELETE FROM goals WHERE user_id = ?", (user_id,))
    conn.executemany(
        "INSERT INTO goals (user_id, name, target_paise, saved_paise, deadline) VALUES (?, ?, ?, ?, ?)",
        [(user_id, n, round(t * 100), round(s * 100), d) for n, t, s, d in goals],
    )
    conn.commit()
    conn.close()

def count_transactions(user_id):
    conn = get_connection()
    row = conn.execute(
        "SELECT COUNT(*) AS total FROM transactions WHERE user_id = ?", (user_id,)
    ).fetchone()
    conn.close()
    return row["total"]


def add_transactions_bulk(user_id, rows):
    """rows: [(date, category, kind, amount)]. All rows are saved together or not at all."""
    conn = get_connection()
    conn.executemany(
        "INSERT INTO transactions (user_id, date, category, kind, amount_paise) VALUES (?, ?, ?, ?, ?)",
        [(user_id, date, category, kind, round(amount * 100)) for date, category, kind, amount in rows],
    )
    conn.commit()
    conn.close()