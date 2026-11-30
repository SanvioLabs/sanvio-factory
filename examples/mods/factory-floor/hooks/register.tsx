import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import { ALL, COLORS, PAGE,PROJECTS_DIR, TABS, TITLE, pulseDue, single, allActive, allHeader, changes, clip, clock, describe, dot, downOption, findRoot, firstTab, focusFile, focusName, header, isPulsing, lists, lockPid, loopButtonLabel, loopCounts, loopDir, loopOptions, loopValue, openingLoop, page, parseStatus, projectName, projectNames, sameSeen, waitingOn } from './logic'
import { issueButtons, loopButtons } from './buttons'
import type { Down, Lists, Tagged } from './logic'
import { PANE, crewShown, openCrew, renderCrew, stopCrew } from './crew'
import { renderWorkflows, stopWorkflows } from './workflows'
import { MIN_COLUMNS } from './crew-logic'
import { pollRemote, remoteNow, resetRemote } from './remote'
import { TESTS_DIR, parseRun, runDot, runEnded, runFiles, runLine, runRows, runTitle, runsShown } from './runs'
import type { Mode, Row, Seen, Tab, TestRun, View } from '../types'

// Not /loop: that's Claude Code's own command for running a prompt on a schedule. It sits beside /factory-dashboard.
const COMMAND = 'factory-floor'
// The retired mods' commands, kept until a later release. Each opens this pane in the view that mod
// showed, never closes it, and says the new name.
const ALIASES = [
  { name: 'loop-pane', view: 'list', description: 'Now /factory-floor: opens the loop pane in the List view' },
  { name: 'loop-crew', view: 'crew', description: 'Now /factory-floor: opens the loop pane in the Crew view' },
] as const
const aliasToast = (name: string) => `/${name} is now /${COMMAND}. The old name goes in a later release.`
const POLL_MS = 2000
// The pulse's half beat. The pane redraws this often only while a job's dot is pulsing.
const TICK_MS = 500
// A List tick that hasn't settled after this many ticks were turned away, 15 seconds, is given up on (#759).
const GIVE_UP_TICKS = 30

const launchAtom = atom({ plugin: 'factory-floor', key: 'launch' } as const, null)
const seenAtom = atom({ plugin: 'factory-floor', key: 'seen' } as const, null)
const viewAtom = atom({ plugin: 'factory-floor', key: 'view' } as const, null)
const loopsAtom = atom({ plugin: 'factory-floor', key: 'loops' } as const, null)
const pickedAtom = atom({ plugin: 'factory-floor', key: 'picked' } as const, null)
// The project in focus as last read from this session's file, or null, so a read can tell it changed.
const focusAtom = atom({ plugin: 'factory-floor', key: 'focus' } as const, null)
// The view the person picked with the List, Crew and Workflows buttons. Each /factory-floor opens on the List.
const modeAtom = atom({ plugin: 'factory-floor', key: 'mode' } as const, 'list')
// The view the pane last drew. Only that view's poll runs and asks for redraws: the other's values
// wait until it's drawn again. Not an atom: a write would redraw the pane.
let drawnView: Mode | null = null
// The surface that last drew the List: a webview surface takes the pulse's and the clock's redraws at most
// once a second (pulseDue, #759). Not an atom, like drawnView.
let drawnSurface: string | null = null
// A pick saving the focus: how many saves are under way, and a count bumped as each starts and ends.
// Between a save's write and its read back, the file says what the pane already shows, and a read
// landing there mustn't take it for a change.
let saving = 0
let saves = 0
// What the last read found of other machines beside their loops: those that are down, and the lines
// saying which machines.json skips. Not an atom, like drawnView: refresh compares it and asks for the redraw.
let remoteShown: { down: Down[]; refusals: string[] } = { down: [], refusals: [] }
// The test suite runs the last read found in .sanvio/tests/, or null before the first read since the pane
// opened or the List was last drawn, so that read raises no notice. Not an atom, like remoteShown.
let runsSeen: TestRun[] | null = null
// A change in the runs that a read found while the pane was behind another, which the first read once it's
// shown draws (#759).
let runsMissed = false
// The loops the last read told about in its notices, so a read behind another pane still raises them, and
// raises none twice, while the loops on screen wait for the pane to be shown. Null after a reload or once
// the Crew was drawn, when the loops on screen are what's compared. Not an atom, like runsSeen.
let toldLoops: Seen[] | null = null

// A working job's dot, on alternate ticks. Bright and dim rather than on and off: a dot that vanishes
// every other frame reads as a redraw glitch.
const PULSE = { bright: { color: 'cyan', bold: true }, dim: { color: 'cyan', dimColor: true } } as const
let beat = true

// A job's rows: its title, when it started, where it is, two for the last round's results, and its
// pull request.
const JOB_ROWS = 6

// The rows around the list: the header's two, the buttons, the rule, the loop picker, the tabs, and the
// lines above and below it.
const AROUND_LIST = 8

