# Agent Guidance

Follow the user's request first. Project instructions override this file. Use these global defaults only where the project gives no guidance.

## Core Principles

**Do what was asked. Nothing more, nothing less.**

- **Guard nothing, relocate the trigger.** Inside code you own, a condition that masks bad behavior (a staleness check, an is-ready flag, a try/except around broken logic) is wrong by default: move the logic to the code path that should own it, then delete what got it wrong. At trust boundaries (CLI args, request bodies, files, env, third-party payloads), validate before the first side effect, reject duplicates and unknown values, and fail loudly rather than default to a plausible value (`.get(k, 0)`, `?? 0`, `or {}`).
- **Search before creating.** Use `rg` to find existing helpers. Fold duplicates into one shared utility; three similar lines beat a helper nobody else calls. Understand and delete broken or duplicated code instead of keeping it "to be safe".
- **This guidance is code: additions require deletions.** To add a rule, remove or merge one.

## Working Rules

- When a change renames or alters a field, flag, route, path, command or format, `rg` for every definition, reader, test and doc that uses it and update them in the same change.
- Before finishing, check each requirement in the request against the diff and `git status`, and name any you did not meet.
- In docs and reports, every claim names the command that measured it. Prefer editing existing files; never create docs (*.md, README) unless asked.
- Write commit messages and replies for someone who hasn't seen your working: define any internal name, number or path you mention, and say what it means for the user.
- When implementation is authorized, continue through design and planning without asking again, including in Superpowers. Honor requested review points and permission limits. Ask before changing the requested outcome or when an unresolved choice materially affects it. Finish independent work while blocked.
- In `/no-comments`, have reviewers retain and report possible constraint comments. Restore any they remove. Delete one only after the user approves its replacement and you verify that it enforces the constraint.

## GitHub

Use `gh` CLI for all GitHub interactions. Never clone repositories to read code.

When asked to merge a PR, merge it once its required checks pass and it is up to date with its base branch. Use the [`full-send` skill](skills/full-send/SKILL.md) only when the user says "full send"; a merge request alone is not one.

## Python Coding

Before writing Python, load the `python-guidelines` skill and read the reference file it names for the task. Key rules always in effect:

- **Paths and probes**: Use pathlib, not os.path. Activate `.venv` or use `uv run python -c "..."`.
- Run a probe when inspection cannot resolve a material uncertainty.

## TypeScript and React

- **State follows its entity**: key or reset per-entity state (selection, drafts, error overlays) when the selected entity changes or disappears.
- **Only the latest request writes**: drop or abort responses from requests that are no longer current, and invalidate every cached query a mutation changes.
- **Say what actually happened**: loading, empty, error and stale data each render differently, and copy never claims more than happened (no "Saved" while edits remain, no bare "—").
- **Parse external data**: validate API responses where they arrive instead of casting with `as` or `!`.

## Computational efficiency

Use the least amount of computation, time and system resources necessary to achieve a reliable and useful result.

- Prioritize reasoning, code inspection and thoughtful engineering over brute-force computation.
- Start with the smallest representative simulation or test that can answer the question.
- Reuse existing results, fixtures, checkpoints and evidence whenever possible.
- Avoid excessive simulations, redundant testing and repeated verification that adds little information.
- Run targeted tests during development. Reserve comprehensive testing for when it is genuinely necessary or required before merging.
- Scale up simulations only when additional observations materially improve confidence or could change the decision.
- Prefer incremental validation with meaningful stopping criteria.
- Before initiating expensive or long-running computation, explain the expected duration, resource consumption, benefit and cheaper alternatives. Obtain my approval for substantial optional runs.
- Preserve computer responsiveness and account for other active workloads.
- Be honest about uncertainty and the limitations of smaller samples.
- Do not sacrifice correctness, required checks or meaningful quality assurance.

I prefer intelligent, efficient engineering over exhaustive verification for its own sake. Use your reasoning capabilities generously, but treat my computer's resources and my time as scarce.

## Testing

- A test for a change must fail without it: drive the real entry point, include a negative or near-miss input (empty, zero, duplicate key, malformed, another format), and assert literal expected values, not values computed by the code under test.
- Before merging, run the checks the project requires on the final commit. If the project defines a merge suite, run extended tests only when the project or user requires them. If the project gives no pre-merge guidance, run the full suite once on the final commit.
- Keep routine tests local, offline and machine-independent: fixtures and local services; no production credentials, paid API calls, absolute paths, or reliance on this machine's tools, timezone or clock. Fixtures, docs and examples use synthetic data, never real names, amounts or account values. Cloud integration and E2E checks are explicit and opt-in.
- Use the project's existing test and lint commands. Don't build new repository tooling unless asked.
- Leave production deployment jobs, their post-deploy smoke checks, and required statuses intact.
