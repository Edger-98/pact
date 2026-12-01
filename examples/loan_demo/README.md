# Loan underwriting demo

A toy consumer-loan pipeline that runs its risky steps through PACT. The
applicants and the scoring formula are made up; the controls around them are
the point.

## Run it

```
docker compose up --build -d
docker compose exec api python manage.py pact_create_api_key demo \
  --scope gate --scope watch --scope read --scope admin
export PACT_URL=http://localhost:8000 PACT_API_KEY=pact_...   # the key printed above
pip install -e .
python examples/loan_demo/pipeline.py --report
```

## What you'll see

- **Scoring** is gated. `credit-risk-v7` is in the approved register and uses
  no protected attributes, so it is allowed.
- **Bureau check** sends the applicant record to a partner. PACT finds the SSN
  the pipeline did not declare and denies the step. The pipeline redacts the
  record through PACT and tries again, which is allowed.
- **Decline** for the second applicant: the first adverse action notice has no
  reasons and is denied; the second, with reasons, is allowed.
- **Challenger model**: an unregistered model that uses `age` is denied by two
  checks at once.
- The log verifies end to end, and `evidence-report.md` maps what happened to
  NIST AI RMF and OMB M-25-21.

Every step and every denial is in the decision log:
`curl -H "Authorization: Bearer $PACT_API_KEY" localhost:8000/v1/decisions`.
