import { useState, useRef, useEffect } from "react";

import { API_URL } from "./config";
import "./ask.css";

const GREETING = {
  role: "bot",
  text: "Hi! Ask me about EMIs, budgeting, credit scores, SIPs, UPI safety and more. I answer only from FinGuru's short knowledge notes, and I will say so when I can't find something.",
  sources: [],
};

function AskKnowledge({ token, onLogout }) {
  const [messages, setMessages] = useState([GREETING]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [aiAvailable, setAiAvailable] = useState(false);
  const [useAi, setUseAi] = useState(false);
  const bottomRef = useRef(null);

  // Ask the server whether an AI provider is set up
  useEffect(() => {
    fetch(API_URL + "/ask/options", { headers: { Authorization: "Bearer " + token } })
      .then((response) => (response.ok ? response.json() : { ai_available: false }))
      .then((data) => setAiAvailable(Boolean(data.ai_available)))
      .catch(() => setAiAvailable(false));
  }, [token]);

  // Scroll to the newest message whenever the list changes
  useEffect(() => {
    if (bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [messages]);

  async function handleSend(event) {
    event.preventDefault();
    const text = question.trim();
    if (text.length < 3 || loading) {
      return;
    }

    setMessages((old) => [...old, { role: "user", text: text, sources: [] }]);
    setQuestion("");
    setLoading(true);

    let botMessage;
    try {
      const params = new URLSearchParams({ question: text });
      if (useAi && aiAvailable) {
        params.set("ai", "true");
      }
      const response = await fetch(API_URL + "/ask?" + params.toString(), {
        headers: { Authorization: "Bearer " + token },
      });

      if (response.status === 401) {
        onLogout();
        return;
      }

      if (!response.ok) {
        botMessage = { role: "bot", text: "Please type a question of 3 to 300 characters.", sources: [] };
      } else {
        const data = await response.json();
        botMessage = { role: "bot", text: data.message, answer: data.answer, sources: data.sources };
      }
    } catch (err) {
      botMessage = { role: "bot", text: "I could not reach the API.", sources: [] };
    }

    setMessages((old) => [...old, botMessage]);
    setLoading(false);
  }

  return (
    <div className="card chat">
      <div className="chat-header">
        <h2>Ask FinGuru notes</h2>
        <button className="ghost" onClick={() => setMessages([GREETING])}>
          Clear chat
        </button>
      </div>

      <div className="chat-messages">
        {messages.map((m, index) => (
          <div key={index} className={"bubble " + m.role}>
            {m.answer && <p className="ai-answer">{m.answer}</p>}
            <p className="bubble-text">{m.text}</p>
            {m.sources.map((s, i) => (
              <div className="source-box" key={s.id}>
                <p className="stat-label">
                  [{i + 1}] {s.source}
                </p>
                <p className="source-text">{s.text}</p>
              </div>
            ))}
          </div>
        ))}
        {loading && (
          <div className="bubble bot">
            <p className="bubble-text">{useAi && aiAvailable ? "Searching the notes and asking the AI..." : "Searching the notes..."}</p>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form className="chat-input" onSubmit={handleSend}>
        <input
          type="text"
          maxLength={300}
          placeholder="Type your question..."
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <button type="submit" disabled={loading}>
          Send
        </button>
      </form>

      {aiAvailable && (
        <label className="ai-option">
          <input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />
          <span>
            Write the answer with AI. This sends your question and the matching notes to an outside AI
            provider, so please do not type personal details.
          </span>
        </label>
      )}

      <p className="note">
        Each question is answered on its own, so I don't remember earlier messages. These notes are
        general education, not financial advice, and they do not cover tax, regulations or current
        interest rates.
      </p>
    </div>
  );
}

export default AskKnowledge;