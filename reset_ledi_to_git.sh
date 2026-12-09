#!/bin/sh
set -eu

DEST_HOST=ledi.local

printf 'Checking pi@%s:~/led-matrix-panel...\n' "$DEST_HOST"
ssh -o BatchMode=yes -o ConnectTimeout=10 "pi@$DEST_HOST" 'cd "$HOME/led-matrix-panel" && printf "Current HEAD: " && git rev-parse --short HEAD && printf "Current changes:\n" && git status --short'
printf 'Discard staged and unstaged tracked changes on %s? Type RESET to continue: ' "$DEST_HOST"
if ! read -r answer || [ "$answer" != RESET ]; then
    printf '%s\n' 'Cancelled; nothing was changed.'
    exit 1
fi

printf 'Restoring tracked files to HEAD on %s...\n' "$DEST_HOST"
ssh -o BatchMode=yes -o ConnectTimeout=10 "pi@$DEST_HOST" 'git -C "$HOME/led-matrix-panel" restore --source=HEAD --staged --worktree -- .'
printf '%s\n' 'Tracked files restored to HEAD. Untracked and ignored files were not removed.'
printf '%s\n' 'Remaining changes:'
ssh -o BatchMode=yes -o ConnectTimeout=10 "pi@$DEST_HOST" 'git -C "$HOME/led-matrix-panel" status --short'
