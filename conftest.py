# A bare `pytest` here runs tests/. agent-delegator/ has its own dependencies and runs its tests with
# `cd agent-delegator && uv run pytest`; the eval fixtures are synthetic projects for a skill to audit.
collect_ignore = ["agent-delegator"]
collect_ignore_glob = ["skills/audit-model-usage/evals/*"]
