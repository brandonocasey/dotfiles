#!/bin/sh
# Renames the tmux session that holds an agent after the worktree it works in,
# else to the agent's session title, in plain words (fix stop-hook loop). A name
# the user chose (Claude /rename or -n, a Codex thread rename) beats both. The
# name never carries the session's port. Usage:
#   agent-tmux-session.sh claude|codex   SessionStart or Stop hook, JSON on stdin
#   agent-tmux-session.sh set <title> [sid]
#                                        from auto-title.sh, right after Haiku
#   agent-tmux-session.sh restore        SessionEnd hook, JSON on stdin
#   agent-tmux-session.sh sync <title> [sid]
#                                        from the Claude status line after /rename;
#                                        renames only when the title changed
#   agent-tmux-session.sh tidy <title> [max]
#                                        print the cleaned title only
#   agent-tmux-session.sh plain <title>  print the title as words, without a port
#   agent-tmux-session.sh bare <title>   print the title without a port in front
#   agent-tmux-session.sh uncap <title>  print an automatic title with its first
#                                        word in lowercase
#   agent-tmux-session.sh part <title>   print the name for work continued after
#                                        /clear: the title with the next Part N
#   agent-tmux-session.sh worktree <sid> print the worktree name of Claude session
#                                        <sid>: a branch not yet taken, else the last
#                                        one taken
#   agent-tmux-session.sh own <sid> <title> <transcript>
#                                        print <title> when the user chose it, not
#                                        Haiku, Claude, or a worktree
#   agent-tmux-session.sh worktree-branch <dir>
#                                        print the branch (detached: the folder name)
#                                        of the linked worktree <dir> is in
#   agent-tmux-session.sh custom <transcript>
#                                        print the last custom title
# The first rename saves the session's old name; restore puts it back when the
# agent exits, unless the user renamed the session since or another agent pane
# still uses it. /clear does not restore it. Over ssh it never restores.
# Inside tmux it renames directly. Over ssh from a local tmux (the remote TERM is
# tmux* or screen*), it sends a marked window-name escape to $SSH_TTY; the
# window-renamed hook in the local tmux.conf turns that into a session rename.
# The marker MUST match tmux.conf. Other terminals can print the escape as text,
# so they get nothing.
# It exits 0 on every path, so a missing tool or title never blocks the agent.

agent=${1:-}
marker='agent-session:'
title_state=${XDG_STATE_HOME:-$HOME/.local/state}/agents/auto-title

# Spaces become hyphens, and a run of spaces and hyphens that has a space in it
# ("Fix  login", "Fix - login") becomes one hyphen.
hyphenate() {
  LC_ALL=C sed -e 's/-* [ -]*/-/g'
}

# The title as plain words (case kept) joined by hyphens, never spaces, at most
# 60 (or $2) bytes, cut at a word break, without a closing period. Claude shows
# this form. A cut drops a
# split UTF-8 character; tmux rejects a name with one.
tidy() {
  printf '%s' "$1" | LC_ALL=C tr -d '[:cntrl:]' |
    LC_ALL=C sed -e 's/[.!?]*[[:space:]]*$//' -e 's/[[:space:]][[:space:]]*/ /g' -e 's/^ //' -e 's/ $//' |
    LC_ALL=C awk -v m="${2:-60}" '{
      if (length($0) > m) {
        s = substr($0, 1, m + 1); sub(/[ -][^ -]*$/, "", s); $0 = substr(s, 1, m)
        sub(/([\300-\337]|[\340-\357][\200-\277]?|[\360-\367][\200-\277]?[\200-\277]?)$/, "")
      }
      print
    }' | hyphenate
}

