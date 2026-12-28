import datetime
from typing import Literal
from app.config import CORS_ORIGINS, MAX_USERS
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from fastapi import FastAPI, Query, Path, HTTPException, Depends, Response
from app.services.finance import (
    calculate_emi,
    calculate_schedule,
    calculate_affordability,
    summarize_by_month,
    simulate_income_change,
    simulate_loan,
    next_best_action,
    health_check,
)
from app.database import (
    init_db,
    add_transaction,
    list_transactions,
    create_user,
    get_user_by_email,
    get_user_by_id,
    delete_transaction,
    update_transaction,
    count_users,
    set_budget,
    list_budgets,
    delete_budget,
    month_spending,
    add_goal,
    list_goals,
    deposit_to_goal,
    delete_goal,
    count_transactions,
    add_transactions_bulk,
)
from app.importer import parse_statement, mark_duplicates
from app import llm
from app.goals import goal_status
from app.budgets import budget_status
from app.report import build_report, month_csv
from app.security import (
    hash_password,
    check_password,
    create_access_token,
    read_access_token,
    is_locked,
    record_failure,
    clear_failures,
)
from app.fraud import score_transaction
from app.demo import prepare_demo_user
from app.rag import load_chunks, search_chunks

app = FastAPI(title="FinGuru")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

init_db()

MAX_MONEY = 100000000
MAX_RATE = 100
MAX_TRANSACTIONS = 5000  # per user, keeps the free database small


class NewTransaction(BaseModel):
    date: datetime.date
    category: str = Field(min_length=1, max_length=50)
    kind: Literal["income", "expense"]
    amount: float = Field(gt=0, le=100000000)


class StatementUpload(BaseModel):
    csv_text: str = Field(min_length=1, max_length=500000)


class BulkTransactions(BaseModel):
    rows: list[NewTransaction] = Field(min_length=1, max_length=500)


class NewBudget(BaseModel):
    category: str = Field(min_length=1, max_length=50)
    limit: float = Field(gt=0, le=100000000)


