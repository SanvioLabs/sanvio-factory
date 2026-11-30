import type { EngineInterface, RenderElement, RenderInput } from 'claude-code'

import { PANE } from './crew'
import { COLORS, clip, single } from './logic'
import type { Tone } from './logic'
import { scrubbed } from './remote'
import type { Workflow } from '../types'

// The Workflows view: each folder under the factory's workflows/, from its workflow.json alone, as
// `python3 scripts/workflows.py list` lists them. register.tsx draws it when the person presses Workflows.
//
// It reads workflow.json files and nothing else in a workflow's folder, and runs nothing: not
// scripts/workflows.py, not a workflow's gate, skill or any file it names. A workflow can be copied in
// from another repo (#812), so its folder is untrusted: a folder or a workflow.json that is a link isn't
// read, since it could point outside workflows/, and every string drawn has its control characters taken out.

// The folder of workflows under the harness root, and the one file read in each. Only the factory's own:
// a project's workflows/ isn't read, whichever loop the picker has.
export const WORKFLOWS_DIR = 'workflows'
export const MANIFEST = 'workflow.json'
// The List's rate.
const POLL_MS = 2000
// A poll that hasn't settled after this many polls were turned away, 16 seconds, is given up on (#759).
const GIVE_UP_POLLS = 8

export const EMPTY = 'No workflows are set up. The blueprint-workflow skill starts one.'

// The statuses the view sorts first, in their order. Any other, or none, comes after them.
const STATUSES = ['live', 'draft', 'retired']

const isString = (v: unknown): v is string => typeof v === 'string'
const text = (v: unknown): string => (isString(v) ? v : '')

// A string with its control characters taken out, by the same rule remote.ts's scrubbed uses for what
// another machine sends.
function plain(s: string): string {
  const clean = scrubbed(JSON.stringify(s))
  const back: unknown = clean === null ? '' : JSON.parse(clean)
  return isString(back) ? back : ''
}

// One workflow from its folder's name and its workflow.json's text, null when it couldn't be read. The
// reason a manifest isn't shown is fixed text: the parser's message could quote the file. Every string
// has its control characters taken out before anything draws it.
export function readManifest(folder: string, raw: string | null): Workflow {
  const name = plain(folder)
  if (raw === null) return { folder: name, reason: "can't be read" }
  const clean = scrubbed(raw)
  if (clean === null) return { folder: name, reason: "isn't valid JSON" }
  const parsed: unknown = JSON.parse(clean)
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return { folder: name, reason: "isn't a JSON object" }
  const m = parsed as Record<string, unknown>
  return {
    folder: name,
    name: isString(m.name) && m.name.trim() ? m.name : name,
    status: text(m.status),
    runs: Array.isArray(m.runs) ? m.runs.filter(isString) : [],
    owner: text(m.owner),
    description: text(m.description),
  }
}

// Where a workflow sorts: live, draft, retired, any other status, then one that can't be shown.
function rank(w: Workflow): number {
  if ('reason' in w) return STATUSES.length + 1
  const at = STATUSES.indexOf(w.status)
  return at === -1 ? STATUSES.length : at
}

const nameOf = (w: Workflow): string => ('reason' in w ? w.folder : w.name)

// Live, then draft, then retired, then any other status, by name within each, and last any manifest
// that can't be shown, by its folder's name.
export function sortWorkflows(workflows: Workflow[]): Workflow[] {
  return [...workflows].sort((a, b) => rank(a) - rank(b) || nameOf(a).localeCompare(nameOf(b)) || a.folder.localeCompare(b.folder))
}

// How a workflow's line draws: live green, retired dim, one that can't be shown red, and a draft, or any
// other status, plain.
export function workflowTone(w: Workflow): Tone | null {
  if ('reason' in w) return 'fail'
  if (w.status === 'live') return 'pass'
  if (w.status === 'retired') return 'quiet'
  return null
}

// One workflow's line, `name  status  runs  owner · description`, cut from the right to `width`: the
// description goes first, then the owner, then the runs. The name and the status are never cut, so a
// pane narrower than they are draws them whole. One that can't be shown is `folder  workflow.json <reason>`.
export function workflowLine(w: Workflow, width = Infinity): string {
  const head = 'reason' in w ? w.folder : [w.name, w.status].filter(Boolean).join('  ')
  const line = 'reason' in w
    ? `${head}  ${MANIFEST} ${w.reason}`
    : [head, w.runs.join(','), w.owner].filter(Boolean).join('  ') + (w.description ? ` · ${w.description}` : '')
  if (line.length <= width) return line
  // clip leaves room for its ellipsis, so the head needs one column more than it takes.
  return clip(line, Math.max(width, head.length + 1))
}

