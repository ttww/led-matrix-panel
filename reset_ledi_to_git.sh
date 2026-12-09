#!/bin/sh
set -eu

printf '%s\n' 'Current changes on ledi:'
ssh -o BatchMode=yes -o ConnectTimeout=10 pi@ledi 'git -C "$HOME/led-matrix-panel" status --short'
printf '%s' 'Discard staged and unstaged tracked changes on ledi? Type RESET to continue: '
if ! read -r answer || [ "$answer" != RESET ]; then
    printf '%s\n' 'Cancelled; nothing was changed.'
    exit 1
fi

ssh -o BatchMode=yes -o ConnectTimeout=10 pi@ledi 'git -C "$HOME/led-matrix-panel" restore --source=HEAD --staged --worktree -- .'
printf '%s\n' 'Tracked files restored to HEAD. Untracked and ignored files were not removed.'
ssh -o BatchMode=yes -o ConnectTimeout=10 pi@ledi 'git -C "$HOME/led-matrix-panel" status --short'
