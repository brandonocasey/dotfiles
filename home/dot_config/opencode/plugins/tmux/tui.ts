import { Plugin } from "@opencode/plugin/tui"
import { execFileSync } from "node:child_process"
import { createEffect, createRoot } from "solid-js"

// Reuse Claude's tmux naming helper: it owns the <project>#<title> format,
// collision suffixes, ssh forwarding, and restoring the original session name.
function helper() {
  const home = process.env.HOME
  return home ? `${home}/.claude/hooks/agent-tmux-session.sh` : ""
}

function run(args: string[], input?: string) {
  const path = helper()
  if (!path) return ""
  try {
    return execFileSync("sh", [path, ...args], {
      input,
      encoding: "utf8",
      stdio: ["pipe", "pipe", "ignore"],
      timeout: 3000,
      env: process.env,
    }).trim()
  } catch {
    return ""
  }
}

export default Plugin.define({
  id: "tmux.rename",
  setup(context) {
    if ((!process.env.TMUX && !process.env.SSH_TTY) || !helper()) return

    const projects = new Map<string, string>()
    const projectFor = (directory: string | undefined) => {
      const dir = directory || context.location?.directory || process.cwd()
      if (!projects.has(dir)) projects.set(dir, run(["project", dir]))
      return projects.get(dir) || ""
    }

    let disposed = false
    let active = false
    let last = ""

    const restore = () => {
      if (!active) return
      active = false
      last = ""
      run(["restore"], JSON.stringify({ reason: "exit" }))
    }

    const disposeRoot = createRoot((dispose) => {
      createEffect(() => {
        if (disposed) return
        const route = context.ui.router.current?.()
        const sessionID = route?.type === "session" ? route.sessionID : undefined
        if (!sessionID) {
          restore()
          return
        }
        const rootID = context.data.session.root?.(sessionID) || sessionID
        const session = context.data.session.get(rootID) ?? context.data.session.get(sessionID)
        if (!session) return
        const title = String(session.title ?? "")
        const project = projectFor(session.location?.directory)
        if (!project) return
        const key = `${project}\0${title}`
        if (key === last) return
        last = key
        active = true
        run(["set", title, project])
      })
      return dispose
    })

    return () => {
      disposed = true
      disposeRoot()
      restore()
    }
  },
})
