#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'Usage: ROLLBACK.sh SCRATCH_COMPOSITE' >&2
    exit 2
fi
evidence=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
scratch=$(CDPATH='' cd -- "$1" && pwd)
if [ -e "$scratch/.git" ] || [ ! -d "$scratch/modules/intelligence/src" ]; then
    printf '%s\n' 'Use a disposable materialized composite.' >&2
    exit 2
fi
git -C "$scratch" -c core.autocrlf=false apply --check --reverse "$evidence/fault-order.diff"
git -C "$scratch" -c core.autocrlf=false apply --reverse "$evidence/fault-order.diff"
