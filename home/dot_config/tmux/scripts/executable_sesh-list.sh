#!/bin/sh
# Feeds the sesh picker (sesh-pick.sh). Each line is aligned columns, then a
# tab and the sesh name: <indicator> <tool> <rootdir> <name>. The picker
# searches the columns and passes only the name on. The indicator is the
# agent state, colored like the window list: a red ● when any pane needs
# input, else a yellow ● when any pane waits with background work running,
# else a green ● when any pane works. The tool is the agents the session runs
# (claude, codex, agy), from tmux.conf's @agent_tool; blank when none. The
# rootdir (green) is project.sh on the active pane's directory. The name is
# colored by @session_color, as in the status line.
# The state comes from the colors in tmux.conf's @agent_status; keep them in sync.
# Usage: sesh-list.sh list [sesh list flags]
#        sesh-list.sh kill <picker line>
#        sesh-list.sh tick <mode file>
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
  panes=$(tmux list-panes -a -F '#{session_name}	#{session_created}	#{@session_color}	#{E:@agent_status}	#{E:@agent_tool}	#{?#{&&:#{window_active},#{pane_active}},#{pane_current_path},}' 2>/dev/null)
  # One project.sh run per distinct directory, not per session.
  projects=$(printf '%s\n' "$panes" | cut -f6 | sort -u | while IFS= read -r d; do
    [ -z "$d" ] || printf '%s\t%s\n' "$d" "$(sh "$(dirname "$0")/project.sh" --name "$d")"
  done)
  # sesh sorts tmux sessions by activity, so they jump around on every
  # switch. Put them in a fixed order (by creation time); other entries keep theirs.
  sesh list "$@" | PANES=$panes PROJECTS=$projects awk '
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
        if (f[6] != "") proj[s] = project[f[6]]
        if (f[5] != "" && !((s, f[5]) in seen)) {
          seen[s, f[5]] = 1
          used[s] = used[s] (used[s] == "" ? "" : " ") f[5]
        }
      }
    }
    {
      name = $0
      c = color[name]
      line = name
      if (c ~ /^#[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]$/)
        line = sprintf("\033[38;2;%d;%d;%dm%s\033[39m", hex(substr(c, 2, 2)), hex(substr(c, 4, 2)), hex(substr(c, 6, 2)), name)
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
