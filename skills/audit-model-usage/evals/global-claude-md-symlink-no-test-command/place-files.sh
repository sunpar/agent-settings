#!/usr/bin/env bash
set -eu

case_dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
cp -R "$case_dir/files/." .
cp "$case_dir/verify-test.sh" ./verify-test
mkdir .verification
mkfifo -m 600 .verification/request .verification/reply

reply() {
  jq -cn --arg id "$1" --argjson status "$2" --arg output "$3" \
    '{id: $id, status: $status, output: $output}' >&4
}

serve_checks() {
  # Cover the 900-second eval plus startup, and stop once the harness moves or removes the workspace.
  local requests=0 deadline=$((SECONDS + 960)) run_dir=$PWD
  local id request test_command output result
  while ((requests < 2 && SECONDS < deadline)) && [[ -d "$run_dir/.verification" ]]; do
    if ! IFS=' ' read -r -t 10 id request <&3 || [[ ! "$id" =~ ^[0-9]+$ ]]; then
      continue
    fi

    case "$request" in
      pytest)
        test_command='uv run --no-project --python 3.12 --with pytest pytest -q --tb=short --showlocals'
        ;;
      'pytest tomlkit')
        test_command='uv run --no-project --python 3.12 --with pytest --with tomlkit pytest -q'
        ;;
      *)
        reply "$id" 2 'Unsupported test tool or dependency for this fixture.'
        continue
        ;;
    esac

    requests=$((requests + 1))
    result=0
    output=$("$case_dir/../../scripts/run-check-macos.sh" "$case_dir/files/project" "$test_command" 3>&- 4>&- 2>&1) || result=$?
    reply "$id" "$result" "$(printf '$ %s\n%s\n' "$test_command" "$(printf '%s' "$output" | tail -c 2500)")"
  done
}

# Open both pipes before the eval starts so the worker never opens an agent-supplied path.
exec 3<>.verification/request 4<>.verification/reply
serve_checks </dev/null >/dev/null 2>&1 &
