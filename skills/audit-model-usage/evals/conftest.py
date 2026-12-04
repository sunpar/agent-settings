# The test fixtures under evals/*/files are synthetic projects for the skill to audit,
# not this repo's tests; keep a bare `pytest` at the repo root from collecting them.
collect_ignore_glob = ["*"]
