#!/usr/bin/env bash
set -euo pipefail
test "$#" -eq 2
root="$(cd -- "$1" && pwd -P)"
diff="$(realpath -- "$2")"
test -f "$root/.r15-rollback-copy"
cd -- "$root"
git apply --check --reverse "$diff"
git apply --reverse "$diff"
