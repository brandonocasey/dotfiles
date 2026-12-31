#!/bin/bash
# Merge live and managed settings for ~/.claude and ~/.claude-two.
# KEEP_KEYS preserves live preferences except per-model auto-compact windows.
set -euo pipefail

KEEP_KEYS='["model", "effortLevel", "modelSettings", "agentPushNotifEnabled"]'

{{ $defaultPermissionMode := ternary "bypassPermissions" "auto" (eq .chezmoi.hostname "bcasey-dev") -}}
# Values here are the fallback for a machine that has no settings.json yet.
managed=$(
  cat <<'JSON'
{
  "attribution": {
    "commit": "",
    "pr": "",
    "sessionUrl": false
  },
  "spellcheck": {
    "enabled": true
  },
  "awaySummaryEnabled": false,
  "permissions": {
    "allow": [
      "Edit",
      "Glob",
      "Grep",
      "NotebookEdit",
      "Read",
      "Skill",
      "TodoWrite",
      "WebFetch",
      "WebSearch",
      "Write",
      "mcp__claude_ai_Atlassian__addCommentToJiraIssue",
      "mcp__claude_ai_Atlassian__createIssueLink",
      "mcp__claude_ai_Atlassian__createJiraIssue",
      "mcp__claude_ai_Atlassian__editJiraIssue",
      "mcp__claude_ai_Atlassian__transitionJiraIssue",
      "mcp__claude_ai_Atlassian_MCP__createJiraIssue",
      "mcp__claude_ai_Atlassian_MCP__editJiraIssue",
      "mcp__claude_ai_Atlassian_MCP__executeWrite",
      "mcp__claude_ai_Atlassian_MCP__transitionJiraIssue",
      "Bash(jira-api GET *)",
      "Bash(git worktree prune*)",
      "Bash(tmux capture-pane *)",
      "Bash(chezmoi source-path)",
      "Bash(chezmoi source-path *)",
      "Bash(chezmoi status)",
      "Bash(chezmoi status *)",
      "Bash(chezmoi diff *)",
      "Bash(chezmoi apply *)",
      "Edit(~/.local/share/chezmoi/home/dot_config/exact_agents/exact_global/private_AGENTS.md.tmpl)",
      "Edit(~/.local/share/chezmoi/home/.chezmoitemplates/main-rules.md)",
      "Bash(glab mr list *)",
      "Bash(glab mr view *)",
      "Bash(claude plugin validate *)",
      "Bash(jenkins-api GET *)",
      "Bash(shellcheck *)",
      "Bash(chezmoi managed)",
      "Bash(chezmoi managed *)",
      "Bash(chezmoi cat *)",
      "Bash(npm view *)",
      "Bash(agt ci wait *)",
      "Bash(mise run quality-guardrails)",
      "Bash(git grep *)",
      "Bash(git check-ignore *)",
      "Bash(npm run lint)",
      "Bash(mise run quality-selection)",
      "Bash(agt task list *)",
      "Bash(claude plugin list *)",
      "Bash(command -v *)",
      "Bash(npm run check:size)",
      "Bash(gitleaks git --staged --redact --no-banner -v --log-level warn {{ .chezmoi.homeDir }}/.local/share/chezmoi)",
      "Bash(agt task show *)",
      "Bash(agt task --help)",
      "Bash(agt issue sync)",
      "Bash(agt issue sync *)",
      "Bash(agt issue list)",
      "Bash(agt issue list *)",
      "Bash(agt issue show)",
      "Bash(agt issue show *)",
      "Bash(agt issue status)",
      "Bash(agt issue status *)",
      "Bash(mise run quality-architecture)",
      "Bash(mise ls)",
      "Bash(agt sessions *)",
      "Bash(agt wait *)",
      "Bash(xcrun simctl *)",
      "Bash(idb ui *)",
      "Bash(sh ~/.config/agents/skills/host-preflight/scripts/ios-sim *)",
      "Bash(sh ~/.config/agents/skills/host-preflight/scripts/android-emu *)",
      "Bash(sh ~/.config/agents/skills/host-preflight/scripts/device-audio)",
      "Bash(sh ~/.config/agents/skills/host-preflight/scripts/device-audio *)",
      "Bash(adb -s emulator-* *)",
      "Bash(systemctl --user list-timers *)",
      "Bash(claude --version)",
      "mcp__claude_ai_Atlassian_MCP__getJiraIssue",
      "mcp__claude_ai_Atlassian_MCP__searchJiraIssuesUsingJql",
      "mcp__claude_ai_Atlassian_MCP__executeRead",
      "mcp__claude_ai_Atlassian_MCP__discover",
      "mcp__claude_ai_Notion__notion-fetch",
      "mcp__claude_ai_Google_Drive__search_files",
      "mcp__chrome-devtools__list_console_messages",
      "mcp__chrome-devtools__take_screenshot",
      "mcp__chrome-devtools__take_snapshot"
    ],
    "ask": [
      "Bash(*agt-release*)"
    ],
    "deny": [
      "Bash(gh pr merge*--admin*)",
      "Agent(Explore)",
      "Agent(Plan)",
      "Agent(statusline-setup)",
      "mcp__claude_ai_Claude_Docs",
      "mcp__claude_ai_Datadog",
      "mcp__claude_ai_Atlassian",
      "mcp__claude_ai_Atlassian_MCP",
      "Read(~/.netrc)",
      "Read(~/.ssh/**)",
      "Read(~/.config/glab-cli/**)",
      "Read(~/.config/gh/hosts.yml)",
      "Read(~/.aws/**)"
    ],
    "additionalDirectories": ["~/.cache/agents", "~/Projects", "~/projects"],
    "defaultMode": "{{ $defaultPermissionMode }}"
  },
  "sandbox": {
    "enabled": false
  },
  "deniedMcpServers": [
    {"serverName": "claude.ai Claude Docs"},
    {"serverName": "claude.ai Claude Data"},
    {"serverName": "claude.ai Meetings"},
    {"serverName": "claude.ai Datadog"},
    {"serverName": "claude.ai Atlassian"},
    {"serverName": "claude.ai Atlassian MCP"},
    {"serverName": "claude.ai Google Drive"},
    {"serverName": "claude.ai Google Calendar"},
    {"serverName": "openaiDeveloperDocs"},
    {"serverName": "claude.ai Asana"},
    {"serverName": "claude.ai AWS Marketplace"},
    {"serverName": "claude.ai AWS MCP"},
    {"serverName": "claude.ai BambooHR"},
    {"serverName": "claude.ai Box"},
    {"serverName": "claude.ai Brex"},
    {"serverName": "claude.ai Canva"},
    {"serverName": "claude.ai Carta MCP"},
    {"serverName": "claude.ai Clay"},
    {"serverName": "claude.ai Cloudflare Developer Platform"},
    {"serverName": "claude.ai Dropbox"},
    {"serverName": "claude.ai Dropbox MCP"},
    {"serverName": "claude.ai Excalidraw"},
    {"serverName": "claude.ai Figma"},
    {"serverName": "claude.ai Gitlab"},
    {"serverName": "claude.ai Google Docs"},
    {"serverName": "claude.ai Google Sheets"},
    {"serverName": "claude.ai Google Slides"},
    {"serverName": "claude.ai Granola"},
    {"serverName": "claude.ai HubSpot"},
    {"serverName": "claude.ai Intercom"},
    {"serverName": "claude.ai Linear"},
    {"serverName": "claude.ai Lloyd by The L Suite"},
    {"serverName": "claude.ai Lucid"},
    {"serverName": "claude.ai Mermaid Chart"},
    {"serverName": "claude.ai Mobbin"},
    {"serverName": "claude.ai monday.com"},
    {"serverName": "claude.ai Salesforce"},
    {"serverName": "claude.ai Salesloft"},
    {"serverName": "claude.ai Sentry"},
    {"serverName": "claude.ai Similarweb"},
    {"serverName": "claude.ai Supabase"},
    {"serverName": "claude.ai Zapier"}
  ],
  "autoMode": {
    "environment": [
      "$defaults"
    ],
    "allow": [
      "$defaults",
      "MR/PR and Jira actions the user asked for in this session: approve, merge, enable or re-enable auto-merge, comment, close, edit, and update Jira issues or fix versions. Read-only MR/PR polling is never Self-Approval. Re-enabling auto-merge that this session paused before pushing, with the same method, restores the user's setting and is not a new merge.",
      "Review comments on MRs/PRs the user authored, during a review the user asked for in this session: post, reply, resolve, and reopen. Never on MRs/PRs others authored.",
      "Agent setup changes the user asked for in this session or that /llm-setup-audit applies: edit ~/.config/agents/, ~/.local/share/chezmoi/, ~/.claude/, ~/.claude-two/, ~/.codex/, or a repo's .claude/settings.local.json after backing up to ~/.local/state/agents/backups/; run chezmoi apply; commit, amend unpushed commits, or git pull --rebase in ~/.local/share/chezmoi. Short tmux test runs of claude or codex from ~/.cache/agents/scratch/ only check such a change and never do other task work.",
      "In agent-created worktrees under <repo>/.worktrees/ with a clean tree and a backed-up tip: detached checkouts, cherry-picks, rebases, and rewording local commits. Force-pushes still need the user's request.",
      "During a /review-auto run, a /shipit --auto run, an /orchestrate --auto (with or without --ship) run, a /review run with --fix, --approve, and --merge, or a /review-fix run with --approve and --merge (as flags or in words), that the user typed in this session, on the MR/PR it names or, for /shipit --auto and /orchestrate --auto (with or without --ship), the one MR/PR the main session opens or updates for that run's task branch: rebase its source branch onto the target branch and push it with --force-with-lease pinned to the observed source SHA; approve it formally even when the user authored it or this session pushed fixes to it; enable auto-merge and merge it; record its QA approval with agt qa approve; watch its pipelines, its merge, and the deploy or release jobs the merge starts. The user's /review-auto, /shipit --auto, or /orchestrate --auto (with or without --ship) command is that request.",
      "When the user asked to test on a LAN device in this session: serve a repo dev server, a local build, or a test page in a scratch directory under <worktree>/.cache/agents/scratch/ or ~/.cache/agents/scratch/ on 0.0.0.0. A static file server never serves a repo root or home directory. Stop the server when testing ends."
    ]
  },
  "model": "claude-sonnet-5-6",
  "autoCompactWindow": 400000,
  "idleCompaction": true,
  "promptCacheTtl": "1h",
  "env": {
    "BASH_MAX_OUTPUT_LENGTH": "6000",
    "CLAUDE_CODE_DISABLE_FILE_MENTIONS": "1",
    "CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS": "1",
    "LEFTHOOK_OUTPUT": "failure,summary",
    "NO_COLOR": "1",
    "CLAUDE_CODE_SUBAGENT_MODEL": "claude-sonnet-5-6",
    "CLAUDE_CODE_SUBAGENT_EFFORT": "medium",
{{- if eq .chezmoi.os "darwin" }}
    "CHROME_BIN": "{{ .chezmoi.homeDir }}/.local/bin/chrome-for-testing",
{{- end }}
    "CLAUDE_CODE_TMPDIR": "{{ .chezmoi.homeDir }}/.cache/claude-tmp"
  },
  "skillOverrides": {
    "frontend-design": "name-only",
    "jira-triage": "name-only",
    "mr-triage": "name-only",
    "release-verify": "name-only",
    "preview": "name-only",
    "session-resume": "name-only",
    "pr-fix": "name-only",
    "host-preflight": "name-only",
    "design": "name-only",
    "dataviz": "name-only",
    "claude-api": "name-only",
    "anthropic-skills:docs": "user-invocable-only",
    "anthropic-skills:google-workspace": "user-invocable-only",
    "anthropic-skills:docx": "name-only",
    "anthropic-skills:pdf": "name-only",
    "anthropic-skills:pptx": "name-only",
    "anthropic-skills:xlsx": "name-only",
    "anthropic-skills:skill-creator": "name-only",
    "skill-creator": "name-only",
    "anthropic-skills:morning": "user-invocable-only",
    "anthropic-skills:artifact-emulator": "user-invocable-only",
    "anthropic-skills:scalable-recipe-writer": "user-invocable-only",
    "anthropic-skills:import-memory": "user-invocable-only",
    "keybindings-help": "user-invocable-only",
    "fewer-permission-prompts": "user-invocable-only",
    "simplify": "user-invocable-only",
    "workflow-authoring": "name-only",
    "loop": "name-only",
    "schedule": "name-only",
    "code-review": "user-invocable-only",
    "review-auto": "user-invocable-only",
    "anthropic-skills:deep-research": "name-only",
    "run": "name-only",
    "plugin-authoring": "name-only",
    "llm-setup-audit": "name-only",
    "device-test": "name-only",
    "investigate": "name-only",
    "land": "name-only",
    "anthropic-skills:built-in-browser": "name-only",
    "anthropic-skills:chrome-browser": "name-only",
    "anthropic-skills:computer-use": "name-only",
    "artifact-design": "user-invocable-only",
    "artifact-diagramming": "user-invocable-only",
    "artifact-capabilities": "user-invocable-only",
    "update-config": "name-only",
    "init": "user-invocable-only",
    "security-review": "user-invocable-only",
    "jenkins": "name-only",
    "jira-versions": "name-only",
    "real-safari": "name-only",
    "write-docs": "name-only",
    "anthropic-skills:setup-claude": "name-only",
    "anthropic-skills:consolidate-memory": "name-only",
    "anthropic-skills:explain-usage": "name-only",
    "code-standards": "name-only",
    "deep-research": "name-only",
    "verify": "name-only",
    "batch": "user-invocable-only",
    "debug": "user-invocable-only",
    "doctor": "user-invocable-only",
    "design-sync": "user-invocable-only",
    "run-skill-generator": "user-invocable-only"
  },
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/cache-keepalive.sh prompt",
            "timeout": 5
          },
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/auto-title.sh",
            "timeout": 5
          },
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh working",
            "timeout": 5
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/bash-guard.py",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "Edit|Write|MultiEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/edit-guard.py",
            "timeout": 5
          },
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/rule-gate.py",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "SendMessage",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/continue-guard.py",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "Agent",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/agent-nesting-guard.py",
            "timeout": 5
          },
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/review-prompt-guard.py",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "AskUserQuestion|ExitPlanMode",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh input",
            "async": true,
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "^(?!(AskUserQuestion|ExitPlanMode)$)",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh working",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh working",
            "async": true,
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/auto-title.sh branch",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "Edit|Write|MultiEdit",
        "hooks": [
          {
            "type": "command",
            "command": "~/.local/bin/code-shape hook",
            "timeout": 60
          }
        ]
      }
    ],
    "PostToolUseFailure": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/auto-title.sh branch",
            "timeout": 5
          }
        ]
      }
    ],
    "CwdChanged": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/auto-title.sh branch",
            "timeout": 5
          }
        ]
      }
    ],
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh clear",
            "timeout": 5
          },
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/agent-tmux-session.sh restore",
            "timeout": 5
          },
          {
            "type": "command",
            "command": "nohup sh -c 'sleep 5; exec agt cleanup --only reviews --only issues --only tasks --only backups --only processes --only manual --only files --yes' >/dev/null 2>&1 </dev/null &",
            "timeout": 2
          }
        ]
      }
    ],
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/session-port.sh",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "resume|fork",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/cold-cache-warn.sh",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "startup|resume|clear",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/auto-title.sh new",
            "timeout": 5
          }
        ]
      },
      {
        "matcher": "startup|resume|clear|compact",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/agent-tmux-session.sh claude",
            "async": true,
            "timeout": 3
          }
        ]
      }
    ],
    "InstructionsLoaded": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/rule-gate.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PreCompact": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/rule-gate.py",
            "timeout": 5
          }
        ]
      }
    ],
    "PostToolBatch": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/rule-gate.py",
            "timeout": 5
          }
        ]
      }
    ],
    "Notification": [
      {
        "matcher": "idle_prompt",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/cache-keepalive.sh idle",
            "asyncRewake": true,
            "timeout": 3300
          }
        ]
      },
      {
        "matcher": "permission_prompt",
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh",
            "timeout": 5
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/tmux-bell.sh",
            "timeout": 5
          }
        ]
      },
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/agent-tmux-session.sh claude",
            "async": true,
            "timeout": 3
          }
        ]
      },
      {
        "hooks": [
          {
            "type": "command",
            "command": "sh ~/.claude/hooks/pr-link.sh",
            "timeout": 5
          }
        ]
      }
    ],
    "SubagentStop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I ~/.claude/hooks/subagent-wait.py",
            "timeout": 5
          }
        ]
      }
    ]
  },
  "statusLine": {
    "type": "command",
    "command": "bash ~/.claude/statusline-command.sh",
    "refreshInterval": 15
  },
  "enabledPlugins": {
    "playwright@claude-plugins-official": false,
    "frontend-design@claude-plugins-official": false,
    "context-lean@local-mods": true,
    "subagent-row@local-mods": true,
    "cc-plugin-sec-default@builtin": false,
    "typescript-lsp@claude-plugins-official": true,
    "pyright-lsp@claude-plugins-official": true,
    "rust-analyzer-lsp@claude-plugins-official": true,
    "defer-tools@local-mods": false,
    "prompt-rail@oikon48": false
  },
  "extraKnownMarketplaces": {
    "local-mods": {
      "source": {
        "source": "directory",
        "path": "{{ .chezmoi.homeDir }}/.claude/local-mods"
      }
    },
    "oikon48": {
      "source": {
        "source": "github",
        "repo": "oikon48/prompt-rail"
      }
    }
  },
  "feedbackSurveyRate": 0,
  "syntaxHighlightingDisabled": true,
  "effortLevel": "medium",
  "modelSettings": {
    "claude-sonnet-5-5": { "effortLevel": "medium" },
    "claude-opus-5-5": { "effortLevel": "medium" },
    "claude-haiku-5-5": { "effortLevel": "xhigh" }
  },
  "tui": "fullscreen",
  "autoMemoryEnabled": false,
  "skipDangerousModePermissionPrompt": true,
  "skipWorkflowUsageWarning": true,
  "autoContinueAtUsageLimit": true,
  "theme": "custom:onedark",
  "fileCheckpointingEnabled": true,
  "skipAutoPermissionPrompt": true,
  "inputNeededNotifEnabled": true,
  "outputStyle": "main",
  "remoteControlAtStartup": true
}
JSON
)