# The branch checked out at <dir> when <dir> is in a linked git worktree; a
# detached worktree has no branch, so it gets its folder name.
worktree_branch() {
  [ -n "$1" ] && [ -d "$1" ] || return 0
  git_dir=$(git -C "$1" rev-parse --path-format=absolute --git-dir 2>/dev/null) || return 0
  common_dir=$(git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || return 0
  [ "$git_dir" != "$common_dir" ] || return 0
  branch=$(git -C "$1" symbolic-ref --short -q HEAD 2>/dev/null)
  if [ -z "$branch" ]; then
    top=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null)
    branch=${top##*/}
  fi
  printf '%s' "$branch"
}

# The tmux form: tmux treats ':' and '#' specially in names and turns '.' into
# '_', so 8.51.14 becomes 8_51_14 here but stays exact in Claude.
# Each run of ':' or '#' with its neighboring hyphens becomes one hyphen.
safe() {
  tidy "$(bare "$1")" | LC_ALL=C sed -e 's/-*[:#][-:#]*/-/g' -e 's/\./_/g' -e 's/^-//' -e 's/-$//'
}

# Headless Claude runs (claude -p, the SDK) are unattended without a job dir;
# background sessions (claude --bg) have one.
headless() {
  [ "${CLAUDE_CODE_SESSION_ATTENDED:-1}" = 0 ] && [ -z "${CLAUDE_JOB_DIR:-}" ]
}

# Titles saved before ports left session names start with the session's port
# ("47950 Fix login"). The pattern MUST match session-port.sh's block layout.
bare() {
  printf '%s' "$1" | LC_ALL=C sed -E 's/^4[0-8][0-9][0-9]0([ -]+|$)//'
}

# Automatic titles start in lowercase. Only a first word that is a capital plus
# lowercase letters ("Fix") changes; "PROJ-123", "GitHub", and "iOS" stay.
uncap() {
  printf '%s' "$1" | LC_ALL=C awk '{
    if ($0 ~ /^[A-Z][a-z]*([^A-Za-z]|$)/) $0 = tolower(substr($0, 1, 1)) substr($0, 2)
    print
  }'
}

# The title as Claude shows it: words joined by hyphens, no port, no closing period.
plain() {
  bare "$1" | LC_ALL=C sed 's/[.!?]*[[:space:]]*$//' | hyphenate
}

# After /clear, Claude carries the old name over and auto-title.sh records it.
# That name, and a port-only name saved before ports left session names, count
# as no title.
cleared_name() {
  [ -n "$1" ] || return 0
  cat "$title_state/$1.cleared" 2>/dev/null
}

# A branch auto-title.sh found mid-turn names session <sid> until Claude takes
# it as the title at the next prompt. Right after /clear, it may still be in the
# Claude process's handoff file.
pending_branch() {
  [ -n "$1" ] || return 0
  cat "$title_state/$1.branch" 2>/dev/null && return 0
  case ${CLAUDE_PID:-} in '' | *[!0-9]*) ;; *) cat "$title_state/pid-$CLAUDE_PID.branch" 2>/dev/null ;; esac
  return 0
}

# The last worktree name auto-title.sh took for Claude session <sid>. The
# process's record survives /clear; the session's own survives a resume.
taken_branch() {
  [ -n "$1" ] || return 0
  case ${CLAUDE_PID:-} in '' | *[!0-9]*) ;; *)
    [ -s "$title_state/pid-$CLAUDE_PID.named" ] && {
      cat "$title_state/pid-$CLAUDE_PID.named"
      return 0
    }
    ;;
  esac
  cat "$title_state/$1.named" 2>/dev/null
  return 0
}

worktree_name() {
  name=$(pending_branch "$1")
  printf '%s' "${name:-$(taken_branch "$1")}"
}

