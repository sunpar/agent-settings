# Guide summary: "Which Claude model should you build with"

Source: https://claude.dev/blog/which-claude-model-should-you-build-with (Addy Osmani, Nov 9, 2026). Text in quote marks is verbatim; everything else is paraphrase. Prefer the live page when it can be read.

## Starting point

"The quick answer is that you should start most work on Opus 5.5 at its default effort level, `medium`."

## Pick a model by task

| Task | Starting model | Starting effort | Why |
|---|---|---|---|
| Everyday engineering and debugging; multi-PR feature work | Opus 5.5 | `medium`, then `high` | "Balance of cost and capability for everyday tasks." |
| Classification, routing, tagging, high-volume extraction | Haiku 5.5 | `medium` | "Lowest cost and latency in the model family." |
| Subagents that search files, read logs, or summarize | Haiku 5.5 or Sonnet 5.5 | the model's default | "Wrong answers are cheap to spot, and the main model has the judgment calls anyway." |
| Chat and interactive sessions | Sonnet 5.5 (Haiku 5.5 for simple chat at volume) | `low` or `medium` | Sonnet 5.5 is fast at these levels. |
| Well-scoped coding: bug fixes, feature iteration, spec-driven work | Sonnet 5.5 | `medium`, then `high` | "It handles scoped tasks well at half the Opus 5.5 token price." |
| Everyday documents, slides, spreadsheets | Sonnet 5.5 | `high` (`medium` in Claude Code) | Fast iteration; start on Opus 5.5 for a complex financial model or many sources. |
| Repeated agent tasks: investigation, review, drafting | Sonnet 5.5 | `medium` | "Well-defined, repeated tasks rarely need a bigger model." |
| Computer use and vision-heavy workflows | Opus 5.5 | `medium` | Long agentic loops over many screenshots. |
| Major refactors and migrations, architecture planning, leading many subagents | Fable 5.2 | `medium`, then `high` | "It's Anthropic's most capable generally available model for technical fields." |
| Deep research, scientific or quantitative analysis | Fable 5.2 | `medium`, then `high` | Built for the hardest technical work. |
| Not sure yet | Opus 5.5 | `medium` | Claude Code's default model. |

## Prices and defaults

| | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 | Fable 5.2 |
|---|---|---|---|---|
| Input / output, $ per million tokens | $0.10 / $0.50 up to 100K-token prompts; $0.50 / $2.50 above | $2 / $10 | $4 / $20 | $8 / $40 |
| Default effort in Claude Code | `medium` | `medium` | `medium` | `medium` |
| Fast mode | No | No | Yes | Yes |

All four models have a 1M-token context and 128K maximum output. `/effort status` shows the current effort.

## Effort

- "Before you move models, try adjusting your effort level. It's a finer dial for both cost and capability."
- "Past `high`, one more effort level can cost as much as a bigger model, so compare both on your own work."
- "If you're past `high`, test the next model up at a lower effort instead."
- On SWE-bench Pro, Opus 5.5 at `medium` scored about 2.5 points below `high` for about 70% of the cost. `xhigh` scored about 1.4 points above `high` for 2.5 times the cost.
- On FrontierCode 2.0, Fable 5.2 at `high` scored about level with Opus 5.5 at `max`, for roughly half the cost per task.
- With automatic checks, run at `low` and re-run only the failures at `high`. On a SWE-bench Pro subset that passed about 97% at about $0.17 per task, against 95.3% at $0.29 with every task at `high`.

## Order of escalation

"1. Check that the model can verify its own work, with a test, a build or a script that calls the endpoint. 2. Raise effort one level. 3. Move to the next model up, starting at a lower effort level than you used on the smaller one."

"Often providing a means of self-verification is more cost effective and adds less latency than changing effort levels."

## Subagents in Claude Code

- "In Claude Code, set `model: haiku` or `model: sonnet` in a subagent's definition."
- `CLAUDE_CODE_SUBAGENT_MODEL` sets the model for subagents that don't name one.
- Keep small models on work where a mistake is cheap to spot (finding files, running tests, reading logs), and keep code edits and judgment calls on the main model.
- The built-in Explore agent runs on the session's model, not always on Haiku. To keep exploration cheap, define your own agent named `Explore` with `model: haiku`.
- On the Anthropic API, the `haiku` alias resolves to Haiku 5.5 from Claude Code v2.1.293. `ANTHROPIC_DEFAULT_HAIKU_MODEL` pins what the alias resolves to.
- The guide's example subagent, `.claude/agents/log-reader.md`, has `tools: Read, Grep, Glob, Bash` and `model: haiku`, and reports each failing test without editing files.

## opusplan

`opusplan` plans with Opus in plan mode, then carries out the plan with Sonnet, which puts code edits on Sonnet. Measure it on your own tasks before you make it your default.

## Comparing cost

- "For a quick check in Claude Code, run one task from your backlog on two models with `/model` and compare what `/usage` reports."
- Run each candidate in its own session. Switching models loses the prompt cache.
- Price the hardest tasks as well as the typical ones, because the hardest tasks carry most of the spend.
