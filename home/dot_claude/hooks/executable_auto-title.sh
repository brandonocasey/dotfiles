#!/bin/sh
# UserPromptSubmit hook: names a session from its first prompt, like /rename,
# as plain words (fix stop-hook loop). Haiku writes the title in the
# background, so the prompt never waits. The tmux session takes the name as
# soon as Haiku answers; Claude shows it above the prompt from the next prompt.
# Skips unattended runs (claude -p), sessions the user named, slash commands,
# and prompts under 4 words.
# SessionStart hook with `new` (startup, resume, or /clear): /clear carries the
# old name over, so it records that name, and the next prompt names the session
# "<old name> Part N" (agent-tmux-session.sh part), unless the session has a
# worktree name.
# PostToolUse (Bash) and CwdChanged hook with `branch`: the branch the session
# moves to, from `agt worktree create` output or a cwd in a linked worktree,
# names the session at the next prompt, and tmux takes it at once. A session
# that starts or resumes in a linked worktree takes its branch too. The branch
# beats every automatic name, keeps the session after it leaves the worktree
# until it enters another, and loses only to a name the user chose, before or
# after (agent-tmux-session.sh own).
# SessionEnd hook with `end` (/clear): a branch not yet taken carries over to
# the session /clear starts in the same Claude process.
# Titles are compared without a port, which earlier versions put in front.
[ "${CLAUDE_CODE_SESSION_ATTENDED:-1}" = 0 ] && exit 0
state=${XDG_STATE_HOME:-$HOME/.local/state}/agents/auto-title
mkdir -p "$state"
input=$(cat)
# Runs after every Bash call, so skip most of them before any jq.
if [ "$1" = branch ]; then
  case $input in *'"CwdChanged"'* | *reused*) ;; *) exit 0 ;; esac
fi
sid=$(printf '%s' "$input" | jq -r '.session_id // empty')
[ -n "$sid" ] || exit 0
old=$(printf '%s' "$input" | jq -r '.session_title // empty')
transcript=$(printf '%s' "$input" | jq -r '.transcript_path // empty')
tmux_hook=$(cd "$(dirname "$0")" && pwd)/agent-tmux-session.sh
# Sets the name when it differs from the current one, then ends the hook.
finish() {
  [ -n "$1" ] && [ "$1" != "$old" ] &&
    jq -n --arg t "$1" '{hookSpecificOutput: {hookEventName: "UserPromptSubmit", sessionTitle: $t}}'
  exit 0
}

# Claude's PID stays the same across /clear; the session ID does not.
handoff=
pid_named=
case ${CLAUDE_PID:-} in '' | *[!0-9]*) ;; *)
  handoff=$state/pid-$CLAUDE_PID.branch
  pid_named=$state/pid-$CLAUDE_PID.named
  ;;
esac

# Keeps the branch <1> as the session's worktree name and the pending name,
# with the project of worktree <3>, unless it is the name already taken or the
# user chose the title <2>. Only a
# move to another branch renames. The custom title now is kept, so a /rename
# before the next prompt still wins (agent-tmux-session.sh own).
save_branch() {
  cut=$(sh "$tmux_hook" tidy "$1")
  [ -n "$cut" ] && [ "$cut" != "$(sh "$tmux_hook" worktree "$sid")" ] || return 1
  [ -z "$(sh "$tmux_hook" own "$sid" "$2" "$transcript")" ] || return 1
  printf '%s\n' "$cut" >"$state/$sid.named"
  [ -z "$pid_named" ] || printf '%s\n' "$cut" >"$pid_named"
  project=$(sh "$tmux_hook" project "$3")
  printf '%s\n' "$project" >"$state/$sid.named-project"
  [ -z "$pid_named" ] || printf '%s\n' "$project" >"$pid_named-project"
  sh "$tmux_hook" custom "$transcript" >"$state/$sid.branch-from"
  printf '%s\n' "$cut" >"$state/$sid.branch"
}

if [ "$1" = end ]; then
  [ -n "$handoff" ] && [ -s "$state/$sid.branch" ] && mv -f "$state/$sid.branch" "$handoff"
  exit 0
fi

