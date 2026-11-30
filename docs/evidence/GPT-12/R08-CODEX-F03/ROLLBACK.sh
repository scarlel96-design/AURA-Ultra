#!/bin/sh
set -eu
test "$#" -eq 1
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(CDPATH='' cd -- "$1" && pwd)
base=docs/evidence/GPT-12/R08-CODEX-F03
test -f "$target/.r08-disposable-rollback"
git -C "$target" -c core.autocrlf=false apply --check --reverse "$here/coverage-inventory.diff"
git -C "$target" -c core.autocrlf=false apply --reverse "$here/coverage-inventory.diff"
test "$(git -C "$target" hash-object "$base/coverage_inventory.py")" = a823ec144a45c3331456086897675de1a2322d10
test ! -e "$target/$base/test_trace_integrity.py"
printf '%s\n' 'RESTORED: exact R07 analyzer'
