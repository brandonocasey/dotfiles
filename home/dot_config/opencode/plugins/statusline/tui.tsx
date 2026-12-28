/** @jsxImportSource @opentui/solid */
import { Plugin } from "@opencode/plugin/tui"
import { RGBA } from "@opentui/core"
import { For, createEffect, createMemo, createSignal, onCleanup } from "solid-js"

type Part = { text: string; fg: any; dim?: boolean }

type Meter = { percent: number; limited?: boolean; resetsAt?: number }
type MeterKey = "rolling" | "weekly" | "monthly"
type MeterSpec = { key: MeterKey; window: number; step: number; lookback: number }
type MeterSample = { t: number; p: number }

const GAUGE_CELLS = 50
const THRESHOLD_YELLOW = 65
const THRESHOLD_RED = 80
const POLL_USAGE_MS = 2000
const POLL_LIMITS_MS = 60000
const DOWNTIME_HOURS = 6

// OpenCode Go's windows: 5h rolling, 7d weekly, 30d monthly.
const METER_SPECS: MeterSpec[] = [
  { key: "rolling", window: 5 * 3600, step: 15 * 60, lookback: 30 * 60 },
  { key: "weekly", window: 7 * 86400, step: 6 * 3600, lookback: 6 * 3600 },
  { key: "monthly", window: 30 * 86400, step: 86400, lookback: 6 * 3600 },
]
const meterHistory: Record<string, MeterSample[]> = {}

function recordMeterSamples(data: any) {
  const go = data?.go
  if (!go) return
  const t = Date.now() / 1000
  for (const spec of METER_SPECS) {
    const meter = go[spec.key]
    if (!meter || typeof meter.percent !== "number") continue
    const list = (meterHistory[spec.key] ??= [])
    const last = list[list.length - 1]
    if (!last || t - last.t >= 60) list.push({ t, p: meter.percent })
    while (list.length && list[0].t < t - 7 * 86400) list.shift()
  }
}

function activeWindow(spec: MeterSpec, nowMs: number, resetMs: number) {
  const W = spec.window
  const R = Math.floor(resetMs / 1000)
  const N = nowMs / 1000
  const start = R - W
  const dl = Math.min(DOWNTIME_HOURS * 3600, 86400)
  const off = -new Date(nowMs).getTimezoneOffset() * 60
  let down: ((x: number) => number) | undefined
  let A = W
  if (W > 86400 && dl > 0) {
    const candidate = (x: number) => {
      const y = x + off
      const q = Math.floor(y / 86400)
      const m = y - q * 86400
      return q * dl + Math.min(m, dl)
    }
    const activeTotal = W - (candidate(R) - candidate(start))
    if (activeTotal > 0) {
      A = activeTotal
      down = candidate
    }
  }
  const active = (a: number, b: number) => (down ? b - a - (down(b) - down(a)) : b - a)
  const raw = down ? N - start - (down(N) - down(start)) : N - start
  const e = Math.max(0, Math.min(W, down ? (W * raw) / A : raw))
  return { W, start, e, A, active }
}

function baseName(path: string | undefined) {
  if (!path) return ""
  const parts = path.replace(/\/+$/, "").split("/")
  return parts[parts.length - 1] || ""
}

function clampPct(value: number) {
  if (!Number.isFinite(value)) return 0
  return Math.max(0, Math.min(100, value))
}

function formatPercent(value: number) {
  return `${value.toFixed(1).replace(/\.0$/, "")}%`
}

function formatIdle(seconds: number) {
  if (seconds < 60) return `${seconds}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`
  if (seconds < 86400) {
    const hours = Math.floor(seconds / 3600)
    const minutes = Math.floor((seconds % 3600) / 60)
    return `${hours}h${String(minutes).padStart(2, "0")}m`
  }
  return `${Math.floor(seconds / 86400)}d`
}

function toEpochMs(value: number | undefined) {
  if (typeof value !== "number" || !Number.isFinite(value)) return undefined
  return value < 1e12 ? value * 1000 : value
}

function formatCountdown(resetsAt: number | undefined, now: number) {
  const resetMs = toEpochMs(resetsAt)
  if (resetMs === undefined) return ""
  const total = Math.max(0, Math.floor((resetMs - now) / 1000))
  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  if (days > 0) return `${days}d${String(hours).padStart(2, "0")}h`
  if (total >= 3600) return `${Math.floor(total / 3600)}h${String(minutes).padStart(2, "0")}m`
  if (total >= 600) return `${Math.floor(total / 60)}m`
  return `${Math.floor(total / 60)}m${String(seconds).padStart(2, "0")}s`
}

