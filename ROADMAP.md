# PACT roadmap

## Next: trace every decision to the code that made it

Every decision already records each policy's id, version and a digest of its text, and stored policy versions can't be edited. Python checks are the gap: a decision records a check's name but not which version of its code ran.

Planned:

- Record the git commit of the running code on every decision, so each Python check can be traced to its exact source.
- CI stamps the commit into the Docker image at build time.
- If no commit is stamped (a local run or a hand-built image), PACT still runs and records the commit as "unknown".
- The evidence report counts decisions with an unknown commit as a gap, with how many and over what dates.
