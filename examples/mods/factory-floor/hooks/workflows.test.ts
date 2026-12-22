import { describe as group, expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'

import { EMPTY, readManifest, sortWorkflows, workflowLine, workflowTone } from './workflows'
import type { Workflow } from '../types'

// The Workflows view, drawn from the workflow.json in each folder under the factory's workflows/.
const ROOT = '/h/starter'
const WF = `${ROOT}/workflows`
const HARNESS = `${ROOT}/.loop`
const ALPHA = `${ROOT}/.loop/projects/alpha`
const NOW = 1_800_000_000_000
const POLL = 2000

// hooks/fixtures/workflows/, word for word: tests/test_factory_floor.py fails if a fixture and its copy
// here differ, and checks that scripts/workflows.py list prints EXPECTED for them.
const A_LIVE = `{
  "name": "a-live",
  "description": "Sorts the week's orders by supplier and drafts an order sheet for each",
  "owner": "Ana Ruiz, kitchen lead",
  "status": "live",
  "runs": ["chat", "loop", "schedule"],
  "restricted_data": "none"
}`
const B_DRAFT = `{
  "name": "supplier-terms",
  "description": "Checks a supplier's agreement and price list against Juniper Bakery's purchasing rules, and drafts a one-page terms review",
  "owner": "Maya Okafor, operations lead",
  "status": "draft",
  "runs": ["chat", "loop"],
  "trigger": "A new or renewed supplier agreement arrives by email",
  "inputs": "inbox/",
  "output": "out/",
  "standard": "standard/purchasing-rules.md",
  "skill": "skills/check-supplier-terms/SKILL.md",
  "gate": "gates/supplier_terms_gate.py",
  "reviewer": "agents/reviewer.md",
  "template": "templates/terms-review.md",
  "receives": "Maya Okafor, who files the signed agreement and tells the supplier",
  "never": ["signs or accepts anything", "sends anything to a supplier", "changes the agreement or the price list"],
  "restricted_data": "none"
}`
const C_RETIRED = `{
  "name": "c-retired",
  "description": "Drafted the monthly stock count, before the till exported one",
  "owner": "Sam Lee, operations",
  "status": "retired",
  "runs": ["chat"]
}`
const BROKEN = `{not json`
const FIXTURES: [string, string][] = [['a-live', A_LIVE], ['b-draft', B_DRAFT], ['broken', BROKEN], ['c-retired', C_RETIRED]]

// hooks/fixtures/workflows/expected.tsv's lines: what scripts/workflows.py list prints for the fixtures,
// name, owner, status, runs and facets, which the fixtures have none of. It prints broken's problem on stderr instead.
const EXPECTED = [
  'a-live\tAna Ruiz, kitchen lead\tlive\tchat,loop,schedule\t',
  'supplier-terms\tMaya Okafor, operations lead\tdraft\tchat,loop\t',
  'c-retired\tSam Lee, operations\tretired\tchat\t',
]
const tsv = (w: Workflow): string | null => ('reason' in w ? null : [w.name, w.owner, w.status, w.runs.join(','), ''].join('\t'))

const fixtureFiles = () => new Map(FIXTURES.map(([folder, text]): [string, string] => [`${WF}/${folder}/workflow.json`, text]))
const statusText = (title: string) => JSON.stringify({ running: false, tmux: null, queue: [{ number: 30, title }], issues: [] })
const manifest = (over: object) => JSON.stringify({ name: 'weekly-orders', status: 'live', runs: ['chat'], owner: 'Ana Ruiz', description: 'Sorts the orders', ...over })

const PANE = {
  plugin: 'factory-floor',
  surface: 'terminal',
  component: 'Pane',
  requestId: 'factory-floor',
  props: { title: 'Loop', isFocused: true, bodyColumns: 80, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const
const sized = (bodyColumns: number, surface = 'terminal') => ({ ...PANE, surface, props: { ...PANE.props, bodyColumns } }) as unknown as typeof PANE

// What a test changes beyond `files`: paths whose fs.stat says they're a link, folders under workflows/
// with nothing in `files`, and folders under workflows/ that are links.
type Odd = { links?: readonly string[]; bare?: readonly string[]; linkedFolders?: readonly string[] }

// The engine beneath the plugin: a factory whose files are `files`, by path, and an open pane. fs.list
// answers for .loop/projects and workflows/ from those paths. Every read, list, stat, write and run is
// recorded. Nothing touches the disk and nothing runs.
function world(on: On, files: Map<string, string>, odd: Odd = {}) {
  const clock = mock.clock(on, { now: NOW })
  const reads: string[] = []
  const lists: string[] = []
  const stats: string[] = []
  const writes: string[] = []
  const ran: string[][] = []
  const written: string[] = []
  const panes: { id: string; isShown: boolean; isPlaced: boolean }[] = []
  on('session.root', async () => ({ value: ROOT }))
  on('session.id', async () => ({ deny: 'no session id' }))
  on('fs.exists', async (_$, e) => ({ value: e.path === `${ROOT}/scripts/loop.py` || files.has(e.path) }))
  on('fs.read', async (_$, e) => {
    reads.push(e.path)
    const text = files.get(e.path)
    return text === undefined ? { deny: `no ${e.path}` } : { value: text }
  })
  on('fs.stat', async (_$, e) => {
    stats.push(e.path)
    if ((odd.links ?? []).includes(e.path)) return { value: { kind: 'file', size: 1, mtimeMs: 0, isLink: true } }
    if (files.has(e.path)) return { value: { kind: 'file', size: 1, mtimeMs: 0, isLink: false } }
    return { deny: `no ${e.path}` }
  })
  on('fs.list', async (_$, e) => {
    lists.push(e.path)
    const under = (dir: string) => [...new Set([...files.keys()].filter(p => p.startsWith(`${dir}/`)).map(p => p.slice(dir.length + 1).split('/')[0]!))]
    if (e.path === `${ROOT}/.loop/projects`) {
      return { value: under(e.path).map(name => ({ name, kind: 'dir' as const, size: 0, mtimeMs: 0, isLink: false })) } as never
    }
    if (e.path === WF) {
      const names = [...new Set([...under(WF), ...(odd.bare ?? [])])]
      if (!names.length) return { deny: `no ${e.path}` }
      return { value: names.map(name => ({ name, kind: 'dir' as const, size: 0, mtimeMs: 0, isLink: (odd.linkedFolders ?? []).includes(name) })) } as never
    }
    return { deny: `no ${e.path}` }
  })
  on('fs.write', async (_$, e) => {
    writes.push(e.path)
    return { value: undefined }
  })
  on('process.run', async (_$, e) => {
    ran.push([...e.argv])
    return { value: { exitCode: 0, stdout: '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('ui.open', async () => {
    panes.length = 0
    panes.push({ id: 'factory-floor', isShown: true, isPlaced: true })
    return { value: { isPlaced: true } }
  })
  on('ui.close', async () => {
    panes.length = 0
    return { value: undefined }
  })
  on('ui.panes', async () => ({ value: [...panes] }) as never)
  on('ui.toast', async () => ({ value: undefined }))
  on('state.set', async (_$, e, next) => {
    const at = e as unknown as { plugin: string; key: string }
    written.push(`${at.plugin}/${at.key}`)
    return next(e)
  })
  // Closes the pane, so every poll stops itself and the next test can start its own.
  const close = async () => {
    panes.length = 0
    await clock.advance(POLL)
    await drain()
  }
  return { clock, reads, lists, stats, writes, ran, written, panes, close }
}

type Node = { props: Record<string, unknown>; children?: unknown[] }
type Ui = {
  find: (q: { key: string }) => Promise<Node | undefined>
  drawn: () => Promise<unknown>
  press: (q: { key: string }) => Promise<void>
  select: (q: { key: string; value: string }) => Promise<void>
  unmount: () => Promise<void>
}
type Dollar = { command: { run: (i: object) => Promise<unknown> }; ui: { mount: (pane: unknown) => Promise<unknown> } }
const typed = { command: 'factory-floor', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 120 } }

// A few turns of the event loop, for the engine calls a press or a poll makes after it returns.
const drain = async () => {
  for (let i = 0; i < 30; i++) await Promise.resolve()
}
// Opens the pane with /factory-floor and mounts it, on the List.
async function opened($: unknown, pane: unknown = PANE): Promise<Ui> {
  const d = $ as Dollar
  await d.command.run(typed)
  return (await d.ui.mount(pane)) as Ui
}
async function press(ui: Ui, key: string): Promise<void> {
  await ui.press({ key })
  await drain()
}
const json = async (ui: Ui, key: string) => JSON.stringify(await ui.find({ key }))
// The keys of the Workflows view's lines, in the order drawn.
const lineKeys = async (ui: Ui): Promise<string[]> =>
  (JSON.stringify(await ui.find({ key: 'workflows' })).match(/"workflow-[^"]*"|"workflows-empty"/g) ?? []).map(k => k.slice(1, -1))
const underWorkflows = (paths: string[]) => paths.filter(p => p === WF || p.startsWith(`${WF}/`))

group('reading a manifest', () => {
  test("the fixtures give expected.tsv's lines, in its order, and broken can't be shown", () => {
    const sorted = sortWorkflows(FIXTURES.map(([folder, text]) => readManifest(folder, text)))
    expect(sorted.map(tsv).filter(line => line !== null)).toEqual(EXPECTED)
    expect(sorted[3]).toEqual({ folder: 'broken', reason: "isn't valid JSON" })
  })

  test("a file that can't be read, isn't JSON, or isn't an object has a fixed reason that never quotes it", () => {
    expect(readManifest('gone', null)).toEqual({ folder: 'gone', reason: "can't be read" })
    expect(readManifest('bad', '{"name": "steal this')).toEqual({ folder: 'bad', reason: "isn't valid JSON" })
    for (const text of ['[1, 2]', 'null', '"a string"', '42']) {
      expect(readManifest('odd', text)).toEqual({ folder: 'odd', reason: "isn't a JSON object" })
    }
    expect(JSON.stringify(readManifest('broken', BROKEN))).not.toContain('not json')
  })

  test("a name that isn't a string falls back to the folder's name, and any other field that isn't shows blank", () => {
    const w = readManifest('weekly', JSON.stringify({ name: 7, status: ['live'], owner: { who: 'Ana' }, description: null, runs: ['chat', 3, 'loop'] }))
    expect(w).toEqual({ folder: 'weekly', name: 'weekly', status: '', runs: ['chat', 'loop'], owner: '', description: '' })
    expect(readManifest('bare', '{}')).toEqual({ folder: 'bare', name: 'bare', status: '', runs: [], owner: '', description: '' })
  })

  test("control characters are taken out of every string, the folder's name included", () => {
    const w = readManifest('we\u001bekly', JSON.stringify({ name: 'a\u001b[31mb', owner: 'An\u0007a', description: 'x\u009by', status: 'live', runs: ['ch\u0000at'] }))
    expect(w).toEqual({ folder: 'weekly', name: 'a[31mb', status: 'live', runs: ['chat'], owner: 'Ana', description: 'xy' })
  })
})

group('order, tones and width', () => {
  const at = (folder: string, status: string): Workflow => ({ folder, name: folder, status, runs: [], owner: '', description: '' })

  test('live, then draft, then retired, then any other status or none, by name within each, and last what can\'t be shown', () => {
    const sorted = sortWorkflows([
      { folder: 'aa', reason: "isn't valid JSON" },
      at('zz-paused', 'paused'), at('b-retired', 'retired'), at('none', ''), at('d-draft', 'draft'),
      at('c-live', 'live'), at('a-draft', 'draft'), at('a-live', 'live'),
    ])
    expect(sorted.map(w => w.folder)).toEqual(['a-live', 'c-live', 'a-draft', 'd-draft', 'b-retired', 'none', 'zz-paused', 'aa'])
  })

  test('a status named like an object property sorts with the other statuses, not first', () => {
    expect(sortWorkflows([at('x', 'constructor'), at('y', 'retired')]).map(w => w.folder)).toEqual(['y', 'x'])
  })

  test('live is pass, retired quiet, one that can\'t be shown fail, and a draft or any other status plain', () => {
    expect(workflowTone(at('a', 'live'))).toBe('pass')
    expect(workflowTone(at('a', 'retired'))).toBe('quiet')
    expect(workflowTone({ folder: 'a', reason: "can't be read" })).toBe('fail')
    expect(workflowTone(at('a', 'draft'))).toBeNull()
    expect(workflowTone(at('a', 'paused'))).toBeNull()
  })

  test('the description is cut first, then the owner, and the name and status never', () => {
    const w: Workflow = { folder: 'w', name: 'weekly-orders', status: 'live', runs: ['chat'], owner: 'Ana Ruiz', description: 'Sorts the orders' }
    const full = 'weekly-orders  live  chat  Ana Ruiz · Sorts the orders'
    const base = 'weekly-orders  live  chat  Ana Ruiz'
    expect(workflowLine(w)).toBe(full)
    expect(workflowLine(w, full.length)).toBe(full)
    expect(workflowLine(w, full.length - 1)).toBe(`${full.slice(0, full.length - 2)}…`)
    // The description has gone and the owner is whole; one column less and the owner is cut.
    expect(workflowLine(w, base.length + 1)).toBe(`${base}…`)
    expect(workflowLine(w, base.length)).toBe(`${base.slice(0, -1)}…`)
    // Narrower than the name and status, they still show whole.
    expect(workflowLine(w, 5)).toBe('weekly-orders  live…')
  })

  test("one that can't be shown names its folder and the reason", () => {
    expect(workflowLine({ folder: 'broken', reason: "isn't valid JSON" })).toBe("broken  workflow.json isn't valid JSON")
  })
})

group('the Workflows view', () => {
  test('the button comes after Crew, and the view shows live, draft and retired in order with a broken one after', async ($, on) => {
    const files = fixtureFiles()
    files.set(`${HARNESS}/status.json`, statusText('factory job'))
    const { close } = world(on, files)
    const ui = await opened($)
    const actions = await json(ui, 'actions')
    expect(actions.indexOf('"mode-crew"')).toBeGreaterThan(actions.indexOf('"mode-list"'))
    expect(actions.indexOf('"mode-workflows"')).toBeGreaterThan(actions.indexOf('"mode-crew"'))
    expect(actions).toContain('"Workflows"')
    await press(ui, 'mode-workflows')
    expect(await lineKeys(ui)).toEqual(['workflow-a-live', 'workflow-b-draft', 'workflow-c-retired', 'workflow-broken'])
    expect(await json(ui, 'workflow-a-live')).toContain('a-live  live  chat,loop,schedule  Ana Ruiz, kitchen lead · ')
    expect(await json(ui, 'workflow-a-live')).toContain('"color":"green"')
    const draft = await json(ui, 'workflow-b-draft')
    expect(draft).toContain('supplier-terms  draft  chat,loop  Maya Okafor')
    expect(draft).not.toContain('"color"')
    expect(draft).not.toContain('"dimColor"')
    expect(await json(ui, 'workflow-c-retired')).toContain('"dimColor":true')
    const broken = await json(ui, 'workflow-broken')
    expect(broken).toContain("broken  workflow.json isn't valid JSON")
    expect(broken).toContain('"color":"red"')
    expect(broken).not.toContain('not json')
    expect((await ui.find({ key: 'mode-workflows' }))?.props.variant).toBe('primary')
    await ui.unmount()
    await close()
  })

  for (const [why, odd] of [['no workflows/ folder', {}], ['a folder with no workflow.json', { bare: ['empty'] }]] as const) {
    test(`with ${why} the view shows exactly one line, which names the blueprint-workflow skill`, async ($, on) => {
      const { close } = world(on, new Map([[`${HARNESS}/status.json`, statusText('factory job')]]), odd)
      const ui = await opened($)
      await press(ui, 'mode-workflows')
      expect(await lineKeys(ui)).toEqual(['workflows-empty'])
      expect(await json(ui, 'workflows-empty')).toContain(EMPTY)
      expect(EMPTY).toContain('blueprint-workflow')
      await ui.unmount()
      await close()
    })
  }

  test('at 42 columns a long owner and description are cut and the name and status stay whole; VS Code shows the line whole', async ($, on) => {
    const text = manifest({ owner: 'Ana Ruiz, kitchen lead, who signs off every order', description: 'Sorts the week of orders by supplier and drafts a sheet for each' })
    const files = new Map([[`${HARNESS}/status.json`, statusText('factory job')], [`${WF}/weekly/workflow.json`, text]])
    const { close } = world(on, files)
    const ui = await opened($, sized(42))
    await press(ui, 'mode-workflows')
    const cut = workflowLine(readManifest('weekly', text), 42)
    expect(cut.length).toBe(42)
    expect(cut.startsWith('weekly-orders  live  chat  Ana Ruiz')).toBe(true)
    expect(cut.endsWith('…')).toBe(true)
    expect(cut).not.toContain(' · ')
    expect(await json(ui, 'workflow-weekly')).toContain(JSON.stringify(cut))
    await ui.unmount()
    const wide = (await ($ as unknown as Dollar).ui.mount(sized(42, 'vscode'))) as Ui
    await drain()
    expect(await json(wide, 'workflow-weekly')).toContain(JSON.stringify(workflowLine(readManifest('weekly', text))))
    await wide.unmount()
    await close()
  })

  test('a manifest added, changed or removed shows within one two-second read, with no press', async ($, on) => {
    const files = new Map([[`${HARNESS}/status.json`, statusText('factory job')], [`${WF}/a-live/workflow.json`, A_LIVE]])
    const { clock, close } = world(on, files)
    const ui = await opened($)
    await press(ui, 'mode-workflows')
    expect(await lineKeys(ui)).toEqual(['workflow-a-live'])
    files.set(`${WF}/b-draft/workflow.json`, B_DRAFT)
    await clock.advance(POLL)
    await drain()
    expect(await lineKeys(ui)).toEqual(['workflow-a-live', 'workflow-b-draft'])
    files.set(`${WF}/a-live/workflow.json`, A_LIVE.replace('"live"', '"retired"'))
    await clock.advance(POLL)
    await drain()
    expect(await lineKeys(ui)).toEqual(['workflow-b-draft', 'workflow-a-live'])
    expect(await json(ui, 'workflow-a-live')).toContain('"dimColor":true')
    files.delete(`${WF}/b-draft/workflow.json`)
    await clock.advance(POLL)
    await drain()
    expect(await lineKeys(ui)).toEqual(['workflow-a-live'])
    await ui.unmount()
    await close()
  })
})

group('the view buttons', () => {
  // From a project's loop and from All loops: every press switches the view, closes nothing, writes no
  // file, and leaves the List on the loop it had.
  for (const value of ['alpha', '*']) {
    test(`each button switches the view, and none closes the pane, writes a file or changes the pick, from ${value === '*' ? 'All loops' : "a project's loop"}`, async ($, on) => {
      const files = fixtureFiles()
      files.set(`${HARNESS}/status.json`, statusText('factory job'))
      files.set(`${ALPHA}/status.json`, statusText('alpha job'))
      const { writes, written, panes, close } = world(on, files)
      const ui = await opened($)
      await ui.select({ key: 'loop-pick', value })
      await drain()
      expect((await ui.find({ key: 'loop-pick' }))?.props.value).toBe(value)
      writes.length = 0
      for (const mode of ['workflows', 'crew', 'workflows', 'list', 'crew', 'list', 'workflows', 'list']) {
        const before = written.length
        await press(ui, `mode-${mode}`)
        expect(panes.length).toBe(1)
        expect((await ui.find({ key: `mode-${mode}` }))?.props.variant).toBe('primary')
        if (mode === 'workflows') {
          expect(await ui.find({ key: 'workflows' })).toBeDefined()
          expect(written.slice(before)).not.toContain('factory-floor/picked')
        }
        if (mode === 'list') expect((await ui.find({ key: 'loop-pick' }))?.props.value).toBe(value)
      }
      expect(writes).toEqual([])
      await ui.unmount()
      await close()
    })
  }

  test("whichever loop is picked, the view reads the factory's workflows/ and never a project's", async ($, on) => {
    const files = fixtureFiles()
    files.set(`${HARNESS}/status.json`, statusText('factory job'))
    files.set(`${ALPHA}/status.json`, statusText('alpha job'))
    files.set(`${ROOT}/projects/alpha/workflows/theirs/workflow.json`, manifest({ name: 'theirs' }))
    const { clock, reads, lists, stats, close } = world(on, files)
    const ui = await opened($)
    for (const value of ['alpha', '*']) {
      await ui.select({ key: 'loop-pick', value })
      await drain()
      await press(ui, 'mode-workflows')
      await clock.advance(2 * POLL)
      await drain()
      expect(await lineKeys(ui)).toEqual(['workflow-a-live', 'workflow-b-draft', 'workflow-c-retired', 'workflow-broken'])
      await press(ui, 'mode-list')
    }
    expect([...reads, ...lists, ...stats].filter(p => p.includes('/projects/') && p.includes('workflows'))).toEqual([])
    expect(lists.filter(p => p.includes('workflows'))).toEqual(lists.filter(p => p === WF))
    await ui.unmount()
    await close()
  })
})

group('who reads what', () => {
  test("while Workflows is drawn no loop file is read, and while the List or the Crew is, nothing under workflows/ is", async ($, on) => {
    const files = fixtureFiles()
    files.set(`${HARNESS}/status.json`, statusText('factory job'))
    files.set(`${ALPHA}/status.json`, statusText('alpha job'))
    files.set(`${ROOT}/.sanvio/tests/run.json`, '{}')
    const { clock, reads, lists, stats, close } = world(on, files)
    const ui = await opened($)
    const since = (from: { reads: number; lists: number; stats: number }) => [
      ...reads.slice(from.reads), ...lists.slice(from.lists), ...stats.slice(from.stats),
    ]
    const mark = () => ({ reads: reads.length, lists: lists.length, stats: stats.length })

    // The List.
    let at = mark()
    await clock.advance(2 * POLL)
    await drain()
    expect(reads.slice(at.reads)).toContain(`${HARNESS}/status.json`)
    expect(underWorkflows(since(at))).toEqual([])

    // Workflows.
    await press(ui, 'mode-workflows')
    at = mark()
    await clock.advance(3 * POLL)
    await drain()
    expect(reads.slice(at.reads)).toContain(`${WF}/a-live/workflow.json`)
    expect(since(at).filter(p => /status\.json$|\/lock$|\/\.sanvio\/tests|usage\.json$|\/\.loop\/projects$/.test(p))).toEqual([])

    // The Crew, then the List again.
    for (const mode of ['crew', 'list']) {
      await press(ui, `mode-${mode}`)
      at = mark()
      await clock.advance(2 * POLL)
      await drain()
      expect(reads.slice(at.reads)).toContain(`${HARNESS}/status.json`)
      expect(underWorkflows(since(at))).toEqual([])
    }
    await ui.unmount()
    await close()
  })
})

group('untrusted folders', () => {
  test('only workflow.json is looked at or read in a folder, and nothing runs', async ($, on) => {
    const files = fixtureFiles()
    files.set(`${HARNESS}/status.json`, statusText('factory job'))
    files.set(`${WF}/a-live/gates/gate.py`, 'print("ran")')
    files.set(`${WF}/a-live/skills/s/SKILL.md`, '# a skill')
    const { clock, reads, lists, stats, ran, close } = world(on, files)
    const ui = await opened($)
    await press(ui, 'mode-workflows')
    ran.length = 0
    await clock.advance(2 * POLL)
    await drain()
    const touched = underWorkflows([...reads, ...stats])
    expect(touched.length).toBeGreaterThan(0)
    expect(touched.filter(p => !p.endsWith('/workflow.json'))).toEqual([])
    expect(underWorkflows(lists).filter(p => p !== WF)).toEqual([])
    expect(ran).toEqual([])
    await ui.unmount()
    await close()
  })

  test('a workflow.json that is a link, or in a folder that is a link, is never read', async ($, on) => {
    const files = new Map([
      [`${HARNESS}/status.json`, statusText('factory job')],
      [`${WF}/a-live/workflow.json`, A_LIVE],
      [`${WF}/linked/workflow.json`, manifest({ name: 'linked' })],
      [`${WF}/away/workflow.json`, manifest({ name: 'away' })],
    ])
    const { clock, reads, close } = world(on, files, { links: [`${WF}/linked/workflow.json`], linkedFolders: ['away'] })
    const ui = await opened($)
    await press(ui, 'mode-workflows')
    await clock.advance(2 * POLL)
    await drain()
    expect(await lineKeys(ui)).toEqual(['workflow-a-live'])
    expect(reads).not.toContain(`${WF}/linked/workflow.json`)
    expect(reads).not.toContain(`${WF}/away/workflow.json`)
    await ui.unmount()
    await close()
  })
})