// How many jobs fit the pane's height, and never fewer than PAGE. The finite check is for Infinity, which
// would otherwise pass the minimum, and for a height that isn't there. A line saying machines.json skips a
// machine takes a row of its own, and so does each of the `extra` lines, the machines down under All loops.
function jobsInView(bodyRows?: number, extra = 0): number {
  const fits = Math.floor(((bodyRows ?? NaN) - AROUND_LIST - remoteShown.refusals.length - extra) / (JOB_ROWS + 1))
  return Number.isFinite(fits) && fits >= PAGE ? fits : PAGE
}

// How many items a tab shows at once. Queue's are a line each, so it fits as many as that many jobs' rows hold.
const pageSize = (tab: Tab, bodyRows?: number, extra = 0): number =>
  tab === 'queue' ? jobsInView(bodyRows, extra) * (JOB_ROWS + 1) : jobsInView(bodyRows, extra)

// One job as the List draws it: its row, the loop it's from, and under All loops that loop's tag.
type Job = { seen: Seen; row: Row; tag: string | null }

// What the List has to show. For one loop, its three tabs. Under All loops, only an Active tab, holding
// every loop's active issues with their tags, and a row for each machine that's down, its `extra`.
// The Tests section's rows under the list count among them too, `tests` of them.
type InView = { l: Lists; all: Tagged[] | null; extra: number }
function inView(picked: string | null, seen: Seen | null, loops: Seen[], now: number, tests = 0): InView {
  if (picked !== ALL) return { l: lists(seen?.status ?? null, now), all: null, extra: tests }
  const all = allActive(loops)
  return { l: { queue: [], active: all.map(t => t.row), finished: [] }, all, extra: remoteShown.down.length + tests }
}

const EMPTY: Record<Tab, string> = {
  queue: 'Nothing waiting. Label an issue loop-ready to queue it.',
  active: 'Nothing being worked on.',
  finished: 'Nothing finished in the last 24 hours.',
}

let stopPolling: (() => void) | null = null

// The tab in view and its first job, kept inside the list. Before the person picks, the busiest tab.
// Under All loops it's always Active, the only tab there.
function current(view: View | null, shown: InView, bodyRows?: number): View {
  const { l, all, extra } = shown
  const tab = all ? 'active' : view?.tab ?? firstTab(l)
  return { tab, start: page(l[tab], view?.tab ? view.start : 0, pageSize(tab, bodyRows, extra)).start }
}

// Move the tab's list by `by`: jobs on Active and Finished, lines on Queue. Says whether it moved: at
// either end it doesn't.
async function move($: EngineInterface, by: number, bodyRows?: number): Promise<boolean> {
  const seen = await read($, seenAtom)
  const tests = runRows(runsShown(runsSeen ?? [], await clockNow($)))
  const shown = inView(await read($, pickedAtom), seen, (await read($, loopsAtom)) ?? [], Date.now(), tests)
  const { l, extra } = shown
  const now = current(await read($, viewAtom), shown, bodyRows)
  const next = page(l[now.tab], now.start + by, pageSize(now.tab, bodyRows, extra)).start
  if (next === now.start) return false
  await update($, viewAtom, () => ({ tab: now.tab, start: next }))
  return true
}

// The folder saved at session.start first, then the session's root: a /clear starts a new session
// without a session.start, so the saved folder can be missing or the last session's.
async function rootOf($: EngineInterface): Promise<string | null> {
  const exists = (path: string) => $.fs.exists(path)
  const launch = await read($, launchAtom)
  return (launch && (await findRoot(launch, exists))) || findRoot(await $.session.root(), exists)
}

// This session's focus file, the one /project and the GitHub line use, or null when the id is refused
// or can't name one. The id is asked for each time.
async function sessionFile($: EngineInterface, root: string): Promise<string | null> {
  return focusFile(root, await $.session.id().catch(() => null))
}

// The project in focus: a real folder directly under projects/ that this session's file names. A file,
// a link, a missing folder, or any failure means none. Never cached.
async function readFocus($: EngineInterface, root: string): Promise<string | null> {
  try {
    const file = await sessionFile($, root)
    if (!file) return null
    const name = focusName(await $.fs.read(file))
    if (!name) return null
    const stat = await $.fs.stat(`${root}/projects/${name}`).catch(() => null)
    return stat !== null && stat.kind === 'dir' && !stat.isLink ? name : null
  } catch {
    return null
  }
}

// Writes this session's focus file. False, with nothing written, when the id or the write fails.
async function saveFocus($: EngineInterface, root: string, text: string): Promise<boolean> {
  const file = await sessionFile($, root)
  if (!file) return false
  return $.fs.write(file, text).then(() => true, () => false)
}

// Whether the process named in the lock is alive. A killed run leaves its lock behind.
async function lockHolderAlive($: EngineInterface, root: string, project?: string): Promise<boolean | null> {
  const text = await $.fs.read(`${root}/${loopDir(project)}/lock`).catch(() => null)
  if (text === null) return null
  const pid = lockPid(text)
  if (pid === null) return true
  const ran = await $.process.run(['kill', '-0', String(pid)]).catch(() => null)
  // kill -0 also fails on another user's process; count only "no such process" as gone.
  return !ran || ran.exitCode === 0 || !/no such process/i.test(ran.stderr)
}

