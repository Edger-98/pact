"""A small Python client for the PACT service, using only the standard library.

    from pact.client import PactClient

    pact = PactClient("http://localhost:8000", api_key=os.environ["PACT_API_KEY"])

    # Gate: ask before a risky step, and do not run it unless allowed.
    pact.require("consumer-loans", "score_applicant", context, run_id=run_id)
    score = model.predict(features)

    # Watch: report a step after it ran.
    pact.watch("consumer-loans", "send_notice", context, run_id=run_id)

``require`` raises ``StepDenied`` for deny and require_review, and also when
PACT cannot be reached, so a gated step never runs without an answer.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class PactError(Exception):
    """PACT answered with an error, or could not be reached."""

    def __init__(self, message: str, status: int | None = None, body: Any = None):
        super().__init__(message)
        self.status = status
        self.body = body


class PactUnavailable(PactError):
    """PACT could not be reached or did not answer in time."""


@dataclass(frozen=True)
class Decision:
    decision_id: int
    outcome: str
    reasons: list[str]
    policy_version: str
    record_hash: str
    detected_classes: list[str] = field(default_factory=list)
    code_commit: str = ""

    @property
    def allowed(self) -> bool:
        return self.outcome == "allow"

    @classmethod
    def from_body(cls, body: dict[str, Any]) -> Decision:
        return cls(
            decision_id=body["decision_id"],
            outcome=body["outcome"],
            reasons=list(body.get("reasons") or []),
            policy_version=body.get("policy_version", ""),
            record_hash=body.get("record_hash", ""),
            detected_classes=list(body.get("detected_classes") or []),
            code_commit=body.get("code_commit") or "",
        )


class StepDenied(Exception):
    """A gated step may not run. ``decision`` is None when PACT was unreachable."""

    def __init__(self, step: str, decision: Decision | None, reason: str):
        super().__init__(f"{step}: {reason}")
        self.step = step
        self.decision = decision


class PactClient:
    def __init__(self, base_url: str, api_key: str, *, timeout: float = 10.0) -> None:
        parsed = urllib.parse.urlparse(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("base_url must be an http or https URL")
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout = timeout

    # -- transport -------------------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        body: Any = None,
        query: dict[str, str | None] | None = None,
        accept: str = "application/json",
    ) -> tuple[int, Any, str]:
        url = f"{self.base_url}{path}"
        params = {k: v for k, v in (query or {}).items() if v is not None}
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(url, data=data, method=method)  # noqa: S310
        request.add_header("Authorization", f"Bearer {self._api_key}")
        request.add_header("Accept", accept)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                return response.status, *self._decode(response.read(), response.headers)
        except urllib.error.HTTPError as exc:
            status, (payload, text) = exc.code, self._decode(exc.read(), exc.headers)
            raise PactError(f"PACT answered {status}: {text[:300]}", status, payload) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PactUnavailable(f"could not reach PACT at {self.base_url}: {exc}") from exc

    @staticmethod
    def _decode(raw: bytes, headers) -> tuple[Any, str]:
        text = raw.decode("utf-8", errors="replace")
        if "json" in (headers.get("Content-Type") or ""):
            try:
                return json.loads(text), text
            except ValueError:
                pass
        return None, text

    # -- gate and watch --------------------------------------------------

    def _step_body(self, pipeline, step, context, run_id) -> dict[str, Any]:
        return {"pipeline": pipeline, "step": step, "context": context or {}, "run_id": run_id}

    def gate(
        self, pipeline: str, step: str, context: dict[str, Any] | None = None, *, run_id: str = ""
    ) -> Decision:
        """Ask before a step runs. Check ``decision.allowed`` before running it."""
        _, body, _ = self._request(
            "POST", "/v1/gate", self._step_body(pipeline, step, context, run_id)
        )
        return Decision.from_body(body)

    def require(
        self, pipeline: str, step: str, context: dict[str, Any] | None = None, *, run_id: str = ""
    ) -> Decision:
        """Like ``gate``, but raise ``StepDenied`` unless the step is allowed.

        PACT being unreachable or answering with an error also raises
        ``StepDenied``: a gated step fails closed.
        """
        try:
            decision = self.gate(pipeline, step, context, run_id=run_id)
        except PactError as exc:
            raise StepDenied(step, None, f"no answer from PACT ({exc})") from exc
        if not decision.allowed:
            raise StepDenied(step, decision, "; ".join(decision.reasons) or decision.outcome)
        return decision

    def watch(
        self, pipeline: str, step: str, context: dict[str, Any] | None = None, *, run_id: str = ""
    ) -> Decision:
        """Report a step that already ran. ``outcome`` says whether policy allowed it."""
        _, body, _ = self._request(
            "POST", "/v1/watch", self._step_body(pipeline, step, context, run_id)
        )
        return Decision.from_body(body)

    # -- policies (admin scope) -------------------------------------------

    def upload_policy(self, source: str, *, activate: bool = False) -> dict[str, Any]:
        """Store a YAML policy version, optionally making it the active one."""
        return self._request("POST", "/v1/policies", {"source": source, "activate": activate})[1]

    # -- utilities -------------------------------------------------------

    def redact(self, data: Any) -> tuple[Any, list[str]]:
        """Return a redacted copy of ``data`` and the data classes found in it."""
        _, body, _ = self._request("POST", "/v1/redact", {"data": data})
        return body["data"], body["detected_classes"]

    def verify_log(self) -> dict[str, Any]:
        """Re-walk the hash chain on the server. A broken chain returns ok False."""
        try:
            return self._request("GET", "/v1/decisions/verify")[1]
        except PactError as exc:
            if exc.status == 409 and isinstance(exc.body, dict):
                return exc.body
            raise

    def evidence_report(
        self, since: str | None = None, until: str | None = None, *, markdown: bool = False
    ) -> Any:
        query = {"since": since, "until": until, "format": "md" if markdown else None}
        accept = "text/markdown" if markdown else "application/json"
        _, body, text = self._request("GET", "/v1/reports/evidence", query=query, accept=accept)
        return text if markdown else body
