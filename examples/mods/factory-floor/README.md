# Factory floor

[`scripts/loop.py`](../../../scripts/loop.py) works without you, which also means you can't see it
work. This mod opens a pane beside the conversation that shows it.

The pane has three views. **List** shows the loop as a list. **Crew** shows a
lane for each issue being worked on, with a figure working at its step.
**Workflows** shows each workflow in the factory's
[`workflows/`](../../../workflows/). The three buttons at the top of the pane
switch between them. The pane is titled **Factory floor** in all three.

It replaces the `loop-pane` and `loop-crew` mods, which are gone. Until a later
release their commands still work here: `/loop-pane` opens this pane in the
List view and `/loop-crew` opens it in the Crew view. Each one says the new
name in a notice, and neither closes the pane.

The list looks like this:

```
starter                                ● Running 2 · up 1h 04m

[ List ] [ Crew ] [ Workflows ] [ Watch it ] [ Copy attach command ]
────────────────────────────────────────────────────────────────────
[ Queue 1 ] [ Active 2 ] [ Finished 4 ]

● #14 Gate: an empty Role cell passes
  started 14:22 · running 6m 12s · 840k tokens · ~$3.40 · opus-5-5
  build, round 2 of 5
  tests failed (1), review FIX

  [ Watch ]

● #15 Proposal: stamp the phase
  started 14:27 · running 1m 03s · 95k tokens · ~$0.41 · sonnet-5-5
  shape


  [ Watch ]
```

The top line names the repo, and on the right whether the loop is running, how
many jobs it's on and how long it has been up. In a narrow pane the state drops
to the second line; the header always takes two, so nothing under it moves.
While the loop is on a job, the dot before **Running** pulses with the jobs' dots.

The dot beside a job the loop is on pulses, bright then dim, about once a
second in the terminal, and about once every two seconds in VS Code and Claude
Desktop, and the clock beside it counts up. If the loop dies mid-step, the dot
stops and turns red with the row. A job that has ended keeps a still dot in its
result's colour, green for a pull request and red for a block, and says how
long it took. A job started by a loop.py older than this one has no clock.

After the time come the job's tokens and, beside them, its cost, totalled over
every run of the issue. The cost is Claude Code's estimate at API prices, not a
bill. A job with no tokens recorded, or from a loop.py older than #179, shows
neither.

Last comes the model the job's latest step ran on, with `claude-` dropped, so
`claude-opus-5-5` reads `opus-5-5`; any other model, an ollama one say, shows
whole. A job with no model recorded, or from a loop.py older than #257, shows
the line as before. In a narrow pane the end of the line is the part that's
cut, so the model goes first, then the usage.

An issue on the **Queue** tab that depends on one still open says so:

```
#16 Gate: check the fee total · waiting on #14, #15
```

Pick **Finished** and it lists the last day's jobs, as many as fit the pane's
height and at least three:

```
▲ 1 more
● #1 Gate: a fee row with 0 hours passes
  started 09:10 · took 18m 03s · 1.2M tokens · ~$3.40 · opus-5-5
  pull request open
  tests passed, review PASS
  [ Open pull request ]

● #9 README: link the loop section
  started 08:02 · took 1h 04m
  blocked
  tests passed, review FIX. still failing after 5 rounds, see .loop/issue-9/

● #7 Gate: a blank fee cell passes
  started 07:41 · took 12m 40s
  pull request open
  tests passed, review PASS
  [ Open pull request ]
```

It's a Claude Code mod, so it works in Claude Code only: in its terminal, in
VS Code and in Claude Desktop. Codex and Kiro don't have mods.

## Open it

It's on by default. A copy that doesn't have it on yet adds `"factory-floor@sanvio-factory": true`
to `enabledPlugins` in the factory's [`.claude/settings.json`](../../../.claude/settings.json). Or load it for one
session with `claude --plugin-dir examples/mods/factory-floor`.

Then type `/factory-floor`. It's not `/loop`, because that's Claude Code's own
command for running a prompt on a schedule.

In fullscreen, from 110 columns, the pane docks beside the conversation.
Narrower, it sits above the prompt. While it's showing, the `×` in its corner
or `/factory-floor` closes it.

Switched on and still no `/factory-floor`? Install it from inside a session, at
the root:

```
/plugin marketplace add ./
/plugin install factory-floor@sanvio-factory
```

A change to what the mod does raises `version` in its [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json), because `/plugin update` keeps an installed copy whose version hasn't changed, and CI checks this on every pull request with [`scripts/check_mod_versions.py`](../../../scripts/check_mod_versions.py).