# The last custom title (/rename or a hook's) and the last ai-title (Claude's
# own), one per line, in a Claude transcript.
transcript_titles() {
  [ -r "$1" ] || return 0
  jq -rn '
    reduce (inputs | select(.type == "custom-title" or .type == "ai-title")) as $e
      ({}; .[$e.type] = ($e.customTitle // $e.aiTitle)) |
    .["custom-title"] // "", .["ai-title"] // ""
  ' "$1" 2>/dev/null
}

# Prints <title>, the custom title of Claude session <sid>, when the user chose
# it. A title is automatic when it is the carried name after /clear (<cleared>),
# Claude's own ai-title, this session's Haiku title, or a worktree name, taken
# or still the title when one was found.
own_title() {
  [ -n "$(bare "$2")" ] && [ "$2" != "$4" ] || return 0
  name=$(plain "$2")
  for automatic in "$3" "$(cat "$title_state/$1.haiku" 2>/dev/null)" \
    "$(worktree_name "$1")" "$(cat "$title_state/$1.branch-from" 2>/dev/null)"; do
    [ "$name" != "$(plain "$automatic")" ] || return 0
  done
  printf '%s' "$2"
}

# The last custom title in a Claude transcript.
custom_title() {
  transcript_titles "$1" | sed -n 1p
}

# "Fix-login" becomes "Fix-login-Part-2", and "Fix-login-Part-2" becomes
# "Fix-login-Part-3". The base is cut so the part number survives the 60-character
# cut.
part() {
  t=$(tidy "$(bare "$1")" 1000)
  [ -n "$t" ] || return 0
  n=$(printf '%s' "$t" | LC_ALL=C sed -nE 's/^.+-Part-([1-9][0-9]{0,5})$/\1/p')
  if [ -n "$n" ]; then
    t=${t%-Part-$n}
    n=$((n + 1))
  else
    n=2
  fi
  suffix="-Part-$n"
  printf '%s%s' "$(tidy "$t" $((60 - ${#suffix})))" "$suffix"
}

no_title() {
  [ -z "$(bare "$1")" ] || [ "$1" = "$2" ]
}

case $agent in
tidy)
  tidy "${2:-}" "${3:-}"
  exit 0
  ;;
bare)
  bare "${2:-}"
  exit 0
  ;;
uncap)
  uncap "${2:-}"
  exit 0
  ;;
plain)
  plain "${2:-}"
  exit 0
  ;;
part)
  part "${2:-}"
  exit 0
  ;;
worktree)
  worktree_name "${2:-}"
  exit 0
  ;;
own)
  own_title "${2:-}" "${3:-}" "$(transcript_titles "${4:-}" | sed -n 2p)" "$(cleared_name "${2:-}")"
  exit 0
  ;;
worktree-branch)
  worktree_branch "${2:-}"
  exit 0
  ;;
custom)
  custom_title "${2:-}"
  exit 0
  ;;
esac

# A headless run inherits the pane of the agent that started it, so it MUST
# NOT rename or restore that agent's tmux session.
case $agent in claude | restore) headless && exit 0 ;; esac

# agy hooks are synchronous and expect {} on stdout.
agy_exit() {
  [ "$agent" = agy ] && printf '{}\n'
  exit 0
}

if [ -n "${TMUX:-}" ] && [ -n "${TMUX_PANE:-}" ] && command -v tmux >/dev/null 2>&1; then
  tmux_command=$(sh "$HOME/.config/tmux/scripts/tmux-client.sh" 2>/dev/null) || agy_exit
  tmux() { "$tmux_command" "$@"; }
  target=tmux
elif [ -n "${SSH_TTY:-}" ] && [ -w "$SSH_TTY" ]; then
  case ${TERM:-} in
  tmux* | screen*) target=ssh ;;
  *) agy_exit ;;
  esac
else
  agy_exit
fi

rename() {
  name=$(safe "$1")
  [ -n "$name" ] || return 0
  if [ "$target" = ssh ]; then
    printf '\033k%s%s\033\134' "$marker" "$name" >"$SSH_TTY" 2>/dev/null
    return 0
  fi
  session=$(tmux display-message -p -t "$TMUX_PANE" '#{session_id}' 2>/dev/null) || return 0
  current=$(tmux display-message -p -t "$session" '#{session_name}' 2>/dev/null)
  # Another session may already use the name; rename-session would fail.
  base=$name
  n=2
  while [ "$name" != "$current" ] && tmux has-session -t "=$name" 2>/dev/null; do
    name="$base-$n"
    n=$((n + 1))
  done
  [ "$name" = "$current" ] && return 0
  [ -n "$(tmux show-options -qv -t "$session" @agent_orig_name)" ] ||
    tmux set-option -t "$session" @agent_orig_name "$current"
  tmux rename-session -t "$session" "$name" 2>/dev/null &&
    tmux set-option -t "$session" @agent_name "$name"
  return 0
}

if [ "$agent" = set ]; then
  rename "${2:-}"
  exit 0
fi

