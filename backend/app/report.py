import csv
import io


def build_report(transactions, month):
    """transactions: list from list_transactions; month: 'YYYY-MM'."""
    rows = [t for t in transactions if t["date"].startswith(month + "-")]
    income = sum(t["amount"] for t in rows if t["kind"] == "income")
    expenses = sum(t["amount"] for t in rows if t["kind"] == "expense")

    by_category = {}
    for t in rows:
        if t["kind"] == "expense":
            key = t["category"].lower()
            entry = by_category.setdefault(key, {"category": t["category"], "amount": 0})
            entry["amount"] += t["amount"]
    categories = sorted(by_category.values(), key=lambda c: c["amount"], reverse=True)
    for c in categories:
        c["amount"] = round(c["amount"], 2)
        c["percent"] = round(c["amount"] / expenses * 100) if expenses > 0 else 0

    return {
        "month": month,
        "income": round(income, 2),
        "expenses": round(expenses, 2),
        "savings": round(income - expenses, 2),
        "savings_rate": round((income - expenses) / income * 100) if income > 0 else None,
        "transaction_count": len(rows),
        "top_categories": categories[:5],
    }


def _safe(text):
    # Stops spreadsheets from running text like "=1+1" as a formula
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def month_csv(transactions, month):
    rows = [t for t in transactions if t["date"].startswith(month + "-")]
    rows.sort(key=lambda t: (t["date"], t["id"]))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Date", "Category", "Type", "Amount (INR)"])
    for t in rows:
        writer.writerow([t["date"], _safe(t["category"]), t["kind"], "%.2f" % t["amount"]])
    return out.getvalue()