On a machine that already knew this marketplace from another copy of this
factory, the first session in a new copy can miss it: Claude Code installs
the enabled mods before it re-reads the marketplace. The second session has
it.

## Reading it

| Line | Shows |
|---|---|
| The header | The loop's name on the left: the project's, or the factory's folder. On the right, **Running** while a live loop holds its lock and works a job (**Running 2** for two), **Idle** in dim green while it holds the lock with nothing to work, **Stopping after this step** after `loop.py stop`, **Not running** otherwise, with how long a live loop has been up. Red when the last run was killed: its lock is still there but its process isn't, and the next run replaces it. A loop.py older than this one writes no start, so no uptime |
| **Copy attach command** | While a loop started in tmux is running, copies the command that opens its session. `loop-control` starts the loop that way when tmux is installed |
| **Watch it** | On a Mac, opens a new Terminal window attached to that session, read-only: you see the loop work and can't type into it. Close the window and the loop keeps running. If the window can't open, it copies the read-only attach command instead. It shows only while the loop runs in tmux on macOS |
| The loop picker | Above the tabs when there's more than one loop. In the terminal, VS Code and Claude Desktop it's a dropdown: the factory's own loop and each project with a `.loop/projects/<name>/status.json`, the loops working a job first, and beside it a line counting the loops running a job and the live loops with ready issues waiting, the one on screen included (`● 2 running · 3 queued`). Pick one to show that loop, on its busiest tab. A loop working a job shows `● ` before its name and how many jobs it's on after it, one included: `● app (1)`, `● app (2)`. A loop on no job, or with no live lock, shows its name alone. A project that has never run isn't listed. It can list other machines' loops too: see [Other machines](#other-machines). With more than one loop, its first option is **All loops**, every loop's working issues on one Active tab: see [All loops](#all-loops). The mobile app draws no dropdown, so it shows a button for each loop instead, the factory's then the projects' by name, and pressing one shows that loop |
| **Queue** | Ready issues the loop will take next, lowest first. One that depends on an open issue says **waiting on** and which |
| **Active** | Issues being worked: what each is on, named as `.loop/loop.log` names the step (shape, test, build, validate, scale), with the round. An issue that improves a metric shows its try and the best value so far instead: `build, try 3 of 30, best 8`. The try is the one under way, so it's one more than the tries finished. One left part way by a run that stopped shows where it was left. In tmux, **Watch** opens a read-only Terminal window on that issue's own `issue-N` window, or copies its attach command when it can't. tmux has one current window per session, so it also switches any other window attached to the session, **Watch it**'s included |
| **Finished** | Issues that reached an end in the last 24 hours: a pull request, blocked, stopped, skipped or, for a metric run that kept no try, no gain. Older ones drop off; `.loop/status.json` still has them |
| Under an issue | The last round's test and review results, and why it was blocked |
| **Open pull request** | Opens the issue's pull request in the browser. It copies the link instead when the link isn't an `https://` link or no browser opens |

Each tab shows its count. The pane opens on **Active** when something is
being worked, else **Queue**, else **Finished**, and stays on the tab you pick.
The lists fill the pane's height, with at least three jobs on **Active** and
**Finished** and at least 21 issues on **Queue**, in the same rows on the terminal, so
nothing moves as you change tabs.
Scroll over the pane, or press the **▲ more** and **▼ more** lines, to move
through the rest, a job at a time on a job list and a line at a time on
**Queue**; the header and the tabs stay put.

`/factory-floor` opens on the session's project in focus, the one `/project <name>`
sets, when that project has a loop listed. Otherwise it opens on the first loop
running, the factory's before any project's, else on the factory's. While it's open
it follows a change of focus: within two seconds it moves to the project now in
focus, or to the factory's loop when `/project off` clears it. A focus on a project
with no loop listed leaves the pane where it is, even once that loop appears.
Otherwise the loop you're on stays, even when another one starts, until you pick
another, the focus changes, or you close and reopen the pane. If a project's
folder goes while you're on it, the pane falls back to the factory's loop.

A pick in the pane sets the focus too: picking a project puts it in focus,
picking the factory's loop clears it. Opening the pane never changes the focus. The
focus is shared with the GitHub line only in a session started at the factory
root: the pane keeps it under the folder holding [`scripts/loop.py`](../../../scripts/loop.py), the GitHub
line under the folder the session started in.

While the pane is open, an issue that reaches an end in any loop, on screen or
not, also pops up a short notice, so you hear about it without reading the pane.
A project's starts with its name (`app: #14 has a pull request`), the factory's
with `Loop:`.

## Tests

Under the list, whichever loop is picked, All loops included, a **Tests**
section shows each test suite run that [`scripts/run_tests.py`](../../../scripts/run_tests.py) has recorded.
A run started with `python3 -m unittest` directly records nothing, so it
doesn't show.

```
Tests
● m657 · loop/issue-647
  started 12:46 · running 11m 52s · 1204 of 3005 · 0 failed
● i681 · i681
  started 11:02 · 3005 passed in 16m 36s
● p655
  started Nov 19 17:40 · 2 failed of 3005
```

Each run's title is its worktree's folder and its branch, with no branch on a
detached head. Runs still going come first, newest first, with a pulsing dot
and a clock, then the three that ended most recently: green for a pass, red
for failures. A run stopped with Ctrl-C shows **stopped at** how far it got. A
run whose file hasn't been written for a minute has died, since the runner
writes at least every 10 seconds, so it shows red and **stopped**. With no runs
recorded there's no section. On the terminal its rows come out of the list's,
so fewer jobs fit.

When a run the pane saw running ends, a notice says so: `Tests on m657: 3005
passed`, `Tests on m657: 2 failed` or `Tests on m657: stopped`. Only while the
List is drawn: the Crew view reads no runs, so a run that ends then says
nothing, and nor does one that dies without ending.

## Crew view

Press **Crew** and the same pane shows the loop on screen as lanes: one for
each issue being worked, the steps left to right, each step's time and spend
under it. **List** goes back to the list, on the loop the Crew had on screen.
No view button closes the pane, writes the session's focus or changes the
loop.

A lane's figure runs to its step's station when the step changes and works
there. The stations and the words are the loop's own step names, as
`.loop/loop.log` writes them, so a lane at `build, round 2` matches the log's
`BUILD round 2`:

| Station | Step | The figure | The work beside it | The words |
|---|---|---|---|---|
| `discover` | No step yet (the loop logs `DISCOVER` as it picks the issue), or any other step | Standing | Three dots taking turns | `discover`, or the step lowercased |
| `shape` | `SHAPE` | Holding a pen | Two lines being ruled | `shape` |
| `test` | `TEST` | Raising and lowering a pen | Four checks turning green | `test` |
| `build` | `BUILD` | Swinging a hammer | Bricks dropping into a stack | `build` |
| `validate` | `VALIDATE` | Holding something up to read | A bar reading across a page | `validate` |
| `scale` | `SCALE` | Stepping with a parcel | A parcel sliding off along the rail | `scale` |

Over the lanes, a header names the stations, each in its colour while an issue
is working there and dim otherwise. A terminal pane under 56 columns cuts each
name to fit before the next, `disco` and `valid` at 42. Each lane has a line of words,
`#<n> <title> · <step's words>, round <r> · <model>`, with the round left off at 0
and the model the issue's latest agent run used, named as the List names it
(`opus-5-5`), left off when `.loop/status.json` has none. An issue that improves
a metric has `try <r> of <most tries>, best <value>` in place of the round, as
on the List. Then comes
the rail, lit up to the figure and dotted beyond it. Under it, one row gives
how long the issue has spent at each step, and one what each step cost and how
many tokens it used, from `.loop/issue-N/usage.json`. A dash means none yet.

```
[ List ] [ Crew ] [ Workflows ] [ Watch it ] [ Copy attach command ]
 discover  shape  test  build  validate  scale
#14 Gate: an empty Role cell passes · build, round 2 [ Watch ] [ Open pull request ]
  (the lane: a figure at build, each step's time and spend under it)
```

In the VS Code panel, with two loops working, on 2026-11-29:

<img src="../../../docs/factory-floor-crew.png" width="440" alt="The Factory floor panel in VS Code with Crew chosen and All loops picked. Two lanes: sanvio-factory #816, Keep each run's stage times in history.jsonl, at build, round 1, with a figure among falling bricks, 1m and $0.48 at shape and 6m at build; and factory-03 skippy-app #214, Preview Excel and Word files in the chat window, at validate, round 4, with a figure reading a page, 9m and $4.20 at build and 40m, $1.57 and 503k at validate. Each lane has a Watch button.">

The Crew has the list's buttons too, and they do the same: **Watch it** and
**Copy attach command** beside the view buttons while the loop runs in tmux, and on
each lane's line **Watch** while the issue has its own window and **Open pull
request** once it has one. On a narrow terminal the top row wraps and a lane's
title is cut to leave room for its buttons.

With more than one loop, the Crew view has its own loop picker under the
buttons. It follows the
session's focus as the list does.

A terminal pane needs 42 columns for the Crew's board. Narrower, the pane
shows the list until it's widened, then the Crew comes back with no press.
Claude Desktop, VS Code and the mobile app draw the board at any width.
`/factory-floor` always opens on the list, also after the `×` closed the pane
in the Crew view.

Only the view on screen reads the loop's files: the list's two-second read
stops while the Crew is drawn, and the Crew's reads and its animation stop
while the list is. While the pane is behind another pane, neither view
redraws: the reads go on, and what changed is drawn once the pane is shown
again, so a Crew figure that moved meanwhile walks then.

## Workflows view

Press **Workflows** and the pane shows each workflow in the factory's
[`workflows/`](../../../workflows/), a line each, from its `workflow.json`: its name, its `status`,
how it `runs`, its `owner` and its `description`, the fields
`python3 scripts/workflows.py list` prints, less its facets. `status` is `draft`, `live` or
`retired`. `runs` is any of `chat`, `loop` and `schedule`.

```
[ List ] [ Crew ] [ Workflows ]
────────────────────────────────────────────────────────────
weekly-orders  live  chat,loop,schedule  Ana Ruiz · Sorts t…
supplier-terms  draft  chat,loop  Maya Okafor · Checks a su…
stock-count  retired  chat  Sam Lee · Drafted the monthly s…
broken  workflow.json isn't valid JSON
```

Live workflows come first, then drafts, then retired ones, then any with
another status or none, by name within each. A live one is green, a draft
plain and a retired one dim. A `workflow.json` that can't be read, isn't valid
JSON or isn't a JSON object comes last, in red, as its folder's name and which
of the three it is; nothing from the file is shown. A manifest with no `name`
shows its folder's name. With no workflows, the view says so in one line,
which names the `blueprint-workflow` skill that starts one.

In a terminal each line is cut from the right to fit the pane, so the
description goes first, then the owner, then the runs. The name and the status
are never cut. Claude Desktop and VS Code wrap a long line instead. The view
draws at any width: the 42 columns are the Crew's board's.

While it's drawn, it reads the folder again every two seconds and redraws only
when a workflow was added, changed or removed, so a change shows with no press.
**List** and **Crew** go back to the loop that was on screen before. It shows
the factory's own [`workflows/`](../../../workflows/) whichever loop the picker has, never a
project's.

It reads `workflow.json` files and nothing else in a workflow's folder, and
runs nothing: not [`scripts/workflows.py`](../../../scripts/workflows.py), not a workflow's gate, skill or any
file it names. A workflow can be copied in from another repo (#812), so its
folder is untrusted. A folder or a `workflow.json` that is a link isn't read,
since it could point outside [`workflows/`](../../../workflows/), and every string from a manifest has
its control characters removed before it's drawn. While it's drawn the List's
and the Crew's reads stop, and while either of them is drawn nothing under
[`workflows/`](../../../workflows/) is read.

## Other machines

If the loop also runs on another machine, the picker can list that machine's
loops beside this one's, in the List and the Crew. Name each machine in
`.sanvio/factory-floor/machines.json`, under the factory's root. Git ignores
`.sanvio/`, so the file stays on this machine. Start from the example:

```bash
mkdir -p .sanvio/factory-floor
cp examples/mods/factory-floor/machines.example.json .sanvio/factory-floor/machines.json
```

The file chooses which hosts this machine connects to over SSH, with your
keys, so [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) asks you before an agent changes anything
under `.sanvio/factory-floor/`, and refuses it outright for a loop agent or a
headless run, where nobody is there to answer. Editing it yourself needs no
yes.

Then put your own machines in place of the two made-up ones:

```json
{
  "machines": [
    { "label": "spare-mac", "ssh": "builder@spare-mac.local", "path": "/Users/builder/factory" }
  ]
}
```

| Field | Is |
|---|---|
| `label` | What the picker calls the machine: `spare-mac` for its factory's loop, `spare-mac · app` for its project `app` |
| `ssh` | Where `ssh` connects: a `user@host`, or a `Host` from your `~/.ssh/config`. One that starts with `-` is skipped |
| `path` | The factory's folder on that machine, the one holding its `.loop/`. It has to start with `/`: a `~/factory` is skipped |
| `tmux_socket` | Optional. The socket of the tmux server the loop runs in on that machine, when it isn't the default one, such as a loop run as a service with `TMUX_TMPDIR` set. Only **Watch** uses it. It has to start with `/` and hold only letters, digits, spaces and `_ . @ % + , : / -`. Any other value gets a dim line, and that machine's issues get no **Watch**, though it's still read |

A machine the file skips gets a dim line under the picker saying why, and the
others are still read. With no file, nothing changes and nothing runs `ssh`.

The pane reads a machine with `ssh -o BatchMode=yes`, so it never asks for a
password: the machine needs key-based SSH from this one, which you set up
yourself. Check it with `ssh -o BatchMode=yes builder@spare-mac.local true`.

While the pane is open, each machine is read at most every 30 seconds, in the
background, so a slow machine never holds up this one's two-second read. A
read that gets no answer within 10 seconds, or can't connect, marks the
machine **down**. It's then one option in the picker, `spare-mac · down, last
read 2m 05s ago` or `never read`, and picking it does nothing until a later
read answers. A loop you're on whose machine goes down falls back to this
factory's loop.

Another machine's loop shows as this one's does, with its own notices
(`spare-mac · app: #14 has a pull request`). Picking it leaves the session's
focus alone, since the project isn't a folder here, and a focus change never
moves the pane to another machine. It has no **Watch it** or **Copy attach
command**: its tmux session is on that machine. Its issues have **Watch**, which
copies a command rather than opening a window: see below.

### Watching an issue on another machine

**Watch** on another machine's issue copies a command that attaches to that
issue's tmux window over SSH, read-only, and a toast says it was copied. Paste
it into a terminal to watch; detach with `Ctrl-b d` and the loop keeps running.
It shows only while that loop is live and was started in tmux, so the machine
needs the loop started as [`loop-control`](../../../skills/loop-control/SKILL.md) starts it, and `tmux_socket` in its
entry when its tmux server isn't on the default socket. It doesn't show for a
session or window whose name holds anything but letters, digits, spaces and
`_ . @ % + , -`.

Pressing it first asks that machine, over SSH, whether the session is still
there (`tmux has-session`). If it isn't, or the machine doesn't answer, a toast
says so and nothing is copied. The copied command is:

```bash
ssh -t -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=yes -o PermitLocalCommand=no -o ControlPath=none -- 'builder@spare-mac.local' "tmux attach -r -t '=loop-factory:=issue-14'"
```

with `tmux -S '<socket>'` in place of `tmux` when `tmux_socket` is set. The
pane never opens a window or runs that command itself.

Watching hands that machine your terminal, as any `ssh` to it does. What it
sends isn't filtered the way the pane filters what it reads, so don't watch a
machine you think is compromised, and if you do, turn off your terminal's
clipboard writes (OSC 52) first.

### All loops

Once the picker lists more than one loop, its first option is **All loops**,
in the List and the Crew. A machine that's down doesn't count towards the two:
it has nothing to show. Picking it shows every issue being worked on every
loop, this machine's and the other machines', each tagged with where it's
running: `spare-mac · alpha #12`, or this machine's by its folder name,
`starter · alpha #12`, as the picker names it. Two loops working the same
issue number are two rows, or two lanes, told apart by their tags. The mobile
app draws no dropdown, so there **All loops** is the first of the loop
buttons.

The List shows only its Active tab while **All loops** is picked: Queue and
Finished come back when you pick one loop. The Crew draws a lane for every
issue a running loop is working, as it does for one loop. Each row and lane
keeps its **Open pull request** and its **Watch**: a remote issue's copies its
attach command, as above. Neither view shows **Watch it** or
**Copy attach command** under **All loops**, since those belong to one loop.

A machine that's down adds nothing, and a dim line names it, as the picker
does: `spare-mac · down, last read 2m 05s ago`. Picking **All loops** leaves
the session's focus alone, but a change of focus still moves the pane to that
project's loop. With fewer than two loops listed, the pane goes back to this
factory's loop. **All loops** reads no machine or file the pane doesn't
already read: it combines every loop's last read, and the Crew reads each
drawn lane's `usage.json` by the same rule as for one loop.

## What it doesn't do

It only reads files. It never starts, stops or changes the loop: run
`python3 scripts/loop.py` for that. **Watch it** opens
`.loop/watch.command`, which `loop.py` writes when a run starts inside tmux
on macOS and removes when it ends, and a job's **Watch** opens
`.loop/issue-N/watch.command`, written when its window opens and removed when it
closes; the windows they open are read-only. Every two seconds while the pane is open,
and not at all while it's closed, it reads `.loop/status.json`, which the loop
rewrites at every step, and checks `.loop/STOP` and `.loop/lock`, with
`kill -0` on the process the lock names. It lists `.loop/projects/` and does the
same in each project's folder, so a project's `.loop/projects/<name>/` stands in
for `.loop/` in every path above. The List also lists `.sanvio/tests/` and
reads its newest 20 `.json` files, for the Tests section. The Crew view also reads each drawn issue's
`.loop/issue-N/usage.json` for its spend. The Workflows view lists [`workflows/`](../../../workflows/) and
reads `workflows/*/workflow.json`, every two seconds while it's drawn, and
nothing else there; it never starts, runs or changes a workflow.

The one file it writes is the session's focus, `.sanvio/project/<id>`, and only
when you pick a loop in the pane: the project's name, or nothing for this
repo. At every read it reads that file back and checks that the project it
names is a folder directly under [`projects/`](../../../projects/).

It shows the loops of the factory the session started in: the nearest folder
at or above it with [`scripts/loop.py`](../../../scripts/loop.py), and the projects that factory has run with
`--project`.

With a `.sanvio/factory-floor/machines.json`, it also reads each machine that
file lists, over SSH, at most every 30 seconds while the pane is open and
never while it's closed. Each read is a few separate `ssh` commands, one at a
time, and each runs one of three commands there: `ls -1A` of a folder under
that machine's `.loop/`, `cat` of a file under it (`status.json`, `lock`, and
`issue-N/usage.json` for a working issue's spend), and `kill -0` on the
process its lock names. A fourth, `tmux has-session`, runs only when you press
**Watch** on one of its issues. It never writes, starts or stops anything on
another machine, never attaches to its tmux itself (**Watch** copies the command
for you to run), and never sets up SSH keys or config. `ls` and `cat` follow links, so a link on that machine under `.loop/`
can make them read a file elsewhere there; what they read stays in the pane.

Each `ssh` overrides your own SSH config to forward nothing (no agent, X11 or
ports), to run no local command, to share no connection (`ControlPath=none`,
so a master connection your config opened is never used and none is left
behind), and to take no stdin, since it runs in the background every 30
seconds. It connects only to a host already in your
`known_hosts`, so connect to each machine once by hand first. The `ssh` value
may hold only a host name's characters, with a user before `@`; the path
can't hold a `'` or a `\`; and a project folder there is listed only if its
name is letters, digits, `_`, `.` and `-`. Text read from a machine has its
control characters removed before it's drawn. It reads `machines.json` again at each two-second read, so an edit
shows without reopening the pane.

## Changing it

[`hooks/logic.ts`](hooks/logic.ts) holds the decisions as plain functions, so they can be tested.
[`hooks/register.tsx`](hooks/register.tsx) reads the files and draws the pane. [`hooks/remote.ts`](hooks/remote.ts) is the
only place that builds or runs `ssh`, for other machines, and both views take their loops from it. The Crew view is
[`hooks/crew.tsx`](hooks/crew.tsx) and [`hooks/crew-logic.ts`](hooks/crew-logic.ts), brought over from the retired `loop-crew` mod. The Workflows view is
[`hooks/workflows.tsx`](hooks/workflows.tsx), tested in [`hooks/workflows.test.ts`](hooks/workflows.test.ts) against the fixtures in
[`hooks/fixtures/workflows/`](hooks/fixtures/workflows/); [`tests/test_factory_floor.py`](../../../tests/test_factory_floor.py) checks that `scripts/workflows.py list`
prints the same lines for them. Both loop views draw
their watch and pull request buttons from one copy, [`hooks/buttons.tsx`](hooks/buttons.tsx). Both views read
loops through one copy: the Crew imports `parseStatus`, the picker's labels and
the focus rules from [`hooks/logic.ts`](hooks/logic.ts), and takes a loop as the same `Seen` and `Row`
in [`types/index.d.ts`](types/index.d.ts). [`tests/test_factory_floor.py`](../../../tests/test_factory_floor.py) fails if a second copy comes back.
The two old commands are aliases in [`hooks/register.tsx`](hooks/register.tsx), tested in
[`hooks/alias.test.ts`](hooks/alias.test.ts). From [`examples/mods/`](../):

```bash
claude plugin validate factory-floor
claude plugin test factory-floor
```

`python3 -m unittest discover -s tests`, and so the loop, runs these wherever Claude Code is installed. CI doesn't install Claude Code, so it skips them.
