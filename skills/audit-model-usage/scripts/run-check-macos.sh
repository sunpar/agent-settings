#!/usr/bin/env bash
set -eu

if [[ $# -ne 2 || ! -d "$1" || -z "$2" ]]; then
  printf 'Usage: %s <project-directory> <test-command>\n' "$0" >&2
  exit 2
fi

project=$(cd -- "$1" && pwd -P)
temp_parent=$(cd /private/tmp && pwd -P)
if [[ "$project" == / || "$temp_parent/" == "$project/"* ]]; then
  printf 'Cannot create a scratch directory outside the project: %s\n' "$project" >&2
  exit 2
fi

scratch=$(mktemp -d "$temp_parent/claude-audit.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/project" "$scratch/home" "$scratch/tmp"
rsync -aL --exclude=.git -- "$project/" "$scratch/project/"

cd "$scratch/project"
HOME="$scratch/home" TMPDIR="$scratch/tmp" /usr/bin/sandbox-exec -D "SCRATCH=$scratch" -p '
  (version 1)
  (allow default)
  (deny file-write*)
  (allow file-write* (subpath (param "SCRATCH")) (literal "/dev/null"))
' /bin/sh -c "$2"
