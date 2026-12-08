#!/bin/sh
# Feeds the sesh picker (sesh-pick.sh). Each line is aligned columns, then a
# tab and the sesh name: <indicator> <tool> <rootdir> <name>. The picker
# searches the columns and passes only the name on. The indicator is the
# agent state, colored like the session tabs: a red ● when any pane needs
# input, else a yellow ● when any pane waits with background work running,
# else a green ● when any pane works. The tool is the agents the session runs
# (claude, codex, agy), from tmux.conf's @agent_tool; blank when none. The
# rootdir (green) is project.sh on the active pane's directory. The name is
# colored by @session_color and drops a leading port, as in the session tabs; a
# name that is only a port shows the active pane's folder.
# A session whose pane runs ssh shows the state and tools of the remote tmux's
# attached sessions instead, read over ssh (BatchMode, 2s timeout, one query per
# ssh pane, in parallel). A host that is down or has no tmux shows nothing.
# The state comes from the colors in tmux.conf's @agent_status, ranked like its
# @session_state; keep them in sync.
# Usage: sesh-list.sh list [sesh list flags]
#        sesh-list.sh kill <picker line>
#        sesh-list.sh tick <mode file>
# Prints the destination (user@host kept) of an ssh command line's arguments:
# the first word that is not an option or an option's value.
ssh_host() {
  skip=
  for a in "$@"; do
    if [ -n "$skip" ]; then
      skip=
      continue
    fi
    case $a in
    -[bcDEeFIiJLlmOopQRSWw]) skip=1 ;;
    -*) ;;
    *)
      printf '%s\n' "$a"
      return
      ;;
    esac
  done
}

