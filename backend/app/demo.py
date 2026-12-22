import datetime
import secrets

from app.database import create_user, get_user_by_email, replace_transactions, replace_budgets, replace_goals
from app.security import hash_password

# No dot after "@", so /register rejects it and nobody can claim this account
DEMO_EMAIL = "demo@local"

# (day of month, category, kind, amount) - made-up data
MONTHLY = [
    (1, "Salary", "income", 60000),
    (2, "Rent", "expense", 15000),
    (5, "Groceries", "expense", 7000),
    (10, "Utilities", "expense", 2500),
    (15, "Transport", "expense", 3000),
    (20, "Dining", "expense", 4000),
]


# (category, monthly limit) - made-up budgets
DEMO_BUDGETS = [("Groceries", 7500), ("Dining", 3500), ("Rent", 16000)]


def demo_goals(today):
    # (name, target, saved, deadline) - made-up goals
    return [
        ("Emergency fund", 100000, 35000, str(today + datetime.timedelta(days=240))),
        ("New laptop", 50000, 12000, str(today + datetime.timedelta(days=150))),
    ]


def sample_rows(today):
    rows = []
    for months_back in (2, 1, 0):
        year, month = divmod(today.year * 12 + today.month - 1 - months_back, 12)
        for day, category, kind, amount in MONTHLY:
            if months_back == 0:
                day = min(day, today.day)  # no future dates
            rows.append((str(datetime.date(year, month + 1, day)), category, kind, amount))
    return rows


def prepare_demo_user():
    user = get_user_by_email(DEMO_EMAIL)
    if user is None:
        try:
            create_user(DEMO_EMAIL, hash_password(secrets.token_urlsafe(32)))
        except ValueError:
            pass  # another request created it first
        user = get_user_by_email(DEMO_EMAIL)
    replace_transactions(user["id"], sample_rows(datetime.date.today()))
    replace_budgets(user["id"], DEMO_BUDGETS)
    replace_goals(user["id"], demo_goals(datetime.date.today()))
    return user["id"]