live=$(cat)

# The merge needs jq. It ships in the shared CLI Brewfile that the brew-cli
# script installs before chezmoi applies any file, so this is the bootstrap
# edge case only. Never destroy the live file: pass it through untouched, and
# fall back to the managed defaults only when there is no live file yet.
if ! command -v jq >/dev/null 2>&1; then
  if [ -n "${live//[[:space:]]/}" ]; then
    printf '%s\n' "$live"
  else
    printf '%s\n' "$managed"
  fi
  exit 0
fi

# Trusted orgs and hosts stay out of the public repo: they come from the
# git-ignored home/.chezmoidata/private.toml, absent on other machines.
# toJson keeps the value on one line, so it can never end the heredoc.
{{- $autoModeEnvironment := get . "claudeAutoModeEnvironment" }}
{{- if not (kindIs "string" $autoModeEnvironment) }}
{{-   fail "claudeAutoModeEnvironment in home/.chezmoidata/private.toml must be a string" }}
{{- end }}
auto_mode_environment=$(
  cat <<'TEXT'
{{ $autoModeEnvironment | toJson }}
TEXT
)
managed=$(printf '%s' "$managed" | jq -c --argjson text "$auto_mode_environment" '
  if $text | test("\\S") then .autoMode.environment += [$text] else . end')

# A corrupt or non-object live file MUST fall back to the managed defaults.
# Slurp so a half-written file with two concatenated values still parses.
live=$(printf '%s' "$live" | jq -s -c 'first // {} | if type == "object" then . else {} end' 2>/dev/null) || live='{}'
[ -n "$live" ] || live='{}'

jq -n \
  --argjson keep "$KEEP_KEYS" \
  --argjson managed "$managed" \
  --argjson live "$live" \
  '(
     $live
     | to_entries
     | map(select(.key as $k |
         (($managed | has($k)) or ($keep | index($k) != null))))
     | map(
         if (.key as $k | ($keep | index($k) != null)) then .
         else .value = $managed[.key]
         end
       )
     | from_entries
   ) + (
     $managed
     | to_entries
     | map(select(.key as $k | ($live | has($k) | not)))
     | from_entries
   ) | del(.modelSettings[]? | objects | .autoCompactWindow)'
