WARN_AT = 0.8  # warn when 80% of the limit is used


def budget_status(budgets, spent_by_category):
    """budgets: [{"category", "limit"}]; spent_by_category: {lowercase category: rupees}."""
    result = []
    for budget in budgets:
        limit = budget["limit"]
        spent = spent_by_category.get(budget["category"].lower(), 0)
        ratio = spent / limit if limit > 0 else 0
        if ratio >= 1:
            status = "over"
        elif ratio >= WARN_AT:
            status = "warning"
        else:
            status = "ok"
        result.append({
            "category": budget["category"],
            "limit": limit,
            "spent": spent,
            "remaining": limit - spent,
            "percent": round(ratio * 100),
            "status": status,
        })
    return result