function effortLetter(variant: string | undefined) {
  if (!variant) return ""
  const value = variant.toLowerCase()
  if (value === "low" || value === "l") return "l"
  if (value === "medium" || value === "med" || value === "m") return "m"
  if (value === "high" || value === "h") return "h"
  if (value === "xhigh" || value === "extra" || value === "extreme" || value === "e") return "e"
  if (value === "max" || value === "x") return "x"
  if (value === "minimal" || value === "min") return "n"
  return value[0] ?? ""
}

function extractVersion(name: string, id: string) {
  const dotted = name.match(/(\d+\.\d+)/) ?? id.match(/(\d+\.\d+)/)
  if (dotted) return dotted[1]
  const numbered = name.match(/(\d+)/) ?? id.match(/(\d+)/)
  if (numbered) return numbered[1]
  const pair = id.match(/(?:^|[-_v])(\d+)-(\d+)(?:$|[-_])/)
  if (pair) return `${pair[1]}.${pair[2]}`
  return ""
}

function compactModel(info: any, ref: any) {
  const name = String(info?.name ?? "")
  const id = String(info?.modelID ?? ref?.modelID ?? "")
  const haystack = `${name} ${id}`.toLowerCase()
  const families: Array<[string, string]> = [
    ["sonnet", "S"],
    ["opus", "O"],
    ["haiku", "H"],
    ["fable", "F"],
    ["deepseek", "DS"],
    ["gemini", "G"],
    ["gpt", "GPT"],
    ["glm", "GLM"],
    ["grok", "Grok"],
    ["kimi", "K"],
    ["qwen", "Q"],
    ["llama", "L"],
    ["claude", "C"],
  ]
  const family = families.find(([needle]) => haystack.includes(needle))
  if (!family) {
    const fallback = name.replace(/\s+\d{4}$/, "").trim() || id || ref?.modelID || ""
    return fallback
  }
  const version = extractVersion(name, id)
  const suffix = /(?:^|[-_ ])flash(?:[-_ ]|$)/i.test(haystack)
    ? "F"
    : /(?:^|[-_ ])pro(?:[-_ ]|$)/i.test(haystack)
      ? "P"
      : /(?:^|[-_ ])mini(?:[-_ ]|$)/i.test(haystack)
        ? "M"
        : ""
  return `${family[1]}${version}${suffix}`
}

function lastMessageTimestamp(messages: any[]) {
  let latest: number | undefined
  for (let i = messages.length - 1; i >= 0; i--) {
    const time = messages[i]?.time
    if (!time || typeof time !== "object") continue
    for (const key of ["completed", "streamed", "firstToken", "created"]) {
      const value = time[key]
      if (typeof value === "number" && Number.isFinite(value)) {
        if (latest === undefined || value > latest) latest = value
      }
    }
    if (latest !== undefined) break
  }
  return latest
}

function replySpeed(messages: any[]) {
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i]
    if (message?.type !== "assistant" || !message.tokens || !message.time?.completed) continue
    const output = (message.tokens.output ?? 0) + (message.tokens.reasoning ?? 0)
    if (output < 100) continue
    const previous = messages[i - 1]
    const start = previous?.time?.created ?? message.time.created
    const stop = message.time.completed
    if (typeof start !== "number" || typeof stop !== "number" || stop <= start) continue
    return Math.round(output / ((stop - start) / 1000))
  }
  return undefined
}