class NewGoal(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    target: float = Field(gt=0, le=100000000)
    saved: float = Field(default=0, ge=0, le=100000000)
    deadline: datetime.date | None = None


class Deposit(BaseModel):
    amount: float = Field(gt=0, le=100000000)


class NewUser(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginData(BaseModel):
    email: str = Field(max_length=100)
    password: str = Field(max_length=128)


bearer = HTTPBearer(auto_error=False)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Not logged in")

    user_id = read_access_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return user


# ---------- Public calculators ----------

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/emi")
def emi(
    principal: float = Query(gt=0, le=MAX_MONEY),
    annual_rate_percent: float = Query(ge=0, le=MAX_RATE),
    tenure_months: int = Query(gt=0, le=600),
):
    return calculate_emi(principal, annual_rate_percent, tenure_months)


@app.get("/schedule")
def schedule(
    principal: float = Query(gt=0, le=MAX_MONEY),
    annual_rate_percent: float = Query(ge=0, le=MAX_RATE),
    tenure_months: int = Query(gt=0, le=600),
):
    return calculate_schedule(principal, annual_rate_percent, tenure_months)


@app.get("/affordability")
def affordability(
    monthly_income: float = Query(gt=0, le=MAX_MONEY),
    existing_emi: float = Query(ge=0, le=MAX_MONEY),
    annual_rate_percent: float = Query(ge=0, le=MAX_RATE),
    tenure_months: int = Query(gt=0, le=600),
):
    return calculate_affordability(monthly_income, existing_emi, annual_rate_percent, tenure_months)


@app.get("/simulate/income-change")
def income_change(
    monthly_income: float = Query(gt=0, le=MAX_MONEY),
    monthly_expenses: float = Query(ge=0, le=MAX_MONEY),
    income_change_percent: float = Query(ge=-100, le=1000),
):
    return simulate_income_change(monthly_income, monthly_expenses, income_change_percent)


@app.get("/simulate/loan")
def loan_scenario(
    monthly_income: float = Query(gt=0, le=MAX_MONEY),
    monthly_expenses: float = Query(ge=0, le=MAX_MONEY),
    loan_amount: float = Query(gt=0, le=MAX_MONEY),
    annual_rate_percent: float = Query(ge=0, le=MAX_RATE),
    tenure_months: int = Query(gt=0, le=600),
):
    return simulate_loan(monthly_income, monthly_expenses, loan_amount, annual_rate_percent, tenure_months)


@app.get("/next-best-action")
def get_next_best_action(
    monthly_income: float = Query(gt=0, le=MAX_MONEY),
    monthly_expenses: float = Query(ge=0, le=MAX_MONEY),
    monthly_emi: float = Query(ge=0, le=MAX_MONEY),
    emergency_fund: float = Query(ge=0, le=MAX_MONEY),
):
    return next_best_action(monthly_income, monthly_expenses, monthly_emi, emergency_fund)


# ---------- Accounts ----------

@app.post("/register", status_code=201)
def register(user: NewUser):
    if count_users() >= MAX_USERS:
        raise HTTPException(status_code=403, detail="Signups are closed for this demo.")

    password_hash = hash_password(user.password)
    try:
        create_user(user.email, password_hash)
    except ValueError:
        raise HTTPException(status_code=409, detail="Email already registered")
    return {"message": "User registered"}


@app.post("/login")
def login(data: LoginData):
    if is_locked(data.email):
        raise HTTPException(status_code=429, detail="Too many failed attempts. Try again in 15 minutes.")

    user = get_user_by_email(data.email)
    if user is None or not check_password(data.password, user["password_hash"]):
        record_failure(data.email)
        raise HTTPException(status_code=401, detail="Invalid email or password")

    clear_failures(data.email)
    return {"access_token": create_access_token(user["id"]), "token_type": "bearer"}


@app.post("/demo-login")
def demo_login():
    user_id = prepare_demo_user()
    return {"access_token": create_access_token(user_id), "token_type": "bearer"}


@app.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    return current_user


# ---------- Private data (login required) ----------

@app.post("/transactions", status_code=201)
def create_transaction(transaction: NewTransaction, current_user: dict = Depends(get_current_user)):
    add_transaction(
        current_user["id"],
        str(transaction.date),
        transaction.category,
        transaction.kind,
        transaction.amount,
    )
    return {"message": "Transaction added"}


@app.get("/transactions")
def get_transactions(current_user: dict = Depends(get_current_user)):
    return list_transactions(current_user["id"])

@app.delete("/transactions/{transaction_id}")
def remove_transaction(
    transaction_id: int = Path(gt=0),
    current_user: dict = Depends(get_current_user),
):
    deleted = delete_transaction(current_user["id"], transaction_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"message": "Transaction deleted"}
@app.put("/transactions/{transaction_id}")
def edit_transaction(
    transaction: NewTransaction,
    transaction_id: int = Path(gt=0),
    current_user: dict = Depends(get_current_user),
):
    updated = update_transaction(
        current_user["id"],
        transaction_id,
        str(transaction.date),
        transaction.category,
        transaction.kind,
        transaction.amount,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"message": "Transaction updated"}

@app.post("/import/preview")
def import_preview(upload: StatementUpload, current_user: dict = Depends(get_current_user)):
    result = parse_statement(upload.csv_text)
    result["rows"] = mark_duplicates(result["rows"], list_transactions(current_user["id"]))
    return result


@app.post("/transactions/bulk", status_code=201)
def import_transactions(body: BulkTransactions, current_user: dict = Depends(get_current_user)):
    if any(not r.category.strip() for r in body.rows):
        raise HTTPException(status_code=400, detail="Every row needs a category")
    if count_transactions(current_user["id"]) + len(body.rows) > MAX_TRANSACTIONS:
        raise HTTPException(status_code=400, detail="Too many transactions saved already")
    add_transactions_bulk(
        current_user["id"],
        [(str(r.date), r.category.strip(), r.kind, r.amount) for r in body.rows],
    )
    return {"imported": len(body.rows)}


@app.get("/budgets")
def get_budgets(current_user: dict = Depends(get_current_user)):
    month = datetime.date.today().strftime("%Y-%m")
    spent = month_spending(current_user["id"], month)
    return budget_status(list_budgets(current_user["id"]), spent)


@app.put("/budgets")
def save_budget(budget: NewBudget, current_user: dict = Depends(get_current_user)):
    try:
        set_budget(current_user["id"], budget.category.strip(), budget.limit)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"message": "Budget saved"}


@app.delete("/budgets/{category}")
def remove_budget(
    category: str = Path(min_length=1, max_length=50),
    current_user: dict = Depends(get_current_user),
):
    if not delete_budget(current_user["id"], category):
        raise HTTPException(status_code=404, detail="Budget not found")
    return {"message": "Budget deleted"}


@app.get("/goals")
def get_goals(current_user: dict = Depends(get_current_user)):
    today = datetime.date.today()
    return [goal_status(g, today) for g in list_goals(current_user["id"])]


@app.post("/goals", status_code=201)
def create_goal(goal: NewGoal, current_user: dict = Depends(get_current_user)):
    try:
        add_goal(
            current_user["id"],
            goal.name.strip(),
            goal.target,
            goal.saved,
            str(goal.deadline) if goal.deadline else None,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"message": "Goal added"}


@app.post("/goals/{goal_id}/deposit")
def add_to_goal(
    deposit: Deposit,
    goal_id: int = Path(gt=0),
    current_user: dict = Depends(get_current_user),
):
    if not deposit_to_goal(current_user["id"], goal_id, deposit.amount):
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"message": "Money added"}