# Compares with the last name set here, not the session name, so a session the
# user renamed in tmux keeps that name until the title changes again.
if [ "$agent" = sync ]; then
  [ "$target" = tmux ] || exit 0
  no_title "${2:-}" "$(cleared_name "${3:-}")" && exit 0
  title=${2:-}
  if [ -z "$(own_title "${3:-}" "$title" '' "$(cleared_name "${3:-}")")" ]; then
    branch=$(worktree_name "${3:-}")
    title=${branch:-$title}
  fi
  session=$(tmux display-message -p -t "$TMUX_PANE" '#{session_id}' 2>/dev/null) || exit 0
  [ "$(safe "$title")" = "$(tmux show-options -qv -t "$session" @agent_name)" ] && exit 0
  rename "$title"
  exit 0
fi

command -v jq >/dev/null 2>&1 || exit 0
hook_input=$(cat)

if [ "$agent" = restore ]; then
  [ "$target" = tmux ] || exit 0
  [ "$(printf '%s' "$hook_input" | jq -r '.reason // empty' 2>/dev/null)" = clear ] && exit 0
  session=$(tmux display-message -p -t "$TMUX_PANE" '#{session_id}' 2>/dev/null) || exit 0
  orig=$(tmux show-options -qv -t "$session" @agent_orig_name)
  [ -n "$orig" ] || exit 0
  others=$(tmux list-panes -s -t "$session" -F '#{pane_id} #{@agent_state}' |
    awk -v p="$TMUX_PANE" '$1 != p && $2 != ""')
  [ -z "$others" ] || exit 0
  current=$(tmux display-message -p -t "$session" '#{session_name}')
  set_name=$(tmux show-options -qv -t "$session" @agent_name)
  tmux set-option -u -t "$session" @agent_orig_name
  tmux set-option -u -t "$session" @agent_name
  [ "$current" = "$set_name" ] || exit 0
  tmux has-session -t "=$orig" 2>/dev/null && exit 0
  tmux rename-session -t "$session" "$orig" 2>/dev/null
  exit 0
fi

case $agent in
claude)
  transcript=$(printf '%s' "$hook_input" | jq -r '.transcript_path // empty' 2>/dev/null)
  [ -n "$transcript" ] || exit 0
  sid=$(printf '%s' "$hook_input" | jq -r '.session_id // empty' 2>/dev/null)
  haiku_file=$title_state/$sid.haiku
  cleared=$(cleared_name "$sid")
  # At /clear, auto-title.sh may not have recorded the carried name yet.
  [ "$(printf '%s' "$hook_input" | jq -r '.source // empty' 2>/dev/null)" = clear ] &&
    cleared=$(printf '%s' "$hook_input" | jq -r '.session_title // empty' 2>/dev/null)
  ;;
codex)
  session_id=$(printf '%s' "$hook_input" | jq -r '.session_id // empty' 2>/dev/null)
  [ -n "$session_id" ] || exit 0
  hook_cwd=$(printf '%s' "$hook_input" | jq -r '.cwd // empty' 2>/dev/null)
  printf '%s' "$hook_input" | sh "$(dirname "$0")/session-port.sh" codex >/dev/null
  sid=$session_id
  index_file="${CODEX_HOME:-$HOME/.codex}/session_index.jsonl"
  # A detached watcher MUST stop when its Codex process exits or another session
  # takes this pane. Hook timeouts must not bound idle /rename synchronization.
  if [ "$target" = tmux ]; then
    owner=$PPID
    while [ "$owner" -gt 1 ] 2>/dev/null; do
      # macOS reports the interpreter, not the script, as comm for a script
      # started through a shebang (node, python), so also read the arguments.
      process=$(ps -p "$owner" -o comm= 2>/dev/null)
      case $process in
      codex | */codex) ;;
      *)
        read -r first second _ <<EOF
