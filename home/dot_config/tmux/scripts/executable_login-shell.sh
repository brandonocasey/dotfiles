#!/bin/sh
# Sets the tmux server's shell to the user's login shell from the user
# database. A server keeps the $SHELL of whatever started it, so a server that
# an agent started (Claude Code exports SHELL=/bin/zsh) would run that shell in
# every new pane. Linux has getent; macOS lacks it, but `id -P` prints a
# master.passwd line there, and both formats end with the shell.
user=$(id -un 2>/dev/null)
shell=$({ getent passwd "$user" || id -P "$user"; } 2>/dev/null | awk -F: 'NR == 1 { print $NF }')
if [ ! -x "$shell" ]; then
  # run-shell shows this output and the exit status, also on the first attach
  # after a server start
  echo "login-shell.sh: no login shell found for user '$user'; new panes keep the current default-shell"
  exit 1
fi
tmux set-environment -g SHELL "$shell"
tmux set-option -g default-shell "$shell"
