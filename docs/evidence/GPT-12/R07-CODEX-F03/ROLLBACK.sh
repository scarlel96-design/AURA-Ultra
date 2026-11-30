#!/bin/sh
set -eu
test "$#" -eq 1
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$(CDPATH='' cd -- "$1" && pwd)
test -f "$root/.r07-disposable-rollback"
git -C "$root" -c core.autocrlf=false apply --check --reverse "$here/coverage-inventory.diff"
git -C "$root" -c core.autocrlf=false apply --reverse "$here/coverage-inventory.diff"
test ! -e "$root/docs/evidence/GPT-12/R07-CODEX-F03/coverage_inventory.py"
test ! -e "$root/docs/evidence/GPT-12/R07-CODEX-F03/test_coverage_inventory.py"
printf '%s\n' 'RESTORED: collector and its tests are absent'