$(ps -p "$owner" -o args= 2>/dev/null)
EOF
        process=
        case $first in
        codex | */codex) process=codex ;;
        node | */node | python* | */python* | */Python | sh | */sh | bash | */bash | env | */env)
          case $second in codex | */codex) process=codex ;; esac
          ;;
        esac
        ;;
      esac
      case $process in
      codex | */codex)
        token="$session_id:$$"
        tmux set-option -p -t "$TMUX_PANE" @codex_title_owner "$token" 2>/dev/null || exit 0
        nohup sh "$0" watch-codex "$session_id" "$owner" "$token" "$hook_cwd" </dev/null >/dev/null 2>&1 &
        exit 0
        ;;
      esac
      owner=$(ps -p "$owner" -o ppid= 2>/dev/null | tr -d ' ')
    done
  fi
  ;;
watch-codex)
  [ "$target" = tmux ] || exit 0
  session_id=${2:-}
  owner=${3:-}
  token=${4:-}
  hook_cwd=${5:-}
  case $owner in '' | *[!0-9]*) exit 0 ;; esac
  [ -n "$session_id" ] && [ -n "$token" ] || exit 0
  index_file="${CODEX_HOME:-$HOME/.codex}/session_index.jsonl"
  sid_file=$(printf '%s' "$session_id" | tr -c 'A-Za-z0-9._-' '_')
  port_file="${XDG_CACHE_HOME:-$HOME/.cache}/claude-statusline/port-$sid_file"
  ;;
agy)
  session_id=$(printf '%s' "$hook_input" | jq -r '.conversationId // empty' 2>/dev/null)
  [ -n "$session_id" ] || agy_exit
  hook_cwd=$(printf '%s' "$hook_input" | jq -r '.cwd // .workspacePaths[0] // empty' 2>/dev/null)
  jq -cn --arg id "$session_id" '{session_id: $id}' | sh "$(dirname "$0")/session-port.sh" agy >/dev/null
  sid=$session_id
  agy_db="${AGY_HOME:-$HOME/.gemini/antigravity-cli}/conversation_summaries.db"
  if [ "$target" = tmux ]; then
    owner=$PPID
    while [ "$owner" -gt 1 ] 2>/dev/null; do
      process=$(ps -p "$owner" -o comm= 2>/dev/null)
      case $process in
      agy | */agy)
        token="$session_id:$$"
        tmux set-option -p -t "$TMUX_PANE" @agy_title_owner "$token" 2>/dev/null || agy_exit
        nohup sh "$0" watch-agy "$session_id" "$owner" "$token" "$hook_cwd" </dev/null >/dev/null 2>&1 &
        agy_exit
        ;;
      esac
      owner=$(ps -p "$owner" -o ppid= 2>/dev/null | tr -d ' ')
    done
  fi
  ;;
watch-agy)
  [ "$target" = tmux ] || exit 0
  session_id=${2:-}
  owner=${3:-}
  token=${4:-}
  hook_cwd=${5:-}
  case $owner in '' | *[!0-9]*) exit 0 ;; esac
  [ -n "$session_id" ] && [ -n "$token" ] || exit 0
  agy_db="${AGY_HOME:-$HOME/.gemini/antigravity-cli}/conversation_summaries.db"
  sid_file=$(printf '%s' "$session_id" | tr -c 'A-Za-z0-9._-' '_')
  port_file="${XDG_CACHE_HOME:-$HOME/.cache}/claude-statusline/port-$sid_file"
  ;;
*)
  echo "agent-tmux-session: unknown agent '$agent'; use claude, codex, agy, or set" >&2
  exit 0
  ;;
esac

# Claude: a title the user chose wins; then the worktree name; then
# auto-title.sh's Haiku title, then Claude's own ai-title. After /clear with none
# of them, the carried name with its next Part N.
session_title() {
  if [ "$agent" = claude ]; then
    { IFS= read -r custom; IFS= read -r ai; } <<EOF
$(transcript_titles "$transcript")
EOF
    chosen=$(own_title "$sid" "$custom" "$ai" "$cleared")
    [ -n "$chosen" ] || chosen=$(worktree_name "$sid")
    if [ -n "$chosen" ]; then
      printf '%s' "$chosen"
      return 0
    fi
    [ -r "$transcript" ] || return 0
    haiku=
    [ -n "$sid" ] && [ -s "$haiku_file" ] && haiku=$(cat "$haiku_file")
    no_title "$custom" "$cleared" && custom=
    title=${custom:-$(uncap "${haiku:-$ai}")}
    [ -n "$title" ] || title=$(part "$cleared")
    printf '%s' "$title"
    return 0
  fi
  if [ "$agent" = agy ] || [ "$agent" = watch-agy ]; then
    [ -r "$agy_db" ] && command -v sqlite3 >/dev/null 2>&1 || return 0
    sql_id=$(printf '%s' "$session_id" | sed "s/'/''/g")
    sqlite3 -cmd '.timeout 500' "$agy_db" \
      "SELECT title FROM conversation_summaries WHERE conversation_id = '$sql_id' LIMIT 1;" 2>/dev/null
    return 0
  fi
  [ -r "$index_file" ] || return 0
  jq -Rnr --arg id "$session_id" '
    reduce (inputs | fromjson? | select(.id == $id and (.thread_name | type) == "string")) as $e
      (""; $e.thread_name)
  ' "$index_file" 2>/dev/null
}