function StatusLine(props: { context: any; sessionID: string }) {
  const context = props.context
  const theme = context.theme
  const [usage, setUsage] = createSignal<any | undefined>()
  const [limits, setLimits] = createSignal<any | undefined>()
  const [tps, setTps] = createSignal<number | undefined>()
  const [idleSince, setIdleSince] = createSignal<number | undefined>()
  const [now, setNow] = createSignal(Date.now())

  const ticker = setInterval(() => setNow(Date.now()), 1000)
  onCleanup(() => clearInterval(ticker))

  createEffect(() => {
    const sid = props.sessionID
    if (!sid) return
    const loc = context.location ?? context.data.location.default()

    let disposed = false
    let usageInFlight = false
    let refreshTimer: ReturnType<typeof setTimeout> | undefined

    setIdleSince(undefined)
    setTps(undefined)
    setUsage(undefined)

    const syncVcs = () => {
      if (!loc) return
      void context.data.location.vcs.sync(loc).catch(() => {})
    }
    const syncModels = () => {
      if (!loc) return
      void context.data.location.model.sync(loc).catch(() => {})
    }

    const refreshUsage = async () => {
      if (usageInFlight) return
      usageInFlight = true
      try {
        const response = await context.client.experimental.session.contextUsage({
          sessionID: sid,
          topItems: 1,
        })
        if (!disposed && props.sessionID === sid) {
          const info = response?.window ? response : response?.data
          setUsage(info)
        }
      } catch {
        // Context usage is optional; keep the last value.
      } finally {
        usageInFlight = false
      }
    }

    const refreshLimits = async () => {
      if (!loc) return
      try {
        const response = await context.client.experimental.usage.limits({
          location: { directory: loc.directory },
        })
        if (!disposed && props.sessionID === sid) {
          recordMeterSamples(response?.data)
          setLimits(response?.data ?? undefined)
        }
      } catch {
        // OpenCode Go usage limits need a Console session; hide gauges when unavailable.
      }
    }

    const refreshMessages = async () => {
      try {
        await context.data.session.message.sync(sid)
        if (disposed || props.sessionID !== sid) return
        const messages = context.data.session.message.list(sid) ?? []
        setTps(replySpeed(messages))
        if (context.data.session.status(sid) !== "running") {
          const last = lastMessageTimestamp(messages)
          const since = idleSince()
          if (last !== undefined && (since === undefined || last > since)) setIdleSince(last)
        }
      } catch {
        // Message history is only used for speed and idle time.
      }
    }

    const scheduleRefresh = (delay = 250) => {
      if (refreshTimer) clearTimeout(refreshTimer)
      refreshTimer = setTimeout(() => {
        refreshTimer = undefined
        void refreshUsage()
        void refreshMessages()
      }, delay)
    }

    syncVcs()
    syncModels()
    void refreshUsage()
    void refreshLimits()
    void refreshMessages()

    const usageTimer = setInterval(() => {
      if (context.data.session.status(sid) === "running") void refreshUsage()
    }, POLL_USAGE_MS)
    const limitsTimer = setInterval(() => void refreshLimits(), POLL_LIMITS_MS)

    const isThisSession = (details: any) => details?.data?.sessionID === sid
    const stopEvents = context.data.listen(({ details }: any) => {
      const type = details?.type ?? ""
      if (type === "session.execution.started" && isThisSession(details)) {
        setIdleSince(undefined)
      } else if (
        (type === "session.execution.succeeded" ||
          type === "session.execution.failed" ||
          type === "session.execution.interrupted") &&
        isThisSession(details)
      ) {
        setIdleSince(Date.now())
        scheduleRefresh(150)
        void refreshLimits()
      } else if (
        (type === "session.step.ended" ||
          type === "session.usage.updated" ||
          type === "session.compaction.ended") &&
        isThisSession(details)
      ) {
        scheduleRefresh(300)
      } else if (type === "session.idle" && isThisSession(details)) {
        if (idleSince() === undefined) setIdleSince(Date.now())
      } else if (type.startsWith("vcs.")) {
        syncVcs()
      }
    })

    onCleanup(() => {
      disposed = true
      clearInterval(usageTimer)
      clearInterval(limitsTimer)
      if (refreshTimer) clearTimeout(refreshTimer)
      stopEvents()
    })
  })

  const location = () => context.location ?? context.data.location.default()
  const model = () => context.ui.model.current()
  const modelInfo = createMemo(() => {
    const ref = model()
    if (!ref) return undefined
    const loc = location()
    const models = loc ? context.data.location.model.list(loc) ?? [] : []
    return models.find(
      (item: any) => item.providerID === ref.providerID && item.modelID === ref.modelID,
    )
  })
  const sessionModel = () => {
    const session = context.data.session.get(props.sessionID)
    return session?.model
  }
  const variant = () => {
    const ref = model()
    return ref?.variant ?? sessionModel()?.variant
  }
  const isRunning = () => context.data.session.status(props.sessionID) === "running"
  const idleSeconds = () => {
    const since = idleSince() ?? context.data.session.get(props.sessionID)?.time?.updated
    if (typeof since !== "number" || !Number.isFinite(since)) return 0
    return Math.max(0, Math.floor((now() - since) / 1000))
  }
  const ctxPct = createMemo(() => {
    const info = usage()
    const measured = info?.window?.measured
    const limit = info?.window?.limit
    if (typeof measured !== "number" || typeof limit !== "number" || limit <= 0) return undefined
    return (measured / limit) * 100
  })
  const pctColor = (pct: number) =>
    pct >= THRESHOLD_RED
      ? theme.text.feedback.error.base
      : pct >= THRESHOLD_YELLOW
        ? theme.text.feedback.warning.base
        : theme.text.feedback.success.base

  const projectName = () => {
    const loc: any = location()
    if (!loc) return ""
    const project = loc.project
    const canonical = project?.canonical ?? project?.directory
    if (project?.name) return project.name
    if (canonical) return baseName(canonical)
    const dir = loc.directory
    const home = (globalThis as any).process?.env?.HOME
    if (home && dir === home) return "HOME"
    return baseName(dir)
  }

  const branch = () => {
    const loc = location()
    const vcs = loc ? context.data.location.vcs.info(loc) : undefined
    const current = vcs?.branch?.current
    if (!current) return ""
    const fallbackDefaults = ["main", "master", "develop", "dev"]
    const defaultBranch = vcs?.branch?.default
    if (defaultBranch ? current === defaultBranch : fallbackDefaults.includes(current)) return ""
    return current
  }

  const account = () => {
    const name = String(limits()?.workspace?.name ?? "").trim()
    if (!name) return ""
    return name.includes("@") ? name.slice(0, name.indexOf("@")) : name
  }

  const parts = createMemo<Part[]>(() => {
    const groups: Part[][] = []
    const accountName = account()
    if (accountName) groups.push([{ text: accountName, fg: theme.text.muted }])
    const ref = model()
    if (ref) {
      const label = compactModel(modelInfo(), ref)
      if (label) {
        const group: Part[] = [{ text: label, fg: theme.text.feedback.info.base }]
        const effort = effortLetter(variant())
        if (effort) group.push({ text: effort, fg: theme.text.feedback.warning.base })
        const speed = tps()
        if (speed !== undefined) group.push({ text: `ϟ${speed}`, fg: theme.text.muted })
        groups.push(group)
      }
    }

    const pct = ctxPct()
    if (pct !== undefined) {
      const group: Part[] = [{ text: formatPercent(pct), fg: pctColor(pct) }]
      const compactions = usage()?.compactionCount ?? 0
      if (compactions > 0) {
        group.push({ text: ":", fg: theme.text.muted })
        group.push({ text: `⟳${compactions}`, fg: theme.text.muted })
      }
      groups.push(group)
    }

    groups.push([
      { text: "idle", fg: theme.text.muted },
      { text: " ", fg: theme.text.muted },
      { text: isRunning() ? "0s" : formatIdle(idleSeconds()), fg: theme.text.muted },
    ])

    const project = projectName()
    if (project) {
      const group: Part[] = [{ text: project, fg: theme.text.feedback.success.base }]
      const currentBranch = branch()
      if (currentBranch) {
        group.push({ text: "#", fg: theme.text.muted })
        group.push({ text: currentBranch, fg: theme.text.base })
      }
      groups.push(group)
    }

    const flat: Part[] = []
    groups.forEach((group, index) => {
      if (index > 0) flat.push({ text: "|", fg: theme.text.muted })
      flat.push(...group)
    })
    return flat
  })

  const gaugeRows = createMemo<Part[][]>(() => {
    const go = limits()?.go
    if (!go) return []
    const nowMs = now()
    const green = theme.text.feedback.success.base
    const yellow = theme.text.feedback.warning.base
    const red = theme.text.feedback.error.base
    const grey = theme.text.muted
    const shade = (color: any, factor: number) =>
      RGBA.fromValues(color.r * factor, color.g * factor, color.b * factor, color.a ?? 1)
    const darkGrey = shade(grey, 0.44)
    const darkYellow = RGBA.fromValues(yellow.r * 0.3, yellow.g * 0.4, yellow.b * 0.45, yellow.a ?? 1)
    const darkRed = shade(red, 0.35)
    const lightTrack = shade(grey, 0.66)
    const rows: Part[][] = []

    for (const spec of METER_SPECS) {
      const meter: Meter | undefined = go[spec.key]
      if (!meter || typeof meter.percent !== "number") continue
      const pct = clampPct(meter.percent)
      const resetMs = toEpochMs(meter.resetsAt) ?? nowMs + spec.window * 1000
      const { W, start, e, A, active } = activeWindow(spec, nowMs, resetMs)
      const nowSec = nowMs / 1000

      const pace = (100 * e) / W
      const stepShare = (100 * spec.step) / W
      const budgetStep = Math.floor((e >= W ? W - 1 : e) / spec.step) * stepShare
      const yellowAt = budgetStep + stepShare
      const redAt = budgetStep + 2 * stepShare
      const zoneAt = (x: number) => (x > redAt ? red : x > yellowAt ? yellow : green)
      const trackZoneAt = (x: number) => (x > redAt ? darkRed : x > yellowAt ? darkYellow : darkGrey)

      const N = GAUGE_CELLS
      const cw = 100 / N
      const filled = Math.min(N, Math.max(0, Math.floor((pct * N) / 100 + 0.5)))
      const full = filled === N
      const pctColor = meter.limited || full ? red : filled > 0 ? zoneAt(cw * (filled - 0.5)) : green

      const cuts = new Set<number>()
      const K = W / (W > 86400 ? 86400 : 3600)
      for (let k = 1; k < K; k++) cuts.add(Math.floor((k * N) / K + 0.5))

      const row: Part[] = [
        { text: formatCountdown(meter.resetsAt, nowMs).padStart(7, " "), fg: grey },
        { text: " ", fg: grey },
      ]
      let run: Part | undefined
      const pushCell = (fg: any, dim: boolean) => {
        if (run && run.fg === fg && Boolean(run.dim) === dim) {
          run.text += "▇"
        } else {
          run = { text: "▇", fg, dim }
          row.push(run)
        }
      }
      for (let i = 0; i < N; i++) {
        const x = cw * (i + 0.5)
        const last = cuts.has(i + 1)
        if (i < filled) {
          pushCell(full ? red : zoneAt(x), last)
        } else {
          pushCell(x < pace ? lightTrack : trackZoneAt(x), last)
        }
      }

      const d = pct - pace
      const g = Math.round((Math.abs(d) / 100) * A / 60) * 60
      const arrow = g === 0 ? "" : d > 0 ? "▲" : "▼"
      let speedText = "-"
      let speedColor = grey
      let t0 = start
      let p0 = 0
      for (const h of meterHistory[spec.key] ?? []) {
        if (h.t > start && h.t <= nowSec - spec.lookback) {
          t0 = h.t
          p0 = h.p
        }
      }
      let sp = active(t0, nowSec)
      if (sp < 60) sp = nowSec - t0
      if (sp >= 60 && pct >= p0) {
        const x = Math.floor(((pct - p0) / sp) * (A / 100) * 100 + 0.5) / 100
        speedText = `${x < 10 ? x.toFixed(2) : String(Math.round(x))}×`
        speedColor = pct + x * (100 - pace) > 100 ? red : x > 1 ? yellow : green
      }

      row.push(
        { text: " ", fg: grey },
        { text: `${Math.round(pct)}%`.padStart(4, " "), fg: pctColor },
        { text: " ", fg: grey },
        { text: arrow || " ", fg: speedColor },
        { text: " ", fg: grey },
        { text: speedText.padStart(5, " "), fg: speedColor },
      )
      if (meter.limited) row.push({ text: " limited", fg: red })
      rows.push(row)
    }
    return rows
  })

  return (
    <box flexDirection="column">
      <box flexDirection="row">
        <For each={parts()}>{(part) => <text fg={part.fg}>{part.text}</text>}</For>
      </box>
      <For each={gaugeRows()}>
        {(row) => (
          <box flexDirection="row">
            <For each={row}>
              {(part) => (
                <text fg={part.fg} attributes={part.dim ? 2 : undefined}>
                  {part.text}
                </text>
              )}
            </For>
          </box>
        )}
      </For>
    </box>
  )
}


