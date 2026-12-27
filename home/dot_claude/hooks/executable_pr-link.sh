#!/bin/sh
# Stop hook: adds the link of the session's newest PR/MR to a reply without one.
# Only the user sees the line, so it costs no model turn.
input=$(cat)
field() { printf '%s' "$input" | jq -r "$1 // empty" 2>/dev/null; }
# auto-title.sh writes this list.
opened=${XDG_STATE_HOME:-$HOME/.local/state}/agents/auto-title/$(field .session_id).prs
[ -s "$opened" ] || exit 0
reply=$(field .last_assistant_message)
# The cache-keepalive hook asks for `ok`, and nobody reads that reply.
case $reply in '' | ok) exit 0 ;; esac
while IFS= read -r url; do
  newest=$url
  case $reply in *"$url" | *"$url"[!0-9]*) exit 0 ;; esac
done <"$opened"
# GitLab puts `/-/` after the project.
project=${newest%/*/*}
project=${project%/-}
kind=PR
case $newest in */merge_requests/*) kind=MR ;; esac
jq -n --arg line "${project##*/} $kind ${newest##*/}: $newest" '{systemMessage: $line}'
