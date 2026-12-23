import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { formatMoney } from "../format";
import { API_URL, NETWORK_ERROR } from "../config";
import "./budgets.css";

function noteFor(b) {
  if (b.status === "over") {
    return "Over budget by ₹" + formatMoney(b.spent - b.limit) + " this month.";
  }
  if (b.status === "warning") {
    return "Careful: only ₹" + formatMoney(b.remaining) + " left this month.";
  }
  return "₹" + formatMoney(b.remaining) + " left this month.";
}

function Budgets() {
  const { token, onLogout, budgets, loaded, reload } = useOutletContext();
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    try {
      await submitForm(event);
    } catch (err) {
      setError(NETWORK_ERROR);
    }
  }

  async function handleDelete(name) {
    try {
      await deleteBudget(name);
    } catch (err) {
      setError(NETWORK_ERROR);
    }
  }

  async function submitForm(event) {
    event.preventDefault();
    setError("");

    const response = await fetch(API_URL + "/budgets", {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + token,
      },
      body: JSON.stringify({ category: category, limit: Number(limit) }),
    });

    if (response.status === 401) {
      onLogout();
      return;
    }
    if (!response.ok) {
      setError("Please check the fields (limit must be above 0, max 20 budgets)");
      return;
    }
    setCategory("");
    setLimit("");
    reload();
  }

  async function deleteBudget(name) {
    if (!window.confirm("Delete the budget for " + name + "?")) {
      return;
    }
    setError("");
    const response = await fetch(API_URL + "/budgets/" + encodeURIComponent(name), {
      method: "DELETE",
      headers: { Authorization: "Bearer " + token },
    });
    if (response.status === 401) {
      onLogout();
      return;
    }
    if (!response.ok) {
      setError("Could not delete that budget");
      return;
    }
    reload();
  }

  return (
    <div>
      <h2 className="page-title">Budgets</h2>

      <div className="card">
        <h2>Set a monthly budget</h2>
        <form className="form-row" onSubmit={handleSubmit}>
          <input
            type="text"
            placeholder="Category (e.g. Dining)"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            required
          />
          <input
            type="number"
            step="0.01"
            placeholder="Monthly limit (₹)"
            value={limit}
            onChange={(e) => setLimit(e.target.value)}
            required
          />
          <button type="submit">Save budget</button>
        </form>
        <p className="budget-note">Saving an existing category updates its limit.</p>
        {error && <p className="error">{error}</p>}
      </div>

      <div className="card">
        <h2>This month</h2>
        {budgets.length === 0 ? (
          <p className="empty">
            {loaded ? (
              "No budgets yet. Add one above."
            ) : (
              <>
                <span className="spinner"></span>Loading your budgets...
              </>
            )}
          </p>
        ) : (
          budgets.map((b) => (
            <div className="budget-row" key={b.category}>
              <div className="budget-head">
                <strong>{b.category}</strong>
                <span>
                  ₹{formatMoney(b.spent)} of ₹{formatMoney(b.limit)}{" "}
                  <button className="danger" onClick={() => handleDelete(b.category)}>
                    Delete
                  </button>
                </span>
              </div>
              <div className="bar">
                <div
                  className={"bar-fill " + b.status}
                  style={{ width: Math.min(b.percent, 100) + "%" }}
                ></div>
              </div>
              <p className={"budget-note " + b.status}>{noteFor(b)}</p>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export default Budgets;