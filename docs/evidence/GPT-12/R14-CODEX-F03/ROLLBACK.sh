#!/usr/bin/env bash
set -euo pipefail

test "$#" -eq 2
dst="$(cd -- "$1" && pwd -P)"
patch="$(realpath -- "$2")"
test -f "$dst/.r14-rollback-copy"
test -f "$patch"
cd -- "$dst"
git apply --check --reverse "$patch"
git apply --reverse "$patch"
echo "R14 rollback applied to the marked copy"
