---
name: audit-model-usage
description: Audit which Claude models and effort levels a Claude Code setup uses, against Anthropic's guide "Which Claude model should you build with", and recommend paste-ready config fixes. Use when asked to audit or review model usage, subagent models, the Explore agent's model, effort levels, opusplan, CLAUDE_CODE_SUBAGENT_MODEL, why Claude Code costs so much, which model fits which work in a project, or how to compare two models with /model and /usage.
---

# Audit model and effort choices

Review the user's Claude Code setup against the guide and recommend the smallest config change for each problem. Keep the audit read-only: report first, and change settings, agents, rules, or CLAUDE.md only when the user asks in a later message.

## Load the guide

Read https://claude.dev/blog/which-claude-model-should-you-build-with. If the fetch fails, use [the guide summary](references/guide.md) and say the report relies on a summary of the Nov 9, 2026 version. Quote only sentences you read verbatim, and label everything else as paraphrase. Where the live page differs from the summary, trust the page and say what changed.

## Inventory the setup

- **Settings:** `~/.claude/settings.json`, each project's `.claude/settings.json` and `.claude/settings.local.json`, and managed settings. Record `model`, `effortLevel`, `advisorModel`, and every model and effort variable in `env`: `ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_OPUS_MODEL`, `ANTHROPIC_DEFAULT_SONNET_MODEL`, `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL_FORCE`, `CLAUDE_CODE_EFFORT_LEVEL`, `CLAUDE_CODE_SUBAGENT_EFFORT`.
- **Where settings come from:** if a file is a symlink or is rendered by an installer (dotfiles, an `install` script), recommend edits in the source and check how the installer merges. A key deleted from the source can survive in the live file. Replace a bad value, or, to remove a key (such as an ignored `effortLevel`), also add it to the installer's list of retired keys. Look for the same variable in other harness configs the repo installs, such as Codex's `shell_environment_policy`.
- **Subagents:** `~/.claude/agents/`, `.claude/agents/` in each project, and the `agents/` folder of every plugin enabled in `enabledPlugins` (under `~/.claude/plugins/cache/`). Record each agent's `name`, `model`, `effort`, and `tools`.
- **Rule files that choose subagent models:** for example `~/.claude/rules/*.md`, such as pstack's `pstack-models.md`.
- **CLAUDE.md layers:** `~/.claude/CLAUDE.md`, the project's `CLAUDE.md` and `.claude/CLAUDE.md`, and the target of each symlink.
- **Shell:** `env` and the login shell's rc files, for the same model and effort variables. A settings `env` entry overrides the same shell variable, while a variable such as `ANTHROPIC_MODEL` overrides the settings `model` field. Name the source that supplies each effective value, so the user edits the right file. In a cloud or remote session this shell is not the user's machine: say so, and give a one-line command to run there.

## Check 1: subagents on the wrong model

- **Search-only agents with no model.** An agent that only searches files, reads logs, or runs tests (read tools plus Bash, a description that says find, read, or report) and sets no `model` runs on the main model or on the shared `CLAUDE_CODE_SUBAGENT_MODEL` when configured. Find the effective model before recommending Haiku. When `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` is enabled, Claude Code ignores per-agent `model` values. Tell the user that setting the shared `CLAUDE_CODE_SUBAGENT_MODEL` to Haiku would also move code-editing agents. Recommend removing the force flag at its source and setting `model: haiku` only on the search agent. Keep the shared model if it already suits unpinned editing agents. Check which models editing agents would use afterward, since removing force restores any explicit model pins. If managed settings keep force enabled, report that the search agent cannot be tuned separately.
- **No Explore agent of the user's own.** The built-in Explore runs on the session's model. If there is no user-defined agent named `Explore` with `model: haiku`, flag it and give the file content and its path. If an installer manages the agents folder, name the line to add there.
- **Alias remaps.** An `ANTHROPIC_DEFAULT_HAIKU_MODEL` that names a Sonnet or Opus ID moves every `model: haiku` agent up a tier; Sonnet costs 20 times Haiku's price for prompts up to 100K tokens, and 4 times above that. Check this before recommending any `model: haiku` fix, because that fix does nothing until the remap is gone. Check the Sonnet and Opus variables the same way.
- **The reverse direction.** Agents that edit code or make judgment calls should stay on the main model. Check `CLAUDE_CODE_SUBAGENT_MODEL` in the settings `env` blocks and the shell only. If it names a small model, it pushes down agents that set no `model`, and every agent when `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` is enabled. An agent with its own `model` keeps it otherwise.

## Check 2: model or effort that doesn't fit the work

Compare against the guide's task table. Flag:

