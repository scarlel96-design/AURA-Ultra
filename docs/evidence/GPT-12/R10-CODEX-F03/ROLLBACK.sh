#!/bin/sh
set -eu
test "$#" -eq 1
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(CDPATH='' cd -- "$1" && pwd)
base=docs/evidence/GPT-12/R10-CODEX-F03
test -f "$target/.r10-disposable-rollback"
git -C "$target" -c core.autocrlf=false apply --check --reverse "$here/runner.diff"
git -C "$target" -c core.autocrlf=false apply --reverse "$here/runner.diff"
for name in approved_poms.py isolated_callers.py run_r10.py test_approved_poms.py; do
    test ! -e "$target/$base/$name"
done
printf '%s\n' 'RESTORED: R10 runner paths are absent'
