# Chezmoi sync during audits

Chezmoi manages `~/.config/agents/`, `~/.codex/`, `~/.claude/`, `~/.claude-two/`,
and the Gemini, opencode, and pi rules files with `autoCommit` and `autoPush` off.
Some sources are `modify_` scripts, `.tmpl` templates, or `symlink_` entries, not
plain files.

1. Run `chezmoi status ~/.config/agents ~/.codex ~/.claude ~/.claude-two ~/.gemini/GEMINI.md ~/.config/opencode/AGENTS.md ~/.pi/agent/AGENTS.md` first.
   For each listed target, summarize `chezmoi diff <target>` in one line.
   Skip targets under the ownership rule in `SKILL.md`.
   Recommend one action for each: copy the target to its source (`dotfiles-sync` step 3), or `chezmoi apply <target>`.
   Ask once for all of them. Apply only the approved actions.
   If a listed source has no target, audit and edit the source itself.
2. Never run `chezmoi add`, `re-add`, `edit`, `merge`, or `update`; they write source files or apply targets outside the audit.
   Never run `chezmoi apply` without a target.
3. For audit edits to managed files, edit the chezmoi source directly (including `.chezmoitemplates/` partials) and apply only the changed targets (and every target that renders an edited partial) with a standalone `chezmoi apply <targets>`.
   When syncing pre-existing live drift from step 1, follow `dotfiles-sync` step 3; stop before its step 4 and stage nothing.
   Require empty `chezmoi status <target>` output for every changed target.
4. If `source-path` fails, edit the unmanaged target in place and report that it has no source copy.
