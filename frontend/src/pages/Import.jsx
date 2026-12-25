import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { formatMoney } from "../format";
import { API_URL, NETWORK_ERROR } from "../config";
import "./budgets.css";
import "./report.css";
import "./import.css";

const MAX_FILE_BYTES = 400000;

const SAMPLE =
  "Date,Description,Amount\n" +
  "2026-01-01,Salary January,60000\n" +
  "2026-01-03,Swiggy order,-450\n" +
  "2026-01-05,Uber trip,-320\n" +
  "2026-01-07,BigBasket groceries,-2150\n" +
  "2026-01-10,Netflix,-199\n";

function Import() {
  const { token, onLogout, reload } = useOutletContext();
  const [rows, setRows] = useState([]);
  const [info, setInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const headers = { "Content-Type": "application/json", Authorization: "Bearer " + token };

  async function handleFile(event) {
    const file = event.target.files[0];
    event.target.value = "";
    setError("");
    setDone("");
    setRows([]);
    setInfo(null);
    if (!file) {
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setError("That file is too big. Please use a statement under 400 KB (about 3,000 rows).");
      return;
    }

    setBusy(true);
    try {
      const response = await fetch(API_URL + "/import/preview", {
        method: "POST",
        headers: headers,
        body: JSON.stringify({ csv_text: await file.text() }),
      });
      if (response.status === 401) {
        onLogout();
        return;
      }
      if (!response.ok) {
        setError("We could not read that file. Please upload a CSV bank statement.");
        return;
      }
      const data = await response.json();
      setInfo(data);
      setRows(data.rows.map((r) => ({ ...r, include: !r.duplicate })));
    } catch (err) {
      setError(NETWORK_ERROR);
    } finally {
      setBusy(false);
    }
  }

  function change(index, patch) {
    setRows(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  }

  async function handleImport() {
    const chosen = rows.filter((r) => r.include);
    if (chosen.some((r) => !r.category.trim())) {
      setError("Every selected row needs a category.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const response = await fetch(API_URL + "/transactions/bulk", {
        method: "POST",
        headers: headers,
        body: JSON.stringify({
          rows: chosen.map((r) => ({
            date: r.date,
            category: r.category.trim(),
            kind: r.kind,
            amount: r.amount,
          })),
        }),
      });
      if (response.status === 401) {
        onLogout();
        return;
      }
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        setError(typeof data.detail === "string" ? data.detail : "The import did not work.");
        return;
      }
      setDone("Imported " + chosen.length + " transactions. You can see them under Transactions.");
      setRows([]);
      setInfo(null);
      reload();
    } catch (err) {
      setError(NETWORK_ERROR);
    } finally {
      setBusy(false);
    }
  }

  function downloadSample() {
    const url = URL.createObjectURL(new Blob([SAMPLE], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "sample-statement.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  const selected = rows.filter((r) => r.include).length;
  const duplicates = rows.filter((r) => r.duplicate).length;

  return (
    <div>
      <h2 className="page-title">Import a bank statement</h2>

      <div className="card">
        <h2>1. Choose a CSV file</h2>
        <div className="report-actions">
          <input type="file" accept=".csv,.txt,text/csv" onChange={handleFile} disabled={busy} />
          <button type="button" className="ghost small" onClick={downloadSample}>
            Download a sample file
          </button>
        </div>
        <p className="import-note">
          Works with most bank CSVs: a Date column, plus either one Amount column or Debit and Credit
          columns. You can check and change everything before it is saved. Descriptions are only
          used to guess a category and are not stored.
        </p>
        {busy && (
          <p className="empty">
            <span className="spinner"></span>Working...
          </p>
        )}
        {error && <p className="error">{error}</p>}
        {done && <p className="budget-note">{done}</p>}
      </div>

      {info && (
        <div className="card">
          <h2>2. Check and import</h2>
          {info.errors.length > 0 && (
            <ul className="import-note">
              {info.errors.map((message, i) => (
                <li key={i}>{message}</li>
              ))}
            </ul>
          )}
          {info.truncated && (
            <p className="import-note">Only the first 500 rows were read. Import them, then upload the rest.</p>
          )}
          {rows.length === 0 ? (
            <p className="empty">No transactions found in this file.</p>
          ) : (
            <>
              <p className="import-note">
                {rows.length} rows found, {duplicates} already in your account (unticked), {info.skipped} skipped.
              </p>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th></th>
                      <th>Date</th>
                      <th>Description</th>
                      <th>Category</th>
                      <th style={{ textAlign: "right" }}>Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r, i) => (
                      <tr key={r.line} className={r.duplicate ? "row-dup" : ""}>
                        <td>
                          <input
                            type="checkbox"
                            checked={r.include}
                            onChange={(e) => change(i, { include: e.target.checked })}
                          />
                        </td>
                        <td>{r.date}</td>
                        <td>
                          {r.description || "-"}
                          {r.duplicate && <span className="tag-dup">already added</span>}
                        </td>
                        <td>
                          <input
                            type="text"
                            maxLength={50}
                            value={r.category}
                            onChange={(e) => change(i, { category: e.target.value })}
                          />
                        </td>
                        <td className={"amount " + r.kind}>
                          {r.kind === "expense" ? "−" : "+"}₹{formatMoney(r.amount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                <button type="button" onClick={handleImport} disabled={busy || selected === 0}>
                  Import {selected} transactions
                </button>
              </p>
            </>
          )}
        </div>
      )}
    </div>
  );
}

export default Import;