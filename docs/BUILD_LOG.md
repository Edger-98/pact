# PACT build log

The plan and every commit, in order. A copy is kept in the "PACT build log" Google Doc.

## Week plan (Dec 1 to Dec 7, 2026)

| Day | Piece | Steps |
|---|---|---|
| Tue Dec 1 | Skeleton | Package layout; Django + DRF service with env settings and health checks; Docker; CI |
| Wed Dec 2 | Decision log | Hash chain core; append-only DecisionRecord with Postgres triggers; append, list and verify API; verify command |
| Thu Dec 3 | Policy engine | YAML rules plus registered Python checks, combined deny-wins; gate and watch endpoints (the pipeline picks the mode per step) |
| Fri Dec 4 | Data boundary checks | Personal data detectors; data classes and boundary rules; redaction; wired into gate decisions |
| Sat Dec 5 | Evidence reports | Control catalog mapped to NIST AI RMF and OMB M-25-21; report builder over a time window; endpoint and CLI |
| Sun Dec 6 | Client and demo | Python client; loan underwriting demo pipeline |
| Mon Dec 7 | Docs and release | Architecture doc, README walkthrough, v0.1.0 |

## Design decisions

- **Dec 1:** PACT runs in two modes, gate (asked before a risky step) and watch (told after a step).
- **Dec 1:** The pipeline code decides which mode each step uses; PACT policy only judges the step.
- **Dec 1:** Policies are YAML rules that can call named Python checks. Every matching rule and check is evaluated and results combine deny-wins, so neither layer can allow on its own. Each contributing rule and check is recorded with the decision.

## Commit log

| Date | Commit | What it does |
|---|---|---|
| 2026-12-01 | 4198791 | Initial commit: README and Apache-2.0 license |
| 2026-12-01 | ac9c6ea | Python package layout and project config |
| 2026-12-01 | cc36bfb | Django service with env-based settings and health checks |
| 2026-12-01 | 1831665 | Dockerfile and docker-compose for Postgres and Redis |
| 2026-12-01 | a0e3f27 | CI workflow for lint, tests and Docker build |
| 2026-12-01 | 1c747a9 | README: project, setup and AI assistance |