# Prints "<local session><TAB><state><TAB><tool>" for each agent pane in the
# attached sessions of the remote tmux behind each ssh pane. $1 is the pane
# list: session<TAB>...<TAB>tty (the tty is set only for panes running ssh).
# The hooks on the remote set @agent_state and @agent_kind in its tmux; without
# @agent_kind the process name says the tool, as in tmux.conf's @agent_tool.
remote_agents() {
  dir=$(mktemp -d 2>/dev/null) || return 0
  printf '%s\n' "$1" | awk -F'\t' '$7 != "" { print $1 "\t" $7 }' | {
    n=0
    while IFS='	' read -r session tty; do
      line=$(ps -t "${tty#/dev/}" -o args= 2>/dev/null | awk '$1 ~ /(^|\/)ssh$/ { print; exit }')
      [ -n "$line" ] || continue
      # shellcheck disable=SC2086
      set -- $line
      shift
      host=$(ssh_host "$@")
      [ -n "$host" ] || continue
      n=$((n + 1))
      (
        set -- -T -o RemoteCommand=none -o BatchMode=yes -o ConnectTimeout=2
        control_path=$(ssh -n "$@" -G "$host" 2>/dev/null | awk '$1 == "controlpath" { sub(/^[^ ]+ /, ""); print }')
        if [ -n "$control_path" ]; then
          # Use the expanded path literally and block a new connection.
          export SESH_SSH_CONTROL_PATH="$control_path"
          set -- "$@" -o ControlMaster=no -S "\${SESH_SSH_CONTROL_PATH}" -o ProxyCommand=false
        fi
        ssh -n "$@" "$host" \
          "tmux list-panes -a -F '#{session_attached}|#{@agent_state}|#{@agent_kind}|#{pane_current_command}'" 2>/dev/null |
          awk -F'|' -v s="$session" '
            $1 > 0 {
              t = $3
              if (t == "") t = ($4 ~ /^[0-9]+\.[0-9]+\.[0-9]+$/) ? "claude" : ($4 ~ /^(claude|codex|agy|pi)$/ ? $4 : "")
              if (t != "") print s "\t" $2 "\t" t
            }' >"$dir/$n"
      ) &
    done
    wait
  }
  cat "$dir"/* 2>/dev/null
  find "$dir" -delete 2>/dev/null
}

case ${1:-} in
tick)
  # Prints the fzf action that reloads the list on screen; the picker runs it
  # every 15 seconds. The mode file holds that list's flags, or "find" for the
  # fd list, which is not reloaded.
  mode=$(cat "$2")
  [ "$mode" = find ] || printf 'track-current+reload-sync(sh %s list %s)' "$0" "$mode"
  ;;
kill)
  name=${2#*"$(printf '\t')"}
  tmux kill-session -t "=$name"
  ;;
list)
  shift
  # One tmux call and one awk pass: under heavy CPU load, each extra
  # process per line made the picker wait seconds for its list.
  panes=$(tmux list-panes -a -F '#{session_name}	#{session_created}	#{@session_color}	#{E:@agent_status}	#{E:@agent_tool}	#{?#{&&:#{window_active},#{pane_active}},#{pane_current_path},}	#{?#{==:#{pane_current_command},ssh},#{pane_tty},}' 2>/dev/null)
  remote=$(remote_agents "$panes")
  # One project.sh run per distinct directory, not per session.
  projects=$(printf '%s\n' "$panes" | cut -f6 | sort -u | while IFS= read -r d; do
    [ -z "$d" ] || printf '%s\t%s\n' "$d" "$(sh "$(dirname "$0")/project.sh" --name "$d")"
  done)
  # sesh sorts tmux sessions by activity, so they jump around on every
  # switch. Put them in a fixed order (by creation time); other entries keep theirs.
  sesh list "$@" | PANES=$panes PROJECTS=$projects REMOTE=$remote awk '
    function hex(h) {
      return (index("0123456789abcdef", substr(h, 1, 1)) - 1) * 16 + index("0123456789abcdef", substr(h, 2, 1)) - 1
    }
    BEGIN {
      n = split(ENVIRON["PROJECTS"], p, "\n")
      for (i = 1; i <= n; i++) {
        split(p[i], f, "\t")
        project[f[1]] = f[2]
      }
      n = split(ENVIRON["PANES"], p, "\n")
      for (i = 1; i <= n; i++) {
        split(p[i], f, "\t")
        s = f[1]
        created[s] = f[2]
        color[s] = tolower(f[3])
        if (f[4] ~ /D70000/) state[s] = "input"
        else if (f[4] ~ /D7AF00/ && state[s] != "input") state[s] = "background"
        else if (f[4] ~ /5FD700/ && state[s] == "") state[s] = "working"
        if (f[6] != "") {
          proj[s] = project[f[6]]
          dir[s] = f[6]
        }
        if (f[5] != "" && !((s, f[5]) in seen)) {
          seen[s, f[5]] = 1
          used[s] = used[s] (used[s] == "" ? "" : " ") f[5]
        }
      }
      # Agents of the remote tmux behind an ssh pane: session, state, tool.
      n = split(ENVIRON["REMOTE"], p, "\n")
      for (i = 1; i <= n; i++) {
        split(p[i], f, "\t")
        s = f[1]
        if (s == "") continue
        if (f[2] == "input") state[s] = "input"
        else if (f[2] == "background" && state[s] != "input") state[s] = "background"
        else if (f[2] == "working" && state[s] == "") state[s] = "working"
        if (f[3] != "" && !((s, f[3]) in seen)) {
          seen[s, f[3]] = 1
          used[s] = used[s] (used[s] == "" ? "" : " ") f[3]
        }
      }
    }
    {
      name = $0
      label = name
      if (name in created) sub(/^4[0-8][0-9][0-9]0([ -]+|$)/, "", label)
      if (label == "") {
        label = dir[name]
        sub(/.*\//, "", label)
      }
      c = color[name]
      line = label
      if (c ~ /^#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$/)
        line = sprintf("\033[38;2;%d;%d;%dm%s\033[39m", hex(substr(c, 2, 2)), hex(substr(c, 4, 2)), hex(substr(c, 6, 2)), label)
      row++
      dot[row] = state[name] == "input" ? "\033[38;5;160m●" : state[name] == "background" ? "\033[38;5;178m●" : state[name] == "working" ? "\033[38;5;76m●" : " "
      tool[row] = used[name]
      root[row] = proj[name]
      shown[row] = line
      raw[row] = name
      key[row] = (name in created) ? created[name] : 10000000000 + NR
      if (length(tool[row]) > toolWidth) toolWidth = length(tool[row])
      if (length(root[row]) > rootWidth) rootWidth = length(root[row])
    }
    END {
      toolFmt = "%-" toolWidth "s"
      rootFmt = "%-" rootWidth "s"
      for (i = 1; i <= row; i++)
        printf "%s\t%s\033[0m \033[38;5;245m" toolFmt "\033[0m \033[38;5;76m" rootFmt "\033[0m %s\t%s\n", key[i], dot[i], tool[i], root[i], shown[i], raw[i]
    }' | sort -n -s -k1,1 | cut -f2-
  ;;
*) exit 2 ;;
esac
