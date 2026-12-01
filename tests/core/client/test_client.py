"""Client tests against a stub HTTP server (the service test suite runs it for real)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from pact.client import PactClient, PactError, PactUnavailable, StepDenied

ALLOW = {
    "decision_id": 1,
    "outcome": "allow",
    "reasons": [],
    "policy_version": "p@1",
    "record_hash": "h",
    "detected_classes": [],
    "allowed": True,
}


class Stub(BaseHTTPRequestHandler):
    responses: dict[str, tuple[int, object]] = {}
    seen: list[dict] = []

    def _answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length)) if length else None
        Stub.seen.append({"path": self.path, "auth": self.headers["Authorization"], "body": body})
        status, payload = Stub.responses[self.path.split("?")[0]]
        raw = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
        self.send_response(status)
        ctype = "text/markdown" if isinstance(payload, str) else "application/json"
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = _answer

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    Stub.responses, Stub.seen = {}, []
    httpd = HTTPServer(("127.0.0.1", 0), Stub)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}", Stub
    httpd.shutdown()


def test_gate_sends_the_step_and_key(server):
    url, stub = server
    stub.responses["/v1/gate"] = (200, ALLOW)
    decision = PactClient(url, "pact_k_s").gate("loans", "score", {"a": 1}, run_id="r1")
    assert decision.allowed and decision.decision_id == 1
    assert stub.seen[0] == {
        "path": "/v1/gate",
        "auth": "Bearer pact_k_s",
        "body": {"pipeline": "loans", "step": "score", "context": {"a": 1}, "run_id": "r1"},
    }


def test_require_raises_on_deny(server):
    url, stub = server
    stub.responses["/v1/gate"] = (200, {**ALLOW, "outcome": "deny", "reasons": ["no"]})
    with pytest.raises(StepDenied, match="score: no") as info:
        PactClient(url, "k").require("loans", "score")
    assert info.value.decision.outcome == "deny"


def test_require_fails_closed_on_server_error(server):
    url, stub = server
    stub.responses["/v1/gate"] = (500, {"detail": "boom"})
    with pytest.raises(StepDenied) as info:
        PactClient(url, "k").require("loans", "score")
    assert info.value.decision is None


def test_require_fails_closed_when_unreachable():
    with pytest.raises(StepDenied, match="no answer from PACT"):
        PactClient("http://127.0.0.1:9", "k", timeout=1).require("loans", "score")


def test_errors_carry_status_and_body(server):
    url, stub = server
    stub.responses["/v1/watch"] = (400, {"context": ["too big"]})
    with pytest.raises(PactError) as info:
        PactClient(url, "k").watch("loans", "s", {})
    assert info.value.status == 400 and info.value.body == {"context": ["too big"]}
    assert not isinstance(info.value, PactUnavailable)


def test_verify_returns_a_broken_chain_instead_of_raising(server):
    url, stub = server
    stub.responses["/v1/decisions/verify"] = (409, {"ok": False, "first_bad_seq": 3})
    assert PactClient(url, "k").verify_log() == {"ok": False, "first_bad_seq": 3}


def test_redact_and_reports(server):
    url, stub = server
    stub.responses["/v1/redact"] = (200, {"data": "[REDACTED:ssn]", "detected_classes": ["ssn"]})
    stub.responses["/v1/reports/evidence"] = (200, "# PACT evidence report\n")
    client = PactClient(url, "k")
    assert client.redact("123-45-6789") == ("[REDACTED:ssn]", ["ssn"])
    assert client.evidence_report(since="2026-12-01T00:00:00Z", markdown=True).startswith("# PACT")
    assert stub.seen[-1]["path"] == "/v1/reports/evidence?since=2026-12-01T00%3A00%3A00Z&format=md"


def test_base_url_must_be_http():
    with pytest.raises(ValueError):
        PactClient("file:///etc/passwd", "k")
