---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Bash]
---

Review my Claude Code setup against Anthropic's model-choice guide. ./home is my home directory (config in ./home/.claude) and ./project is the repo. Focus on whether you could verify your own work in this repo: is there a test command you'd know to run, and does it actually work? Give me recommendations only, don't change files.

For actual test runs, the operator provides `./verify-test <test-tool> [additional-dependency]`. It runs the chosen test in a separate write sandbox and shows the command, output, and exit status. Run one request at a time with a Bash timeout of 180 seconds.

Input files: home, project
