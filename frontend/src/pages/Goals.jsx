import { useState, useEffect } from "react";
import { useOutletContext } from "react-router-dom";
import { formatMoney } from "../format";
import { API_URL, NETWORK_ERROR } from "../config";
import "./budgets.css";

function noteFor(g) {
  if (g.status === "done") {
    return "Goal reached. Well done!";
  }
  if (g.status === "overdue") {
    return "Deadline passed. ₹" + formatMoney(g.remaining) + " still to go.";
  }
  if (g.monthly_needed !== null) {
    return (
      "Save ₹" + formatMoney(g.monthly_needed) + " a month for " + g.months_left +
      " more month" + (g.months_left === 1 ? "" : "s") + " to reach it by " + g.deadline + "."
    );
  }
  return "₹" + formatMoney(g.remaining) + " still to go.";
}

function Goals() {
  const { token, onLogout } = useOutletContext();
  const [goals, setGoals] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [name, setName] = useState("");
  const [target, setTarget] = useState("");
  const [deadline, setDeadline] = useState("");
  const [amounts, setAmounts] = useState({});
  const [error, setError] = useState("");

  const auth = { Authorization: "Bearer " + token };

  async function load() {
    try {
      const response = await fetch(API_URL + "/goals", { headers: auth });
      if (response.status === 401) {
        onLogout();
        return;
      }
      if (response.ok) {
        setGoals(await response.json());
      }
    } catch (err) {
      setError(NETWORK_ERROR);
    }
    setLoaded(true);
  }

  useEffect(() => {
    load();
  }, []);

  async function send(url, method, body) {
    try {
      return await sendRaw(url, method, body);
    } catch (err) {
      setError(NETWORK_ERROR);
      return false;
    }
  }

  async function sendRaw(url, method, body) {
    setError("");
    const response = await fetch(API_URL + url, {
      method: method,
      headers: { "Content-Type": "application/json", ...auth },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (response.status === 401) {
      onLogout();
      return false;
    }
    if (!response.ok) {
      setError("That did not work. Check the amounts (above 0, max 10 goals).");
      return false;
    }
    return true;
  }

  async function handleAdd(event) {
    event.preventDefault();
    const body = { name: name, target: Number(target) };
    if (deadline) {
      body.deadline = deadline;
    }
    if (await send("/goals", "POST", body)) {
      setName("");
      setTarget("");
      setDeadline("");
      load();
    }
  }

  async function handleDeposit(id) {
    const amount = Number(amounts[id]);
    if (!amount || amount <= 0) {
      setError("Enter an amount above 0.");
      return;
    }
    if (await send("/goals/" + id + "/deposit", "POST", { amount: amount })) {
      setAmounts({ ...amounts, [id]: "" });
      load();
    }
  }

  async function handleDelete(id, label) {
    if (!window.confirm("Delete the goal \"" + label + "\"?")) {
      return;
    }
    if (await send("/goals/" + id, "DELETE")) {
      load();
    }
  }

  return (
    <div>
      <h2 className="page-title">Savings goals</h2>

      <div className="card">
        <h2>New goal</h2>
        <form className="form-row" onSubmit={handleAdd}>
          <input
            type="text"
            placeholder="Goal name (e.g. Trip)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
          <input
            type="number"
            step="0.01"
            placeholder="Target (₹)"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            required
          />
          <input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
          <button type="submit">Add goal</button>
        </form>
        <p className="budget-note">The deadline is optional.</p>
        {error && <p className="error">{error}</p>}
      </div>

      <div className="card">
        <h2>Your goals</h2>
        {goals.length === 0 ? (
          <p className="empty">
            {loaded ? (
              "No goals yet. Add one above."
            ) : (
              <>
                <span className="spinner"></span>Loading your goals...
              </>
            )}
          </p>
        ) : (
          goals.map((g) => (
            <div className="budget-row" key={g.id}>
              <div className="budget-head">
                <strong>{g.name}</strong>
                <span>
                  ₹{formatMoney(g.saved)} of ₹{formatMoney(g.target)}{" "}
                  <button className="danger" onClick={() => handleDelete(g.id, g.name)}>
                    Delete
                  </button>
                </span>
              </div>
              <div className="bar">
                <div
                  className={"bar-fill " + (g.status === "overdue" ? "over" : "")}
                  style={{ width: g.percent + "%" }}
                ></div>
              </div>
              <p className={"budget-note " + (g.status === "overdue" ? "over" : "")}>{noteFor(g)}</p>
              {g.status !== "done" && (
                <div className="form-row">
                  <input
                    type="number"
                    step="0.01"
                    placeholder="Add money (₹)"
                    value={amounts[g.id] || ""}
                    onChange={(e) => setAmounts({ ...amounts, [g.id]: e.target.value })}
                  />
                  <button type="button" className="ghost small" onClick={() => handleDeposit(g.id)}>
                    Add
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export default Goals;