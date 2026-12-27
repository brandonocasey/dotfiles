#!/bin/sh
# Stop hook: shows the link of the session's newest PR/MR under a reply that
# links none of its PRs/MRs. auto-title.sh records them. Only the user sees the
# line, so it costs no model turn.
input=$(cat)
field() { printf '%s' "$input" | jq -r "$1 // empty" 2>/dev/null; }
opened=${XDG_STATE_HOME:-$HOME/.local/state}/agents/auto-title/$(field .session_id).prs
[ -s "$opened" ] || exit 0
reply=$(field .last_assistant_message)
# The cache-keepalive hook asks for `ok`, and nobody reads that reply.
case $reply in '' | ok) exit 0 ;; esac
while IFS= read -r url; do
  newest=$url
  case $reply in *"$url" | *"$url"[!0-9]*) exit 0 ;; esac
done <"$opened"
# GitLab has `/-/` between the project and the number's path.
project=${newest%/*/*}
project=${project%/-}
kind=PR
case $newest in */merge_requests/*) kind=MR ;; esac
jq -n --arg line "${project##*/} $kind ${newest##*/}: $newest" '{systemMessage: $line}'
