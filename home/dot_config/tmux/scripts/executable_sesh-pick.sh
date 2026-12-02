#!/bin/sh
# Opens the sesh picker (prefix + s or T in tmux.conf); tmux sessions show
# their agent state, from sesh-list.sh.
# fzf --tmux, not fzf-tmux -p: tmux starts the latter's popup through
# default-shell (fish), and loading its config delays the picker.
list=~/.config/tmux/scripts/sesh-list.sh
# run-shell drops stderr and shows only "returned N". On failure, keep the
# trace in a log and show its last error line in the status bar instead.
log=${XDG_STATE_HOME:-$HOME/.local/state}/tmux/sesh-pick.log
trace=$(mktemp "${TMPDIR:-/tmp}/sesh-pick.XXXXXX") || exit
exec 2>"$trace"
on_exit() {
  rc=$?
  set +x
  if [ "$rc" -ne 0 ]; then
    mkdir -p "${log%/*}"
    { printf -- '--- %s rc=%s\n' "$(date '+%F %T')" "$rc"; cat "$trace"; } >>"$log"
    esc=$(printf '\033')
    reason=$(sed "s/$esc\[[0-9;]*m//g" "$trace" | grep -Ev '^\+|^[[:space:]]*(ERROR)?[[:space:]]*$' | tail -1 | tr -s ' ')
    tmux display-message "sesh-pick failed (rc $rc):${reason:- no message}  log: $log"
  fi
  rm -f "$trace"
  exit 0
}
trap on_exit EXIT
set -x
# The popup gets keys before tmux does, so fzf binds tmux.conf's prefix + C
# itself. ctrl-b turns C on until the search text changes.
new_session=:new-session
picked=$(sh "$list" list -t | fzf --tmux center,80%,70% --print-query \
  --no-sort --ansi --delimiter '\t' --with-nth 1 --border-label ' sesh ' --prompt '🪟  ' \
  --header '  ^a all  ^t tmux  ^g configs  ^x zoxide  ^f find  ^d kill' \
  --bind 'tab:down,btab:up' \
  --bind "ctrl-a:change-prompt(⚡  )+reload(sh $list list)" \
  --bind "ctrl-t:change-prompt(🪟  )+reload(sh $list list -t)" \
  --bind "ctrl-g:change-prompt(⚙️  )+reload(sh $list list -c)" \
  --bind "ctrl-x:change-prompt(📁  )+reload(sh $list list -z)" \
  --bind 'ctrl-f:change-prompt(🔎  )+reload(fd -H -d 2 -t d -E .Trash . ~)' \
  --bind "ctrl-d:execute(sh $list kill {})+change-prompt(🪟  )+reload(sh $list list -t)" \
  --bind 'start:unbind(C)' --bind 'change:unbind(C)' --bind 'ctrl-b:rebind(C)' \
  --bind "C:become(echo $new_session)")
# --print-query puts the search text on line 1 and the picked row on line 2.
# The C key prints $new_session as line 1 instead.
query=$(printf '%s\n' "$picked" | sed -n 1p)
if [ "$query" = "$new_session" ]; then
  session=$(tmux new-session -d -P -F '#{session_id}') || exit
  tmux switch-client -t "$session"
  exit
fi
# The sesh name follows the tab; ctrl-f rows are plain paths without one.
choice=$(printf '%s\n' "$picked" | sed -n 2p)
choice=${choice#*"$(printf '\t')"}
# Esc or Enter with no match leaves no picked row.
[ -n "$choice" ] || exit 0
sesh connect "$choice"