@app.delete("/goals/{goal_id}")
def remove_goal(
    goal_id: int = Path(gt=0),
    current_user: dict = Depends(get_current_user),
):
    if not delete_goal(current_user["id"], goal_id):
        raise HTTPException(status_code=404, detail="Goal not found")
    return {"message": "Goal deleted"}


MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


@app.get("/report")
def monthly_report(
    month: str = Query(default=None, pattern=MONTH_PATTERN),
    current_user: dict = Depends(get_current_user),
):
    month = month or datetime.date.today().strftime("%Y-%m")
    report = build_report(list_transactions(current_user["id"]), month)
    spent = month_spending(current_user["id"], month)
    report["budgets"] = budget_status(list_budgets(current_user["id"]), spent)
    return report


@app.get("/report/csv")
def monthly_report_csv(
    month: str = Query(default=None, pattern=MONTH_PATTERN),
    current_user: dict = Depends(get_current_user),
):
    month = month or datetime.date.today().strftime("%Y-%m")
    body = month_csv(list_transactions(current_user["id"]), month)
    return Response(
        content=body,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="finguru-' + month + '.csv"'},
    )


@app.get("/summary")
def summary(current_user: dict = Depends(get_current_user)):
    return summarize_by_month(list_transactions(current_user["id"]))


@app.get("/health-check")
def get_health_check(
    monthly_emi: float = Query(ge=0, le=MAX_MONEY),
    emergency_fund: float = Query(ge=0, le=MAX_MONEY),
    current_user: dict = Depends(get_current_user),
):
    transactions = list_transactions(current_user["id"])
    return health_check(transactions, monthly_emi, emergency_fund)


# ---------- Fraud model ----------

@app.get("/fraud-score")
def fraud_score(
    amount: float = Query(gt=0, le=100000000),
    hour: int = Query(ge=0, le=23),
    is_foreign: int = Query(ge=0, le=1),
    txns_last_24h: int = Query(ge=0, le=1000),
    current_user: dict = Depends(get_current_user),
):
    try:
        return score_transaction(amount, hour, is_foreign, txns_last_24h)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Fraud model not available")


# ---------- Knowledge notes (retrieval only) ----------

knowledge_chunks = load_chunks()  # loaded once, when the app starts
search_chunks("warm up", knowledge_chunks)  # builds the search index now, not on the first question


NOT_IN_NOTES = "I could not find this in the FinGuru knowledge notes, so I won't guess."

AI_MESSAGES = {
    "used": "Written by an AI model using only the passages below. Check the passages before relying on it (general education, not personal advice):",
    "unavailable": "The AI answer is not available right now, so here are the passages from the notes (general education, not personal advice):",
    "limit": "The AI answer limit has been reached for now, so here are the passages from the notes (general education, not personal advice):",
}


@app.get("/ask/options")
def ask_options(current_user: dict = Depends(get_current_user)):
    return {"ai_available": llm.is_enabled()}


@app.get("/ask")
def ask(
    question: str = Query(min_length=3, max_length=300),
    ai: bool = Query(default=False),
    current_user: dict = Depends(get_current_user),
):
    results = search_chunks(question, knowledge_chunks, top_k=3, min_score=0.1, min_coverage=0.5)

    if len(results) == 0:
        # The AI is never asked about questions the notes cannot answer
        return {
            "found": False,
            "message": NOT_IN_NOTES,
            "answer": None,
            "answered_by": None,
            "ai_status": "off",
            "sources": [],
        }

    response = {
        "found": True,
        "message": "Passages from the knowledge notes (general education, not personal advice):",
        "answer": None,
        "answered_by": "notes",
        "ai_status": "off",
        "sources": results,
    }
    if not ai:
        return response

    if not llm.is_enabled():
        status = "unavailable"
    elif not llm.reserve(current_user["id"]):
        status = "limit"
    else:
        outcome = llm.answer_from_notes(question, results)
        if outcome == llm.NOT_FOUND:
            return {**response, "found": False, "message": NOT_IN_NOTES, "ai_status": "used", "sources": []}
        if outcome is None:
            status = "unavailable"
        else:
            status = "used"
            response["answer"] = outcome
            response["answered_by"] = "ai"

    response["ai_status"] = status
    response["message"] = AI_MESSAGES[status]
    return response