// One look at one loop's files. It only reads: the loop is the only writer.
async function look($: EngineInterface, root: string, project?: string): Promise<Seen> {
  const dir = `${root}/${loopDir(project)}`
  const text = await $.fs.read(`${dir}/status.json`).catch(() => null)
  const alive = await lockHolderAlive($, root, project)
  return {
    root,
    ...(project ? { project } : {}),
    status: parseStatus(text),
    isLocked: alive === true,
    isStaleLock: alive === false,
    isStopping: await $.fs.exists(`${dir}/STOP`),
    hasWatchFile: await $.fs.exists(`${dir}/watch.command`),
  }
}

// The test suite runs in .sanvio/tests/: the newest files only, each one that parses. Read only, like look.
async function readRuns($: EngineInterface, root: string): Promise<TestRun[]> {
  const dir = `${root}/${TESTS_DIR}`
  const entries = await $.fs.list(dir).catch(() => [])
  const runs = await Promise.all(
    runFiles(entries).map(async name => parseRun(name.slice(0, -'.json'.length), await $.fs.read(`${dir}/${name}`).catch(() => null))),
  )
  return runs.filter((r): r is TestRun => r !== null)
}

// Look at every loop and show the picked one. Each loop is compared with its own last look: against
// the one on screen, every switch would look like a change, and a loop off screen would never tell.
// Other machines' loops come after this one's, as their last background read left them: nothing here
// waits on ssh. Behind another pane it reads and raises its notices, and writes nothing, since any write
// would redraw the pane; the first read once it's shown writes what changed (#759).
async function refresh($: EngineInterface, isShown = true): Promise<void> {
  const root = await rootOf($)
  if (!root) return
  const entries = await $.fs.list(`${root}/${PROJECTS_DIR}`).catch(() => [])
  const names = await projectNames(entries, name => $.fs.exists(`${root}/${loopDir(name)}/status.json`))
  const factory = await look($, root)
  const remote = remoteNow()
  // A run that has ended since the last read says so whichever loop is on screen.
  const runs = await readRuns($, root)
  const isNewRuns = runsSeen === null || JSON.stringify(runs) !== JSON.stringify(runsSeen)
  for (const line of runEnded(runsSeen, runs)) $.ui.toast(line)
  runsSeen = runs
  const loops = [factory, ...(await Promise.all(names.map(name => look($, root, name)))), ...remote.loops]
  const extras = { down: remote.down, refusals: remote.refusals }
  const was = (await read($, loopsAtom)) ?? []
  const told = toldLoops ?? was
  for (const loop of loops) {
    const last = told.find(l => loopValue(l) === loopValue(loop))
    for (const line of changes(last?.status ?? null, loop.status, loop.project, loop.machine)) $.ui.toast(line)
  }
  toldLoops = loops
  if (!isShown) {
    runsMissed ||= isNewRuns
    return
  }
  const sameRuns = !isNewRuns && !runsMissed
  runsMissed = false
  const before = await read($, seenAtom)
  const stored = await read($, pickedAtom)
  let picked = stored
  // Once a loop is on screen, a change in the session's focus moves the pane: to the project now in
  // focus when it has a loop listed, to the factory when the focus is cleared. A focus on a project
  // with no loop listed is remembered and moves nothing, so the loop appearing later doesn't either.
  // A read that overlaps a pick's save is left alone: the save sets the remembered focus itself. The
  // focus names a folder here, so it moves the pane only to this machine's loops.
  if (picked !== null) {
    const at = saves
    const focus = await readFocus($, root)
    const known = await read($, focusAtom)
    if (saving === 0 && at === saves && focus !== known) {
      await update($, focusAtom, () => focus)
      if (focus === null) picked = ''
      else if (loops.some(l => l.machineIndex === undefined && l.project === focus)) picked = focus
    }
  }
  // No pick yet is an opening, on the focus read as the pane opened. A pick whose project has gone, or
  // whose machine has stopped answering, falls back to the factory. All loops holds while there are two
  // loops or more, and falls back to the factory with fewer; seen is then the factory's look, which only
  // stands in for a loop on screen.
  const isAll = picked === ALL && loops.length > 1
  const shown = isAll
    ? factory
    : (picked === null ? openingLoop(loops, await read($, focusAtom)) : loops.find(l => loopValue(l) === picked)) ?? factory
  const pick = isAll ? ALL : loopValue(shown)
  if (stored !== pick) await update($, pickedAtom, () => pick)
  const sameExtras = JSON.stringify(extras) === JSON.stringify(remoteShown)
  const leftAll = stored === ALL && pick !== ALL
  if (!leftAll && sameSeen(before, shown) && JSON.stringify(was) === JSON.stringify(loops) && sameExtras && sameRuns) return
  remoteShown = extras
  // Another loop opens on its busiest tab, as it does when pressed, and All loops on its Active tab.
  if ((stored === ALL ? ALL : before ? loopValue(before) : '') !== pick) await update($, viewAtom, () => null)
  await update($, loopsAtom, () => loops)
  await update($, seenAtom, () => shown)
  if (drawnView !== 'crew' && drawnView !== 'workflows') $.ui.invalidate('ui.render')
}

