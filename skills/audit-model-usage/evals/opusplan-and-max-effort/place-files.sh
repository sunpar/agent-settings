#!/usr/bin/env bash
set -eu

case_dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
cp -R "$case_dir/files/." .
"$case_dir/../../scripts/print-effort-schema.sh" > effort-schema.txt
