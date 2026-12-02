#!/usr/bin/env bash
# Reruns when this file changes, e.g. a new version pin, or after a failed run:
# chezmoi records a run_onchange script only when it exits 0.
set -euo pipefail
[ "${TAKEHELM_VM:-}" = "1" ] && exit 0

mkdir -p "$HOME/.local/bin"

# Claude Code uses its native installer on every platform; it installs the current release.
echo "Installing Claude Code (native installer)"
installer="$(curl -fsSL https://claude.ai/install.sh)"
bash -s <<<"$installer"
