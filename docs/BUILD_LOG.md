# PACT build log

The plan and every commit, in order. A copy is kept in the "PACT build log" Google Doc.

## Week plan (Dec 1 to Dec 7, 2026)

| Day | Piece | Steps |
|---|---|---|
| Tue Dec 1 | Skeleton | Package layout; Django + DRF service with env settings and health checks; Docker; CI |
| Wed Dec 2 | Decision log (done early, Dec 1) | Hash chain core; append-only DecisionRecord with Postgres triggers; append, list and verify API; verify command |
| Thu Dec 3 | Policy engine (done early, Dec 1) | YAML rules plus registered Python checks, combined deny-wins; gate and watch endpoints (the pipeline picks the mode per step) |
| Fri Dec 4 | Data boundary checks | Personal data detectors; data classes and boundary rules; redaction; wired into gate decisions |
| Sat Dec 5 | Evidence reports | Control catalog mapped to NIST AI RMF and OMB M-25-21; report builder over a time window; endpoint and CLI |
| Sun Dec 6 | Client and demo | Python client; loan underwriting demo pipeline |
| Mon Dec 7 | Docs and release | Architecture doc, README walkthrough, v0.1.0 |

## Design decisions

- **Dec 1:** PACT runs in two modes, gate (asked before a risky step) and watch (told after a step).
- **Dec 1:** The pipeline code decides which mode each step uses; PACT policy only judges the step.
- **Dec 1:** Policies are YAML rules that can call named Python checks. Every matching rule and check is evaluated and results combine deny-wins, so neither layer can allow on its own. Each contributing rule and check is recorded with the decision.

- **Dec 1:** Records are written only by PACT's gate and watch evaluation; there is no endpoint to write a record directly.
- **Dec 1:** A gated step with no active policy is denied (PACT fails closed). A Python check that is missing or crashes counts as a deny.
- **Dec 1:** Every gated or watched step is scanned for personal data. Detected classes join the ones the pipeline declared before policy runs, and the log stores only the redacted context, because nothing written to an append-only log can be removed.
- **Dec 1:** The boundary check stays strict (Edger's call): every step carrying personal data must declare where it goes (`destination.zone`), even when it stays inside the bank, or it is denied. The loan demo surfaced the question.
- **Dec 1:** Evidence reports map PACT's own controls to framework items and say "covered" only where PACT alone produces the outcome (GV 1.4, MP 4.2, MS 2.8, MS 2.10, following the control map); everything else is "partial", with each control's limits stated in the report.- **Dec 10:** Python checks are traced by the git commit of the running code (Edger's call), not a hand-bumped version per check. CI stamps it into the image at build time. With no commit stamped, PACT still starts and records decisions as "unknown", and the evidence report flags them as a gap.

## Commit log

| Date | Commit | What it does |
|---|---|---|
| 2026-12-01 | 4198791 | Initial commit: README and Apache-2.0 license |
| 2026-12-01 | ac9c6ea | Python package layout and project config |
| 2026-12-01 | cc36bfb | Django service with env-based settings and health checks |
| 2026-12-01 | 1831665 | Dockerfile and docker-compose for Postgres and Redis |
| 2026-12-01 | a0e3f27 | CI workflow for lint, tests and Docker build |
| 2026-12-01 | 1c747a9 | README: project, setup and AI assistance |
| 2026-12-01 | f4b849f | Build log with week plan, design decisions and commit log |
| 2026-12-01 | 926d412 | Canonical JSON and SHA-256 hash chain verification in the core |
| 2026-12-01 | 91745ee | DecisionRecord model with serialized appends |
| 2026-12-01 | 5216fa0 | Database triggers that block updates, deletes and truncates on the log |
| 2026-12-01 | b8760e8 | Read-only decision log API and chain verification endpoint |
| 2026-12-01 | 96cbd7f | Timestamps hashed in one fixed UTC format |
| 2026-12-01 | 674d87b | Commands to verify and export the log for offline audit |
| 2026-12-01 | 8fed828 | Condition language for YAML policy rules |
| 2026-12-01 | 91e6390 | Registry for named Python policy checks |
| 2026-12-01 | c50f501 | YAML policy format and validating loader |
| 2026-12-01 | 13609fb | Deny-wins evaluation of YAML rules and Python checks |
| 2026-12-01 | 0ab941d | Example lending policy with built-in checks |
| 2026-12-01 | d05fe7d | Immutable, activatable policy versions |
| 2026-12-01 | 395b619 | Gate and watch endpoints that judge steps and log the result |
| 2026-12-01 | 3222914 | Scoped API keys on every endpoint |
| 2026-12-01 | 2884177 | Admin API for policy versions |
| 2026-12-01 | ac39745 | README API table and policy model; build log brought up to date |
| 2026-12-01 | fd5d8ba | Detectors for personal and financial data with checksum validation |
| 2026-12-01 | 35b6939 | Scanning nested data and redacting what it finds |
| 2026-12-01 | d5ca820 | Data boundary check: which data classes may go to which destinations |
| 2026-12-01 | 817d33e | Every step scanned before policy runs; only redacted context is logged |
| 2026-12-01 | d86e297 | POST /v1/redact to clean data before sending it on |
| 2026-12-01 | e038a24 | README section on data boundaries; build log updated |
| 2026-12-01 | 0f0ed78 | Each rule evaluation records which Python check it ran |
| 2026-12-01 | 2af27a6 | Control catalog mapped to NIST AI RMF and OMB M-25-21; evidence report builder |
| 2026-12-01 | 6ec2af2 | Evidence report endpoint and command |
| 2026-12-01 | 24c2301 | README section on evidence reports; build log updated |
| 2026-12-01 | 60893b8 | Standard-library Python client that fails closed |
| 2026-12-01 | 29aaea3 | Already-redacted values are not flagged again |
| 2026-12-01 | c658445 | Loan underwriting demo pipeline; client can upload policies |
| 2026-12-01 | 283b486 | Architecture doc; README sections on the client and demo |
| 2026-12-01 | 5e7fe27 | Decision recorded: the data boundary check stays strict |
| 2026-12-10 | 543276a | ROADMAP.md with the rule-version tracking plan |
| 2026-12-11 | 7449e79 | Read the build's git commit from PACT_CODE_COMMIT |
| 2026-12-11 | 40f973d | Record the code commit on every decision, inside the hash chain |
| 2026-12-11 | 4b3ac2c | Evidence report flags decisions with no code commit as a gap |
| 2026-12-11 | 65f1d2b | CI stamps the commit into the Docker image and checks it |
