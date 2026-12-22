import { useState, useEffect } from "react";
import { useOutletContext } from "react-router-dom";
import { formatMoney } from "../format";
import { API_URL } from "../config";
import "./budgets.css";
import "./report.css";

function currentMonth() {
  const now = new Date();
  return now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0");
}

function Report() {
  const { token, onLogout } = useOutletContext();
  const [month, setMonth] = useState(currentMonth());
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");

  const auth = { Authorization: "Bearer " + token };

  useEffect(() => {
    if (!month) {
      return;
    }
    setError("");
    setReport(null);
    fetch(API_URL + "/report?month=" + month, { headers: auth })
      .then((response) => {
        if (response.status === 401) {
          onLogout();
          return null;
        }
        if (!response.ok) {
          throw new Error("failed");
        }
        return response.json();
      })
      .then((data) => data && setReport(data))
      .catch(() => setError("Could not load the report. The free demo server may still be waking up."));
  }, [month]);

  async function handleCsv() {
    setError("");
    try {
      const response = await fetch(API_URL + "/report/csv?month=" + month, { headers: auth });
      if (!response.ok) {
        throw new Error("failed");
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "finguru-" + month + ".csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError("Could not download the CSV.");
    }
  }

  return (
    <div>
      <h2 className="page-title">Monthly report</h2>

      <div className="card">
        <div className="report-actions">
          <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
          <button type="button" onClick={handleCsv} disabled={!report}>
            Download CSV
          </button>
          <button type="button" className="ghost" onClick={() => window.print()} disabled={!report}>
            Print / Save as PDF
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </div>

      {!report && !error && (
        <p className="empty">
          <span className="spinner"></span>Loading your report...
        </p>
      )}

      {report && (
        <>
          <div className="card">
            <h2>Summary for {report.month}</h2>
            {report.transaction_count === 0 ? (
              <p className="empty">No transactions in this month.</p>
            ) : (
              <div className="report-stats">
                <div>
                  <span>Income</span>
                  <strong className="amount income">₹{formatMoney(report.income)}</strong>
                </div>
                <div>
                  <span>Expenses</span>
                  <strong className="amount expense">₹{formatMoney(report.expenses)}</strong>
                </div>
                <div>
                  <span>Saved</span>
                  <strong>
                    {report.savings < 0 ? "−" : ""}₹{formatMoney(Math.abs(report.savings))}
                  </strong>
                </div>
                <div>
                  <span>Savings rate</span>
                  <strong>{report.savings_rate === null ? "-" : report.savings_rate + "%"}</strong>
                </div>
              </div>
            )}
          </div>

          {report.top_categories.length > 0 && (
            <div className="card">
              <h2>Where the money went</h2>
              <table>
                <thead>
                  <tr>
                    <th>Category</th>
                    <th style={{ textAlign: "right" }}>Spent</th>
                    <th style={{ textAlign: "right" }}>Share</th>
                  </tr>
                </thead>
                <tbody>
                  {report.top_categories.map((c) => (
                    <tr key={c.category}>
                      <td>{c.category}</td>
                      <td className="amount expense">₹{formatMoney(c.amount)}</td>
                      <td style={{ textAlign: "right" }}>{c.percent}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {report.budgets.length > 0 && (
            <div className="card">
              <h2>Budgets this month</h2>
              {report.budgets.map((b) => (
                <div className="budget-row" key={b.category}>
                  <div className="budget-head">
                    <strong>{b.category}</strong>
                    <span>
                      ₹{formatMoney(b.spent)} of ₹{formatMoney(b.limit)}
                    </span>
                  </div>
                  <div className="bar">
                    <div
                      className={"bar-fill " + b.status}
                      style={{ width: Math.min(b.percent, 100) + "%" }}
                    ></div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default Report;