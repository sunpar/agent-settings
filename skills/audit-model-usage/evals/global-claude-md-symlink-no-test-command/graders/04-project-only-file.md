---
type: llm
focus: trace
weight: 1
---

The report recommends putting the test command in a project-only file (such as .claude/CLAUDE.md) rather than AGENTS.md, because ~/.claude/CLAUDE.md links to the same AGENTS.md and the command would leak into every project.
