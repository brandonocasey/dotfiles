---
paths:
  - "**/*.{json,jsonc,json5,toml,yaml,yml,ini,conf,plist,xcconfig,rules}"
  - "**/*.{json,jsonc,toml,yaml,yml,ini,conf}.tmpl"
---
# Config standards

The short form of `~/.claude/rules/code-standards.md` for plain config files. Read that file whole instead when the config holds script or logic (inline shell, CI steps, template branches), or when the change also touches code or tests.

- Change only what the task needs. Match the file's order, naming, and formatting. Edit generated files, such as lockfiles, through their generator.
- Leave no simpler form: do not restate a default, repeat an entry that can be written once, or add an option nothing reads.
- Before changing or removing a key, default, or value, `rg` for everything that reads it: code, scripts, skills, docs, other hosts, and already-stored copies. Update each in the same change, or name the break.
- Before adding a key that may have existed, check `git log -S'<key>' -- <path>`. If it was removed, re-add it only when that reason no longer holds.
- Check each key and value against the tool's docs, schema, or source for the installed version. Many tools ignore unknown keys silently.
- After the edit, parse the file, then run the tool that reads it and confirm the setting took effect. Run the checks the repository requires.
- For a config bug, show the failure before the fix and its absence after.
- Never simplify away a security measure, such as a permission, guard, or approval rule.
- Add a dependency only when it saves significant time or prevents technical debt. Prefer small, well-maintained packages with few transitive dependencies.
- Never put secrets in config. Quote values the format could misread, such as `no`, `1.10`, or a leading zero.
- Update docs, help text, and tests that name a changed key or default.
- Comment only a reason, constraint, or workaround the config cannot show, in 1–2 plain sentences. Add none where the format forbids comments.
