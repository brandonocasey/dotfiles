import { expect, test } from 'claude-code/testing'

type Engine = Parameters<Parameters<typeof test>[1]>[0]
type On = Parameters<Parameters<typeof test>[1]>[1]

const ANSI = /\u001b\[[0-9;]*m/g
const MINUTE_MS = 60_000

const NOW_MS = 1_700_000_000_000
const SESSION_DIR = '/work/main'

// The engine refuses an escape sequence in a tree, so the stand-in row keeps the body it is handed.
let lastBody = ''

type EngineAnswers = {
  settings?: Record<string, unknown>
  agentFiles?: Record<string, string>
  env?: Record<string, string>
}

// Stands in for the engine's row, and for its settings, agent files, clock and session directory.
const engineRow = (on: On, { settings = {}, agentFiles = {}, env = { HOME: '/home/me' } }: EngineAnswers = {}) => {
  on('settings.read', () => ({ value: settings }) as never)
  on('env.get', ($, e) => ({ value: env[(e as { name: string }).name] }) as never)
  on('fs.read', ($, e) => {
    const file = agentFiles[(e as { path: string }).path]
    if (file === undefined) throw new Error('no such file')
    return { value: file } as never
  })
  on('clock.now', () => ({ value: NOW_MS }) as never)
  on('session.cwd', () => ({ value: SESSION_DIR }) as never)
  on('ui.render', ($, e) => {
    lastBody = (e.props as { body?: string }).body ?? ''
    return { type: 'Text', children: [''] }
  })
}

const baseRow = () => ({
  id: 'a1',
  type: 'reviewer',
  status: 'running',
  model: 'claude-sonnet-5-5',
  effort: 'high',
  contextWindowSize: 1000000,
  tokenCount: 250000,
  startTime: NOW_MS - 2 * MINUTE_MS - 5000,
  cwd: SESSION_DIR,
  label: 'Reviewing diff',
  description: 'Review',
})

const drawn = async ($: Engine, props: object) => {
  lastBody = ''
  await $.ui.render({ component: 'AgentRow', surface: 'terminal', props } as never)

  return lastBody
}

test('draws model, effort, context share, agent, age and label', async ($, on) => {
  engineRow(on)

  const text = await drawn($, baseRow())

  expect(text.replace(ANSI, '')).toBe('S5.5h|1M:25.0% · reviewer · 2m · Reviewing diff')
  expect(text).toContain('\u001b[34mS5.5\u001b[0m\u001b[35mh\u001b[0m')
  expect(text).toContain('\u001b[32m25.0%')
})

test('colours the share yellow from 65% and red from 80%', async ($, on) => {
  engineRow(on)
  const row = baseRow()

  expect(await drawn($, { ...row, tokenCount: 650000 })).toContain('\u001b[33m65.0%')
  expect(await drawn($, { ...row, tokenCount: 800000 })).toContain('\u001b[31m80.0%')
})

test('measures against the compaction point and labels it only when it is not the usual one', async ($, on) => {
  engineRow(on, { settings: { autoCompactWindow: 200000, modelSettings: { 'claude-sonnet-5-5': { autoCompactWindow: 400000 } } } })
  const row = baseRow()

  // 400k window -> compacts at 367k; 183.5k of it is 50.0%. A 200k window (the usual one) would be unlabelled.
  expect((await drawn($, { ...row, tokenCount: 183500 })).replace(ANSI, '')).toContain('S5.5h|367k:50.0%')
  expect((await drawn($, { ...row, model: 'claude-opus-5-5', tokenCount: 83500 })).replace(ANSI, '')).toContain('O5.5h|50.0%')
})

test('lets the model window cap the compaction window', async ($, on) => {
  engineRow(on, { settings: { autoCompactWindow: 500000 } })

  // The model's 200k window is below 500k, so compaction is at 167k.
  const text = await drawn($, { ...(baseRow()), contextWindowSize: 200000, tokenCount: 83500 })

  expect(text.replace(ANSI, '')).toContain('S5.5h|167k:50.0%')
})

test('measures against the limit of the agent file when it is the lower one', async ($, on) => {
  const file = (size: number) => `---\nname: worker\nautoCompactWindow: ${size}\n---\nautoCompactWindow: 100000\n`
  const agentFiles = {
    '/home/me/.claude/agents/worker.md': file(250000),
    '/home/me/.claude/agents/higher.md': file(900000),
    '/home/me/.claude/agents/plain.md': '---\nname: plain\n---\nautoCompactWindow: 100000\n',
  }
  engineRow(on, { settings: { autoCompactWindow: 400000 }, agentFiles })
  const text = async (type: string, tokenCount: number) => (await drawn($, { ...baseRow(), type, tokenCount })).replace(ANSI, '')

  // 250k compacts at 217k, 400k at 367k.
  expect(await text('worker', 108500)).toContain('S5.5h|217k:50.0%')
  expect(await text('higher', 183500)).toContain('S5.5h|50.0%')
  expect(await text('plain', 183500)).toContain('S5.5h|50.0%')
  expect(await text('Explore', 183500)).toContain('S5.5h|50.0%')
})

test('reads the agent file from the configured Claude folder', async ($, on) => {
  const agentFiles = { '/work/claude/agents/worker.md': '---\nautoCompactWindow: 250000\n---\n' }
  engineRow(on, { settings: { autoCompactWindow: 400000 }, agentFiles, env: { HOME: '/home/me', CLAUDE_CONFIG_DIR: '/work/claude' } })

  const text = await drawn($, { ...baseRow(), type: 'worker', tokenCount: 108500 })

  expect(text.replace(ANSI, '')).toContain('S5.5h|217k:50.0%')
})

test('takes the agent file of the project over the one of the user', async ($, on) => {
  const limited = (size: number) => `---\nautoCompactWindow: ${size}\n---\n`
  const agentFiles = {
    '/home/me/.claude/agents/worker.md': limited(250000),
    '/work/main/.claude/agents/worker.md': limited(200000),
    '/home/me/.claude/agents/unlimited.md': limited(250000),
    '/work/main/.claude/agents/unlimited.md': '---\nname: unlimited\n---\n',
  }
  engineRow(on, { settings: { autoCompactWindow: 400000 }, agentFiles })
  const text = async (type: string, tokenCount: number) => (await drawn($, { ...baseRow(), type, tokenCount })).replace(ANSI, '')

  // 200k compacts at 167k, 400k at 367k.
  expect(await text('worker', 83500)).toContain('S5.5h|167k:50.0%')
  expect(await text('unlimited', 183500)).toContain('S5.5h|50.0%')
})

test('shows state, working directory and name, and hides nothing for a missing model', async ($, on) => {
  engineRow(on)
  const row = baseRow()

  const finished = await drawn($, { ...row, status: 'completed', cwd: '/work/fix-auth', name: 'fix-auth', model: undefined, effort: undefined, tokenCount: 0 })
  const failed = await drawn($, { ...row, status: 'failed' })
  const idle = await drawn($, { ...row, status: 'idle' })

  expect(finished.replace(ANSI, '')).toBe('reviewer@fix-auth · done · fix-auth · 2m · Reviewing diff')
  expect(failed).toContain('\u001b[31mfailed')
  expect(idle.replace(ANSI, '')).toContain('reviewer · idle · 2m')
})

test('cuts the label to the row width and falls back to the description', async ($, on) => {
  engineRow(on)
  const row = baseRow()
  // Fixed parts are 8 + 2 + 14 = 24 characters plus 3 for each of the 3 separators; 43 columns leave 10 for the label.
  const columns = 43

  const cut = (await drawn($, { ...row, label: 'x'.repeat(100), columns })).replace(ANSI, '')
  const none = (await drawn($, { ...row, columns: 20 })).replace(ANSI, '')

  expect(cut.endsWith(` · ${'x'.repeat(9)}…`)).toBe(true)
  expect(none).toBe('S5.5h|1M:25.0% · reviewer · 2m')
  expect((await drawn($, { ...row, label: undefined })).replace(ANSI, '')).toContain('Review')
})
