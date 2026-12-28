import type { EngineInterface, Register } from 'claude-code'

const ESC = '\u001b['
const DIM = `${ESC}38;5;245m`
const RESET = `${ESC}0m`
const BLUE = '34'
const MAGENTA = '35'
const CYAN = '36'
const GREEN = '32'
const YELLOW = '33'
const RED = '31'

// Compaction runs this many tokens below the window: a 20k output reserve plus a 13k buffer.
const COMPACT_MARGIN = 33000
const MIN_COMPACT_WINDOW = 100000
const MAX_COMPACT_WINDOW = 1000000
const NO_COLUMNS_ROOM = 1000
const SEGMENT_SEPARATOR = `${DIM} · ${RESET}`

const paint = (color: string, text: string) => `${ESC}${color}m${text}${RESET}`
const dim = (text: string) => `${DIM}${text}${RESET}`
const visibleLength = (text: string) => text.replace(/\u001b\[[0-9;]*m/g, '').length

// "claude-sonnet-5-5[1m]" and "claude-sonnet-5-5-20260101" name the same model as "claude-sonnet-5-5".
const canon = (model: string) => model.replace(/\[[^\]]*\]$/, '').replace(/-\d{8}$/, '')

const FAMILY_LETTERS: [RegExp, string][] = [
  [/sonnet/, 'S'],
  [/opus/, 'O'],
  [/haiku/, 'H'],
  [/fable/, 'F'],
]

// "claude-sonnet-5-5" and "Claude Opus 5.5" become "S5.5" and "O5.5"; a bare "haiku" becomes "H".
const shortModel = (model: string) => {
  const name = canon(model)
  const letter = FAMILY_LETTERS.find(([family]) => family.test(name.toLowerCase()))?.[1]
  if (letter === undefined) return name.replace(/^[Cc]laude[- ]/, '')
  const version = name.match(/[0-9]+[-.][0-9]+|[0-9]+/)?.[0] ?? ''

  return letter + version.replace(/-/g, '.')
}

const EFFORT_LETTERS: Record<string, string> = { low: 'l', medium: 'm', med: 'm', high: 'h', xhigh: 'e', extreme: 'e', max: 'x' }
const shortEffort = (effort: string) => EFFORT_LETTERS[effort.toLowerCase()] ?? effort.slice(0, 1)

const formatTokens = (tokens: number) =>
  tokens >= 1000000 ? `${String(Math.floor(tokens / 100000) / 10).replace(/\.0$/, '')}M` : `${Math.round(tokens / 1000)}k`

const percentColor = (percent: number) => (percent >= 80 ? RED : percent >= 65 ? YELLOW : GREEN)

// A whole token count, or undefined for "auto", unset or junk.
const wholeNumber = (value: unknown) => {
  if (typeof value === 'number' && Number.isInteger(value)) return value
  if (typeof value === 'string' && /^[0-9]+$/.test(value)) return Number(value)

  return undefined
}

type Settings = {
  autoCompactWindow?: unknown
  modelSettings?: Record<string, { autoCompactWindow?: unknown } | undefined>
  agentWindow?: number
}

const acceptedWindow = (size: number | undefined) =>
  size !== undefined && size >= MIN_COMPACT_WINDOW && size <= MAX_COMPACT_WINDOW ? size : undefined

// A per-model autoCompactWindow wins over the top-level one. The agent's own can only lower the result. Claude Code
// accepts 100k to 1M and never exceeds the context window.
const compactWindow = (settings: Settings, model: string, window: number) => {
  const key = canon(model)
  const entries = Object.entries(settings.modelSettings ?? {}).filter(([name]) => canon(name) === key)
  entries.sort(([a], [b]) => Number(canon(a) !== a) - Number(canon(b) !== b))
  const perModel = entries.map(([, value]) => value?.autoCompactWindow).find(value => value !== undefined && value !== null)
  const configured = acceptedWindow(wholeNumber(perModel ?? settings.autoCompactWindow))
  const sizes = [configured, acceptedWindow(settings.agentWindow)].filter(size => size !== undefined)
  if (sizes.length === 0) return undefined

  return Math.min(...sizes, window > 0 ? window : Infinity)
}

type Ceiling = { limit: number; label: string }

// The compaction point is the real ceiling when one is set; the usual (top-level) point goes unlabelled.
const ceilingOf = (settings: Settings, model: string, window: number): Ceiling | undefined => {
  const size = compactWindow(settings, model, window)
  const compactAt = size === undefined ? 0 : size - COMPACT_MARGIN
  if (size !== undefined && compactAt > 0) {
    return { limit: compactAt, label: size === wholeNumber(settings.autoCompactWindow) ? '' : formatTokens(compactAt) }
  }

  return window > 0 ? { limit: window, label: formatTokens(window) } : undefined
}

