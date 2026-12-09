#!/bin/sh
# Numbers the tmux sessions 1, 2, 3 in tab order (oldest first, the order of the tabs) in
# each session's @session_number, which the session tabs and the sesh picker
# show. tmux.conf runs this on load and when a session is created, closed, or
# renamed, so the numbers follow the tabs with no gaps.
# Usage: session-number.sh          number the sessions
#        session-number.sh go <N>   number them, then switch the client to session N
tmux list-sessions -F '#{session_id}' 2>/dev/null | sed 's/^\$//' | sort -n | {
  n=0
  while read -r id; do
    n=$((n + 1))
    id=\$$id
    tmux set-option -t "$id" @session_number "$n"
    [ "${1:-}" = go ] && [ "${2:-}" = "$n" ] && target=$id
  done
  [ -n "${target:-}" ] && tmux switch-client -t "$target"
}
exit 0
