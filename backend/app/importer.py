import csv
import datetime
import io
import re
from collections import Counter
from decimal import Decimal, InvalidOperation

MAX_ROWS = 500
MAX_AMOUNT = 100000000

# Indian banks write day first, so DD/MM/YYYY is tried before anything else
DATE_FORMATS = [
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d/%b/%Y", "%Y/%m/%d",
]

HEADERS = {
    "date": ["date", "txn date", "transaction date", "tran date", "posting date", "value date"],
    "description": ["description", "narration", "details", "particulars", "remarks",
                    "transaction remarks", "memo", "payee"],
    "amount": ["amount", "transaction amount"],
    "debit": ["debit", "withdrawal", "withdrawals", "dr"],
    "credit": ["credit", "deposit", "deposits", "cr"],
    "type": ["type", "dr/cr", "cr/dr", "transaction type"],
}

# (category, kind, keywords). The first match wins, so more specific rows go first.
CATEGORY_RULES = [
    ("Salary", "income", ["salary", "payroll"]),
    ("Interest", "income", ["interest", "int pd"]),
    ("Refund", "income", ["refund", "cashback", "reversal"]),
    ("Groceries", "expense", ["bigbasket", "blinkit", "zepto", "dmart", "jiomart", "instamart",
                              "grocery", "supermarket", "reliance fresh"]),
    ("Dining", "expense", ["swiggy", "zomato", "restaurant", "cafe", "starbucks", "mcdonalds",
                           "dominos", "pizza", "kfc", "burger"]),
    ("Travel", "expense", ["irctc", "makemytrip", "goibibo", "indigo", "air india", "redbus", "hotel"]),
    ("Transport", "expense", ["uber", "ola", "rapido", "petrol", "fuel", "hpcl", "bpcl", "iocl",
                              "metro", "fastag"]),
    ("Shopping", "expense", ["amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho"]),
    ("Utilities", "expense", ["electricity", "bescom", "water bill", "gas bill", "airtel", "jio",
                              "vodafone", "broadband", "recharge"]),
    ("Rent", "expense", ["rent"]),
    ("Entertainment", "expense", ["netflix", "hotstar", "spotify", "prime video", "bookmyshow", "youtube"]),
    ("Health", "expense", ["pharmacy", "apollo", "medplus", "hospital", "clinic", "1mg", "pharmeasy"]),
    ("Insurance", "expense", ["insurance", "lic", "premium"]),
    ("Loan EMI", "expense", ["emi", "loan"]),
    ("Investments", "expense", ["sip", "mutual fund", "zerodha", "groww", "ppf", "nps"]),
    ("Education", "expense", ["school", "college", "tuition", "udemy", "coursera"]),
]

_COMPILED = [
    (category, kind, re.compile(r"\b(" + "|".join(re.escape(k) for k in words) + r")\b"))
    for category, kind, words in CATEGORY_RULES
]


def suggest_category(description, kind):
    text = re.sub(r"[^a-z0-9]+", " ", description.lower())
    for category, rule_kind, pattern in _COMPILED:
        if rule_kind == kind and pattern.search(text):
            return category
    return "Income" if kind == "income" else "Other"


def _normalize_header(text):
    text = re.sub(r"\(.*?\)", "", text.lower())
    return re.sub(r"\s+", " ", text.replace(".", "")).strip()


def _find_columns(row):
    names = [_normalize_header(cell) for cell in row]
    found = {}
    for field, aliases in HEADERS.items():
        for exact in (True, False):
            for alias in aliases:
                if not exact and len(alias) <= 3:
                    continue
                for index, name in enumerate(names):
                    if index in found.values():
                        continue
                    if name == alias or (not exact and name.startswith(alias)):
                        found[field] = index
                        break
                if field in found:
                    break
            if field in found:
                break
    return found


