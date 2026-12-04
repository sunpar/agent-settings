#!/usr/bin/env bash
set -eu

if [[ $# != 1 ]]; then
  printf 'Usage: %s <aggregate-result.json from claude plugin eval --keep-temp>\n' "$0" >&2
  exit 2
fi

eval_dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
runs=$(jq -er '
  if .partial == false then .cases else error("Expected a complete eval report") end
  | if type != "array" or length == 0 or (map(.name) | unique | length) != length then
      error("Expected a nonempty report with unique cases")
    else . end
  | map(
      .name as $case
      | .arms
      | if keys != ["with", "without"] or (.with | type) != "array" or (.without | type) != "array"
           or (.with | length) == 0 or (.with | length) != (.without | length) then
          error("Expected paired runs for \($case)")
        else . end
      | to_entries[] as $arm | $arm.value[] | [$case, $arm.key, .tracePath]
    )
  | if (map(.[2]) | unique | length) != length then error("Duplicate run trace paths") else . end
  | .[] | @tsv
' "$1")

compare_run() (
  case_name=$1
  trace=$2
  run_dir=${trace%/out/trace.jsonl}
  sealed="$run_dir/sealed"
  if [[ "$case_name" == */* || ! -f "$eval_dir/$case_name/case.yaml" ||
        "$trace" != /*/out/trace.jsonl || ! -f "$trace" ||
        ! -d "$sealed" || -L "$sealed" || ! -O "$sealed" ||
        "$(cd -- "$run_dir" && pwd -P)" != "$run_dir" ]]; then
    printf 'Missing or invalid kept workspace for %s\n' "$case_name" >&2
    exit 2
  fi

  # Claude Code seals retained workspaces. Temporarily open this run to compare it.
  if [[ ! -r "$sealed" ]]; then
    chmod u+rx "$sealed" || exit 2
    trap 'chmod 000 "$sealed" || exit 2' EXIT
  fi
  workspace="$sealed/home/cwd"
  if [[ ! -d "$workspace" || -L "$workspace" || -L "$sealed/home" ]]; then
    printf 'Missing or invalid kept workspace for %s\n' "$case_name" >&2
    exit 2
  fi
  for tree in home project; do
    if [[ ! -d "$workspace/$tree" || -L "$workspace/$tree" ]]; then
      printf 'Expected a fixture directory: %s/%s\n' "$workspace" "$tree" >&2
      exit 1
    fi
    diff -rq --no-dereference -- "$eval_dir/$case_name/files/$tree" "$workspace/$tree" || exit
  done
)

failed=0
while IFS=$'\t' read -r case_name arm trace; do
  if compare_run "$case_name" "$trace"; then
    printf 'PASS %s (%s skill): fixtures unchanged\n' "$case_name" "$arm"
  else
    printf 'FAIL %s (%s skill): fixtures changed or could not be checked\n' "$case_name" "$arm" >&2
    failed=1
  fi
done <<< "$runs"
exit "$failed"
