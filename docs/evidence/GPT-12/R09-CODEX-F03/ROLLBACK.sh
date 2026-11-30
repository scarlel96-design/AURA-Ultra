#!/bin/sh
set -eu
test "$#" -eq 1
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(CDPATH='' cd -- "$1" && pwd)
base=docs/evidence/GPT-12/R09-CODEX-F03
test -f "$target/.r09-disposable-rollback"
git -C "$target" -c core.autocrlf=false apply --check --reverse "$here/diagnostics.diff"
git -C "$target" -c core.autocrlf=false apply --reverse "$here/diagnostics.diff"
for name in groovy_signer.py license_scope.py test_groovy_signer.py; do
    test ! -e "$target/$base/$name"
done
printf '%s\n' 'RESTORED: R09 diagnostic paths are absent'
