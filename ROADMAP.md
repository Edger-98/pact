# PACT roadmap

## Done: trace every decision to the code that made it

Every decision already recorded each policy's id, version and a digest of its text, and stored policy versions can't be edited. Python checks were the gap: a decision recorded a check's name but not which version of its code ran. Now:

- Every decision records `code_commit`, the git commit of the running code, so each Python check can be traced to its exact source. The field is inside the hash chain, so it can't be changed later without breaking verification.
- CI stamps the commit into the Docker image at build time (`PACT_CODE_COMMIT`), and checks that the built image reports it.
- If no commit is stamped (a local run or a hand-built image), PACT still runs, logs a warning at startup and records the commit as `unknown`.
- The evidence report has a new control, PACT-CODE-1, and a Gaps section. It counts decisions with an unknown commit, and decisions logged before commit tracking existed, with how many and over what dates.

Records written before this change have no `code_commit` and keep the hashes they were written with, so existing logs still verify.

## Next

To be chosen. Candidate features for v0.2 are listed in the pull request that shipped the item above.