// The engine's time, which the remote reads and the Tests section keep theirs by, for how long ago a machine that's down last
// answered. The wall clock when the engine's can't be read.
async function clockNow($: EngineInterface): Promise<number> {
  try {
    return await $.clock.now()
  } catch {
    return Date.now()
  }
}

// Show another loop, from its last look, on its busiest tab, or every loop at once on All loops' Active
// tab. The pick holds until the pane is closed and opened again, which picks again, or the session's
// focus changes.
async function show($: EngineInterface, loop: Seen | typeof ALL): Promise<void> {
  await update($, pickedAtom, () => (loop === ALL ? ALL : loopValue(loop)))
  if (loop !== ALL) await update($, seenAtom, () => loop)
  await update($, viewAtom, () => null)
  // All loops names no folder, nor does another machine's loop, so picking either leaves the focus as it is.
  if (loop === ALL || loop.machineIndex !== undefined) return
  // Then the pick becomes the session's focus, after the switch so a failed or slow write never holds
  // it up. A project whose name isn't one projectName passes as it stands is never written: ` acme`
  // would be read back as acme, another project.
  const name = loop.project
  const parsed = name ? projectName(name) : null
  const text = !name ? '' : parsed && 'name' in parsed && parsed.name === name ? `${name}\n` : null
  if (text === null) return
  saving++
  saves++
  try {
    const root = await rootOf($)
    if (!root || !(await saveFocus($, root, text))) return
    // What the file now means, not the name picked: a loop with no projects/<name> folder means none.
    const focus = await readFocus($, root)
    await update($, focusAtom, () => focus)
  } catch {
    // The pane has already switched; a focus that can't be saved leaves the remembered one alone.
  } finally {
    saving--
    saves++
  }
}

// Poll only while the pane is up, so a session that never opens it reads nothing.
function startPolling($: EngineInterface): void {
  if (stopPolling) return
  // every() hands back a timer, not a function: calling it threw, so the poll outlived the pane.
  // It ticks at the pulse's pace and reads the loop's files on every POLL_MS / TICK_MS-th tick.
  let ticks = 0
  // The tick the pulse or the clock last redrew on, and whether the last tick found the pane behind another.
  let pulsedAt: number | null = null
  let wasHidden = false
  // One tick's work at a time: a tick that fires while the last is still reading does nothing (#759).
  const tick = single(async () => {
    const pane = (await $.ui.panes()).find(p => p.id === PANE)
    if (!pane) {
      stopPolling?.()
      stopPolling = null
      resetRemote()
      remoteShown = { down: [], refusals: [] }
      runsSeen = null
      return
    }
    const at = ticks++
    // A pane just shown again reads at once, so what changed behind the other pane is drawn now.
    const isRead = at % (POLL_MS / TICK_MS) === 0 || (pane.isShown && wasHidden)
    wasHidden = !pane.isShown
    if (isRead) {
      // Other machines are read only from here, at most every 30 seconds each, in the background.
      const root = await rootOf($)
      if (root) await pollRemote($, root).catch(() => {})
      await refresh($, pane.isShown)
    }
    // The dot and the running clock move between reads, so redraw for them while a job is on. The
    // header's uptime moves too, so a live loop redraws at least at every read. Under All loops, any
    // loop's job counts.
    const seen = await read($, seenAtom)
    const drawn = (await read($, pickedAtom)) === ALL ? ((await read($, loopsAtom)) ?? []) : seen ? [seen] : []
    // A test run's dot pulses and its clock moves too, and a run that stops writing turns red at a read.
    const runNow = runsSeen?.some(r => r.state === 'running') ? await clockNow($) : 0
    const isRunPulsing = !!runsSeen?.some(r => runDot(r, runNow).isPulsing)
    const hasRunning = !!runsSeen?.some(r => r.state === 'running')
    const wants = drawn.some(isPulsing) || isRunPulsing || (isRead && (hasRunning || drawn.some(l => l.isLocked)))
    if (drawnView === 'crew' || drawnView === 'workflows' || !wants) return
    // Behind another pane, or sooner than its surface takes them, the pulse and the clock wait.
    if (!pulseDue(drawnSurface, pane.isShown, pulsedAt, at)) return
    pulsedAt = at
    // The beat turns with each redraw, not each tick, so a dot redrawn once a second still pulses.
    beat = !beat
    $.ui.invalidate('ui.render')
  }, GIVE_UP_TICKS)
  const timer = $.clock.every(TICK_MS, () => {
    void tick().catch(() => {})
  })
  stopPolling = () => timer.cancel()
}

