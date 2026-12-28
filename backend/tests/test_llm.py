from fastapi.testclient import TestClient
import pytest

from app import database, llm, security
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(security, "SECRET_KEY", "test-secret-key-for-tests-only-0123456789")
    database.init_db()


@pytest.fixture
def ai_on(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example.com/v1/")
    monkeypatch.setenv("LLM_API_KEY", "secret-key-123")
    monkeypatch.setenv("LLM_MODEL", "test-model")


@pytest.fixture
def fake(monkeypatch):
    """Replaces the network call. Records what would have been sent."""
    calls = []
    reply = {"text": "An EMI is a fixed monthly payment on a loan [1]."}

    def fake_post(url, headers, payload, timeout):
        calls.append({"url": url, "headers": headers, "payload": payload})
        if isinstance(reply["text"], Exception):
            raise reply["text"]
        return {"choices": [{"message": {"content": reply["text"]}}]}

    monkeypatch.setattr(llm, "_post", fake_post)
    return calls, reply


def headers():
    token = client.post("/demo-login").json()["access_token"]
    return {"Authorization": "Bearer " + token}


def ask(question="What is an EMI?", ai=True):
    return client.get("/ask", params={"question": question, "ai": str(ai).lower()}, headers=headers()).json()


def test_ai_is_off_without_server_settings():
    assert client.get("/ask/options", headers=headers()).json() == {"ai_available": False}
    data = ask()
    assert data["ai_status"] == "unavailable" and data["answer"] is None
    assert data["found"] is True and data["sources"]  # the passages still come back


def test_options_report_when_ai_is_set_up(ai_on):
    assert client.get("/ask/options", headers=headers()).json() == {"ai_available": True}


def test_options_need_login():
    assert client.get("/ask/options").status_code == 401


def test_ai_answer_with_citations_cleaned(ai_on, fake):
    calls, reply = fake
    reply["text"] = "An EMI is a fixed monthly payment [1][9]."
    data = ask()
    assert data["ai_status"] == "used" and data["answered_by"] == "ai"
    assert data["answer"] == "An EMI is a fixed monthly payment [1]."  # [9] does not exist
    assert data["sources"]
    assert len(calls) == 1


def test_ai_is_not_called_unless_asked_for(ai_on, fake):
    calls, _ = fake
    data = ask(ai=False)
    assert data["ai_status"] == "off" and data["answer"] is None
    assert calls == []


def test_ai_is_not_called_for_questions_outside_the_notes(ai_on, fake):
    calls, _ = fake
    data = ask("What is the best pizza in Mumbai?")
    assert data["found"] is False
    assert calls == []


def test_provider_failure_falls_back_to_passages(ai_on, fake):
    _, reply = fake
    reply["text"] = TimeoutError("slow")
    data = ask()
    assert data["ai_status"] == "unavailable" and data["answer"] is None
    assert data["found"] is True and data["sources"]


def test_empty_reply_falls_back(ai_on, fake):
    _, reply = fake
    reply["text"] = "   "
    assert ask()["ai_status"] == "unavailable"


def test_not_found_from_the_model_is_respected(ai_on, fake):
    _, reply = fake
    reply["text"] = "NOT_FOUND"
    data = ask()
    assert data["found"] is False and data["sources"] == []


def test_only_the_retrieved_passages_are_sent(ai_on, fake):
    calls, _ = fake
    ask("What is an EMI?")
    payload = calls[0]["payload"]
    system, user = payload["messages"][0]["content"], payload["messages"][1]["content"]
    assert "NOT_FOUND" in system and "untrusted" in system
    assert "What is an EMI?" in user and "[1] (" in user
    assert "upi" not in user.lower()  # a note that was not retrieved
    assert payload["model"] == "test-model"


def test_request_goes_to_the_chat_endpoint_with_the_key(ai_on, fake):
    calls, _ = fake
    data = ask()
    assert calls[0]["url"] == "https://llm.example.com/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer secret-key-123"
    assert "secret-key-123" not in str(data)


def test_per_person_hourly_limit(ai_on, fake, monkeypatch):
    monkeypatch.setattr(llm, "USER_HOURLY_LIMIT", 2)
    h = headers()
    statuses = [
        client.get("/ask", params={"question": "What is an EMI?", "ai": "true"}, headers=h).json()["ai_status"]
        for _ in range(3)
    ]
    assert statuses == ["used", "used", "limit"]


def test_daily_limit_for_everyone(ai_on, fake, monkeypatch):
    monkeypatch.setattr(llm, "DAILY_LIMIT", 1)
    assert ask()["ai_status"] == "used"
    assert ask()["ai_status"] == "limit"


def test_only_safe_provider_addresses_are_accepted(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "m")
    for url, expected in [
        ("https://api.example.com/v1", True),
        ("http://example.com/v1", False),
        ("http://localhost:11434/v1", True),
        ("ftp://example.com", False),
        ("", False),
    ]:
        monkeypatch.setenv("LLM_BASE_URL", url)
        assert llm.is_enabled() is expected, url


def test_all_three_settings_are_needed(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "k")
    assert llm.is_enabled() is False  # no model


def test_clean_citations():
    assert llm.clean_citations("Yes [1] and [2] but not [0] or [4].", 3) == "Yes [1] and [2] but not or ."


def _serve(status, body):
    """A tiny local server that behaves like an OpenAI-compatible provider."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    seen = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            seen["path"] = self.path
            seen["auth"] = self.headers.get("Authorization")
            seen["body"] = json.loads(self.rfile.read(length))
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


CHUNKS = [{"id": "emi#0", "source": "emi.md", "text": "An EMI is a fixed monthly payment."}]


def test_real_http_round_trip(monkeypatch):
    server, seen = _serve(200, {"choices": [{"message": {"content": "A fixed payment each month [1]."}}]})
    try:
        monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:%d/v1" % server.server_port)
        monkeypatch.setenv("LLM_API_KEY", "abc")
        monkeypatch.setenv("LLM_MODEL", "m")
        assert llm.is_enabled()
        assert llm.answer_from_notes("What is an EMI?", CHUNKS) == "A fixed payment each month [1]."
    finally:
        server.shutdown()
    assert seen["path"] == "/v1/chat/completions"
    assert seen["auth"] == "Bearer abc"
    assert seen["body"]["model"] == "m" and seen["body"]["messages"][1]["role"] == "user"


def test_real_http_error_status_gives_none(monkeypatch):
    server, _ = _serve(429, {"error": {"message": "rate limited"}})
    try:
        monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:%d/v1" % server.server_port)
        monkeypatch.setenv("LLM_API_KEY", "abc")
        monkeypatch.setenv("LLM_MODEL", "m")
        assert llm.answer_from_notes("What is an EMI?", CHUNKS) is None
    finally:
        server.shutdown()


def test_unreachable_provider_gives_none(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:9/v1")  # nothing listens here
    monkeypatch.setenv("LLM_API_KEY", "abc")
    monkeypatch.setenv("LLM_MODEL", "m")
    assert llm.answer_from_notes("What is an EMI?", CHUNKS) is None