#!/usr/bin/env bash
set -eu

if [[ $# -eq 0 || "$*" == *$'\n'* ]]; then
  printf 'Usage: %s <test-tool> [additional-dependency]\n' "$0" >&2
  exit 2
fi

cd -- "$(dirname -- "$0")"
mkdir .verification/lock || exit 2
trap 'rmdir .verification/lock' EXIT
exec 3<>.verification/request 4<>.verification/reply
printf '%s %s\n' "$$" "$*" >&3

deadline=$((SECONDS + 170))
while ((SECONDS < deadline)) && IFS= read -r -t "$((deadline - SECONDS))" response <&4; do
  if jq -e --arg id "$$" '.id == $id' <<< "$response" >/dev/null; then
    jq -r '.output' <<< "$response"
    exit "$(jq -r '.status' <<< "$response")"
  fi
done
printf 'The isolated test runner did not respond.\n' >&2
exit 2
