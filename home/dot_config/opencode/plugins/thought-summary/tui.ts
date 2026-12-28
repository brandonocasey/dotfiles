import { Plugin } from "@opencode/plugin/tui"

// OpenCode's low-verbosity transcript folds each run of thoughts and tool calls into
// one line such as "+ 52 commands, 1 edit, 39 thoughts". Pi also shows the latest
// thought under its counts; this plugin adds the same line under OpenCode's header:
//
//   + 52 commands, 1 edit, 39 thoughts
//     Checking the auth flow before I touch the handler.
//
// OpenCode has no slot for transcript rows, so the plugin finds the header text in the
// render tree, matches it to the messages it summarizes, and inserts a text row
// after it. The row is hidden while the group is expanded.

const POLL_MS = 300
const MAX_LINES = 2
const INDENT = 2
const ITALIC = 4

const HEADER = /^\d+ [a-z]+(, \d+ [a-z]+)*$/
const THOUGHTS = /\b(\d+) thoughts?\b/

// First sentence of a thought, without Markdown marks.
function firstSentence(text: string) {
  const flat = text.replace(/[*`#>]+/g, "").replace(/\s+/g, " ").trim()
  return flat.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? flat
}

// OpenCode draws a group's header in the box of the group's first message, and the group
// runs on through the messages after it until a text reply or another break. So count
// thoughts from that message on; the thought that brings the count to the header's is
// the latest one of the group. A group still streaming has fewer thoughts than its
// header, so its latest so far is used.
function latestThought(messages: ReadonlyArray<any>, messageID: string, count: number) {
  const start = messages.findIndex((message) => message?.id === messageID)
  if (start < 0) return ""
  let thoughts = 0
  let latest = ""
  for (let i = start; i < messages.length; i++) {
    const message = messages[i]
    if (message?.type !== "assistant") {
      thoughts = 0
      latest = ""
      continue
    }
    for (const part of message.content ?? []) {
      if (part.type === "text") {
        thoughts = 0
        latest = ""
      } else if (part.type === "reasoning") {
        thoughts++
        latest = firstSentence(String(part.text ?? "")) || latest
        if (thoughts === count) return latest
      }
    }
  }
  return latest
}

// Cut at a word boundary so the text fits the lines the row may use.
function clip(text: string, budget: number) {
  if (text.length <= budget) return text
  const cut = text.slice(0, Math.max(1, budget - 1))
  const space = cut.lastIndexOf(" ")
  return (space > budget / 2 ? cut.slice(0, space) : cut).replace(/[\s,;:]+$/, "") + "…"
}

export default Plugin.define({
  id: "thought-summary",
  setup(context) {
    const rows = new Map<any, any>()

    const drop = (header: any) => {
      const row = rows.get(header)
      rows.delete(header)
      try {
        row?.parent?.remove?.(row.id)
        row?.destroy?.()
      } catch {
        // The host already removed it.
      }
    }

    const tick = () => {
      const route = context.ui.router.current?.()
      const sid = route?.type === "session" ? route.sessionID : undefined
      const messages = sid ? (context.data.session.message.list(sid) ?? []) : []
      const seen = new Set<any>()
      // A group that starts after a text reply is drawn outside any message box, right after
      // the box of the message holding that reply, so that message is where counting starts.
      let lastMessageID: string | undefined

      const visit = (node: any, messageID: string | undefined) => {
        if (!node) return
        const id = String(node.id ?? "")
        if (id.startsWith("msg_")) {
          messageID = id
          lastMessageID = id
        }
        const text = node.plainText
        if (typeof text === "string" && text.length < 120 && HEADER.test(text)) {
          const count = Number(THOUGHTS.exec(text)?.[1])
          if (count && node.parent?.parent) {
            seen.add(node)
            show(node, messageID ?? lastMessageID, count)
          }
          return
        }
        for (const child of node.getChildren?.() ?? []) visit(child, messageID)
      }

      const show = (header: any, messageID: string | undefined, count: number) => {
        const latest = messageID ? latestThought(messages, messageID, count) : ""
        const rowBox = header.parent
        const column = rowBox.parent
        const rowID = `thought-summary-${header.id}`
        // A plugin reload leaves the old row in the tree: take it over rather than add a second.
        let row = rows.get(header) ?? (column.getChildren?.() ?? []).find((child: any) => child.id === rowID)
        if (row) rows.set(header, row)
        if (!latest) {
          if (row) drop(header)
          return
        }
        const width = Math.max(10, (column.width || 80) - INDENT)
        const content = clip(latest, width * MAX_LINES - 4)
        if (!row || row.parent !== column) {
          if (row) drop(header)
          const Text = header.constructor
          row = new Text(context.renderer, {
            id: rowID,
            content,
            fg: header.fg,
            attributes: ITALIC,
            wrapMode: "word",
            marginLeft: INDENT,
            flexShrink: 0,
          })
          const siblings = column.getChildren?.() ?? []
          const next = siblings[siblings.indexOf(rowBox) + 1]
          if (next) column.insertBefore(row, next)
          else column.add(row)
          rows.set(header, row)
        } else if (row.plainText !== content) {
          row.content = content
        }
        // The header's glyph turns from "+" to "−" when the group is expanded; the summary is for the folded group.
        const glyph = String(rowBox.getChildren?.()[0]?.plainText ?? "")
        row.visible = glyph !== "−" && glyph !== "-"
      }

      visit(context.renderer.root, undefined)
      for (const header of [...rows.keys()]) if (!seen.has(header)) drop(header)
    }

    const timer = setInterval(() => {
      try {
        tick()
      } catch {
        // A render-tree shape this plugin does not know: leave the host's own line alone.
      }
    }, POLL_MS)
    return () => {
      clearInterval(timer)
      for (const header of [...rows.keys()]) drop(header)
    }
  },
})
