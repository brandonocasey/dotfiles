#!/bin/sh
# Numbers the tmux sessions 1, 2, 3 in tab order (oldest first, the order of the tabs) in
# each session's @session_number, which the session tabs and the sesh picker
# show. tmux.conf runs this on load and when a session is created, closed, or
# renamed, so the numbers follow the tabs with no gaps.
# Usage: session-number.sh          number the sessions
#        session-number.sh go <N>   number them, then switch the client to session N
#        session-number.sh next|prev <session id> [client]
#                                   number them, then switch the client to the session
#                                   one number after or before that one, wrapping around
tmux list-sessions -F '#{session_id}' 2>/dev/null | sed 's/^\$//' | sort -n | {
  n=0
  while read -r id; do
    n=$((n + 1))
    id=\$$id
    commands="${commands:-}set-option -t '$id' @session_number $n
"
    [ "${1:-}" = go ] && [ "${2:-}" = "$n" ] && target=$id
    [ "${1:-}" = next ] && [ "${before:-}" = "${2:-}" ] && target=$id
    [ "${1:-}" = prev ] && [ "$id" = "${2:-}" ] && target=${before:-}
    [ -z "${first:-}" ] && first=$id
    before=$id
  done
  # one call for all sessions: each call waits for a redraw while clients are attached
  printf %s "${commands:-}" | tmux source-file -
  [ "${1:-}" = next ] && [ -z "${target:-}" ] && target=${first:-}
  [ "${1:-}" = prev ] && [ -z "${target:-}" ] && target=${before:-}
  [ -n "${target:-}" ] && tmux switch-client ${3:+-c} ${3:+"$3"} -t "$target"
}
exit 0
