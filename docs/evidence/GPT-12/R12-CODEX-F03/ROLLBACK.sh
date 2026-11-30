#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || [ ! -f "$1/.r12-rollback-copy" ]; then
    printf '%s\n' 'Use a separate marked R12 rollback copy.' >&2
    exit 2
fi
ev=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
copy=$(CDPATH= cd -- "$1" && pwd -P)
case "$ev/" in
    "$copy/"*) exit 2 ;;
esac
git -C "$copy" -c core.autocrlf=false apply --check --reverse "$ev/runner.diff"
git -C "$copy" -c core.autocrlf=false apply --reverse "$ev/runner.diff"
printf '%s\n' 'R12 additions removed from the separate copy.'