- **Effort above `high`** anywhere it is set: `effortLevel`, `modelSettings`, `CLAUDE_CODE_EFFORT_LEVEL`, `CLAUDE_CODE_SUBAGENT_EFFORT`, agent `effort:` frontmatter, model slugs that carry an effort (`-xhigh`), and rule files. Recommend testing the next model up at a lower effort first.
- **`opusplan` as the default model**, because it puts code edits on Sonnet.
- **A main model that doesn't match the work** Check 4 finds.
- **A setting the installed Claude Code ignores.** Claude Code drops a setting it can't apply without a warning, so the setting does nothing. Before you say a setting takes effect, check the installed program (`B="$(readlink -f "$(command -v claude)")"`):
  - **Which models read a top-level `effortLevel` in `~/.claude/settings.json`:** `grep -a -o 'new Set(\["claude-3-5-haiku"[^)]*)' "$B"`. In 2.1.336 only the older models in that list read it, plus model IDs Claude Code can't parse, such as some custom provider IDs. Current models such as Opus 5.5 read `modelSettings.<model>.effortLevel` instead, so a top-level user `effortLevel` does nothing for them. Project and local settings still apply a top-level `effortLevel`.
  - **Values `modelSettings` accepts:** `grep -a -o 'effortLevel:B(\[[^]]*\])' "$B"` prints the per-model schema. Version 2.1.336 accepts `low`, `medium`, `high` and `xhigh`, so `max` there does nothing.

  Report an ignored setting as having no effect, and recommend the form that applies: delete it if the model's default is the effort you want, or move it under `modelSettings`.

Mention without flagging: a default of `high` where the table starts at `medium`, and model IDs a generation behind. Before recommending a newer ID for a slot, confirm the slot accepts it. For example, an advisor must be at least as capable as the model it advises.

Before recommending a value for a role in a plugin's rule file, `rg` the role's label across the plugin's skills. A role that only the plugin's setup docs mention is retired, so a value there does nothing. Also update any budget or header line the plugin reads back on re-setup, or a rerun restores the old effort.

## Check 3: no way to verify work

- Find the project's checks: `package.json` scripts, `pyproject.toml`, a Makefile, CI workflows, and inline script dependencies (`# /// script`).
- Check whether a CLAUDE.md the project loads names the command.
- Create a private temporary directory with `mktemp -d` outside the checkout and live settings. Remove it when verification ends, including on failure. Set `scratch` to its physical path (`pwd -P`), and create `project`, `home`, and `tmp` inside it. Copy the project, including uncommitted changes, into `"$scratch/project"` with `rsync -aL --exclude=.git` to dereference symlinks and omit Git metadata.
- Run each candidate command once in the copy. Use an OS sandbox that permits file writes only inside the temporary directory and protects the original checkout, live `~/.claude`, and symlink targets outside the copy. Run the test shell and its redirections inside the sandbox. On macOS, set `test_command` to the command to verify and run:

  ```bash
  cd "$scratch/project" && HOME="$scratch/home" TMPDIR="$scratch/tmp" \
    /usr/bin/sandbox-exec -D "SCRATCH=$scratch" -p '
    (version 1)
    (allow default)
    (deny file-write*)
    (allow file-write* (subpath (param "SCRATCH")) (literal "/dev/null"))
    ' /bin/sh -c "$test_command"
  ```

- Report the command as unverified if it needs Git, cannot run from the copy, or you cannot enforce write isolation. Apply that rule to commands that delegate writes to a service outside the sandbox. Report the pass and fail counts for each command that produces them. If a missing dependency or another environment issue calls for a different command, verify it under the same isolation and report both results.
- If the user-level CLAUDE.md and the project's are the same file (a symlink), put the command in a project-only file such as `.claude/CLAUDE.md`, so it doesn't show up in every other project.
- The guide's order: verify first, then raise effort one level, then move to the next model up at a lower effort.

## Check 4: which work fits which model

Read the code layout and `git log --stat -40`. Group the commits into kinds of work, cite example commit hashes, and map each kind to a model and effort from the guide's table, with a one-line reason. Note where a check exists, because the guide's run-low-then-retry-failures pattern only works with one.

## Report

Lead with a "Fix these first" list of at most four items, most costly first. Then, for each problem:

- **Your setting:** the quoted value, with `file:line`.
- **Guide:** a verbatim quote or a labeled paraphrase.
- **What it costs and where it goes wrong:** concrete prices, the agents or commands it affects, and the failure the user would see.
- **Smallest fix:** paste-ready config, aimed at the source file.

Say plainly what passed, such as "`CLAUDE_CODE_SUBAGENT_MODEL` is unset in X and Y". Then give the table from Check 4 and this procedure for comparing two models:

1. Pick a backlog task with a pass/fail check, and price a hard task as well as a typical one, because the hardest tasks carry most of the spend.
2. Run each model in a fresh session and its own git worktree, starting from the same commit. Switching models partway through a session drops the prompt cache and skews the cost.
3. Start each session with `claude --model <alias> --effort <level>`, using the same effort for both. Picking with `/model` or `/effort` inside a session can save the choice as your default. Run `/effort status` to confirm and `/usage` to record the starting figure.
4. Paste the identical prompt, ending with the verify command, and run `/usage` again at the end.
5. Compare cost per finished task, counting correction turns, plus pass/fail and time taken. On a subscription, `/usage` shows plan use rather than dollars, so compare the before-and-after difference.

End by naming what you couldn't check, such as the user's local shell, and offer to apply the fixes they choose.