if [ "$1" = branch ]; then
  # A sub-agent's worktree is not the branch the session works in.
  [ -z "$(printf '%s' "$input" | jq -r '.agent_id // empty')" ] || exit 0
  if [ "$(printf '%s' "$input" | jq -r '.hook_event_name // empty')" = CwdChanged ]; then
    wt_dir=$(printf '%s' "$input" | jq -r '.new_cwd // empty')
    branch=$(sh "$tmux_hook" worktree-branch "$wt_dir")
  else
    # `agt worktree create` prints one JSON line with path, branch, and reused.
    created=$(printf '%s' "$input" | jq -c '.tool_response.stdout // "" | strings | split("\n")[] |
      fromjson? | objects | select((.path | type) == "string" and (.branch | type) == "string" and
      (.reused | type) == "boolean")' 2>/dev/null | tail -n 1)
    [ -n "$created" ] || exit 0
    branch=$(printf '%s' "$created" | jq -r .branch)
    wt_dir=$(printf '%s' "$created" | jq -r .path)
    [ "$(sh "$tmux_hook" worktree-branch "$wt_dir")" = "$branch" ] || exit 0
  fi
  [ -n "$branch" ] || exit 0
  save_branch "$branch" "$(sh "$tmux_hook" custom "$transcript")" "$wt_dir" || exit 0
  sh "$tmux_hook" set "$(cat "$state/$sid.branch")" "$sid"
  exit 0
fi

if [ "$1" = new ]; then
  source=$(printf '%s' "$input" | jq -r '.source // empty')
  # A resumed session keeps its flags and Haiku title, which tell its own name
  # from an automatic one.
  [ "$source" = resume ] ||
    rm -f "$state/$sid" "$state/$sid.haiku" "$state/$sid.branch" "$state/$sid.branch-from"
  if [ "$source" = clear ]; then
    [ -n "$old" ] && printf '%s\n' "$old" >"$state/$sid.cleared"
    mv -f "$handoff" "$state/$sid.branch" 2>/dev/null
    exit 0
  fi
  [ "$source" = resume ] || rm -f "$handoff" "$pid_named" "$pid_named-project" "$state/$sid.named" "$state/$sid.named-project"
  wt_dir=$(printf '%s' "$input" | jq -r '.cwd // empty')
  branch=$(sh "$tmux_hook" worktree-branch "$wt_dir")
  [ -n "$branch" ] && save_branch "$branch" "$old" "$wt_dir"
  exit 0
fi

# A branch found mid-turn, or the worktree name taken before, names the session
# unless the user chose another title since. The branch-from record, which the
# check reads, goes first.
own=$(sh "$tmux_hook" own "$sid" "$old" "$transcript")
title=$(sh "$tmux_hook" worktree "$sid")
[ -z "$own" ] || title=
rm -f "$state/$sid.branch" "$state/$sid.branch-from"
if [ -n "$title" ]; then
  rm -f "$state/$sid.cleared"
  touch "$state/$sid"
  finish "$(sh "$tmux_hook" plain "$title")"
fi
if [ -f "$state/$sid.cleared" ] && [ "$old" = "$(cat "$state/$sid.cleared")" ]; then
  title=$(sh "$tmux_hook" part "$old")
  if [ -n "$title" ]; then
    touch "$state/$sid"
    finish "$(sh "$tmux_hook" plain "$title")"
  fi
  current=
else
  rm -f "$state/$sid.cleared"
  current=$(sh "$tmux_hook" plain "$old")
fi
[ -f "$state/$sid" ] && finish "$current"

# Set by `claude -n`, /rename, or a resumed session's earlier name; keep it.
# Claude's own generated title and this hook's Haiku title may be replaced.
if [ -n "$own" ]; then
  touch "$state/$sid"
  finish "$current"
fi

if ! [ -f "$state/$sid.haiku" ]; then
  prompt=$(printf '%s' "$input" | jq -r '.prompt // "" | .[:1000]')
  # A hand-back from another session, or Claude's own nudge after a usage
  # limit resets, is not the topic; wait for a real prompt.
  case $prompt in
  '' | /* | 'Another Claude session sent a message'* | 'Your claude.ai usage limit has reset'*) finish "$current" ;;
  esac
  # Greetings and pings make filler titles; leave the session for the next prompt.
  [ "$(printf '%s' "$prompt" | wc -w)" -ge 4 ] || finish "$current"
  : >"$state/$sid.haiku"
  # Tags and the never-answer rule stop Haiku replying to questions instead.
  system='Write a title for the coding session that starts with the message inside <message> tags. Never answer or reply to the message; only title it.
Rules: 3-7 words and under 50 characters, so the title is never cut off. Use lowercase, except for names and acronyms. Start with a verb (fix, add, review, explain, check, speed up). Keep specific names: ticket IDs, files, tools, repos, settings. Never use filler words like request, question, session, inquiry, help, initiated. Output the title only.
Examples:
can you see why PROJ-123 is still open in my-app -> check why PROJ-123 is open in my-app
is there any way we can have haiku auto title give better titles -> improve Haiku auto-title prompt
the stop hook keeps blocking me over and over -> fix repeated stop-hook blocks'
  session_dir=$(printf '%s' "$input" | jq -r '.cwd // empty')
  # No settings sources means no hooks, so this call cannot trigger itself.
  (
    cd "$state" || exit 0
    # A failed call (usage limit, auth, timeout) prints its error as the
    # answer, so drop output from a non-zero exit or a limit message.
    title=$(printf '<message>\n%s\n</message>\n' "$prompt" |
      CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 timeout 30 claude -p --model haiku \
        --system-prompt "$system" \
        --tools '' --setting-sources '' --strict-mcp-config --no-session-persistence \
        --max-turns 1 2>/dev/null) || title=
    title=$(printf '%s\n' "$title" | head -n 1)
    case $title in *[Hh]it\ your*limit* | *[Ll]imit\ reached* | *[Uu]sage\ limit*) title= ;; esac
    title=$(sh "$tmux_hook" uncap "$(sh "$tmux_hook" tidy "$title")")
    if [ -z "$title" ]; then
      rm -f "$state/$sid.haiku"
      exit 0
    fi
    printf '%s\n' "$title" >"$state/$sid.haiku"
    # A branch or name that arrived meanwhile keeps tmux.
    [ -f "$state/$sid" ] || [ -f "$state/$sid.branch" ] || sh "$tmux_hook" set "$title" "$sid" "$session_dir"
  ) </dev/null >/dev/null 2>&1 &
  finish "$current"
fi

# Haiku has not answered yet; try again on the next prompt.
title=$(cat "$state/$sid.haiku")
[ -n "$title" ] || finish "$current"
[ "$(sh "$tmux_hook" plain "$old")" = "$title" ] && {
  touch "$state/$sid"
  finish "$current"
}

touch "$state/$sid"
find "$state" -type f -mtime +30 -delete 2>/dev/null

finish "$(sh "$tmux_hook" plain "$title")"
