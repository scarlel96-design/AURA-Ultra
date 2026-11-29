#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'Usage: ROLLBACK.sh DISPOSABLE_COPY' >&2
    exit 2
fi
evidence=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
copy=$(CDPATH='' cd -- "$1" && pwd)
if [ -e "$copy/.git" ] || [ ! -f "$copy/docs/evidence/GPT-12/R02-CODEX-F03/verify_candidate_inputs.py" ]; then
    printf '%s\n' 'Use a disposable copy with the exact evidence guard and tests.' >&2
    exit 2
fi
git -C "$copy" -c core.autocrlf=false apply --check --reverse "$evidence/candidate-input-guard.diff"
git -C "$copy" -c core.autocrlf=false apply --reverse "$evidence/candidate-input-guard.diff"
