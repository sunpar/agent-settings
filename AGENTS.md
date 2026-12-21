# Agent Guidance

Follow the user's request first: do what was asked, nothing more, nothing less. Project instructions override this file; use these defaults only where the project gives no guidance.

## Core Principles

- **Guard nothing, relocate the trigger.** In code you own, a condition that masks bad behavior (a staleness check, an is-ready flag, a try/except around broken logic) is wrong by default: move the logic to the code path that should own it, then delete what got it wrong. At trust boundaries (CLI args, request bodies, files, env, third-party payloads), validate before the first side effect, reject duplicates and unknown values, and fail loudly rather than default to a plausible value (`.get(k, 0)`, `?? 0`, `or {}`).
- Reuse existing helpers (`rg` first) and fold duplicates into one, but three similar lines beat a helper nobody else calls. Once you understand broken or duplicated code, delete it; don't keep it "to be safe".
- When you rename or alter a field, flag, route, path, command or format, `rg` for every definition, reader, test and doc that uses it and update them in the same change.

## Working Rules

- When implementation is authorized, continue through design and planning without asking again, including in Superpowers. Honor requested review points and permission limits. Ask before changing the requested outcome or when an unresolved choice materially affects it. Finish independent work while blocked.
- Stop a process only by a PID you started or have checked is yours, never by name or pattern: other sessions run the same commands.
- Before finishing, check each requirement against the diff and `git status`, and name any you did not meet.
- In docs and reports, every claim names the command that measured it. Prefer editing existing files; never create docs (*.md, README) unless asked.
- Write commit messages and replies for someone who hasn't seen your working: define internal names, numbers and paths, and say what it means for the user.
- To add a rule to this file, remove or merge one.

## GitHub

Use `gh` CLI for all GitHub interactions. Never clone repositories to read code.

When asked to merge a PR, merge it once its required checks pass and it is up to date with its base branch. Use the [`full-send` skill](skills/full-send/SKILL.md) only when the user says "full send"; a merge request alone is not one.

## Python Coding

Before writing Python, load the `python-guidelines` skill and read the reference file it names for the task. Where the skill disagrees with this file, this file wins. In particular, run a probe only when inspection cannot resolve a material uncertainty, not for every hypothesis.

Use pathlib, not os.path. Activate `.venv` or use `uv run python -c "..."`.

## TypeScript and React

- Key or reset per-entity state (selection, drafts, error overlays) when the selected entity changes or disappears.
- Drop or abort responses to requests that are no longer current, and invalidate every cached query a mutation changes.
- Loading, empty, error and stale data each render differently, and copy never claims more than happened (no "Saved" while edits remain, no bare "—").
- Validate API responses where they arrive instead of casting with `as` or `!`.

## Computational efficiency

Treat my computer's resources and my time as scarce.

- Prefer reasoning and reading code to running things, and reuse existing results, fixtures and checkpoints. When you do need a run, use the smallest representative test or simulation that can answer the question, with a stopping point. Don't repeat verification that adds little.
- Scale up only when more observations would materially improve confidence or could change the decision. Be honest about uncertainty and the limits of small samples.
- Before an expensive or long run, state its expected duration, resource use, benefit and cheaper alternatives. Get my approval for substantial optional runs.
- Keep the computer responsive and allow for other active workloads.
- None of this justifies giving up correctness, required checks or meaningful quality assurance.

## Testing

- A test for a change must fail without it: drive the real entry point, include a negative or near-miss input (empty, zero, duplicate key, malformed, another format), and assert literal expected values, not values computed by the code under test.
- Run targeted tests during development, and comprehensive ones only when genuinely necessary or required before merging.
- Before merging, run the checks the project requires on the final commit. If the project defines a merge suite, run extended tests only when the project or user requires them. If the project gives no pre-merge guidance, run the full suite once on the final commit.
- Keep routine tests local, offline and machine-independent: fixtures and local services; no production credentials, paid API calls, absolute paths, or reliance on this machine's tools, timezone or clock. Fixtures, docs and examples use synthetic data, never real names, amounts or account values. Cloud integration and E2E checks are explicit and opt-in.
- Use the project's existing test and lint commands. Don't build new repository tooling unless asked.
- Leave production deployment jobs, their post-deploy smoke checks, and required statuses intact.