// OpenCode has no setting or slot for the prompt's metadata row (agent, model,
// provider, variant), and the prompt footer fallback is rendered by the host
// alongside a replace claim. Hide that row in the render tree: find the agent
// label text whose sibling box carries the model/provider row, then hide the
// wrapper so there is no leftover blank line.
function hidePromptMetadata(root: any) {
  const visit = (node: any): boolean => {
    if (!node) return false
    const text = String(node.plainText ?? "")
    if (text && node.parent) {
      const siblings = node.parent.getChildren?.() ?? []
      if (siblings.length >= 2) {
        for (const sibling of siblings) {
          if (sibling === node || !sibling.getChildren) continue
          const texts = (sibling.getChildren() ?? []).map((child: any) => String(child.plainText ?? ""))
          if (texts.includes("·") && texts.length >= 3) {
            const target = node.parent.parent ?? node.parent
            if (target && target.visible) target.visible = false
            return true
          }
        }
      }
    }
    for (const child of node.getChildren?.() ?? []) {
      if (visit(child)) return true
    }
    return false
  }
  visit(root)
}

export default Plugin.define({
  id: "statusline.claude",
  setup(context) {
    const metadataTimer = setInterval(() => hidePromptMetadata(context.renderer.root), 200)
    const offStatus = context.ui.slot({
      replace: "prompt.footer.status",
      render: (input) => <StatusLine context={context} sessionID={input.sessionID ?? ""} />,
    })
    const offFile = context.ui.slot({
      replace: "prompt.footer.file",
      render: () => <text />,
    })
    return () => {
      clearInterval(metadataTimer)
      offFile()
      offStatus()
    }
  },
})
