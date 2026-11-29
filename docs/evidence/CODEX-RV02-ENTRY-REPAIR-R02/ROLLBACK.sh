#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    printf '%s\n' 'Usage: ROLLBACK.sh CLEAN_CANDIDATE_WORKTREE' >&2
    exit 2
fi

target=$1
case "$target" in /*|[A-Za-z]:/*) ;; *) target=$PWD/$target ;; esac
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
patch=$here/authority-fence.diff
if [ "$(git -C "$target" rev-parse HEAD)" != 'ca37da5072e288bbc738bc8fecf07b6193949afc' ]; then
    printf '%s\n' 'Expected the exact source-only candidate' >&2
    exit 3
fi
if [ -n "$(git -C "$target" status --porcelain --untracked-files=all)" ]; then
    printf '%s\n' 'Expected a clean candidate copy' >&2
    exit 4
fi

git -C "$target" apply --check --reverse --index "$patch"
git -C "$target" apply --reverse --index "$patch"
if [ "$(git -C "$target" write-tree)" != '0ec7630a1ea0a078c84611daec9544fc0fdd17d5' ]; then
    printf '%s\n' 'Restored tree mismatch' >&2
    exit 5
fi
printf 'ROLLBACK_TREE_EXACT %s\n' '0ec7630a1ea0a078c84611daec9544fc0fdd17d5'
