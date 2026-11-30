#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || [ ! -f "$1/.r11-retention-rollback" ]; then
    printf '%s\n' 'Use a separate copy with the .r11-retention-rollback marker.' >&2
    exit 2
fi
evidence=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
copy=$(CDPATH= cd -- "$1" && pwd -P)
case "$evidence/" in
    "$copy/"*) exit 2 ;;
esac
git -C "$copy" -c core.autocrlf=false apply --check --reverse "$evidence/runner.diff"
git -C "$copy" -c core.autocrlf=false apply --reverse "$evidence/runner.diff"
printf '%s\n' 'R11 source additions removed from the copy.'
