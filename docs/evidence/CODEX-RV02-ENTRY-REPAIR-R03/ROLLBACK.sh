#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'Usage: ROLLBACK.sh SCRATCH_COMPOSITE' >&2
    exit 2
fi
artifact_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
scratch=$(CDPATH='' cd -- "$1" && pwd)
if [ -e "$scratch/.git" ] || [ ! -d "$scratch/modules/intelligence/src" ]; then
    printf '%s\n' 'Use a separate materialized composite, not a Git worktree.' >&2
    exit 2
fi
git -C "$scratch" -c core.autocrlf=false apply --check --reverse "$artifact_dir/protected-boundary.diff"
git -C "$scratch" -c core.autocrlf=false apply --reverse "$artifact_dir/protected-boundary.diff"
