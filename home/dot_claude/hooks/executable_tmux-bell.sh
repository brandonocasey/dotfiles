#!/bin/sh
# Marks this tmux pane's agent state for the status line (see tmux.conf).
# Usage: tmux-bell.sh [input|working|clear] [codex]
#   input    Stop and permission prompts; also rings the bell so tmux flags the window.
#            On Stop (hook JSON on stdin) it marks background instead while the
#            agent's background work runs, without the bell.
#   working  prompt submitted, or a tool starts or finishes
#   clear    agent exited
# Skips unattended runs (claude -p), codex started by Claude (it shares Claude's
# pane), and sessions outside tmux. Prints nothing: hook output costs tokens.
# Also sets @agent_kind, so tmux.conf's @agent_tool still knows the agent while
# another program (an editor, a ! command) holds the pane's terminal.
state=${1:-input}
kind=${2:-claude}
# agy hooks are synchronous and expect {} on stdout.
agy_exit() {
  [ "$kind" = agy ] && printf '{}\n'
  exit 0
}
[ "${CLAUDE_CODE_SESSION_ATTENDED:-1}" = 0 ] && agy_exit
[ "$kind" = codex ] && [ -n "${CLAUDECODE:-}" ] && exit 0
[ -n "$TMUX_PANE" ] || agy_exit
tmux_command=$(sh "$HOME/.config/tmux/scripts/tmux-client.sh" 2>/dev/null) || agy_exit

find_codex_parent() {
  hook=$$
  parent=$PPID
  while [ "$parent" -gt 1 ] 2>/dev/null; do
    case $(ps -p "$parent" -o comm= 2>/dev/null) in
      codex | */codex) return 0 ;;
    esac
    hook=$parent
    parent=$(ps -p "$parent" -o ppid= 2>/dev/null | tr -d ' ')
  done
  return 1
}

watch_codex_turn() {
  prompt=$(jq -c 'select(.hook_event_name == "UserPromptSubmit")' 2>/dev/null)
  [ -n "$prompt" ] || return 0
  turn=$(printf '%s\n' "$prompt" | jq -r '.turn_id // empty')
  current_turn=$("$tmux_command" show-options -pqv -t "$TMUX_PANE" @codex_turn 2>/dev/null) || return 0
  [ "$turn" != "$current_turn" ] || return 0
  "$tmux_command" set-option -p -t "$TMUX_PANE" @codex_turn "$turn" 2>/dev/null || return 0
  transcript=$(printf '%s\n' "$prompt" | jq -r '.transcript_path // empty')
  [ -n "$turn" ] && [ -n "$transcript" ] && find_codex_parent || return 0
  offset=0
  if [ -f "$transcript" ]; then
    offset=$(wc -c <"$transcript") || return 0
  fi
  # The prompt hook runs before Codex can write the turn's completion record.
  nohup python3 "$(dirname "$0")/codex-tmux-turn.py" \
    "$tmux_command" "$TMUX_PANE" "$turn" "$parent" "$transcript" "$offset" </dev/null >/dev/null 2>&1 &
}

# Codex runs each command in a new session, without the pane's terminal; its MCP
# servers keep that terminal. Prints the PIDs of commands of Codex process $1
# still running (not zombies), apart from hooks and process $2.
codex_terminals() {
  pane_tty=$("$tmux_command" display-message -p -t "$TMUX_PANE" '#{pane_tty}' 2>/dev/null) || return 0
  ps -A -o pid=,ppid=,stat=,tty=,args= 2>/dev/null |
    awk -v codex="$1" -v skip="${2:-}" -v tty="${pane_tty#/dev/}" \
      '$2 == codex && $1 != skip && $3 !~ /^Z/ && $4 != tty && $0 !~ /\.claude\/hooks\// { print $1 }'
}

ring() {
  tty=$("$tmux_command" display-message -p -t "$TMUX_PANE" '#{pane_tty}' 2>/dev/null) || return 0
  [ -w "$tty" ] && printf '\a' >"$tty"
}

# Codex starts no turn when its background terminals end, so a watcher started
# on Stop marks input once they are gone. It MUST stop when the pane leaves the
# background state or a later Stop starts a newer watcher.
if [ "$state" = watch-codex ]; then
  codex=$2 token=$3
  while sleep 3; do
    [ "$("$tmux_command" display-message -p -t "$TMUX_PANE" '#{@agent_state} #{@agent_watch}' 2>/dev/null)" = "background $token" ] || exit 0
    kill -0 "$codex" 2>/dev/null || exit 0
    [ -z "$(codex_terminals "$codex")" ] || continue
    "$tmux_command" set-option -p -t "$TMUX_PANE" @agent_state input 2>/dev/null
    ring
    exit 0
  done
  exit 0
fi

if [ "$state" = working ] && [ "$kind" = codex ] && [ ! -t 0 ]; then
  watch_codex_turn
elif [ "$state" = input ] && [ "$kind" = agy ] && [ ! -t 0 ]; then
  agy_idle=$(jq -r 'select(.hookEventName == "Stop") | (.fullyIdle // false)' 2>/dev/null)
  [ "$agy_idle" = false ] && state=background
elif [ "$state" = input ] && [ ! -t 0 ]; then
  background_tasks=$(jq -r 'select(.hook_event_name == "Stop") | (.background_tasks // []) | length' 2>/dev/null)
  if [ "${background_tasks:-0}" -gt 0 ] 2>/dev/null; then
    state=background
  elif [ -n "$background_tasks" ] && [ "$kind" = codex ]; then
    if find_codex_parent && [ -n "$(codex_terminals "$parent" "$hook")" ]; then
      state=background
      "$tmux_command" set-option -p -t "$TMUX_PANE" @agent_watch "$$" 2>/dev/null
      nohup sh "$0" watch-codex "$parent" "$$" </dev/null >/dev/null 2>&1 &
    fi
  fi
fi

case $state in
clear) "$tmux_command" set-option -p -u -t "$TMUX_PANE" @agent_state \; set-option -p -u -t "$TMUX_PANE" @agent_kind 2>/dev/null ;;
*)
  # Every set-option redraws every client's status line, and hooks fire on each tool call,
  # so skip the write when the pane already has this state and kind.
  "$tmux_command" if-shell -F -t "$TMUX_PANE" "#{&&:#{==:#{@agent_state},$state},#{==:#{@agent_kind},$kind}}" '' \
    "set-option -p -t \"$TMUX_PANE\" @agent_state \"$state\" ; set-option -p -t \"$TMUX_PANE\" @agent_kind \"$kind\"" 2>/dev/null
  ;;
esac
[ "$state" = input ] && ring
agy_exit