# Codex thread names are the user's own renames, so they beat the worktree name.
# agy summary titles are automatic, so the worktree name beats them.
worktree_title() {
  branch_title=$(tidy "$2")
  case $agent in
  agy | watch-agy) printf '%s' "${branch_title:-$1}" ;;
  *) printf '%s' "${1:-$branch_title}" ;;
  esac
}

if [ "$agent" = watch-codex ] || [ "$agent" = watch-agy ]; then
  if [ "$agent" = watch-agy ]; then
    owner_opt=@agy_title_owner
    port_mode=agy
  else
    owner_opt=@codex_title_owner
    port_mode=codex
  fi
  pane_opt=@codex_title_pane
  mkdir -p "$title_state" 2>/dev/null
  wt_branch_file=$title_state/$sid_file.wt-branch
  last_title=
  last_branch=$(cat "$wt_branch_file" 2>/dev/null)
  while kill -0 "$owner" 2>/dev/null &&
    [ "$(tmux show-options -pqv -t "$TMUX_PANE" "$owner_opt" 2>/dev/null)" = "$token" ]; do
    if [ ! -f "$port_file" ]; then
      jq -cn --arg id "$session_id" '{session_id: $id, source: "compact"}' |
        sh "$(dirname "$0")/session-port.sh" "$port_mode" >/dev/null
    fi
    touch -c "$port_file" 2>/dev/null
    active=$(tmux display-message -p -t "$TMUX_PANE" '#{pane_active} #{window_active}' 2>/dev/null)
    if [ "$active" = '1 1' ]; then
      pane_path=$(tmux display-message -p -t "$TMUX_PANE" '#{pane_current_path}' 2>/dev/null)
      branch=$(worktree_branch "${hook_cwd:-$pane_path}")
      if [ -n "$branch" ] && [ "$branch" != "$last_branch" ]; then
        last_branch=$branch
        printf '%s' "$last_branch" >"$wt_branch_file" 2>/dev/null
      fi
      title=$(worktree_title "$(session_title)" "$last_branch")
      title_pane=$(tmux display-message -p -t "$TMUX_PANE" "#{$pane_opt}" 2>/dev/null)
      if [ -n "$title" ] && { [ "$title" != "$last_title" ] || [ "$title_pane" != "$TMUX_PANE" ]; }; then
        [ "$(tmux show-options -pqv -t "$TMUX_PANE" "$owner_opt" 2>/dev/null)" = "$token" ] || break
        session=
        rename "$title"
        if [ -n "$session" ] && [ "$(tmux show-options -pqv -t "$TMUX_PANE" "$owner_opt" 2>/dev/null)" = "$token" ]; then
          tmux set-option -t "$session" "$pane_opt" "$TMUX_PANE" 2>/dev/null
        fi
        last_title=$title
      fi
    else
      last_title=
    fi
    sleep 1
  done
  exit 0
fi

# The title entry can land just after the hook fires, so retry briefly. A
# session without a title or worktree keeps its tmux name.
attempt=0
while [ "$attempt" -lt 10 ]; do
  title=$(worktree_title "$(session_title)" "$(worktree_branch "${hook_cwd:-}")")
  if [ -n "$title" ]; then
    rename "$title"
    agy_exit
  fi
  attempt=$((attempt + 1))
  sleep 0.1
done
agy_exit