// Every workflow under the root's workflows/, sorted. Each folder's workflow.json is looked at first, and
// read only when it's a file and not a link; a folder that is a link, a hidden one, or one with no
// workflow.json is left out. Nothing else in a folder is listed, looked at or read.
export async function readWorkflows($: EngineInterface, root: string): Promise<Workflow[]> {
  const dir = `${root}/${WORKFLOWS_DIR}`
  const entries = await $.fs.list(dir).catch(() => [])
  const found = await Promise.all(
    entries
      .filter(e => e.kind === 'dir' && !e.isLink && !e.name.startsWith('.') && !e.name.includes('/'))
      .map(async e => {
        const path = `${dir}/${e.name}/${MANIFEST}`
        const stat = await $.fs.stat(path).catch(() => null)
        if (!stat || stat.kind !== 'file' || stat.isLink) return null
        return readManifest(e.name, await $.fs.read(path).catch(() => null))
      }),
  )
  return sortWorkflows(found.filter((w): w is Workflow => w !== null))
}

// What the view last read and drew, or null before its first read since it was drawn. Not an atom: a
// write would redraw the pane, and the poll redraws only when the rows change.
let rows: Workflow[] | null = null
let stopPolling: (() => void) | null = null
// Bumped each time the view stops, so a read that was under way then stores nothing.
let stops = 0

// Read every POLL_MS while this view is drawn, and redraw only when the rows differ from what's drawn.
// Behind another pane it reads nothing; the first poll once it's shown reads and draws what changed.
function startPolling($: EngineInterface, root: string): void {
  if (stopPolling) return
  const poll = single(async () => {
    const pane = (await $.ui.panes()).find(p => p.id === PANE)
    if (!pane) return stopWorkflows()
    if (!pane.isShown) return
    const at = stops
    const fresh = await readWorkflows($, root)
    if (at !== stops || JSON.stringify(fresh) === JSON.stringify(rows)) return
    rows = fresh
    $.ui.invalidate('ui.render')
  }, GIVE_UP_POLLS)
  const timer = $.clock.every(POLL_MS, () => {
    void poll().catch(() => {})
  })
  stopPolling = () => timer.cancel()
}

// Stop the poll and forget what was read, so nothing under workflows/ is read while another view is
// drawn or the pane is closed. The next drawing of this view reads again.
export function stopWorkflows(): void {
  stopPolling?.()
  stopPolling = null
  rows = null
  stops++
}

// The pane's drawing in the Workflows view: register.tsx's view buttons, a rule, then a line a workflow.
// `root` is the factory's root, as the List finds it, or null when there is none. The terminal cuts each
// line to the pane; Claude Desktop and VS Code wrap, so there a line shows whole.
export async function renderWorkflows($: EngineInterface, e: RenderInput<'Pane'>, modes: RenderElement[], root: string | null) {
  const { Box, Text } = $.ui.resolve(e)
  if (root) startPolling($, root)
  if (rows === null) {
    const at = stops
    const fresh = root ? await readWorkflows($, root) : []
    if (at === stops) rows = fresh
  }
  const shown = rows ?? []
  const columns = Math.max(10, e.props.bodyColumns)
  const wraps = e.surface === 'desktop' || e.surface === 'vscode'
  return (
    <Box flexDirection="column">
      <Box key="actions" flexDirection="row" flexWrap="wrap" columnGap={1}>
        {modes}
      </Box>
      <Text dimColor>{'─'.repeat(columns)}</Text>
      <Box key="workflows" flexDirection="column">
        {shown.length === 0 ? (
          <Box key="workflows-empty">
            <Text dimColor>{EMPTY}</Text>
          </Box>
        ) : (
          // Each line is a keyed Box, since a drawn Text keeps no key to find it by.
          shown.map(w => {
            const tone = workflowTone(w)
            return (
              <Box key={`workflow-${w.folder}`}>
                <Text {...(tone ? COLORS[tone] : {})}>{workflowLine(w, wraps ? Infinity : columns)}</Text>
              </Box>
            )
          })
        )}
      </Box>
    </Box>
  )
}
