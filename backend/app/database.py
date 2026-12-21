import sqlite3

from app.config import DB_FILE


def get_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # lets us read columns by name
    return conn


def init_db():
    conn = get_connection()
    conn.execute(
        """
            CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            kind TEXT NOT NULL,
            amount_paise INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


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
    except sqlite3.IntegrityError:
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