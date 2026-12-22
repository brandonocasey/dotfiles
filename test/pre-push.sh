#!/bin/sh
# Git pre-push hook: runs the tests that the pushed commits can affect, and blocks the push when one fails.
# chezmoi's bootstrap script links it to .git/hooks/pre-push.
# It tests an export of each pushed commit, so uncommitted edits neither break nor hide a failure.
set -eu

MAX_JOBS=6

# Prints the names of the test files to run for the changed paths in file $1.
# The slow tests run when a file they cover, their own test file, or this hook changed; every other test always runs.
select_python_tests() {
  settings='home/\.chezmoitemplates/claude-settings-modify\.sh|test/unit/settings_template\.py'
  for file in test/unit/test_*.py; do
    name=$(basename "$file" .py)
    case $name in
      test_agent_tmux_session) covers='home/dot_claude/hooks/.*\.sh|home/dot_codex/hooks\.json|home/dot_config/tmux/.*' ;;
      test_bash_guard) covers='home/dot_claude/hooks/executable_bash-guard\.py' ;;
      test_code_shape) covers="home/private_dot_local/bin/executable_code-shape|$settings" ;;
      test_rule_gate) covers="home/dot_claude/hooks/executable_rule-gate\.py|$settings" ;;
      test_tmux_bell) covers='home/dot_claude/hooks/(executable_tmux-bell\.sh|codex-tmux-turn\.py)|home/dot_(codex|gemini/config)/hooks\.json|home/dot_config/tmux/.*' ;;
      *) covers='.*' ;;
    esac
    if grep -qxE "$covers|$file|test/pre-push\.sh" "$1"; then
      printf '%s\n' "$name"
    fi
  done
}

# Tests commit $1 against the changed paths in file $2, using $3 as a work directory for the export and logs.
# Callers test its result, which turns off `set -e` inside it, so each step that can fail returns by itself.
test_commit() {
  mkdir "$3/tree" "$3/logs" || return 1
  git archive -o "$3/tree.tar" "$1" || return 1
  tar -xf "$3/tree.tar" -C "$3/tree" || return 1
  (
    # Git exports GIT_DIR and more to hooks; tests that create repositories would act on this one.
    # shellcheck disable=SC2046
    unset $(git rev-parse --local-env-vars)
    cd "$3/tree" || exit 1
    [ -d test/unit ] || exit 0
    status=0
    select_python_tests "$2" >"$3/selected"
    # GNU xargs runs its command once even when no test is selected.
    [ ! -s "$3/selected" ] || LOGS="$3/logs" xargs -P "$MAX_JOBS" -n 1 sh -c '
      python3 -m unittest discover -s test/unit -p "$1.py" >"$LOGS/$1" 2>&1 && exit 0
      cat "$LOGS/$1"
      exit 1' sh <"$3/selected" >&2 || status=1
    if grep -qE '^(home/dot_config/exact_agents/exact_skills/.*\.[cm]?js|home/private_dot_local/bin/.*|test/pre-push\.sh)$' "$2"; then
      node --test home/dot_config/exact_agents/exact_skills/*/exact_test/*.test.*js >"$3/logs/node" 2>&1 || {
        cat "$3/logs/node" >&2
        status=1
      }
    fi
    exit "$status"
  )
}

# Tests put tmux sockets inside the export, and macOS limits a socket path to 104 bytes, which $TMPDIR uses up.
work=$(mktemp -d /tmp/pre-push.XXXXXX)
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT TERM

count=0
while read -r _ local_sha _ remote_sha; do
  case $local_sha in *[!0]*) ;; *) continue ;; esac # a branch deletion pushes no commit
  count=$((count + 1))
  mkdir "$work/$count"
  # A new branch, or a remote commit this clone lacks, has no base to compare: treat every file as changed.
  if git cat-file -e "$remote_sha^{commit}" 2>/dev/null; then
    git diff --no-renames --name-only "$remote_sha" "$local_sha" >"$work/$count/changed"
  else
    git ls-tree -r --name-only "$local_sha" >"$work/$count/changed"
  fi
  [ -s "$work/$count/changed" ] || continue
  echo "pre-push: testing $(git rev-parse --short "$local_sha")" >&2
  test_commit "$local_sha" "$work/$count/changed" "$work/$count" </dev/null || {
    echo "pre-push: tests failed; push blocked" >&2
    exit 1
  }
done
