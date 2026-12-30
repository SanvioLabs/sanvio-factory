// What scripts/loop.py writes to .loop/status.json. Every field is optional here: an older or
// half-written file still draws, with what it has.
// waiting_on: the open issues it depends on, while the loop waits for them to close.
export type QueueItem = { number: number; title: string; waiting_on?: number[] }

export type Row = {
  number: number
  title: string
  step: string
  state: string
  round: number
  max_rounds?: number
  tests: string | null
  review: string | null
  pr: string | null
  note: string
  // When this run of the issue began, in local time. An older loop.py doesn't write it. usage.json
  // stamps each entry with it, as run_started.
  started?: string
  updated?: string
  // Totals over every run of the issue. A loop.py older than #179 doesn't write them.
  tokens?: number
  cost_usd?: number
  // The model the issue's latest agent run used. A loop.py older than #257 doesn't write it.
  model?: string
  // The issue's tmux window, issue-N, while it's open.
  window?: string
  // Whole seconds spent on each step in the current run, by step name. There only when the loop that
  // wrote the row records it.
  step_seconds?: Record<string, number>
  // When the current step began, as loop.py writes it, or null once the row has left working. There
  // only when the loop that wrote the row records it.
  step_started?: string | null
  // An issue that improves a metric: its value at the base and at best, the tries finished and kept, and
  // the most it may take. round is then the try under way. Unset for any other issue, and for one whose
  // best or max_tries isn't a number.
  metric?: { name: string; base: number; best: number; tries: number; kept: number; max_tries: number }
}

export type Status = {
  running: boolean
  updated: string | null
  // The tmux session a running loop is in, when it was started in one.
  tmux: string | null
  // When the running loop started, in UTC with its offset. An older loop.py doesn't write it.
  started?: string | null
  queue: QueueItem[]
  issues: Row[]
}

// What the pane draws from: the status file, plus whether the lock and a stop request are there.
export type Seen = {
  root: string
  // The project under .loop/projects/ this loop belongs to. Unset for the factory's own.
  project?: string
  status: Status | null
  // A lock whose process is alive: the loop is running.
  isLocked: boolean
  // A lock left by a process that's gone: the last run was killed. The next run replaces it.
  isStaleLock: boolean
  isStopping: boolean
  // The loop's watch.command is there: loop.py wrote it, on macOS inside tmux, for the Watch it button.
  // Always false for another machine's loop: its watch file opens nothing here.
  hasWatchFile: boolean
  // Another machine's loop, read over SSH: the machine's label in .sanvio/factory-floor/machines.json, and
  // its place in that file's list, which the picker's value carries. Both unset for this machine's loops.
  // root is then the factory's path on that machine.
  machine?: string
  machineIndex?: number
}

// One test suite run, from the file scripts/run_tests.py keeps in .sanvio/tests/, with the file's name,
// less .json, as its id. Times are ISO 8601 with their offset. total is null until the suite has loaded.
// exit_code and ended are there once the run has ended; 130 is a run stopped with Ctrl-C.
export type TestRun = {
  id: string
  state: 'running' | 'passed' | 'failed'
  worktree: string
  branch: string
  started: string
  updated: string | null
  ended: string | null
  total: number | null
  ran: number
  failed: number
  skipped: number
  exit_code: number | null
}

// Which tab the pane shows, and the first job of its list in view. Null until the person picks a tab.
export type Tab = 'queue' | 'active' | 'finished'
export type View = { tab: Tab; start: number }

// Which view the pane draws: the List of tabs, the Crew's lanes, or the factory's workflows.
export type Mode = 'list' | 'crew' | 'workflows'

// One folder under the factory's workflows/, as the Workflows view draws it, from that folder's
// workflow.json alone. folder is the folder's name. A manifest that can't be read, isn't JSON or isn't a
// JSON object is a row with a reason and nothing else: reason is fixed text, never the parser's message,
// which could quote the file. Otherwise every field is a string from the manifest, or blank when it's
// missing or isn't one, and name falls back to the folder's name. runs is the strings the manifest's
// runs lists, in its order, as scripts/workflows.py list keeps them: chat, loop or schedule, any of them.
export type Workflow =
  | { folder: string; reason: "can't be read" | "isn't valid JSON" | "isn't a JSON object" }
  | { folder: string; name: string; status: string; runs: string[]; owner: string; description: string }

declare module 'claude-code' {
  interface PluginState {
    // seen: the loop on screen, the factory's look under All loops. loops: every loop's last look, the
    // factory first. picked: the loop to show, a project's name, '' for the factory, or ssh:<i>/<project>
    // for another machine's loop (ssh:<i>/ for its factory's), or * for All loops, null until the pane has
    // opened on one. focus: the
    // project last read from this session's .sanvio/project/<id>, or null, so a read can see it change.
    // mode: the view the person picked. The crew- keys are the Crew view's own, as loop-crew keeps them:
    // crew-shown the loop it shows, by the picker's value, * for All loops, crew-seen that loop's last
    // look, crew-loops every loop its picker
    // lists, crew-focus the focus as it last read it. Both views look at a loop the same way, as a Seen.
    // The Crew view shares launch with the List.
    'factory-floor': {
      launch: string | null; seen: Seen | null; view: View | null; loops: Seen[] | null; picked: string | null; focus: string | null
      mode: Mode
      'crew-shown': string; 'crew-seen': Seen | null; 'crew-loops': Seen[] | null; 'crew-focus': string | null
    }
  }
}

// Each station's tokens and cost in the current run, from usage.json. Null: no entry reported one.
// The stations are crew-logic.ts's Station, written out: this contract has to stand alone.
export type CrewSpend = Record<'discover' | 'shape' | 'test' | 'build' | 'validate' | 'scale', { tokens: number | null; cost: number | null }>