def _read_money(text):
    """Returns (amount, side). amount can be negative; side is 'dr', 'cr' or None."""
    text = (text or "").strip()
    if not text:
        return None, None
    negative = text.startswith("(") and text.endswith(")")
    side = None
    match = re.search(r"\s*\b(dr|cr)\b\.?$", text, re.IGNORECASE)
    if match:
        side = match.group(1).lower()
        text = text[: match.start()]
    text = re.sub(r"(?i)₹|rs\.?|inr", "", text)
    text = text.replace(",", "").replace(" ", "").strip("()")
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None, None
    if not value.is_finite():
        return None, None
    return (-value if negative else value), side


def _read_date(text):
    text = (text or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _split_rows(text):
    lines = [line for line in text.splitlines() if line.strip()]
    sample = lines[:10]
    delimiter = max([",", ";", "\t", "|"], key=lambda d: sum(line.count(d) for line in sample))
    return list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter))


def _kind_from_text(text):
    text = (text or "").lower()
    if re.search(r"\b(dr|debit|withdrawal|expense|purchase)\b", text):
        return "expense"
    if re.search(r"\b(cr|credit|deposit|income|refund)\b", text):
        return "income"
    return None


def parse_statement(text, today=None):
    """Turns bank statement CSV text into rows. Returns rows, errors, skipped, truncated."""
    today = today or datetime.date.today()
    rows = _split_rows(text.replace("\ufeff", ""))

    header_at, columns = None, {}
    for index, row in enumerate(rows[:30]):
        found = _find_columns(row)
        if "date" in found and ("amount" in found or "debit" in found or "credit" in found):
            header_at, columns = index, found
            break
    if header_at is None:
        return {
            "rows": [], "skipped": 0, "truncated": False,
            "errors": ["Could not find the columns. The file needs a Date column and an "
                       "Amount (or Debit and Credit) column in the first rows."],
        }

    def cell(row, field):
        index = columns.get(field)
        return row[index].strip() if index is not None and index < len(row) else ""

    result, errors, skipped, truncated = [], [], 0, False
    for offset, row in enumerate(rows[header_at + 1:], start=header_at + 2):
        if len(result) >= MAX_ROWS:
            truncated = True
            break

        date = _read_date(cell(row, "date"))
        if "debit" in columns or "credit" in columns:
            debit, _ = _read_money(cell(row, "debit"))
            credit, _ = _read_money(cell(row, "credit"))
            debit = abs(debit) if debit else None
            credit = abs(credit) if credit else None
            if debit and credit:
                errors.append("Line %d: has both a debit and a credit, so it was skipped." % offset)
                continue
            amount = debit or credit
            kind = "expense" if debit else "income"
        else:
            value, side = _read_money(cell(row, "amount"))
            amount = abs(value) if value else None
            kind = None
            if value:
                kind = {"dr": "expense", "cr": "income"}.get(side) or _kind_from_text(cell(row, "type"))
                kind = kind or ("expense" if value < 0 else "income")

        if not amount:
            skipped += 1  # blank lines, totals and zero amounts
            continue
        if date is None:
            if len(errors) < 10:
                errors.append("Line %d: could not read the date '%s'." % (offset, cell(row, "date")))
            skipped += 1
            continue
        if date > today + datetime.timedelta(days=1) or date.year < 2000:
            if len(errors) < 10:
                errors.append("Line %d: the date %s looks wrong." % (offset, date))
            skipped += 1
            continue
        if amount > MAX_AMOUNT:
            if len(errors) < 10:
                errors.append("Line %d: the amount is too large." % offset)
            skipped += 1
            continue

        description = re.sub(r"\s+", " ", cell(row, "description"))[:80]
        result.append({
            "line": offset,
            "date": str(date),
            "description": description,
            "category": suggest_category(description, kind),
            "kind": kind,
            "amount": float(round(amount, 2)),
        })

    return {"rows": result, "errors": errors, "skipped": skipped, "truncated": truncated}


def mark_duplicates(rows, existing):
    """Flags rows that match a saved transaction (same date, type and amount)."""
    seen = Counter((t["date"], t["kind"], round(t["amount"], 2)) for t in existing)
    for row in rows:
        key = (row["date"], row["kind"], round(row["amount"], 2))
        row["duplicate"] = seen[key] > 0
        if row["duplicate"]:
            seen[key] -= 1
    return rows