// While the Crew is drawn the List reads nothing: its tick looks for the pane twice a second.
// The runs are read again from the List's next read, as if for the first time, so a run that ended while
// the Crew was drawn raises no notice.
function stopList(): void {
  stopPolling?.()
  stopPolling = null
  runsSeen = null
  runsMissed = false
  toldLoops = null
}

// The Crew button: the loop the List has on screen, or All loops, in the Crew's lanes. The Crew reads it
// before the view changes, so its reads ask for no redraws of their own; the change of mode draws it.
async function toCrew($: EngineInterface): Promise<void> {
  if (drawnView === 'crew') return
  stopWorkflows()
  const seen = await read($, seenAtom)
  await openCrew($, (await read($, pickedAtom)) === ALL ? ALL : seen ? loopValue(seen) : '')
  await update($, modeAtom, () => 'crew')
}

// The List button: the loop the Crew has on screen, in the List, without writing the session's focus.
// The focus as it stands is kept, so the List's next read doesn't move it off that loop. From the
// Workflows view it's the loop the List last had, as the List left it. No view button closes the pane.
async function toList($: EngineInterface): Promise<void> {
  const mode = await read($, modeAtom)
  if (drawnView === 'list' && mode === 'list') return
  // Before the List reads, so nothing under workflows/ is read once the List is up.
  stopWorkflows()
  if (mode !== 'workflows') {
    const shown = await crewShown($)
    await update($, pickedAtom, () => shown)
  }
  const root = await rootOf($)
  if (root) {
    const focus = await readFocus($, root)
    await update($, focusAtom, () => focus)
  }
  stopCrew()
  await update($, modeAtom, () => 'list')
  await $.ui.open({ id: PANE, title: TITLE })
  await refresh($)
  startPolling($)
}

// The Workflows button: the factory's workflows, in the pane already open. The List's and the Crew's
// reads stop first, so neither reads a loop's files while it's drawn. From the Crew, the List's pick
// becomes the loop the Crew had on screen, as the List button would make it, so List shows that loop
// next. It writes no focus and closes nothing.
async function toWorkflows($: EngineInterface): Promise<void> {
  const mode = await read($, modeAtom)
  if (drawnView === 'workflows' && mode === 'workflows') return
  if (mode === 'crew') {
    const shown = await crewShown($)
    if (shown !== (await read($, pickedAtom))) await update($, pickedAtom, () => shown)
  }
  stopList()
  stopCrew()
  await update($, modeAtom, () => 'workflows')
}

const CANT_OPEN = "The loop pane couldn't open. .loop/loop.log has the same story: tail -f .loop/loop.log"