const contextSegment = (used: number, ceiling: Ceiling | undefined) => {
  if (ceiling === undefined || used <= 0) return ''
  // Tenths of a percent; integer maths keeps the text free of float noise.
  const tenths = Math.round((used * 1000) / ceiling.limit)
  const label = ceiling.label === '' ? '' : `${ceiling.label}${dim(':')}`

  return `${label}${paint(percentColor(tenths / 10), `${Math.floor(tenths / 10)}.${tenths % 10}%`)}`
}

const ageSegment = (ageSeconds: number) => {
  if (ageSeconds < 0) return ''
  if (ageSeconds < 60) return dim(`${ageSeconds}s`)
  if (ageSeconds < 3600) return dim(`${Math.floor(ageSeconds / 60)}m`)

  return dim(`${Math.floor(ageSeconds / 3600)}h${Math.floor((ageSeconds % 3600) / 60)}m`)
}

const statusSegment = (status: string) => {
  if (status === 'running') return ''
  if (status === 'completed') return paint(GREEN, 'done')
  if (status === 'failed' || status === 'killed') return paint(RED, status)

  return dim(status)
}

type Row = {
  type: string
  name?: string
  status: string
  model?: string
  effort?: string | number
  contextWindowSize?: number
  tokenCount: number
  startTime: number
  cwd: string
  label: string
  description: string
  columns?: number
}

const joinSegments = (segments: string[], separator: string) => segments.filter(segment => segment !== '').join(separator)

// Stats first, then who the agent is, then what it is doing. The progress label falls back to the description and
// is cut to fit the row.
const rowBody = (row: Row, settings: Settings, sessionCwd: string, nowMs: number) => {
  const model = row.model ?? ''
  const effort = row.effort === undefined ? '' : String(row.effort)
  const modelSegment = joinSegments([model === '' ? '' : paint(BLUE, shortModel(model)), effort === '' ? '' : paint(MAGENTA, shortEffort(effort))], '')
  const stats = joinSegments([modelSegment, contextSegment(row.tokenCount, ceilingOf(settings, model, row.contextWindowSize ?? 0))], dim('|'))
  const own = row.name !== undefined && row.name !== '' && row.name !== row.type ? row.name : ''
  const who = (row.type === '' ? '' : paint(CYAN, row.type)) + (own === '' ? '' : (row.type === '' ? '' : dim('@')) + own)
  const dir = row.cwd !== '' && row.cwd !== sessionCwd ? dim(row.cwd.split('/').pop() ?? '') : ''
  const age = ageSegment(Math.floor((nowMs - row.startTime) / 1000))
  const fixed = [who, statusSegment(row.status), dir, age, stats].filter(segment => segment !== '')
  const used = fixed.reduce((total, segment) => total + visibleLength(segment), 0)
  const room = row.columns !== undefined && row.columns > 0 ? row.columns - used - 3 * fixed.length : NO_COLUMNS_ROOM
  const words = (row.label ?? row.description).replace(/[\r\n\t]+/g, ' ')
  const what = room <= 1 ? '' : words.length > room ? `${words.slice(0, room - 1)}…` : words

  return joinSegments([stats, who, statusSegment(row.status), dir, age, what], SEGMENT_SEPARATOR)
}

// The autoCompactWindow in the agent file's frontmatter. A project's file wins over the user's, even without a limit.
// Built-in and plugin types have no such file.
const readAgentWindow = async ($: EngineInterface, type: string) => {
  if (!/^[\w-]+$/.test(type)) return undefined
  const projectDir = `${await $.session.cwd()}/.claude`
  const userDir = (await $.env.get('CLAUDE_CONFIG_DIR')) ?? `${await $.env.get('HOME')}/.claude`
  const readUserFile = () => $.fs.read(`${userDir}/agents/${type}.md`).catch(() => '')
  const file = await $.fs.read(`${projectDir}/agents/${type}.md`).catch(readUserFile)
  const frontmatter = file.match(/^---\n([\s\S]*?)\n---/)?.[1] ?? ''

  return wholeNumber(frontmatter.match(/^autoCompactWindow: *(\d+) *$/m)?.[1])
}

export const register: Register = on => {
  on('ui.render', { component: 'AgentRow' }, async ($, e, next) => {
    const settings = ((await $.settings.read({ key: 'modelSettings' })) ?? undefined) as Settings['modelSettings']
    const autoCompactWindow = await $.settings.read({ key: 'autoCompactWindow' })
    const row = e.props as Row
    const agentWindow = await readAgentWindow($, row.type)
    const body = rowBody(row, { modelSettings: settings, autoCompactWindow, agentWindow }, await $.session.cwd(), await $.clock.now())

    return next({ ...e, props: { ...e.props, body } })
  })
}
