# PACT

PACT makes AI and data pipelines auditable. It gives a pipeline three things:

- **Policy as code.** Rules about what a pipeline may do live in versioned policy files, not in someone's head.
- **Data boundary controls.** Personal and regulated data is detected and kept from crossing into places it shouldn't go.
- **A tamper-evident decision log.** Every decision is written to an append-only log where each record is chained to the one before it by hash, so any later edit is detectable.

From that log PACT produces evidence reports mapped to the NIST AI Risk Management Framework and OMB memo M-25-21. The first target domain is regulated financial services.

> Status: v0.1.0, the first working release. APIs may still change.

## How a pipeline uses PACT

The pipeline developer marks each step as one of two modes:

- **Gate:** the pipeline asks PACT before a risky step runs and gets back allow, deny or require review, with reasons.
- **Watch:** the pipeline reports a step after it runs. PACT records it and checks it against policy after the fact.

Both modes write to the same decision log.

Policies are YAML rules that can call named Python checks. Every rule and
check runs on every step and the results combine deny-wins, so neither a
YAML rule nor a Python check can allow a step on its own. See
[`policies/examples/lending-baseline.yaml`](policies/examples/lending-baseline.yaml).

## Data boundaries

PACT scans every gated or watched step for personal and financial data:
emails, phone numbers, SSNs, card numbers (Luhn-checked), bank routing
numbers (checksum-checked), IP addresses, and values under fields such as
`account_number` or `tax_id`. What it finds is added to `data.classes`, so a
policy rule fires even when the pipeline forgot to declare an SSN.

The built-in `pact.data_boundary` check lets a policy say which data classes
may go to which destination, and denies anything else. The decision log only
ever stores the redacted context (`[REDACTED:ssn]`) and where each finding was,
never the raw value.

## Evidence reports

PACT keeps a catalog of its eleven controls (policy versions, fail-closed
evaluation, code traceability, gate, watch, the decision log, data detection,
data boundaries, API keys, the model register and protected-feature checks). Each control says
what it does, what it does not cover, and which NIST AI RMF 1.0 subcategories
and OMB M-25-21 requirements it covers or partly covers.

An evidence report takes a time window and shows, per control, what happened
in the log, whether the hash chain is intact, any gaps in the evidence, the
framework items that evidence speaks to, and the decisions that were denied or
sent for review:

```
python manage.py pact_evidence_report --since 2026-12-01T00:00:00Z > evidence.md
curl -H "Authorization: Bearer $KEY" "localhost:8000/v1/reports/evidence?format=md"
```

## Tracing decisions to code

Every decision names the policy versions that judged it (id, version and a
digest of the YAML) and the git commit of the PACT code that ran, including its
Python checks. CI stamps the commit into the Docker image:

```
docker build --build-arg PACT_CODE_COMMIT=$(git rev-parse HEAD) -t pact .
```

`/healthz` shows the running commit. A build without one still runs and
records `unknown`; the evidence report lists those decisions under Gaps, with
how many and between which dates, because an auditor can't tie them to code.

Most mappings are partial: PACT records and enforces controls on pipeline
steps, and does not test models, assess impact or take appeals. Framework
summaries are paraphrases; check the ids against the source documents before
citing them.

## API

Every endpoint except the health checks needs an API key with the right scope
(`Authorization: Bearer pact_...`).

| Endpoint | Scope | What it does |
|---|---|---|
| `POST /v1/gate` | gate | Ask before a step runs; answers allow, deny or require_review |
| `POST /v1/watch` | watch | Report a step that already ran; answers whether it was a violation |
| `POST /v1/redact` | gate | Return a redacted copy of some data; nothing is logged |
| `GET /v1/decisions` | read | The decision log, filterable by pipeline, step, run, outcome and time |
| `GET /v1/decisions/verify` | read | Re-walk the hash chain; 409 with the first bad record if tampered |
| `GET /v1/reports/evidence` | read | Evidence report for a window, as JSON or Markdown (`format=md`) |
| `POST /v1/policies` | admin | Upload a YAML policy version (optionally activate it) |
| `POST /v1/policies/<id>/<version>/activate` | admin | Make a version the active one |

```
python manage.py pact_create_api_key loan-pipeline --scope gate --scope watch
curl -X POST localhost:8000/v1/gate -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{"pipeline": "consumer-loans", "step": "score_applicant",
       "context": {"step": {"kind": "inference"},
                   "model": {"id": "credit-risk-v7", "features": ["income", "dti"]}}}'
```

The log can also be checked offline: `python manage.py pact_export_log > log.jsonl`,
then verify it with `pact.ledger.verify_chain`.

## Python client

Pipelines can call PACT with `pact.client.PactClient`, which needs only the
standard library:

```python
from pact.client import PactClient, StepDenied

pact = PactClient("http://localhost:8000", api_key=key)
pact.require("consumer-loans", "score_applicant", context, run_id=run_id)  # raises StepDenied
pact.watch("consumer-loans", "send_notice", context, run_id=run_id)
```

`require` raises `StepDenied` on deny or review, and also when PACT can't be
reached, so a gated step fails closed. [`examples/loan_demo`](examples/loan_demo)
is a loan underwriting pipeline that uses every part of PACT.

## Layout

```
src/pact/            framework-free core: hash chain, policy engine, boundary checks, evidence, client
src/pact_service/    Django + DRF service that pipelines call over HTTP
policies/examples/   example policies
examples/loan_demo/  demo loan underwriting pipeline
docs/                architecture and build log
tests/               pytest suite (core and service)
```

## Running it

With Docker:

```
cp .env.example .env
docker compose up --build
curl localhost:8000/readyz
```

Locally (Python 3.11+ and a Postgres database):

```
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export PACT_DEBUG=true PACT_DB_PASSWORD=pact
python manage.py migrate
python manage.py runserver
```

Run the checks:

```
ruff check . && ruff format --check .
pytest
```

All settings come from `PACT_*` environment variables; `.env.example` lists them.

How it fits together: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Roadmap

What's next is in [`ROADMAP.md`](ROADMAP.md). v0.1.0 shipped:

1. Project skeleton, Docker and CI
2. Append-only decision log with hash chain verification
3. Policy engine with gate and watch modes
4. Data boundary checks and redaction
5. Evidence reports mapped to NIST AI RMF and OMB M-25-21
6. Python client and a loan underwriting demo pipeline

## How PACT is built

I designed PACT: the policy model, deny-wins evaluation, the hash-chained decision log and the evidence mapping. The code is written with Claude, an AI coding assistant, and I review every change before it is merged.

## License

Apache License 2.0. See [LICENSE](LICENSE).
