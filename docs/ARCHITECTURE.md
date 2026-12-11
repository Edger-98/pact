# PACT architecture

PACT sits beside a data or AI pipeline. The pipeline asks PACT before risky
steps and reports the rest; PACT judges each step against policy, keeps a
record that can't be quietly changed, and turns that record into evidence.

```
 pipeline ──gate──▶ ┌──────────────── PACT service (Django + DRF) ────────────────┐
   (client)  ◀──────│ 1. authenticate the API key and check its scope             │
          ──watch─▶ │ 2. scan the step's context for personal data                │
                    │ 3. evaluate every active policy (YAML rules + Python checks) │
                    │ 4. append the decision, with redacted context, to the log   │
                    └──────┬───────────────────────────────┬──────────────────────┘
                           ▼                               ▼
                 PostgreSQL: decision log,        evidence reports (JSON / Markdown),
                 policy versions, API keys        chain verification, log export
```

## Two packages

- **`pact`** is plain Python with one dependency (PyYAML). It holds the hash
  chain, the policy engine, the data boundary scanner, the evidence catalog
  and report builder, and the client. Everything in it can be tested and
  reused without a database or web server, including verifying an exported
  log offline.
- **`pact_service`** is the Django + DRF service that stores state and serves
  the API. It calls into `pact` for every decision.

## Gate and watch

The pipeline decides, step by step, which mode to use; PACT policy only
judges. A gated step must not run unless the answer is `allow`, and the
client's `require()` raises when the answer is anything else or when PACT
can't be reached. A watched step has already run, so PACT records whether
policy would have allowed it. Both modes write to the same log.

## Policy engine

A policy is a YAML document with versioned rules. A rule can match on the
step's context with a small condition language, call a named Python check, or
both. Every rule in every active policy runs on every step and the results
combine deny-wins (`deny` beats `require_review` beats `allow`), so neither a
YAML rule nor a Python check can allow a step on its own. The engine fails
closed: a missing or crashing check counts as a deny, and a gated step with no
active policy is denied. Policy versions are immutable once stored, carry a
content digest, and every decision names the versions that judged it.

## Data boundaries

Before policy runs, the service scans the step's context for emails, phone
numbers, SSNs, card numbers (Luhn), routing numbers (ABA checksum), IP
addresses and values under fields such as `account_number`. Detected classes
are merged into `data.classes`, so rules fire even when the pipeline didn't
declare what it was sending. The `pact.data_boundary` check takes an
allow-list of data classes per destination zone. It is deliberately strict:
a step that carries personal data must say where it goes, even when the data
stays inside the bank, or it is denied. The log stores only the
redacted context and where each finding was, because nothing written to an
append-only log can be taken out again.

## Decision log

Each record stores `record_hash = SHA-256(prev_hash || canonical_json(payload))`,
starting from 64 zeros. Canonical JSON has sorted keys, no whitespace and one
fixed UTC timestamp format, so the hash can be recomputed anywhere. Appends are
serialized with a Postgres advisory lock. The log is append-only in three
layers: the model refuses saves and deletes, the queryset refuses bulk updates
and deletes, and database triggers block `UPDATE`, `DELETE` and `TRUNCATE`.
`/v1/decisions/verify`, `pact_verify_log` and `pact.ledger.verify_chain` all
re-walk the chain and name the first record that doesn't match.

## Tracing a decision to code

A decision has to be explainable months later, so it records what judged it.
YAML policies are covered by `policy_version` and each evaluation's policy id,
version and digest, and stored versions are immutable. Python checks are code,
so each record also stores `code_commit`: the git commit stamped into the image
by CI as `PACT_CODE_COMMIT` (see `pact.build_info`). Only full 40- or 64-character
commit ids count; anything else is stored as `unknown`. PACT never refuses to
start over a missing commit, because a pipeline that can't get a decision is
worse than a decision with a known gap. `code_commit` is part of the hashed
payload. Records written before it existed have it as null and the payload
leaves it out, so they keep their original hashes. The evidence report's
PACT-CODE-1 control counts decisions per commit and lists the untraceable ones
under Gaps, with their count, dates and seq range.

## Evidence

`pact.evidence` lists PACT's eleven controls, what each does and does not do,
and which NIST AI RMF 1.0 subcategories and OMB M-25-21 requirements it covers
or partly covers. A report for a time window shows each control's activity,
the chain verification result, gaps in the evidence (such as decisions with
no code commit), the framework items that activity speaks to, and the
decisions that were denied or sent for review.

## Security choices

- API keys are stored as SHA-256 hashes and compared in constant time. Scopes
  (`gate`, `watch`, `read`, `admin`) limit each key, and an endpoint that
  doesn't declare a scope is closed by default.
- Contexts are capped at 64 KB and 32 levels of nesting.
- The container runs as a non-root user; settings come only from `PACT_*`
  environment variables.

## Not in v0.1

Model testing evidence, bias testing of outcomes, signed exceptions and
waivers, appeal and incident intake, and a pipeline inventory. These are the
main gaps the control map names, and the evidence report says so per control.
