# agent-settings

Global instructions, skills, hooks, settings, and plugins for Claude Code and Codex, installed from one repo.

- `AGENTS.md`: global instructions for both tools (`CLAUDE.md` symlinks to it).
- `skills/`: [tstack](https://github.com/t3dotgg/tstack) at `1a1d7b0` (MIT, see `skills/LICENSE-tstack`), plus local skills. Merge upstream `council` changes into the local version. Use `/catch-up` to resume or close out an old work thread. It uses `leaving-pr-comments` for GitHub comments.
- `plugins/` holds the `agent-settings` marketplace. Both tools use the pinned [pstack-claude port](https://github.com/michael-denyer/pstack-claude). Claude Code also gets [Matt Pocock's skills](https://github.com/mattpocock/skills) from this marketplace.
- `hooks/`: edit-check hooks shared by both tools.
- `claude/`: Claude Code settings, statusline, rules, and the `Explore` subagent.
- `codex/`: Codex `config.toml`, approved command rules, and the Codex catalog for public Cowork packages.
- `opencode/`: OpenCode config. Not installed.
- `agent-delegator/`: `agentctl`, the CLI the `delegate` skill runs (formerly the `sunpar/agent-delegator` repo). Run its tests with `cd agent-delegator && uv run pytest`.

## Install

```sh
git pull && ./install
```

`./install` needs [uv](https://docs.astral.sh/uv/). It prints each change, then links, renders, and merges the files into `~/.claude`, `~/.codex`, and `~/.agents`. Settings and config files are merged, so keys that Claude Code and Codex write themselves (permission approvals, project trust, hook trust) are kept. Run it again any time. When nothing changed it prints `up to date`.

- `./install --dry-run` prints the plan and writes nothing.
- `./install claude` or `./install codex` installs one tool only.
- Every file it replaces or removes is copied first to `~/.local/state/agent-settings/backups/<UTC timestamp>/`.
- After the first run, and whenever `hooks/hooks.json` changes, Codex asks you to trust the hooks again.
- In a Claude Code cloud container (detected by `~/.ccr`), `claude/settings.cloud.json` is merged over `claude/settings.json` and `./install` drops `model`, `attribution` and every `hooks.PostToolUse` hook, keeping only the shell guard in `PreToolUse`. Cloud sessions then keep claude.ai connectors and git instructions on, use the session's model and Claude Code's attribution, and skip per-edit lint and type checks.

When `uv` is on `PATH`, `./install` also installs `agentctl`, which the `delegate` skill runs, from this checkout's `agent-delegator/` folder, so `git pull && ./install` updates it. A running orchestrator keeps the old code. Once `agentctl status` shows no running task, stop it with `pkill -f 'agent_delegator.cli (serve|notifier)'`; stopping it mid-task fails that task. The next `agentctl delegate`, `send`, or `runtimes` starts it again.

When `claude` is on `PATH`, `./install claude` installs or updates pstack and Matt Pocock's skills through Claude Code. When `codex` is on `PATH`, `./install codex` fetches the configured marketplace packages through Codex, including plugins installed for on-demand use. If you use the desktop app alone, open its Plugins view after installation to let Codex fetch the packages. The ChatGPT account supplies connected plugins, and the app supplies its bundled plugins. Codex applies the skill exclusions for Spotify, Google Drive, Pages, and Sites from `codex/config.toml`.

To update pstack, change the pinned revision in both `plugins/.claude-plugin/marketplace.json` and `plugins/.agents/plugins/marketplace.json`. To update Matt Pocock's skills, change the pinned revision in `plugins/.claude-plugin/marketplace.json` for Claude Code and in the `mattpocock` marketplace of `codex/config.toml` for Codex.

## Run the model audit evals

On macOS, use Claude Code, `jq`, `rsync`, and `uv` to compare one run per case with and without the skill. Both arms can invoke a fixture runner that executes Python 3.12 checks under a separate write sandbox. The eval grades the answers. For every case, including the CLAUDE.md symlink case, `check-fixtures.sh` compares both fixture trees for additions, deletions, and changes to file contents or symlink targets. Both commands must pass.

```bash
audit_results=$(mktemp -d)
audit_status=0
claude plugin eval skills/audit-model-usage --ablation with-without --runs 1 \
  --scaffold --trust-plugin --keep-temp --no-publish --allow-tools Bash Write \
  --output-dir "$audit_results/report" || audit_status=$?
skills/audit-model-usage/evals/check-fixtures.sh "$audit_results/report/aggregate-result.json" || audit_status=$?
test "$audit_status" -eq 0
```