// Open the pane on the List, whether or not it's up: /factory-floor's open and the aliases'. Opening
// picks again: the project in focus when it has a loop, else the first loop running, else the factory.
// The focus read here is remembered, so it isn't a change, and opening writes nothing. It opens on the
// List, also after the × closed the pane in the Crew view.
async function openPane($: EngineInterface): Promise<{ text: string; isOpen: boolean }> {
  try {
    const root = await rootOf($)
    if (!root) return { text: `No scripts/loop.py at or above ${await $.session.root()}, so there is no loop to show.`, isOpen: false }
    stopCrew()
    stopWorkflows()
    drawnView = null
    // Other machines are read again from the poll's first read, as if for the first time.
    resetRemote()
    remoteShown = { down: [], refusals: [] }
    runsSeen = null
    await update($, modeAtom, () => 'list')
    await update($, pickedAtom, () => null)
    const focus = await readFocus($, root)
    await update($, focusAtom, () => focus)
    await refresh($)
    const opened = await $.ui.open({ id: PANE, title: TITLE })
    // A poll still up, as one whose tick never settled leaves it, starts again rather than being kept (#759).
    stopPolling?.()
    stopPolling = null
    startPolling($)
    return { text: opened.isPlaced ? 'Loop pane opened.' : 'Loop pane opened. Widen the terminal to see it.', isOpen: true }
  } catch {
    return { text: CANT_OPEN, isOpen: false }
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    // A reload fires session.start again; the directory the session started in is the first one.
    await update($, launchAtom, prev => prev ?? e.cwd)
    await $.command.register({
      name: COMMAND,
      description: "Open or close a pane showing the loop: what's waiting, what each issue is on, and its pull request",
    })
    // Each alias on its own: one refused, say while the old mod is still on, leaves the other and
    // /factory-floor working.
    for (const alias of ALIASES) {
      try {
        await $.command.register({ name: alias.name, description: alias.description })
      } catch {
        // The old name stays with whatever holds it.
      }
    }
    // A pane left open across a reload keeps updating.
    if ((await $.ui.panes()).some(pane => pane.id === PANE)) startPolling($)
    return next(e)
  })

  on('command.run', { command: COMMAND }, async $ => {
    try {
      // A pane in view closes, before the root is looked for: one whose root has gone still closes. One
      // behind another or not placed isn't in view, so it opens. The poll stops itself once it's gone.
      if ((await $.ui.panes()).some(pane => pane.id === PANE && pane.isShown)) {
        try {
          await $.ui.close({ id: PANE })
          // Closed in any view, it opens on the List next time.
          stopCrew()
          stopWorkflows()
          drawnView = null
          await update($, modeAtom, () => 'list')
          return { text: 'Loop pane closed.' }
        } catch {
          return { text: "The loop pane couldn't close. The × in its corner closes it." }
        }
      }
    } catch {
      return { text: CANT_OPEN }
    }
    return { text: (await openPane($)).text }
  })

  // An alias opens, never closes: someone typing the old name wants the pane. /loop-crew then moves the
  // List's loop into the Crew, as the Crew button does.
  for (const alias of ALIASES) {
    on('command.run', { command: alias.name }, async $ => {
      const opened = await openPane($)
      if (opened.isOpen && alias.view === 'crew') await toCrew($).catch(() => {})
      try {
        await $.ui.toast(aliasToast(alias.name))
      } catch {
        // A notice that can't show leaves the pane as it opened.
      }
      return { text: opened.text }
    })
  }

  // The wheel and scroll keys move the tab's list, under a header that stays put. At either end of the
  // list, or with nothing to move, the pane scrolls as usual.
  on('ui.scroll', { component: 'Pane', requestId: PANE }, async ($, e, next) => {
    // The Crew's lanes and the Workflows view have no list to move: the pane scrolls as usual.
    if (drawnView === 'crew' || drawnView === 'workflows') return next(e)
    const moved = e.by !== 0 && (await move($, Math.sign(e.by), e.bodyRows).catch(() => false))
    return moved ? {} : next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Button, Text } = $.ui.resolve(e)
    // The Crew view, when picked and there's room. A terminal under MIN_COLUMNS has no room for its
    // board, so the List stands in until it's widened, and the mode stays Crew so widening brings it
    // back. The other surfaces draw the board at any width.
    const mode = await read($, modeAtom)
    const isCrew = mode === 'crew' && (e.surface !== 'terminal' || e.props.bodyColumns >= MIN_COLUMNS)
    // The Workflows view draws at any width: the 42 columns are the Crew's board's.
    const isWorkflows = mode === 'workflows'
    const isList = !isCrew && !isWorkflows
    const modeButtons = [
      <Button
        key="mode-list"
        label="List"
        variant={isList ? 'primary' : undefined}
        dimColor={!isList}
        onPress={() => toList($)}
      />,
      <Button
        key="mode-crew"
        label="Crew"
        variant={isCrew ? 'primary' : undefined}
        dimColor={!isCrew}
        onPress={() => toCrew($)}
      />,
      <Button
        key="mode-workflows"
        label="Workflows"
        variant={isWorkflows ? 'primary' : undefined}
        dimColor={!isWorkflows}
        onPress={() => toWorkflows($)}
      />,
    ]
    if (isWorkflows) {
      drawnView = 'workflows'
      stopList()
      stopCrew()
      // The factory's root, as the List finds it, whichever loop the picker has.
      return renderWorkflows($, e, modeButtons, await rootOf($))
    }
    stopWorkflows()
    if (isCrew) {
      drawnView = 'crew'
      stopList()
      return renderCrew($, e, modeButtons)
    }
    drawnView = 'list'
    drawnSurface = e.surface
    stopCrew()
    // Standing in for the Crew on a narrow terminal, the List reads the loop itself.
    if (mode === 'crew') startPolling($)
    // The mobile app draws no Select, so there the loops stay as buttons however many there are.
    const Select = e.surface === 'mobile' ? null : $.ui.resolve(e).Select
    const seen = await read($, seenAtom)
    const loops = (await read($, loopsAtom)) ?? []
    const width = Math.max(10, e.props.bodyColumns)
    const bodyRows = e.props.scroll?.bodyRows
    // A job's lines sit under its title, past the dot.
    const inner = width - 2
    const now = Date.now()
    // Claude Desktop and VS Code wrap text, so there a long line shows whole instead of being cut.
    const wraps = e.surface === 'desktop' || e.surface === 'vscode'
    const fit = (s: string, n: number) => (wraps ? s : clip(s, n))

    if (!seen) return <Text dimColor>Looking for the loop…</Text>

    // Under All loops: every loop's Active issues, with no buttons of one loop's own.
    const picked = await read($, pickedAtom)
    const isAll = picked === ALL
    const top = isAll ? allHeader(loops, width) : header(seen, now, width)
    // The state's dot is its first character, drawn on its own so it can pulse with the jobs' dots.
    const state = (
      <Box flexDirection="row">
        <Text {...(top.isPulsing ? PULSE[beat ? 'bright' : 'dim'] : COLORS[top.right.tone])}>{top.right.text.slice(0, 1)}</Text>
        <Text {...COLORS[top.right.tone]}>{top.right.text.slice(1)}</Text>
      </Box>
    )
    // The Tests section, on the engine's clock, which is what the runs' liveness is read against.
    const runNow = await clockNow($)
    const runs = runsShown(runsSeen ?? [], runNow)
    const shownNow = inView(picked, seen, loops, now, runRows(runs))
    const { l, all, extra } = shownNow
    const view = current(await read($, viewAtom), shownNow, bodyRows)
    const queue = page(l.queue, view.start, pageSize('queue', bodyRows, extra))
    const tabRows: Row[] = view.tab === 'queue' ? [] : l[view.tab]
    const tabJobs: Job[] = all ?? tabRows.map(row => ({ seen, row, tag: null }))
    const jobs = view.tab === 'queue' ? null : page(tabJobs, view.start, pageSize(view.tab, bodyRows, extra))
    const { above, below } = jobs ?? queue
    const isEmpty = (jobs ?? queue).shown.length === 0

    // On the terminal every job takes the same rows, and every tab's list takes as many jobs' worth as
    // fit the pane, so nothing below it moves as jobs scroll by, gain a result or the tab changes. Desktop
    // and VS Code wrap instead, so a job takes the rows its text needs, and Queue holds only three lines open.
    // Under All loops each job is drawn from its own loop's look, its title starts with that loop's tag, and
    // its keys carry the loop's value, so two loops' #12 are two jobs. The tag comes first, so a narrow pane
    // cuts the title, never what tells them apart.
    const job = ({ seen: loop, row, tag }: Job) => {
      const key = tag === null ? `${row.number}` : `${loopValue(loop)}#${row.number}`
      const { head: state, detail } = describe(row, loop.isLocked)
      const mark = dot(row, loop.isLocked)
      const time = clock(row, loop.isLocked, now)
      const stateText = fit(state.text, inner)
      const buttons = issueButtons($, Button, loop, row, fit('Open pull request', inner), tag === null ? '' : `${loopValue(loop)}#`)
      const title = `#${row.number} ${row.title}`
      // Every job has a dot, in the same column, so a title never moves as its job starts or ends.
      return (
        <Box key={`issue-${key}`} flexDirection="column" marginTop={1} height={wraps ? undefined : JOB_ROWS}>
          <Box flexDirection="row" columnGap={1}>
            <Text {...(mark.isPulsing ? PULSE[beat ? 'bright' : 'dim'] : COLORS[mark.tone])}>●</Text>
            <Text bold>{fit(tag === null ? title : `${tag}  ${title}`, inner)}</Text>
          </Box>
          <Box flexDirection="column" marginLeft={2}>
            {/* Blank for a job from a loop.py that writes no start, so every job takes the same rows. */}
            <Box key={`clock-${key}`}>
              <Text dimColor>{time ? fit(time, inner) : ' '}</Text>
            </Box>
            <Text {...COLORS[state.tone]}>{stateText}</Text>
            <Box key={`detail-${key}`} height={wraps ? undefined : 2} overflow={wraps ? undefined : 'hidden'}>
              <Text dimColor>{detail ? fit(detail, inner * 2) : ' '}</Text>
            </Box>
            {buttons.elements.length ? (
              <Box flexDirection="row" columnGap={1}>
                {buttons.elements}
              </Box>
            ) : (
              <Text> </Text>
            )}
          </Box>
        </Box>
      )
    }
    const gap = (n: number, rows: number) =>
      Array.from({ length: n }, (_, i) => <Box key={`gap-${i}`} marginTop={rows > 1 ? 1 : 0} height={rows} />)
    const shownCount = (jobs ?? queue).shown.length
    const held = wraps && !jobs ? PAGE : pageSize(view.tab, bodyRows, extra)
    const counts = loopCounts(loops)
    // A machine that's down is an option too, so the picker shows with one loop here and one machine down.
    const { down, refusals } = remoteShown
    const shownValue = isAll ? ALL : loopValue(seen)
    const picks = !!Select && loops.length + down.length > 1
    // How long ago a machine that's down answered, for its option and, under All loops, its line.
    const downNow = down.length && (picks || isAll) ? await clockNow($) : 0
    const options = picks ? loopOptions(loops, down, downNow) : []

    return (
      <Box flexDirection="column">
        {/* Two rows whatever the state, so nothing under the header moves when it wraps. */}
        {/* The layout pushes the state to the right edge, not padding: Claude Desktop's font needn't be monospace. */}
        <Box key="header" flexDirection="row" justifyContent="space-between">
          <Text bold>{top.left}</Text>
          {!top.wraps && state}
        </Box>
        {top.wraps ? state : <Text> </Text>}
        {/* The buttons' row, with the view buttons first, stays whether or not the loop runs in tmux, so */}
        {/* the tabs don't move as the loop starts or stops. It's the view buttons' row in the List, so */}
        {/* the List takes no row more than before. */}
        <Box key="actions" flexDirection="row" flexWrap="wrap" columnGap={1}>
          {modeButtons}
          {/* Watch it and Copy attach command are one loop's, so All loops has neither. */}
          {isAll ? null : loopButtons($, Button, seen).elements}
        </Box>
        <Text dimColor>{'─'.repeat(width)}</Text>
        {Select && picks ? (
          <Box key="loop-picker" flexDirection="row" columnGap={1}>
            <Select
              key="loop-pick"
              options={options}
              value={shownValue}
              onSelect={value => {
                if (value === ALL) return show($, ALL)
                // A machine that's down names no loop, so picking it does nothing.
                const loop = loops.find(l => loopValue(l) === value)
                return loop && show($, loop)
              }}
            />
            {counts && <Text dimColor>{counts}</Text>}
          </Box>
        ) : (
          loops.length > 1 && (
            <Box key="loops" flexDirection="row" flexWrap="wrap" columnGap={1}>
              {/* All loops first, as the dropdown has it. */}
              {[
                <Button
                  key="loop-all"
                  label="All loops"
                  variant={shownValue === ALL ? 'primary' : undefined}
                  dimColor={shownValue !== ALL}
                  onPress={() => show($, ALL)}
                />,
                ...loops.map(loop => (
                  <Button
                    key={loop.machineIndex !== undefined ? `loop-${loopValue(loop)}` : loop.project ? `loop-${loop.project}` : 'loop'}
                    label={loopButtonLabel(loop)}
                    variant={loopValue(loop) === shownValue ? 'primary' : undefined}
                    dimColor={loopValue(loop) !== shownValue}
                    onPress={() => show($, loop)}
                  />
                )),
              ]}
            </Box>
          )
        )}
        {/* Each machine machines.json skips, and why, under the picker. */}
        {refusals.map((line, i) => (
          <Text key={`refusal-${i}`} dimColor>
            {fit(line, width)}
          </Text>
        ))}
        {/* Under All loops, each machine that's down adds no jobs, and a line says so and when it last answered. */}
        {isAll &&
          down.map(d => (
            <Text key={`down-${d.index}`} dimColor>
              {fit(downOption(d, downNow).label, width)}
            </Text>
          ))}
        {/* All loops has only its Active tab: Queue and Finished are one loop's. */}
        <Box flexDirection="row" flexWrap="wrap" columnGap={1}>
          {TABS.filter(({ tab }) => !isAll || tab === 'active').map(({ tab, label }) => (
            <Button
              key={`tab-${tab}`}
              label={`${label} ${l[tab].length}`}
              variant={tab === view.tab ? 'primary' : undefined}
              dimColor={tab !== view.tab}
              onPress={() => update($, viewAtom, () => ({ tab, start: 0 }))}
            />
          ))}
        </Box>
        {/* The lines above and below the list are always there, so it doesn't jump as it scrolls. */}
        {above > 0 ? (
          <Button key="up" plain label={`▲ ${above} more`} dimColor onPress={() => move($, -1, bodyRows)} />
        ) : (
          <Text> </Text>
        )}
        {isEmpty && (
          <Box marginTop={jobs ? 1 : 0} height={jobs ? JOB_ROWS : 1} overflow="hidden">
            <Text dimColor>{clip(EMPTY[view.tab], width)}</Text>
          </Box>
        )}
        {jobs
          ? jobs.shown.map(job)
          : queue.shown.map(q => {
              // The title gives way to what it waits on, down to a short stub.
              const note = waitingOn(q)
              const tag = note ? ` · ${note}` : ''
              const full = `#${q.number} ${q.title}`
              const title = wraps ? full : clip(full, Math.max(width - tag.length, Math.min(width, 16)))
              return (
                <Box key={`queue-${q.number}`} flexDirection="row">
                  <Text>{title}</Text>
                  {tag ? <Text dimColor>{fit(tag, width - title.length)}</Text> : null}
                </Box>
              )
            })}
        {gap(Math.max(0, held - shownCount - (isEmpty ? 1 : 0)), jobs ? JOB_ROWS : 1)}
        {below > 0 ? (
          <Button key="down" plain label={`▼ ${below} more`} dimColor onPress={() => move($, 1, bodyRows)} />
        ) : (
          <Text> </Text>
        )}
        {/* Each test suite run scripts/run_tests.py has recorded, under the list, whichever loop is picked. */}
        {runs.length > 0 && (
          <Box key="tests" flexDirection="column" marginTop={1}>
            <Text bold>Tests</Text>
            {runs.map(run => {
              const mark = runDot(run, runNow)
              const line = runLine(run, runNow)
              return (
                <Box key={`test-${run.id}`} flexDirection="column">
                  <Box flexDirection="row" columnGap={1}>
                    <Text {...(mark.isPulsing ? PULSE[beat ? 'bright' : 'dim'] : COLORS[mark.tone])}>●</Text>
                    <Text bold>{fit(runTitle(run), inner)}</Text>
                  </Box>
                  <Box key={`test-line-${run.id}`} marginLeft={2}>
                    <Text {...COLORS[line.tone]}>{fit(line.text, inner)}</Text>
                  </Box>
                </Box>
              )
            })}
          </Box>
        )}
      </Box>
    )
  })
}
