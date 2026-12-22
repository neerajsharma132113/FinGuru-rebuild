import datetime
import math


def goal_status(goal, today):
    """goal: {"id","name","target","saved","deadline" (YYYY-MM-DD or None)}."""
    target, saved = goal["target"], goal["saved"]
    remaining = max(target - saved, 0)
    percent = min(round(saved / target * 100), 100) if target > 0 else 0

    months_left = None
    monthly_needed = None
    overdue = False
    if goal["deadline"]:
        days_left = (datetime.date.fromisoformat(goal["deadline"]) - today).days
        overdue = days_left < 0
        months_left = max(1, math.ceil(days_left / 30)) if days_left >= 0 else 0
        if remaining > 0 and months_left > 0:
            monthly_needed = round(remaining / months_left, 2)

    if remaining == 0:
        status = "done"
    elif overdue:
        status = "overdue"
    else:
        status = "active"

    return {
        "id": goal["id"],
        "name": goal["name"],
        "target": target,
        "saved": saved,
        "remaining": remaining,
        "percent": percent,
        "deadline": goal["deadline"],
        "months_left": months_left,
        "monthly_needed": monthly_needed,
        "status": status,
    }