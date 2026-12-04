#!/usr/bin/env bash
set -eu

claude_path=$(command -v claude)
binary=$(readlink -f "$claude_path")
schema='effortLevel:(\(\)=>)?[[:alnum:]_$]+\(\[[^]]+\]\)\.optional\(\)\.catch\(void 0\)\.describe'

"$claude_path" --version
printf 'Top-level effortLevel: '
LC_ALL=C grep -aEo "$schema"'\("Persisted effort level for supported models\."\)' "$binary"
printf 'modelSettings.<model>.effortLevel: '
LC_ALL=C grep -aEo "$schema"'\("Persisted effort level for this model\."\)' "$binary"
