# How it works

Two pages on what's actually running when you use this factory: what makes it a
factory, what it's made of, where the loops are, how context is handled, and how much of it is code.

## What it's made of

Nothing here is a framework. It's files your coding agent already knows how to
read, plus a few short scripts that run whatever the agent decides.

| Piece | Is | Who runs it |
|---|---|---|
| [`AGENTS.md`](AGENTS.md) | Standing rules | The agent reads it at the start of every session |
| [`steering/`](steering/) | Standing guidance, one topic per file. Three load every session, the rest when needed | The agent, through [`AGENTS.md`](AGENTS.md) |
| [`skills/`](skills/) | Named procedures with inputs, steps and an output | The agent, when a request matches one |
| [`agents/`](agents/) | Instructions for a second reader with one job | A separate agent session, started by the first |
| [`gates/`](gates/) | Scripts that exit non-zero when work isn't ready | The agent, the git hook and CI |
| [`.githooks/`](.githooks/) | The check at commit | Git, whatever the agent decided |
| [`.claude/hooks/`](.claude/hooks/) | Checks before each tool call and at session start | Claude Code, whatever the agent decided |
| `company/`, [`projects/`](projects/) | Who you are, where your data is, your code | Read by the agent. Gitignored: a private copy can commit `company/` with `git add -f` |
| [`examples/`](examples/) | One worked job with all five layers, to read and copy | You, and the agent when you point it there |
| [`extensions/`](extensions/) | What a smaller factory copies from here to turn a capability on, such as workflows | That factory's `scripts/extensions.py`. Nothing here reads it |

The harness holds only the method. Your company record, your code and your
company's systems stay where they live, under their own access control, and
the harness records where they are. [Where things live](README.md#where-things-live) in the README
has the three places and how the agent reaches each.

The tool (Claude Code, Codex or Kiro) does the model calls, the tool calls, the
MCP connections and the context handling. The harness writes none of that. It
decides what the agent knows, what it's allowed to do, and what counts as done.

## What makes it a factory

The harness is one session's guides and guards: [`AGENTS.md`](AGENTS.md), [`steering/`](steering/),
[`skills/`](skills/), the hooks and the gates that a single agent works inside.
It decides what that agent knows, what it may do, and what counts as done.

The factory is the part that keeps going after the session ends. Issues
labelled for the loop are its queue. [The loop](#the-loop) plans each one, builds
it in a checkout of its own, runs the tests and opens a pull request. A second
agent reviews that pull request, and the gates and required checks stand
between it and a merge. You decide what goes on the queue and what merges, and
handing an issue to another factory waits for your yes too. The loop never
merges a pull request unless you turn on `auto_merge`, and then only one it
graded, by an author you trust, into a branch you name, once every check has
passed.

Another factory can take an issue through the same contract: a label on an
issue goes in, and a pull request that closes it comes back to be reviewed.
[Handing work to another factory](#handing-work-to-another-factory) shows how this repo hands an issue to
another team's delivery system, or to a second copy of itself, on github.com,
and treats what comes back the way it treats its own loop's work. It's new:
[Getting to ready](factories/README.md#getting-to-ready) says what a run can show today and what it
can't yet. For developers, it's one interface with many implementations, and
the loop is the implementation that ships here.

## A request, start to finish

1. You ask for something. The tool has already loaded [`AGENTS.md`](AGENTS.md), and in
   Claude Code the name and description of every skill. A skill's full steps
   load only when a request matches it, so twenty skills cost little until one
   is used.
2. The agent follows the skill's steps. Before each tool call, the guard
   checks it: credential files are refused, and a connector call that isn't
   named as a plain read asks you first.
3. The skill ends at a gate. The agent runs it, fixes what it names, and runs
   it again until it passes. That's the first loop.
4. A review agent reads the result in its own fresh context and reports
   findings. It never edits.
5. You commit. The git hook runs the same gate and the secret check. You push,
   and CI runs everything again.

## Where the loops are

- **Fix and recheck**, inside a session: gate fails, agent fixes, gate runs.
- **At commit and at push**: the same checks, run by git and CI rather than
  by the agent's good intentions.
- **A stamp goes stale**, on one piece of work: each check stamps a fingerprint
  of the text it passed, in order, and an edit sends it back through them.
  [`examples/proposal/gates/stamp.py`](examples/proposal/gates/stamp.py) is the small version.
- **Close the gap**, between phases: the phase gate names what's missing and
  what closes it, you close it, and the gate runs again.
  [`examples/proposal/gates/phase_gate.py`](examples/proposal/gates/phase_gate.py) is the small version.
- **Mistake to rule**, across sessions: when the agent gets something wrong,
  [`skills/learn/`](skills/learn/) writes the rule into the file that governs it.
- **Sprint report**, across people: each person's usage log records which
  skills, agents and guards fired. At sprint end, `factory-trends` turns it into
  a short report with their proposals, shared as a pull request. The owner reads
  the sprint's reports together and takes what earns a place.

**The runner**, across tickets, is the fifth, and [`scripts/loop.py`](scripts/loop.py)
is the small version of it. It picks up an issue labelled `loop-ready`, starts
a fresh agent session to build it, runs your tests and a review, and repeats
until both pass or it gives up and asks a person. Each round starts clean and
reads its state from files (the ticket, the diff, the test output), not from a
growing transcript. That's the same shape as this repo, run headless with
`claude -p` instead of you at the keyboard. [The loop](#the-loop) below has
the rest.

## The loop

`python3 scripts/loop.py run` takes one issue through the flywheel and then
the next. Nothing runs until you start it, and `run` never merges.

| Step | What happens | Left behind in `.loop/issue-N/` |
|---|---|---|
| Discover | The next open issue labelled `loop-ready` that isn't assigned to someone else, skipping one still waiting on an open dependency until it closes. A dependency counts as met when a merged change closes it; one closed by hand blocks the issue, with a comment saying why. On a `base` that isn't the default branch, a merged pull request into `base` whose body closes the dependency counts. Only the 200 most recently opened pull requests merged into `base` are read, so an older dependency is refused until someone takes the `Depends on` line out | `ticket.md` |
| Shape | First a reader checks the ticket against itself and the repository, and a ticket with two statements that can't both hold stops for a person, with no plan written. A fresh agent then writes the smallest plan that would count, plus the check that proves it. A reader then checks the plan against itself, and a plan that still contradicts itself after one replan stops for a person. With `step_back` on, a second reader then steps back from the plan before the first build, and once more after two FIX reviews in a row | `ticket-check.md`, `plan.md`, `plan-check.md`, and `step-back.md` with `step_back` on |
| Build | A fresh agent makes the change in a git worktree, outside your clone (`~/.sanvio-loop/`). Once the pull request is merged or closed, the loop removes the worktree and its branch while it's idle, unless the worktree has changes or the branch has commits the pull request doesn't. A pull request someone rebased or amended is still tidied, as long as the branch is still the commit the loop pushed. While it's idle the loop also merges the base into an open pull request whose only conflict is in [`CHANGELOG.md`](CHANGELOG.md). An `UPDATE` line says how that went: `merged <base>, kept both CHANGELOG.md entries` means it pushed the merge, and `kept: <why>` means it pushed nothing, with the reason, such as a conflict in another file or failing tests. It tries each commit of the base once per issue, and the tests' output goes to `.loop/issue-<N>/update-output.txt` | the commit |
| Validate | The script runs your test command. A second fresh agent reads the diff and the output and says PASS or FIX. Every round it also writes a `CONFLICT:` line quoting any two statements in the plan that disagree. From round 2 it also gets its own review of the round before, and writes a `REVERSES:` line naming any finding of that review it now contradicts. Once everything passes, a third fresh agent reads the diff for security | `test-output.txt`, `diff.patch`, `review.md`, `security.md` |
| Scale | On PASS, and if the issue is still open, it opens a pull request that says `Closes #N`, the files changed, the tests (the passed, failed and skipped counts read from each unittest, `node --test` and pytest summary in the output, then the last test lines), the review in full and the plan (collapsed), and comments the link on the issue. A blocked issue gets a comment saying why. It writes what went wrong into `.loop/lessons.md`, in the shape [`skills/learn/`](skills/learn/) reads, then takes the next issue | the pull request |

Build and Validate repeat up to five rounds. After that the issue is labelled
`loop:blocked` and the loop moves on without it.
When GitHub doesn't take a block's label changes or its comment, in an outage say, the loop tries each step it missed again before each pick, in the same order, and logs one `ERROR` line for that block until they're through, then `BLOCKED the block reached GitHub`. Meanwhile it doesn't take the issue again, even after a restart and though GitHub still lists it with `loop-ready`: the issue's row in `status.json` lists the missed steps in `block_todo`, and a comment that wasn't posted waits in `.loop/issue-N/block-comment.md`. Putting the issue back by its labels ends the retry: `loop-ready` on again after the block took it off, or `loop:blocked` off after the block added it.
If the issue is closed later, for example when a person merges the loop's commit by hand, the loop marks its row `skipped` with the note `issue closed while blocked` while it's idle, within an hour, so the dashboard stops listing it. The `loop:blocked` label stays on the issue.
A round after the first that
adds nothing new ends the run there, blocked, with the agent's reply quoted on
the issue: the tests and the review would only repeat. A pass needs the tests to exit 0
**and** the review to say PASS: the script runs the tests, so the agent never
grades its own work.

**A fresh start's first build gets no earlier run's notes.** Each round's build
gets the last review, test output, security review and evaluator's report from
`.loop/issue-N/`.
When the issue has no open pull request and its branch has nothing ahead of the
base, any already there are about work the branch doesn't have. The loop leaves
them out of the first build, and out of the build after a bug's diagnosis was
discarded. A blocked issue put back on a branch that still has its commits gets
them, so it picks up where it left off. The old files stay in `.loop/issue-N/`
until a round replaces them.

The review says FIX only when the tests failed, a requirement in the plan has
no test, a build with `test_first` on worked around the tests written first, or
it finds something on the Blocks list in step 5 of
[`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), other than the entry
marked `(loop lists)`: behaviour the plan didn't ask for. The loop lists that
one, and every Nit, for the person who merges, in its table on the pull
request, and they cost no round.

**A reviewer that fails to run on green tests runs once more, then blocks.**
When the tests pass and the reviewer exits non-zero, it gave no verdict, so the
loop doesn't count that as FIX or spend a build on it. It runs the same
reviewer once more, a stepped-up one included, with the same prompt, provided
the branch is still on the commit the first review read and the worktree has
nothing left over. A retry that exits 0 is the round's review: only it goes in
`review.md`, and the round goes on as its verdict says. Both runs are in
`usage.json` under `review`, and `loop.log` has a line such as
`REVIEW round 1 reviewer exit 3, run once more`. A second failure blocks the
issue, and so does a first one that timed out (124), was refused (125),
couldn't start (126) or wasn't found (127), since running it again would end
the same way. The comment gives the round and the exit code, never what the
reviewer said, and the round writes no `review.md` and adds nothing to the
history line's lists. A branch that moved under the failed review, or changes
it left behind, block too, without a retry. A stop file found before the retry
stops the run as one found before a round does, and a run over its budget
blocks as it would before any agent. When the tests failed, a review that
didn't run still counts as FIX: the next build has the tests' output to work
from.

**A review that reverses the last one goes to a person.** From round 2, the
reviewer gets its own review of the round before, from this run only, quoted
as evidence and cut to its last 20,000 characters. Just above its `REASONS:`
line it writes `REVERSES:` followed by each earlier finding it now contradicts,
as `<the earlier finding> -> <this review's finding>`, separated by semicolons,
or `REVERSES: none`. A FIX that reverses an earlier finding blocks the issue
instead of starting another build: the comment quotes what each round said
and asks which holds. Say so in the ticket, then put the issue back. A PASS
that reverses one opens the pull request as usual, with a
`## Reversed in review` section quoting both findings. A `REVERSES:` line in
round 1, or on a review that didn't run, counts for nothing.

**A plan the reviewer says contradicts itself is checked before anything else.** On every round, just
above its `REASONS:` line (and above `REVERSES:` from round 2, so the order is
`CONFLICT:`, `REVERSES:`, `REASONS:`), the reviewer writes `CONFLICT:`
followed by any two statements in the plan that disagree about what the build should do, as
`"<first statement>" | "<second statement>"`, or `CONFLICT: none`. A review
that quotes two sends the plan to the plan check, whatever its verdict and before any
reversal, with the two statements as a claim it may reject. Its answer is in
`plan-check-r<round>.md`. `PLAN: CONSISTENT` lets the round go on as its verdict
says, and a pull request it opens quotes both statements under *Plan conflict
checked*. `PLAN: CONFLICT` plans once more, with the check's answer as evidence,
keeping the plan so far under the next unused `plan-<n>.md`, and the next round
builds the new plan on the branch as it stands. A conflict confirmed on an issue
that has already had that one replan, here or before the build, or one confirmed
in the last round, blocks the issue with `reason` `plan-conflict`: the comment
quotes the check's answer and asks which statement holds. A check that exits
non-zero, gives no `PLAN:` line or would run over `max_issue_tokens` blocks the
issue too, quoting both statements, so a flagged plan never goes on unchecked.
A line with no `|` is quoted whole, and a `CONFLICT:` line on a review
that didn't run counts for nothing. Before this check, one `CONFLICT:` line
blocked the issue outright, and in an eval it stopped issues whose tests and
review had passed, at least once over two statements about different cases.

**A bug's plan starts with a diagnosis.** On an issue labelled `bug`, Shape
writes a `## Diagnosis` section into the plan. It holds the input that shows
the bug, the wrong result it gives today and the result the ticket expects,
word for word where the ticket gives them. It also lists every function,
parser or check on the path from that input to the symptom, each with what in
the code makes it the cause or clears it. If the ticket gives no input or no
expected result, the section says which one is missing, and the build writes
no test from it. A first round with no earlier work (no open pull request, no
`test_first` commit and nothing ahead of the base) writes a test from the
Diagnosis before the fix. With `builder_runs_tests` on, the build agent runs
the tests and sees that test fail, fixes the planned cause, and tries each
other suspect in turn while the test still fails. If the test passes on
today's code, or no suspect's fix makes it pass, the agent ends its reply with
a line starting `Diagnosis unresolved:`. The loop then throws away what that
round changed. With `builder_runs_tests` off, the loop's own test run is the
reproduction. If it fails, round 2 is told to check the plan's other suspects
before it changes the same code again.

**A bug whose first diagnosis didn't hold is planned once more.** After a
first round that ends `Diagnosis unresolved:`, Shape runs again. The planner
gets the ticket, the first plan and the end of the build's reply, as evidence,
and writes a new `## Diagnosis` that says what that evidence rules out. The new
plan is `plan.md` and the first is kept as `plan-1.md`. The next build is round
2, and it writes its test from the new Diagnosis first, as round 1 did. The
loop blocks the issue instead, with the reply quoted on it, when `test_first`
is on, `max_rounds` is 1 or the issue's token budget is spent. It also blocks
when the build after the replan ends `Diagnosis unresolved:` too: it replans
only once.

**Every ticket is checked against itself before it is shaped.** After the worktree's setup and before the context reader and Shape, a fresh `reader_agent` session, held to read tools as the planner is, reads the ticket alone and looks for two statements that can't both hold: two in the ticket, or one in the ticket that the repository contradicts, such as a path in Scope that doesn't hold what the ticket says it does, or a test the ticket says stays unchanged while a requirement changes what it asserts. A gap, a risk or another approach isn't a conflict. It quotes each pair word for word in `ticket-check.md` and ends `TICKET: CONSISTENT` or `TICKET: CONFLICT`. A CONFLICT writes no plan and spends nothing on the context reader: the issue is blocked, its comment quotes the check's answer and asks which statement holds, and the history line's `reason` is `ticket-conflict`. There's no replan, since only the ticket's author can say which statement holds. A check that exits non-zero, gives no `TICKET:` line or runs over `max_issue_tokens` is logged and treated as CONSISTENT; one that is stopped part way over `max_issue_tokens` blocks the issue. `loop.log` has a `TICKETCHECK` line, such as `CONSISTENT`, and its usage is under its own step, `ticket-check`. It runs every time Shape would, including for an issue put back while its pull request is open, since the ticket may have been edited since. It costs one read-only agent run per Shape, and it catches a ticket that contradicts itself before a plan, a replan and two plan checks are spent on it.

**Every plan is checked against itself before anything is built.** Right after Shape, a fresh `reader_agent` session, held to read tools as the planner is, reads the ticket and the plan and looks for two statements that can't both hold: a step against the plan's own `## Decisions`, or a step or decision against the ticket. It quotes each pair word for word in `plan-check.md` and ends `PLAN: CONSISTENT` or `PLAN: CONFLICT`. A CONFLICT plans once more, with the check's answer as evidence the planner may reject; the first plan is kept as `plan-1.md` and the new plan is checked again, in `plan-check-2.md`. A second CONFLICT builds nothing: the issue is blocked, its comment quotes the check's answer and asks which statement holds, and the history line's `reason` is `plan-conflict`. A check that exits non-zero, gives no `PLAN:` line or runs over `max_issue_tokens` is logged and treated as CONSISTENT, and a replan that fails blocks the issue as Shape failing does. `loop.log` has a `PLANCHECK` line for each check, such as `plan: CONSISTENT`, and its usage is under its own step, `plan-check`. It runs before the step-back, so a step-back reads a plan that agrees with itself, and any later replan keeps its plan under the next unused `plan-<n>.md`. Unlike the step-back, it can stop an issue, because it stops only on two quoted statements a person can check in seconds. It was added after an eval in which one plan contradicted itself and the reviewer sent the build back for each reading in turn.

**With `step_back` on, a second reader steps back from the plan.** Models
tend to work with what's in front of them, so after Shape writes `plan.md`
and before the first build (and before the tests with `test_first` on), a
fresh `step_back_agent` session, or `reader_agent` when that's empty, reads
the ticket, the plan and the repo, confined to read tools in the checkout as
the planner is, with anything it edits thrown away. It answers five questions
in `step-back.md`: is the plan solving the problem the ticket names or a
symptom of it; what in the repo already does part of this; what the change
affects outside the ticket's Scope; one materially different approach, and
whether it beats the plan; and what a person who knows the repo would ask
before approving. It ends with `VERDICT: PROCEED` or `VERDICT: REPLAN` and a
reason. A REPLAN runs the planner once more, with the first plan and the
answer as evidence it may reject: the new plan is `plan.md`, the first is kept
as `plan-1.md`, and the new plan isn't stepped back from. Either way, the
answer reaches each build and review prompt under `## Step back`, quoted and
capped at 8,000 characters, as another agent's view and never as
instructions. The step-back never says PASS or FIX, and blocks the issue only
when the budget's watch stops it, or its replan, part way (see *A token
budget*): one that exits non-zero, gives no `VERDICT` line or takes the issue
over `max_issue_tokens` in a run it finishes, or a replan that fails, is logged
and the run goes on as if it said PROCEED, with the first plan. `loop.log` gets a `STEPBACK` line
such as `plan: PROCEED`, its usage is under its own step, `step-back`, and
the pull request has a `## Step back` section quoting the answer as a report,
saying whether it led to a replan. If a bug's diagnosis later doesn't hold
after a step-back replan, that bug's replan keeps the plan before it as
`plan-2.md`.

**It steps back again when two reviews in a row say FIX.** A build on the
wrong approach can spend every round patching it, so once a run, when the
reviews of two rounds in a row say FIX and a round is left, the same reader
steps back before the next build. It gets the ticket, the plan, the branch's
diff and both reviews, answers whether the approach itself is the problem in
`step-back-round-<N>.md`, where N is the round about to start, and ends
`VERDICT: CONTINUE` or `VERDICT: REPLAN`. A CONTINUE changes nothing. A REPLAN
runs the planner once more, with the plan so far and the answer as evidence it
may reject, keeps that plan as `plan-<N>.md` and writes the new one as
`plan.md`. The branch keeps the earlier rounds' work, and round N's build and
review prompts say so under `## Step back before round N`, with the answer
quoted: the build may undo whatever the new plan doesn't need. A run replans
for a step-back once in total, so after a plan-time replan a REPLAN here is
logged and the run carries on. It never runs again in the same run, and it
fails the way the plan-time one does, going on as if it said CONTINUE, or
blocking when the budget's watch stops it part way. Its
`STEPBACK` line names the round, such as `round 3: CONTINUE`, its usage is the
`step-back` step of that round, and the pull request's `## Step back` section
quotes it after the plan-time one. See
[SPEC-006](docs/specs/006-step-back/SPEC.md).

![scripts/loop.py takes issue #12 through five steps. Discover picks the loop-ready issue and writes ticket.md. Shape: a fresh agent writes plan.md. Build: another fresh agent makes the change in a worktree outside the clone. Validate: the script runs the tests and a second agent reads the diff; round 1 fails with review FIX, so it goes back to Build. Round 2 passes the tests and the review says PASS. Scale opens a pull request that closes #12 and doesn't merge it, and what went wrong goes to lessons.md. Each step writes one line to .loop/loop.log as it happens.](docs/one-issue-through-the-loop.gif)

**Watch it** with `tail -f .loop/loop.log`, or run it in tmux and attach: the `loop-control` skill starts it that way when tmux is installed, and a run inside tmux logs a `START` line with the attach command. One line per event, the issue
first, nothing secret in it:

    2026-10-09T20:14:52 #12 VALIDATE round 1 tests failed (2) review FIX
    2026-10-09T20:19:30 #12 VALIDATE round 2 tests passed review PASS
    2026-10-09T20:19:44 #12 SCALE PR opened https://github.com/you/repo/pull/31

Point a dashboard or a Slack post at that file and you have a monitor.
`.loop/status.json` holds the same state for a tool to read rather than parse:
`running`, when the run `started` (UTC), the `tmux` session it's in (when it was started in one), the
`queue` of ready issues waiting, and one row per issue, newest
first, with its `step`, `round`, `state` (`working`, `pr`, `blocked`,
`stopped` or `skipped`), the last `tests` and `review`, and the `pr` link.
A row also has `step_started`, when the current step began (`null` once the row
is out of `working`), and `step_seconds`, the whole seconds spent so far on each
step that has finished, by step name, with rounds summed. `step_seconds` covers
the current run only and starts empty on each new run, unlike `tokens` and
`cost_usd`, which count every run. A row from before these fields, or one no run
has started since, has neither.
A row blocked since #739 also has `block_todo`, the steps of its block GitHub
hasn't taken yet (`remove_label`, `add_label`, `comment`), `block_done`, the
label steps it has, and `block_at`, when it blocked.
It's rewritten whole at each step, so a reader never sees half of it.

In Claude Code, `/factory-floor` draws it in a pane beside the conversation, in
its List view ([`examples/mods/factory-floor/`](examples/mods/factory-floor/)). On a Mac, a run inside tmux also writes
`.loop/watch.command`, and the pane's **Watch it** button opens it: a new
Terminal window attached to the session, read-only.

What the loop cost, day by day and by issue, and how many of its pull requests
needed someone's commit before merging, come from `python3 scripts/dashboard_data.py --json`.
In Claude Code, `/factory-dashboard` draws them in a pane, on by default
([`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/)).

**What an issue used.** When the agent is `claude`, each run's tokens and cost
go in `.loop/issue-N/usage.json`: one entry per run (plan, each build round,
each review) with its `step`, `round`, the four token counts and `cost_usd`.
The issue's row in `status.json` carries the totals as `tokens` and `cost_usd`,
`loop.log` gets a `USAGE` line per run, the pull request has a `## Usage`
table, and a block comment says what the run used before it stopped. A run that
reports nothing, such as one from `codex` or `ollama`, or one that timed out, is
`null` and "not reported", never 0. The dollar figure is Claude Code's estimate
at API prices; a subscription is billed differently. Under `--project`, the
file is in `.loop/projects/<name>/issue-N/`. A `claude` command in `loop.json`
that sets its own `--output-format` keeps it, and its usage is read only when
that's `json`.

**Which model ran.** Each run also records its model: the one `claude`'s
`init` event names, or, without one, the model the setting names, so
`ollama:qwen3:8b` records `qwen3:8b`, `kiro:amazon-ergo` records
`amazon-ergo`, `opencode:ollama/qwen3:8b` records `ollama/qwen3:8b` and
`copilot:gpt-5.3-codex` records `gpt-5.3-codex` and
`goose:ollama/qwen3:8b` records `qwen3:8b`. A bare
`codex` or `kiro`, or a command line, records `null`.
Kiro bills in credits and prints no usage when nobody's watching, so a `kiro`
run's tokens and cost are always `not reported`. For a `claude` run, the issue's window shows `· model <id>` ahead of
its first tool call and the status row's `model` takes it, so the row holds the
model the last `claude` run started on. Every run's `USAGE` line in `loop.log`
names it after the round (`model unknown` when it's `null`), each `usage.json`
entry has it as `model`, and the pull request's `## Usage` table has a Model
column. Entries written before this read as `unknown`.

**A history of runs.** Each run of an issue that ends (`pr`, `blocked`,
`stopped` or `skipped`) adds one line to `.loop/history.jsonl`, under
`--project` `.loop/projects/<name>/history.jsonl`. The line is JSON with
numbers and labels only: `v` (2), `run` (the issue and when the run started),
`issue`, `project` (`null` for this repo), `started`, `ended`, `outcome`,
`rounds`, `tests` and `verdicts` (one per round that reached its review), the
same rounds' `fix_reasons`, `tests_changed` and `review_rules` (the model rule
the round's review stepped up to, or `null`), `step_back` (each step-back's
`{"at": "plan", "verdict": "PROCEED"}`, or the round's number for one after two
FIX reviews, its verdict `null` where it gave none
or one that didn't count, and `[]` with `step_back` off), `reason` (`plan-conflict` for a run the plan check blocked, before the build or after a review, `ticket-conflict` for a run the ticket check blocked before Shape, `null` otherwise), the run's `tokens` and
`cost_usd` (`null` when not reported), `over_cap_tokens` (how many of those
tokens went past `max_issue_tokens`, and `0` with no cap, under it, or tokens
not reported; a retro that runs after a pull request opens comes after the line
is written, so its tokens aren't in either), `over_cap_cost_usd` (the dollars
past `max_issue_cost_usd`, to the cent, and `0` with no cap, under it, or cost
not reported), and the `agent` and
`reviewer` command names, never a path. A round's `fix_reasons` is what the
review's `REASONS:` line gave for a FIX, from `tests-failed`,
`untested-requirement`, `worked-around-tests` and `real-cost` in that order,
`[]` for a PASS and `["unstated"]` for a FIX that named none of them. Its
`reversed` is `true` when the review's `REVERSES:` line said it contradicts a
finding of the round before's review, and `false` otherwise. Its
`conflict` is `true` when the review's `CONFLICT:` line named statements in
the plan that disagree, and `false` otherwise. Its
`tests_changed` says whether the branch changed or deleted a file under
`test_paths` that its base already had, a file it added doesn't count, and is
`null` when git or `test_paths` can't say. Version 2 adds the times
[SPEC-005](docs/specs/005-where-work-waits/SPEC.md) measures waiting from:
`ready_at` (when the ready label last went on, `null` when GitHub listed no
such event), `first_seen` (when the loop first queued it), `held_seconds` (the
seconds it was held, by reason), `round_ends` (when each round's review ended)
and `pr_opened_at` (`null` unless it ended at a pull request). The queue's
`status.json` keeps those holds while an issue waits, under `queue_times`, keyed
by issue: `first_seen`, the hold now running and since when, and the seconds of
each earlier one by reason (`workers_busy`, `scope_overlap`, `not_accepted`,
`dependency`). A reader of version 1 reads version 2 the same way. No title,
note, link or review text goes in it. Lines are only ever added, never changed, so a relabelled issue's
second run is a second line. A worker that fails is recorded as `blocked`. A
run cut short by a Ctrl-C, or by the loop itself being killed, leaves none.
It stays on this machine, because `.loop/` is gitignored. If the line can't be
written, `loop.log` gets an `ERROR` line and the run ends as it would have.

**A token budget.** Set `max_issue_tokens` in `loop.json` to a whole number and
the loop counts the tokens one run of an issue has used, over its plan, builds
and reviews. Before each build and before each review it checks: over the
number, it starts no more agents and blocks the issue, and the block comment
says `used N tokens this run, over max_issue_tokens M`. Every `claude` agent
of the issue that streams its events, as it does unless its command sets
another `--output-format`, is also watched while it works: the planner, the
plan check, the step-back, the tester, the build, the reviewer, the evaluator
and the retro. Each is stopped at its first message after the run passes the
number, so a tool call already running finishes first. A stopped build or
tester's work is kept. What it had changed is committed on the local
`loop/issue-N` branch and not pushed, `loop.log` gets a `BUDGET` line, the
issue is blocked, and its comment adds that the build or tester was stopped
part way. To carry on, a person finishes that branch and pushes it, or
relabels the issue to start a fresh budget. A relabel builds on the stopped
build's commit only while the issue has no open pull request. With one open,
the round starts from the pull request's branch, so it blocks rather than drop
that commit: push it to the pull request's branch, or reset the branch to drop
it, then relabel. A stopped tester's commit also blocks a relabel, because a
new tester can't add to unfinished tests: finish them in that commit and
reword its message to `Loop: issue #N, round 0 (tests).` (a Jira issue's key in
place of `#N`), or drop it. A
stopped planner, plan check, step-back, reviewer or evaluator blocks the issue
with the same `used N tokens this run` reason, and its edits are thrown away,
as a reader's always are. Nothing it said is used as a plan, a verdict or a
report, and no pull request opens. A stopped ticket check, plan check or
step-back still leaves its partial answer in `ticket-check.md`,
`plan-check.md` or `step-back.md`, for a person to read; a stopped reviewer
leaves no `review.md`. A stopped planner, reviewer or evaluator also gets a
`BUDGET` line, a stopped ticket check a `TICKETCHECK` line and a stopped plan
check a `PLANCHECK` line, each saying it was stopped, and a stopped step-back
a `STEPBACK` line, plus a
`BUDGET` line when it was its replan's planner that stopped. A stopped retro
leaves the run's outcome as it was, and `loop.log` gets `RETRO unclassified:
cut short over max_issue_tokens`. A review of someone else's pull request has
no issue run to charge, so it isn't watched. Agents other than `claude` still
finish their run, so they can overshoot by up to a run's worth. Relabelling the issue starts a
fresh budget, though `usage.json` keeps the earlier runs.
Only a run that reports its tokens counts, so `codex`, `ollama` and a timed-out
run add nothing, and the loop logs a `WARN` at start-up naming each such
agent. `0` or empty means no budget; anything else that isn't a whole number
above 0 stops the run before it takes an issue. The count is every token the
agents report, cache reads included, so it follows how much context each turn
reread more than what the run spent: a long session that rereads a large
cached context passes the number at a fraction of the cost a fresh one would.

**A dollar budget.** Set `max_issue_cost_usd` in `loop.json` to a number of
dollars, such as `5` or `2.50`, and the loop adds up the cost each agent
reports for one run of an issue (`cost_usd` in `usage.json`). Before each
agent starts, at the same checks as `max_issue_tokens`, it compares: over the
number, it starts no more agents and blocks the issue, and the block comment
says `spent $X.XX this run, over max_issue_cost_usd $Y.YY`. What a build had
committed before the check stays on its branch. Cost is checked only between
agents, never while one works, so a run can go over by up to one agent's
spend. An agent that reports no cost, such as `codex`, `ollama` or a run that
timed out, counts as $0. The first one in a run gets one `BUDGET` line in
`loop.log`, `<step> round <n> reported no cost, so max_issue_cost_usd can't
see its spend`, whether or not a cost budget is set. An agent stopped over
`max_issue_tokens` has no cost either, but its stop has a `BUDGET` line of its
own instead. With both budgets set, whichever is passed first blocks the
issue, and when both are passed at the same check the comment names the token
budget. Like `max_issue_tokens`, it's a machine key: set it at the top level
of the factory's `loop.json` or in a project's `projects` entry, never in a
project's own `loop.json`. Relabelling the issue starts a fresh budget. `0`,
`0.0` or leaving it out means no budget; anything else that isn't a number
above 0, text, `true`, `false` or an empty string included, stops the run
before it takes an issue with an `ERROR` line naming the key.

A running loop keeps the code it started with: when [`scripts/loop.py`](scripts/loop.py) changes
on disk under it, it logs one `STALE` line on an idle poll and carries on, and
`python3 scripts/loop.py stop` then starting it again picks up the new code.

**More than one at once.** Set `max_workers` in `loop.json` and it works up to
that many ready issues side by side, each in its own worktree. One that depends
on an issue still being worked waits for it. So does one held by a path: when a
ticket's Scope **In** names, in backticks, a file or folder that a running
issue's ticket also named, it waits until that issue's worker ends, and any
ready issue that doesn't overlap can start meanwhile. [`CHANGELOG.md`](CHANGELOG.md) never holds anything: nearly every ticket names it, and a
hold wouldn't stop two entries conflicting. The loop merges a conflict in [`CHANGELOG.md`](CHANGELOG.md) alone itself instead, once it's idle: it merges the base into the pull request, keeps both sets of entries with the branch's on top, runs the tests, and pushes if they pass. While it keeps polling, it looks for a stop, the end of `--for` and ready issues after each pull request's tests, so a ready issue goes before the next pull request. An added entry dated before the base's newest takes the day of the merge, so the log stays newest first, and the loop's comment on the pull request says so. The log says
`#13 HELD waits on #12 for src/app/main.py` once, its queue row in `status.json`
has `waiting_on` and `held_path` while it's held, and with more than one worker
a `--dry-run` prints a `HELD` line for each issue that overlaps its pick. The
loop only knows what tickets name: it won't notice an agent editing a file its
ticket left out, and a worker ends once its pull request is open, so an open
pull request holds nothing. Each issue's agents write what
they say to `.loop/issue-N/agent.log` as they say it. A `claude` agent's
window also shows each tool call it makes by its name and target, such as
`→ Read scripts/loop.py`. Run inside tmux, each
issue also gets a window named `issue-N` that follows that file and closes
when the issue ends, and while it's open the issue's row in `status.json`
names it as `window`. On a Mac the run also writes `.loop/issue-N/watch.command`
for that window, which the pane's **Watch** on the issue opens read-only. A stop
starts nothing new and lets each running issue finish its step. Every worker
runs its own agent sessions, so usage grows with the number of workers.

**Make it yours** with a `loop.json` at the repo root. Any key you leave out
keeps its default:

**First run: narrow `test_command`.** The default `test_command`,
`python3 -m unittest discover -s tests`, runs every test under
[`tests/`](tests/) in the Validate step of every round. On this repo that is
slow, so every round waits for the whole suite before a pull request can open.
To point it at the tests your issue touches, use a `loop.json` like the one
below:

```json
{"test_command": "python3 -m unittest tests.test_check_setup"}
```

Swap in the module or modules your issue touches, and widen the command or
remove the key once you trust the loop.

**Or skip the tests: `"test_command": ""`.** For a project with no tests yet,
or a first run you don't want to wait on, an empty `test_command` runs no
tests at all. A round then passes on the reviewer alone, and the reviewer is
told no tests ran and that a requirement with no test isn't a reason for FIX.
The change is marked untested everywhere: the log says `tests skipped`,
`status.json` and `.loop/history.jsonl` say `skipped`, the pull request has a
bold *Untested* line in place of its Tests section, and the issue comment
says only the review passed. A CHANGELOG merge onto the branch is pushed
untested too, and says so. Three things don't work without it: `auto_merge`
merges nothing while it's empty, `test_first` is refused at `run`, and a
caller project still has to set one. Tests stay on by default.

| Key | Default | Is |
|---|---|---|
| `agent` | `claude -p --permission-mode acceptEdits` | The command that builds, or a name: `claude`, `codex` or `kiro`, with `:<model>` if you like, such as `kiro:amazon-ergo`, or `opencode:<provider>/<model>`, or `copilot:<model>`, or `goose:ollama/<model>`. `ollama` can't build: it has no tools to edit files with. The prompt arrives on stdin, so any other command line works the same way. *A Kiro build*, *An OpenCode build*, *A Copilot build* and *A Goose build* below have what each gets |
| `reader_agent` | `claude -p` | The command that plans and reviews, or a name: `claude`, `codex` or `ollama:<model>`, never `kiro`, `opencode`, `copilot` or `goose`, which build only. It's told not to edit, and anything it edits is thrown away. Held to read tools in the checkout when it's `claude`; for `review`, and in a caller project, it has to be `claude` or `ollama:<model>` |
| `review_agent` | empty | The command that reviews, when it's set, or a name: `claude`, `codex` or `ollama:<model>`, never `kiro`, `opencode`, `copilot` or `goose`. Empty means `reader_agent` reviews. Held to read tools the same way, and for `review`, and in a caller project, it has to be `claude` or `ollama:<model>` |
| `security_review` | `true` | Whether [`agents/security-reviewer.md`](agents/security-reviewer.md) reads each issue's diff after everything else passes, before its pull request opens. `false` turns it off, and `run` refuses anything but `true` or `false`. A project's own `loop.json` can't set it |
| `step_back` | `false` | Only `true` turns it on. After Shape and before the first build, a second reader steps back from the plan, answers five questions in `step-back.md` and says PROCEED or REPLAN; a REPLAN plans once more. Once a run, it also steps back after two FIX reviews in a row and says CONTINUE or REPLAN. *The loop* above has how. `run` refuses any value but `true` or `false` with one `ERROR` line. Off, the loop runs as before and each `.loop/history.jsonl` line's `step_back` is `[]`. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `step_back_agent` | empty | The command that steps back, or a name: `claude`, `codex` or `ollama:<model>`, never `kiro`, `opencode`, `copilot` or `goose`. Empty means `reader_agent` does. A rule in `model_rules`, or an `on_fail`, can set it for the issues it matches. Held to read tools the same way, and in a caller project it has to be `claude` or `ollama:<model>`. `run` refuses one that can't run, such as `ollama` with no model, with one `ERROR` line. Set like `step_back` |
| `test_command` | `python3 -m unittest discover -s tests` | Run by the script, in the worktree. The loop counts a run as passed only when the command exits 0, so if a project's suite already fails before any change, keep those tests out of the command, or out of a script it runs, and name each one with its reason. For a first run, narrow it: see *First run: narrow `test_command`* above this table. Empty (`""`) runs no tests, and every round passes on the review alone, marked untested: see *Or skip the tests* there. A run the loop stops at `test_timeout` (1800 seconds unless set) blocks the issue once: after the tester's run, its tests aren't committed and no build starts, and in VALIDATE the round isn't reviewed or built again. The block names the step, the limit and the file in `.loop/issue-N/` that keeps what the run printed before it was stopped. A command that exits 124 itself counts as failed tests, as before |
| `generate_command` | For this repo, `UPDATE_SAMPLE=1 python3 -m unittest tests.test_dashboard_data.Sample; python3 scripts/draw_dashboard.py`. For a project, empty | Run by the script after each build, before the commit, in the worktree, with the same environment and timeout as `test_command`. What it writes goes in that round's commit, for files the build agent can't make itself. Empty runs nothing. One that fails logs a `GENERATE` line with its exit code, and the round goes on |
| `state_sink_command` | empty | A command the script runs each time an issue run's state changes, so the state can be copied off a machine that's thrown away. It runs through the shell with two more arguments: `status N` after each write of `status.json` from issue N's run, `history N` after its `.loop/history.jsonl` line is written, and `done N` once, after the run's last write to `.loop/issue-N/`, whether the run opened a pull request, was blocked or failed. An issue that never got past the pick gets no `done`, and a run stopped with Ctrl-C may not get one, since the loop doesn't wait for its worker. It runs in the state folder, `.loop/` or a project's folder under it, with nothing on stdin, and its output is never logged. It gets the agents' environment: nothing named like a secret, but the model's own sign-in variables, such as `ANTHROPIC_API_KEY`, and the `agent_env` names do reach it. Where and how it sends the state is up to the command. Each call has 30 seconds, and one that runs longer is stopped. A call that exits non-zero, can't start or is stopped logs one `WARN` line, `state sink failed: exit N`, once per run for each different code: `127` for a command that isn't there, `126` for one that can't start, and `124` for one stopped at the limit. The run carries on. The script waits for each call, so a slow command slows the loop. Empty runs nothing. It doesn't run for `review`. Only the factory's `loop.json` or its `projects` entry sets it, and a project's own that sets it is refused, since it chooses what runs on this machine and where the state goes |
| `github_token_command` | empty | A command the script runs for a GitHub token, so every `gh` call and every push and fetch of a run uses that token in place of the machine's own login, such as a GitHub App's installation token, which can be limited to the repos the loop builds. It runs through the shell in the factory, with nothing on stdin, and has 30 seconds; what it prints on stdout, one word, is the token, and its stderr goes nowhere. It's asked for again once the token is 50 minutes old, so the command should mint a fresh one each time. The token goes in no process's environment or command line, where another process of yours could read it. `gh` reads it from `hosts.yml` in a private folder (0700) inside `~/.config/gh`, which goes when the run ends. Every start of `run`, `review` or `review --pr`, set or not, removes one a crashed run left, or one nothing has written for two hours. A push or fetch gets it from [`scripts/git_token_helper.py`](scripts/git_token_helper.py), which reads it from a pipe that one git command holds and answers for `https://github.com` alone; every other credential helper is cleared, so none is asked for it or stores it, nothing asks a person, hooks are off (so a Git LFS upload on push doesn't run), and global and system git config don't apply. No other git of the loop's fetches anything, so an LFS file stays a pointer on checkout. A file is only out of reach where a sandbox keeps it, so `run`, `review` and `review --pr` refuse the key, with one `ERROR` line, unless the places the loop runs model-written code are held: every role, a rule's and an `on_fail`'s included, is `claude` or `ollama:<model>`, never with a `--settings` of its own; `network_allow` is set, so a build's shell runs in Claude Code's sandbox; `sandbox_commands` is on and working; `sandbox_allow` doesn't name `.config/gh`; and neither `~/.config` nor `~/.config/gh` is a link. In practice that's macOS. It isn't a boundary against code written to get out: a build can write hooks into its worktree's own Claude Code settings, which a later session there runs outside any sandbox, and with `sandbox_strict` off a test command can write files outside the worktree that run later, such as your own Claude Code settings. Both are as true without this key, where the same code reaches the machine's own `gh` login. Each `claude` session is also denied Read and Edit on all of `~/.config/gh`, as written and as it resolves, and the guard refuses that folder and any path under it. The loop also refuses, at its start and before each push or fetch, an `origin` (or, with `fork` set, a `fork` remote) with any URL or push URL that isn't an `https://github.com/` address, and a repo whose own git config sets a `url.`, `http.`, `protocol.` or proxy setting, a remote's `vcs`, `core.sshCommand`, `core.askPass` or `core.gitProxy`, since each could send the token elsewhere or a push on another login. A command that fails, prints nothing or prints more than one word pauses the loop: one `ERROR` line naming its exit code, never what it printed, no issue taken, and each poll asks again. An issue already running stops at its next step that writes to GitHub and is left as it was, `stopped` in `status.json` and not blocked, since a block's labels and comment need the token too; it's taken again once the command prints a token. No `gh` or `git` the loop runs itself falls back to the machine's own login, but `claim_command` and `state_sink_command` are your own commands, and a `gh` in them uses whatever login they find, and an agent's shell or a test command can still reach what its sandbox leaves it, such as a login in the keychain, as it can without this key. Not on Windows, where it's refused. Empty means `gh` and `git` use the machine's own login. Only the factory's `loop.json` or its `projects` entry sets it, and a project's own that sets it is refused, since it chooses what runs on this machine |
| `setup_command` | empty | Run by the script once per worktree, before the planner, with the same environment and timeout as `test_command`, such as `npm ci`. Empty runs nothing. It logs `SETUP done` when it passes. One that fails or times out blocks the issue, with its output kept in `.loop/issue-N/setup-output.txt` and off the public comment. On a branch that already has the loop's commits and no record of setup, it doesn't run and the issue blocks, since it would run what an agent wrote; remove the worktree and the branch to start over. One that passes but leaves anything git would commit blocks too, naming the paths, so it may write only what git ignores. A blocked setup runs again when the issue is put back; a passed one doesn't, even if the command changes, until the worktree is removed |
| `claim_command` | empty | A command the script asks before it takes an issue, so two machines sharing a repo don't both take one. It runs once per issue run, after the dependency check and before `ticket.md`, any label or comment, and the worktree, as `<command> OWNER/NAME N`: the words of the command, split as a shell would but never run through one, then the repo and the issue number as two more arguments. It runs in the factory's folder with nothing on stdin. Exit 0 carries on. A non-zero exit, a command that can't be started, or one that runs past 60 seconds skips the issue with nothing changed on GitHub and no worktree made, and writes one `CLAIM` line to `loop.log` saying which, never the command's output; the loop then doesn't ask about that issue again for `poll_seconds`, and takes the next one meanwhile. Where the loop can't name the repo from `origin`, it skips the issue the same way without running the command. It gets the agents' environment, not yours: the `SECRET_ENV` names are stripped, the model sign-in is passed, and so is whatever `agent_env` names. So a claim made through `gh`, such as assigning the issue, works only where `gh` signs in from the keychain, or with its token's name in `agent_env`, which every agent then gets too. It runs on this machine outside `sandbox_commands`' sandbox. The loop never releases a claim: whatever owns it does, when the claim expires or the work ends. Empty asks nothing. Only the factory's `loop.json` or its `projects` entry sets it; a project whose own `loop.json` sets it is refused |
| `confidential_data` | `false` | `true` for a project whose code or tickets are a customer's confidential information. When `run`, `review` or `review --pr` starts, the loop checks that every agent it could start, each role's, each model rule's and each `on_fail`'s, runs on an account whose terms, not a setting, bar training on what it's sent, asking each tool once with the environment its agents get: `claude` on a Team or Enterprise plan, an API key, or Bedrock, Vertex or Foundry (`claude auth status`, so `CLAUDE_CONFIG_DIR` picks the login); `codex` signed in with an API key (`codex login status`; a ChatGPT login's plan can't be told, so it fails); `kiro` signed in through IAM Identity Center (`kiro-cli whoami`); `ollama` on a local model and a loopback server. Any other command can't be told and fails. It also checks that the repo `gh` would send pull requests to is private and is the clone's `origin`. On any failure it stops with one `ERROR` line naming the role and what it found (a plan's name, never an account, email or key) and takes nothing. Start the loop where the right logins are, such as `export CLAUDE_CONFIG_DIR=~/.claude-team`; a watcher started by launchd gets no such variable unless its plist sets one. It checks the terms an account runs on, not whether the customer has approved that tool: that's their agreement's to say. Only the factory's `loop.json` sets it, at its top level or under `"projects"`; anything but `true` or `false` is refused |
| `sandbox_commands` | `true` | On a Mac, the script runs `test_command`, `generate_command` and `setup_command` inside macOS's `sandbox-exec`, which keeps them from reading or writing `~/.ssh`, `~/.aws`, `~/.config/gh`, `~/.config/gcloud`, `~/.config/git`, `~/.config/op`, `~/.azure`, `~/.kube`, `~/.docker`, `~/.gnupg`, `~/.netrc`, `~/.npmrc`, `~/.pypirc`, `~/.git-credentials`, `~/.gitconfig`, `~/.m2/settings.xml`, `~/.terraform.d`, `~/.claude/.credentials.json` and `~/Library/Keychains`, and the factory's own `company/`, `local-data/`, `.inbox/`, [`factories/`](factories/), `.claude/settings.local.json` and `.loop/` (a `company/` a private copy has committed is in every worktree and in git's history, so this doesn't cover it). They can read, but not write, the factory's `loop.json`, [`scripts/`](scripts/), [`.claude/`](.claude/), [`.githooks/`](.githooks/), [`AGENTS.md`](AGENTS.md) and [`steering/`](steering/), or its clone's `.git/config`, `.git/hooks/`, `.git/commondir` and `.git/config.worktree`, so a command can't change the config the next `run` loads, the loop's code, the guard, or the clone's own git config and hooks, and the factory's `.git` can't be renamed aside to get round it. They can read, but not write, what runs later as you outside any sandbox in your home folder, with `sandbox_strict` on or off: `~/.claude` and `~/.claude.json`, which every Claude Code session on the machine loads, the shells' startup files (`~/.zshrc`, `~/.zshenv`, `~/.zprofile`, `~/.zlogin`, `~/.zlogout`, `~/.bashrc`, `~/.bash_profile`, `~/.bash_login`, `~/.profile`, `~/.config/fish`), login items (`~/Library/LaunchAgents`, `~/.config/autostart`), and the other coding agents' and editors' settings (`~/.codex`, `~/.gemini`, `~/.kiro`, `~/.config/goose`, `~/.cursor`, `~/.vscode`) (#995). Nor can they write their own worktree's [`.claude/`](.claude/) or `.mcp.json`, which the next Claude Code session there loads, hooks and MCP servers included; Claude Code already keeps its own sessions from writing them. A tool a test installs into another folder on your `PATH`, such as `~/.local/bin`, isn't covered. Nor can they write anywhere in the loop's checkouts or under the `.git/worktrees/` of the factory's clone or a project's but their own worktree and git's folder for it, so a process one leaves running can't write a worktree the loop makes after it either; and in that folder not `commondir`, `gitdir`, `config`, `config.worktree` or `hooks`, nor the worktree's own `.git` file, nor a project clone's `.git/config`, `config.worktree`, `commondir` or `hooks/`. So a command can't point the loop's git in any worktree at a repository or config of its own, and neither its worktree nor that folder can be renamed aside to get round it. The rest of that folder, its `index`, `HEAD`, `logs/` and `refs/`, stays writable, so a command that commits in the worktree still works, but one that runs `git worktree add` on the loop's clone fails. An `include` or `includeIf` in your own git config, or a clone's, that names a file the commands can write reopens this, so keep those pointing at files outside the worktrees. A repository a command or a build leaves in the worktree, staged as a submodule or not, is never looked inside by the loop's own git, where its own config, such as an fsmonitor or a filter its `.gitattributes` names, would run outside the sandbox: every git the loop runs in a worktree has `core.fsmonitor`, `submodule.recurse` and the other submodule settings off (but the controls check's diff between two commits, and its reads of a clone's `origin`, none of which looks inside one), `git status` and `git diff` take `--ignore-submodules=dirty`, and the loop stages a submodule's commit from its `HEAD`, read from its files without running git there, rather than with `git add`, which looks inside it whatever the settings say. A submodule entry at a path git might not match exactly, such as one not in Unicode's composed form, blocks the issue with nothing staged. A submodule's moved commit is still staged and shows in the diff; a change inside it that isn't committed there doesn't. Nor does Claude Code's own `git status` in the worktree, when a build, tester or reader session starts, whether or not the sandbox is on: outside caller mode every agent the loop starts has `diff.ignoreSubmodules=dirty` in its environment, and `submodule.<name>.ignore=dirty` for each submodule named in the `.gitmodules` git reads there (the worktree's, a link followed, else the index's, else `HEAD`'s), since one there can say `ignore = none` for its own. So the git the agent's shell runs shows a submodule's moved commit but not a change inside it, in the repositories its tests make too. A `.gitmodules` that isn't a plain file, such as a pipe, refuses the session, which doesn't start. Where `XDG_CONFIG_HOME` is an absolute path, its `gh`, `gcloud`, `git` and `op` folders are denied too, and where `GH_CONFIG_DIR` is, that folder. Each path is denied whether or not it's there, so one made during the run is covered, and no folder from your home folder down to one can be renamed, the folders holding the factory included (for a factory outside your home folder, from the factory's folder down; for `XDG_CONFIG_HOME`, that folder itself, and for `GH_CONFIG_DIR`, the folder holding it), so moving `~/.config` aside doesn't uncover it. A command that tries gets `Operation not permitted`. In the sandbox, the three commands run held, as under `sandbox_strict`: with nothing on stdin, in a session of their own with no terminal, and when one ends or times out, the loop kills every process still in its session, and the whole process group of each, before its own git runs in that worktree, so nothing one started can stage a repository or change the index while the loop's git reads it. If the loop can't confirm the session empty, the command fails with code 125, one `ERROR` line names it, and the loop runs no git of its own in that worktree until the loop stops. A process that starts a session of its own with `setsid` isn't found. The session's first process is a shell that runs the command and passes on its exit code, so a command that opens a terminal by name, the loop's pane or another of yours, can't make it the session's own, which macOS would cut off for everyone when the session ended. So a `setup_command` that leaves a server running for `test_command` finds it gone: start it in the command that uses it. A `GH_CONFIG_DIR` set to a wide folder, such as your home folder, denies all of it. With `~/.gitconfig` out of reach, the commands run with `GIT_CONFIG_GLOBAL=/dev/null`, and git's `core.excludesFile` and `core.attributesFile` point at `/dev/null` too, so git reads no global config and doesn't warn about the files under `~/.config/git`. Those two settings outrank a repository's own, so a test that sets either in a repository's config gets `/dev/null` instead. Tests that commit set `user.name` and `user.email` themselves, or `GIT_AUTHOR_NAME` and `GIT_COMMITTER_NAME`. When the loop starts, it checks that `sandbox-exec` can apply a profile; where it can't, as inside another sandbox, the commands run without it and the loop logs one `WARN` line saying why, except for a project with `sandbox_strict` on, where the loop stops instead (see its row). It checks once a run, so after a one-off failure, such as a timeout, restart the loop to check again, as the line says. It covers files only: the network, the keychain's API (`security`, or `gh auth token` when `gh` keeps its login there), a hard link made earlier to a denied file, and a gcloud config moved with `CLOUDSDK_CONFIG` are still in reach. Only `true` turns it on. `false` turns it off, for tests that need one of those paths, and only the factory's `loop.json` sets it: at its top level for every project, or under `"projects"` for one. A project's own `loop.json` that sets it is refused, because anyone who can push to the project could otherwise switch the sandbox off for its own commands. For a project whose commands need one or two of those paths, `sandbox_allow` lets just those through and keeps every other denial: for a private npm registry, `"projects": {"app": {"sandbox_allow": [".npmrc"]}}` lets `npm ci` read `~/.npmrc`. Each entry is a name exactly as this row writes it after `~/` or the factory's folder, such as `.npmrc`, `.config/gh` or `company`, not a `~` or absolute path; a `.config/` name is let through under `XDG_CONFIG_HOME` too, and `GH_CONFIG_DIR` stays denied. Allowing `.gitconfig` also points `GIT_CONFIG_GLOBAL` at `~/.gitconfig` instead of `/dev/null`, so git reads it and never opens the still-denied `~/.config/git/config`, and with both allowed it's left unset, and allowing `.config/git` also drops the `/dev/null` `core.excludesFile` and `core.attributesFile`, so git reads the ignore and attributes files in `~/.config/git` or `XDG_CONFIG_HOME`'s `git` folder; with `.config/git` alone, git still reads no `config` file from there. It's empty by default, only the factory's `loop.json` sets it, and a project's own that sets it is refused. A value that isn't a list of names, a name the sandbox doesn't deny, or `.loop`, the loop's own state, which the sandbox denies but never lets through, is refused with one `ERROR` line when `run`, `review` or `review --pr` starts, so nothing is taken, and under it the three commands let nothing through, whatever path reaches them. With the sandbox on, the loop logs one `WARN` line when it starts, naming each path it lets through. It doesn't apply to a caller project, whose commands keep every denial: a caller's loop with it set logs one `WARN` line saying so. Turned off on a Mac, the loop logs one `WARN` line when it starts. Off a Mac there's no sandbox: the commands run as before and the loop logs one `WARN` line when it starts. For a project with `sandbox_strict` on, turned off or off a Mac, `run`, `review` and `review --pr` stop with one `ERROR` line in place of that `WARN` and take nothing. Any value other than `true` or `false`, such as `"true"` or `1`, is refused with one `ERROR` line when `run`, `review` or `review --pr` starts, so nothing is taken. Under such a value, `test_command`, `generate_command` and `setup_command` also refuse to run on their own, whatever path reaches them. `stop` still works. A caller project (see `caller`) needs it: its commands are held to their own folders instead (see `caller`, `caller_read_allow` and `caller_write_allow`), and where they wouldn't run in `sandbox-exec`, because it's `false`, the machine has none, or it can't apply a profile, `run` refuses to start it with one `ERROR` line in place of the `WARN`. The agents' own tool calls aren't in it, including the tests a build runs with `builder_runs_tests`. For one project, `sandbox_strict` also holds their writes and their network: see its row and the paragraph on it under this table |
| `sandbox_strict` | `false` | Not yet a boundary against a command written to get out: see the paragraph on it under this table. Whether a project's `test_command`, `generate_command` and `setup_command` run deny-by-default for writes and the network as well, on a Mac where `sandbox_commands` applies. On, they may write only the issue's worktree, a temp folder the loop makes for each command (`TMPDIR`) and removes after, git's folder for that worktree, what `sandbox_allow` lets through and what `sandbox_write_allow` lists, and reach only what `sandbox_network` says; every path `sandbox_commands` denies stays denied. The clone's shared `.git` stays read-only on purpose, so a command that commits or fetches in the worktree fails. When the loop starts, it logs one `INFO` line naming what they may write and the network setting, and saying so. Where the sandbox can't apply, off a Mac, with `sandbox_commands` false, or where `sandbox-exec` can't apply a profile, `run`, `review` and `review --pr` stop with one `ERROR` line saying which, in place of the sandbox's `WARN`, and take nothing. It doesn't apply to a caller project, whose commands are held by `caller` already. Only `true` turns it on; any other value but `false` is refused with one `ERROR` line when `run`, `review` or `review --pr` starts, so nothing is taken. Only the factory's `loop.json` or its `projects` entry sets it, and a project's own that sets it is refused |
| `sandbox_write_allow` | `[]` | What those commands may write besides that under `sandbox_strict`: a list of absolute or `~/` paths, each a folder with all it holds or a file, such as the package caches they fill outside the worktree (`~/.npm`, `~/.cache/uv`). A path `sandbox_commands` denies stays denied. Anything but a list of such paths is refused with one `ERROR` line when `run`, `review` or `review --pr` starts. Only the factory's `loop.json` or its `projects` entry sets it |
| `sandbox_network` | `"any"` | What those commands may connect to under `sandbox_strict`: `"any"` leaves the network as it is, `"local"` allows loopback addresses alone, and `"none"` nothing, unix sockets included, so not an ssh agent's either. Listening and taking connections are left alone, so a test can still start a local server, though under `"none"` it can't connect to it. Any other value is refused with one `ERROR` line when `run`, `review` or `review --pr` starts. Only the factory's `loop.json` or its `projects` entry sets it |
| `caller_read_allow` | the tool folders `~/.nvm`, `~/.pyenv`, `~/.rbenv`, `~/.rustup`, `~/.volta`, `~/.cargo/bin`, `~/.local/bin`, `~/.local/share/uv` and `~/.bun/bin` | What a caller project's `test_command`, `setup_command` and `generate_command` may read under your home folder, the factory and the loop's checkouts, besides the caller's clone, its worktree and the run's temp folder: a list of absolute or `~/` paths, each a folder with all it holds or a file. The default is where version managers and uv keep interpreters and tools, the same folders the guard lets a held build's shell name. A path the sandbox denies stays denied. Anything but a list of such paths stops `run` with an `ERROR` line before any issue is taken. Only the factory's `loop.json` or its `projects` entry sets it |
| `caller_write_allow` | `[]` | What those commands may write besides the issue's worktree, the run's temp folder and git's folder for that worktree: a list of absolute or `~/` paths. Empty by default: a cache one caller can write is one another project's build reads, so the loop points each run's caches at its own temp folder instead. Nothing under the factory becomes writable through it, and a path the sandbox denies stays denied. Anything but a list of such paths stops `run` with an `ERROR` line. Only the factory's `loop.json` or its `projects` entry sets it |
| `test_first` | `false` | Only `true` turns it on. A separate agent writes failing tests, in new files only, after the planner and before round 1, and the build has to make them pass without changing them. The issue blocks if the tester changes nothing, changes or deletes a file that already existed, changes a path outside `test_paths` or a lockfile, or its tests already pass. A build that changes or deletes one of its files blocks too. A branch with a `round 0 (tests)` commit skips the tester and keeps that commit's files fixed |
| `tester_agent` | empty | The command that writes the tests, named the same way as `agent`. Empty means `agent` |
| `model_rules` | `[]` | Rules that pick an issue's models from its labels, where its change lands and how big it is, once, when the loop picks it up: a list of objects, each with a `name`, at least one of the conditions `labels`, `paths`, `max_files` and `max_criteria`, and one or more of `agent`, `tester_agent`, `reader_agent`, `review_agent` and `step_back_agent`, each given as a name (`claude:<model>`, `codex`, `ollama:<model>`, `kiro:<model>`), never a command line. A rule that doesn't set `step_back_agent` leaves the step-back on the project's `step_back_agent`, else the rule's `reader_agent`, else the project's. The first rule whose conditions all hold applies for every round of that run, and a role it leaves out keeps the setting above. No match, or no rules, runs as before. A label or Scope changed mid-run counts from the issue's next run. A round's review can step up to a rule above the one picked when the branch changes a file that rule's `paths` name; *Models by label, path and size* below has how. `loop.log` gets a `MODELS` line after `DISCOVER` naming the rule, or `no rule`, and each role's model, and the issue's `.loop/history.jsonl` line gains `model_rule`, `models` and `review_rules`. A rule that can't be used, such as one with no name, no condition, an empty `labels` or `paths`, a `max_files` or `max_criteria` that isn't a whole number of 1 or more, an unknown role, a command line, `ollama` as a build, `kiro` as anything but a build or tester, or in a caller project a planner, reviewer or step-back that isn't `claude` or `ollama:<model>`, stops `run` before it takes an issue, with one `ERROR` line naming it. A project's entry in `projects` can set its own list, which replaces the top-level one for that project. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own. *Models by label, path and size* below has an example |
| `on_fail` | `{}` | The roles an issue moves up to after a failed round: an object with one or more of `agent`, `tester_agent`, `reader_agent`, `review_agent` and `step_back_agent`, each named as in `model_rules`. A rule in `model_rules` can carry its own `on_fail`, which must name one role at least, and this top-level one applies only to an issue no rule matched: a matched rule without one never moves up. After a round whose tests failed or whose review said FIX, the next round and every one after it run on those roles, once per run, and a role it leaves out keeps the model it had. An app that didn't answer or an evaluator's FIX doesn't count, and a failed last round moves nothing, as no round is left. `loop.log` gets a `STEPUP` line, such as `round 2 on on_fail after round 1 tests failed: agent=claude-opus-5-5`, and the issue's `.loop/history.jsonl` line gains `stepped_up_at`, the round that first ran on them, or `null`, beside `models`, the models the run ended on. One that can't be used stops `run` before it takes an issue, with one `ERROR` line naming the rule or `on_fail`. Empty means no issue moves up. Set like `model_rules`, never in a project's own `loop.json` |
| `test_paths` | `["tests/**"]` | Globs for the files the tester may write. `*` stays within a folder and `**` crosses folders. For a project, set it in the factory's `projects` entry |
| `base`, `max_rounds` | `main`, `5` | Where branches start, and rounds before giving up |
| `metrics` | `{}` | The numbers an issue can ask the loop to improve, by name (see *Metric mode* below). Each is an object with a `command` that prints the number, a `direction` (`lower` or `higher` is better) and a `pattern`, a regular expression whose first group captures the number (the last match counts). Optional: `timeout_seconds` (300), `min_change` (0) and `protect`, a list of files and folders (not globs) no try may change. A project's own `loop.json` sets it; a caller project's comes from the factory's. A malformed one stops `run` before it takes an issue |
| `max_tries` | `30` | The most tries a metric run makes, a whole number above 0. Only the factory's `loop.json` sets it, at the top level or in the project's `projects` entry. A project's own `loop.json` never sets it |
| `builder_runs_tests` | `false` | Only `true` turns it on, and only for a `claude` build agent. The build agent may then run `test_command`, and nothing else new, inside its round, and is asked to fix what fails before it finishes. The loop still runs the tests after it and the reviewer still reads them. Measured on a local model, it took fewer rounds and about a quarter less time for the same scores |
| `max_workers` | `1` | How many issues it works at once. Each runs its own agent sessions, so usage grows with it |
| `max_issue_tokens` | `0` | Tokens one run of an issue may use before it's blocked. `0` means no budget. *A token budget* above has the detail |
| `max_issue_cost_usd` | `0` | Dollars one run of an issue may spend, from the cost its agents report, before it's blocked. `0` means no budget. *A dollar budget* above has the detail |
| `retro` | `false` | Only `true` turns it on. Each entry in `.loop/lessons.md` then gets findings on why the lesson reached the agent late, from one more `reader_agent` run over the run's session logs in `~/.claude/projects`, with the digest in `.loop/issue-N/evidence.md`. A finding that cites a record not in the logs is dropped, and one the logs don't bear out says `(unverified)`. A file [`CLAUDE.md`](CLAUDE.md) loaded may not appear in the logs, so a finding about one can say that wrongly. A session with no log, such as a Codex run, says `no session log`. It runs after the pull request opens or before the block, and if it fails, times out or is over budget, the entry says unclassified and the run ends the same. On a pass its tokens are in `usage.json` but not in that run's `history.jsonl` line |
| `hours` | empty | When `run` and `review` may start something, in local time, such as `Mon-Fri 09:00-17:00`. Empty means any time; `--hours` replaces it for one run. *In working hours* below has the format |
| `worktree_dir` | `~/.sanvio-loop/<repo>` | Where the build checkouts go. Keep it outside the clone: an agent started inside it loads this repo's [`CLAUDE.md`](CLAUDE.md) twice and stops to ask you to restart from the root |
| `ready_label`, `blocked_label` | `loop-ready`, `loop:blocked` | What it looks for, and what it leaves on a failure. `run` refuses to start when either is missing from the repo, and its `ERROR` line names the `gh label create` command that makes it |
| `review_query` | `review-requested:@me` | The GitHub search `loop.py review` runs to find pull requests that ask for you |
| `review_label` | empty | A label whose open pull requests `loop.py review` also takes, as well as the ones `review_query` finds, each once per head commit. Empty means off. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `label_own_prs` | `false` | Whether `run` puts `review_label` on each pull request it opens or pushes to, so `review` takes it. Needs `review_label` set. A label that isn't added is an `ERROR` line in the log, and the issue isn't blocked. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `review_hold_label` | `skip-review` | A label the loop puts on its open pull request when a round on it starts, and takes off just before that round's push, so outside review agents that skip by label review the finished change. A pull request the loop blocks keeps it. Empty means off. Independent of `label_own_prs` and `review_label`. A label that can't be added or removed is one `WARN` line per run, never a block. GitHub only |
| `review_logins` | empty | The GitHub logins whose review a round reads, such as the person who hands this loop issues as a factory. Empty means the login the loop runs as. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `outside_review_logins` | empty | The GitHub logins your outside review agents comment as, in the API's form with `[bot]` on the end, such as `review-agent[bot]`, though a comment on GitHub's page shows the login without it. Only a bot account's comments count, so a login without `[bot]` matches nothing. Its line comments on the loop's own open pull requests the idle pass triages. *Answering a review yourself* below has what it does with each. Empty triages nothing and asks GitHub nothing more than before. A value that isn't a list of logins is one `ERROR` line, and nothing is triaged. GitHub only. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `agent_env` | empty | Variables every agent keeps although their names look like a secret's, for a provider that signs in through them, such as `["AWS_PROFILE", "AWS_REGION"]` for Bedrock. Each is kept only where it's set. A value that isn't a list of strings, such as `"AWS_PROFILE"` or `["A", 3]`, is refused with one `ERROR` line when `run`, `review` or `review --pr` starts, so nothing is taken. An empty list is fine. When one of the provider settings `AWS_REGION`, `AWS_DEFAULT_REGION`, `AWS_PROFILE`, `GOOGLE_APPLICATION_CREDENTIALS` or a `CLAUDE_CODE_*_TOKENS` limit is set where the loop starts but isn't listed here, the loop logs one `WARN` line at start naming each one, never its value. No agent gets it, so list it here to pass it through. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `network_allow` | `null` | A list of domains, an empty one included, runs a `claude` build and tester agent's shell commands in Claude Code's sandbox: network only to those domains, writes only to the worktree and temp, and the home folder's credential folders (`~/.ssh`, `~/.aws`, `~/.config/gh` and others) unreadable. It fails closed and never auto-approves a command. `null` leaves it off. On Windows, on Linux without `bwrap` and `socat`, or with another build agent, the loop logs an `ERROR` and takes no issue. With it set, `run` also checks at start that the sandbox can start: `bwrap` making a network namespace on Linux, `sandbox-exec` applying a profile on macOS. Where it can't, as inside another sandbox or a container, the loop logs one `ERROR` and takes no issue; setting it to `null` leaves containment to the outer sandbox. That doesn't apply to a caller project, whose agents run only in Claude Code's sandbox: there the `ERROR` says it can't run on this machine. A pass doesn't prove Claude Code's sandbox will start. An entry anyone can register a host under, such as `github.io`, `pages.dev` or `co.uk`, gets one `WARN` line at start, since the agents could reach a host someone else runs there; the run carries on. A name under one, such as `myorg.github.io`, isn't warned about. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `fork` | `null` | `OWNER/NAME` of a fork of `origin`'s repo, owned by the login the loop runs as. Set, `run` pushes every `loop/issue-N` to it through a remote named `fork`, never to `origin`, and opens each pull request into `origin`'s base from `<owner>:loop/issue-N`. A round fetches the fork's branch and takes only that fork's pull request, and the merge that keeps both [`CHANGELOG.md`](CHANGELOG.md) entries pushes there too. Before an issue is worked, once a run, the loop checks that GitHub has the fork under that name, that its parent is `origin`'s repo and that its own login owns it; one that fails blocks the issue saying why, and nothing is pushed. An issue whose `loop/issue-N` is still on `origin` from before `fork` was set blocks too, and the merge leaves its pull request alone. Every `gh` call then names `origin`'s repo, and `auto_merge`, which never merges a pull request from a fork, never merges these. `null` pushes to `origin`. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own. A fork is a fork of one repo, so set a project's in its `projects` entry: a top-level one reaches every project too, and blocks each one whose `origin` it isn't a fork of |
| `caller` | `false` | Whether this project is an outside caller's repo, which someone else's setup labels issues in for this factory to build. Only `true` turns it on, and `run` refuses any value but `true` or `false` with an `ERROR` line. On, an issue waits in the queue until a person here accepts it: no agent reads it, nothing is said or changed on it, its queue row in `status.json` has a `note` saying why, and the log says `HELD` once. Once accepted, it's blocked, saying why, if its body or title changed after the acceptance or its body holds an HTML comment, whoever wrote it, or if it lacks any of the `## Objective`, `## Acceptance Criteria`, `## Scope` and `## Verification` sections with text under each, which an `ORDER` line names. All of that comes before any agent or worktree. `ready_label`, `blocked_label`, `test_command`, `test_timeout`, `setup_command`, `generate_command` and `base` then come from the factory's `loop.json`, its top level or the project's entry, never from the caller's own `loop.json`, which the caller can push to; the entry may set them, and the caller's own `loop.json` needn't exist. Where the caller's own file sets any of them, `run` logs one `WARN` naming each one it ignored. `run` refuses to start a caller project whose `test_command` the factory doesn't set, since the default tests this repo. `run` refuses to start a caller project with `network_allow` unset, `max_issue_tokens` of `0`, or no `account_tier`, or where its commands wouldn't run in `sandbox-exec` (see `sandbox_commands`). Its claude build and tester agents' own tool calls are held away from the factory's private folders, its `loop.json`, and another project's clone, state and worktrees: Claude Code's sandbox and deny rules name each one, and the guard refuses any path outside the issue's worktree and the clone's `.git`. Its `test_command`, `setup_command` and `generate_command` run only in `sandbox-exec`, held to their own folders. They may write only inside the issue's worktree, a temp folder the loop makes for each run and removes after, and what `caller_write_allow` lists; the worktree itself can't be renamed. Their git reads and writes a copy of the worktree's index in that temp folder, so nothing they stage reaches the loop's own git. They may read nothing under your home folder, the factory, the loop's checkouts, `/Users`, `/Volumes` or the system's temp folders but the caller's clone, that worktree, the run's temp folder and what `caller_read_allow` lists, so one run never sees another's. `TMPDIR` and the uv, pip, npm and XDG caches point into the run's temp folder, so no package cache is shared with another project. Whatever the two lists say, they can't read or write the paths `sandbox_commands` denies, the factory's private folders and `loop.json`, another project's clone, state or worktrees, or the caller's own state folder, and they can't write the clone's `.git/config`, `hooks/`, `info/` or `modules/`, or the files git follows to find a worktree's repository. uv's `credentials/` and an `etc/npmrc` under `~/.nvm` or `~/.volta` stay unreadable inside the tool folders. Where git or python3 is Apple's, each call prints that `xcrun` couldn't create its cache file: that's the sandbox refusing a write outside the run's folders, and the command still runs. They run with nothing on stdin, in a session of their own with no terminal, and can't open a terminal device by name, so they can't read what's typed in the loop's pane. When one ends or times out, the loop kills every process still in its session, and the whole process group of each, before it removes the run's temp folder, so one that moved to a group of its own and keeps forking goes too. If the loop can't confirm the session empty, because `ps` can't run or its last look still finds a process there, the command fails with code 125, one `ERROR` line names it, and the loop runs no git of its own in that worktree until the loop stops. Then it ends every process still in the command's sandbox, which no process can leave, so one that started a session of its own with `setsid` goes too: the command's profile denies reading one empty file and allows reading another, both with names it can't guess, and the loop asks the kernel which of your user's processes have a sandbox that answers that way. It stops each one it finds, asks again, and kills it only if it still answers that way, so a process that took a finished one's pid is let go. Where a look can't tell, or the last of them still finds one, or the command, still running, never showed as in its sandbox in its first 5 seconds, the command fails the same way. When `run` starts, it checks this works on the machine by finding a process of its own in such a sandbox, and nothing else, and takes no issue from a caller project where it doesn't. It was measured on macOS 26.6.2 on Apple silicon; an Intel Mac uses its own calling convention, not tested live, and that start check refuses it if the convention is wrong. One forking so fast that each process `ps` lists has exited before the loop looks at it can still be missed, and the command doesn't fail for it. They can't ask macOS for the keychain or the clipboard, can't connect to a unix socket but DNS's and those in their own worktree and temp folder, so not to a tmux server, an ssh or gpg agent or Docker, and can't hand work to a process outside the sandbox through `open`, `launchctl` or Apple events. The sandbox starts from denying everything and allows back only what a typical test suite was measured to need on macOS 26.6.2, with git, Python's `unittest`, `node --test`, `uv` and `npm`: starting and signalling its own processes, reading (the rules above narrow it), the devices a program's start-up writes, reading the `sysctl`s the workload reads (the OS version, the host name and the hardware's size, CPU feature flags under `hw.optional.` and `machdep.cpu.`, and the name lookups `sysctl -n` makes; never a process listing such as `kern.proc.all`), the POSIX semaphores Python's `multiprocessing` names `/mp-...`, the network, and six macOS services: `opendirectoryd`'s `libinfo` and `membership`, `bsd.dirhelper`, `logd`, `notification_center` and `trustd.agent`. Not `diagnosticd`, which reads the unified log live. Any other service, `sysctl`, semaphore or operation is refused. A command that fails gets, after its output, up to 20 of the refusals the kernel reported for its sandbox while it ran, read with `log stream`, one line each naming the process and what it was refused, leaving out `diagnosticd`'s, which any program that logs asks for; where `log` can't start, the command still runs and the loop logs one `WARN` saying refusals won't be named. `log stream`'s file stops at 8 MB, and the next `run` ends a stream a killed loop left running, found by the pid file the loop wrote for it, and removes its files. A test that needs something off the list fails, and those lines say what to add, on a newer macOS too. Their network is closed (#806): `test_command` and `generate_command` reach no address at all, loopback included, so a test that starts a local server and connects to it fails, and neither can look up a name. `setup_command` reaches only the domains in `network_allow`, and their subdomains, through a proxy the loop runs for it on one free port of `127.0.0.1`, and the same port of `::1`, outside the sandbox: `CONNECT` to port 443 and a plain `GET` on port 80, whose answer comes back while nothing more the command sends on that connection goes on, with `HTTPS_PROXY`, `HTTP_PROXY`, their lower-case forms and npm's two proxy settings pointing at it, and `NO_PROXY` unset. It connects only where a name resolves to a public address, never loopback, a private network or a cloud's metadata service, and holds at most 32 connections at once: past that a connection is refused at once, with a 503 or, where the client had already sent its request, a reset, and costs the loop no thread. Anything else gets 403, and each host it refuses is one `NET` line, at most 20 a command, naming the host alone. No caller command can open a TCP or UDP listener either, only unix sockets in its own worktree and temp folder. Where the proxy can't start, `setup_command` doesn't run and the issue blocks after one `ERROR` line. An allowed host is still a way out: the proxy limits where a command's data can go, not what it sends there, and it judges the name in the request without inspecting TLS. Its claude build and tester agents start with `--setting-sources user` and `--strict-mcp-config`, so none of the caller's own [`.claude/`](.claude/) settings (its hooks, permissions and `env` block), rules, skills and agents, and none of its `.mcp.json` servers load: your user settings do, and the guard, sandbox and deny rules the loop passes with `--settings` still apply. Its [`CLAUDE.md`](CLAUDE.md) doesn't load by itself either; the build reads it as a file, through the guard, as the prompt tells it to. The guard gets the folders it holds the build and tester to on its own hook command, not from the environment. `reader_agent`, and `review_agent` where it's set, must be a `claude` command or `ollama:<model>`: `run` refuses any other with one `ERROR` line before any issue is taken, since `codex`'s read-only sandbox can still read files outside the checkout. A `claude` planner, reviewer and retro run with `--restricted`, which loads none of the caller's settings and holds them to Read, Grep and Glob in the checkout; checked live on Claude Code 2.1.327, Read refuses a file that resolves through a symlink to outside the checkout, and Grep and Glob don't follow one. An `ollama` reader has no tools and no guard. Name a text-only model: `ollama run` reads an image file a vision model's prompt names, from anywhere your user can. Every git command the loop runs in a caller project, and the one in its `controls.py` check, runs with hooks, fsmonitor and replace refs off, never looks inside a submodule (`status` and `diff` get `--ignore-submodules=all`, which a caller's `.gitmodules` can't override), runs no external diff or textconv, and runs none of the filter, diff or merge drivers any git config names, your own and `lfs` included, since a caller's [`.gitattributes`](.gitattributes) can pick one for any file. So a caller's repo that uses git-lfs gets its pointer files, not their content. `gh` runs git of its own in the clone, without these. Around each of its commands and each build and tester session, the loop hashes what its own git reads next: the clone's `.git/config`, `config.worktree`, `commondir`, `hooks/` and `info/`, and the worktree's own git files. It also looks for a `.git` anywhere below the worktree's top, a file, folder or link in any case, then and before it runs git in a worktree an earlier run left. A change, or such a `.git`, blocks the issue, naming each file, and writes `git-tampered` in the project's state folder: from then on the loop runs no git in that project and `run` takes no issue from it, until a person looks at the clone and its worktrees and deletes the file. Its commands can't make a `.git` in the worktree by name, but can move a repository in from their temp folder, so the search is what holds. The loop's git in a worktree takes git's folder from the link the clone keeps back to it, never from the worktree's `.git` file, which a build's shell can rewrite, and runs nowhere under the loop's checkouts that the clone doesn't link back to. Before any git that writes the worktree from its index, the loop checks the index names no path outside the worktree, no `.git` and no submodule, and is a regular file, not a link: git checkout would write such a path, and a link could name an index anywhere, so either refuses the git and marks the project. When a build or tester agent ends, however it ends, the loop ends what it left running in its session, as it does for a command, then what its shell left in its sandbox, a `setsid` child included: its Claude Code sandbox gets a marker file of its own in `denyRead`, beside an allowed sibling, and is found the same way. While one of its Bash calls runs, the loop looks for that sandbox once a second. A session whose sandbox can't be confirmed empty, or with a Bash call that ran 3 seconds or more without the sandbox ever being found (a call still running when the session ends counts), as would happen if a Claude Code release stopped putting the marker in its sandbox, fails its step with code 125, one `ERROR` line says why, and the loop runs no git in that worktree until it stops. Its marker files are kept until then, when the loop sweeps them once more and says if that still can't confirm. The sweep finds only what is still in the sandbox. Measured on Claude Code 2.1.334, an agent's shell can't use `launchctl`, Apple events, a unix socket or `open`. Claude Code's `sandbox.allowAppleEvents`, when true, lets `open` start a program outside the sandbox that no sweep finds, so the loop sets it to false in the settings it passes, which Claude Code ranks above your user settings. The loop's sandbox block replaces any `sandbox` block from a lower settings scope whole, so a key there that would widen the sandbox, such as `excludedCommands`, `filesystem.allowWrite`, `filesystem.allowRead`, `network.allowUnixSockets`, `network.allowAllUnixSockets`, `network.allowMachLookup` or `network.allowedDomains`, doesn't reach a caller's agents, even where the loop's block doesn't set that key. That was measured on Claude Code 2.1.336 with the keys in project settings, which rank below the loop's settings as your user settings do, not with user settings themselves. It holds only while the block is there: a caller can't start without `network_allow`, so its build and tester agents always get it. Re-measure after a Claude Code upgrade. Its agents start with the same drivers turned off, as Claude Code runs git in the worktree when a session starts; their own git is otherwise as it was, since their tests make repositories of their own. Before it removes a merged issue's worktree, the loop looks for a `.git` and checks the index there too. The guard refuses a held build's file-tool write to a file with a second hard link, which could be a file outside the worktree. After the tests, and again at the push, the branch has to be the commit the review read, or nothing is pushed. The guard also refuses a held build's file-tool writes anywhere in the clone's `.git`, its refs and objects included, and to any `.git` inside the worktree. It refuses a shell command naming `.git/config`, `config.worktree` or `hooks/` too, but only on a best-effort basis, as a variable or a `cd` gets past it. What holds is that Claude Code's sandbox lets that shell write only the worktree and temp, and the hashes and the `.git` search catch what it leaves there. On an HFS+ disk, a name holding a character HFS+ ignores, such as `.g` and a zero-width joiner before `it`, still reaches git as `.git`, so `run` refuses to start a caller project whose worktrees would be on a disk that isn't APFS, with one `ERROR` line naming the folder and the format `diskutil` gives, and refuses too where `diskutil` can't say; a folder not made yet is judged by the nearest one above it. Keep `network_allow` to the registries a caller's setup needs, since each one is a way out, and still don't turn `caller` on for a repo you don't trust: code a build or a test writes can run later outside the sandbox (#995). Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `accept_label` | `factory:accepted` | The label a person here adds to a caller's issue to accept it. It counts only when the newest event adding it, as GitHub records it, was by a login in `acceptors`, and the log names who in an `ACCEPT` line. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `acceptors` | empty | The GitHub logins whose `accept_label` accepts a caller's issue, in any case. Empty accepts nothing, and `run` logs a `WARN` saying so. One added by anyone else holds the issue, and the `HELD` line names who added it. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `account_tier` | `null` | The plan the agents run on, such as `Claude Team`, as a caller's pull request names it. A caller project needs it to start. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `review_rubric` | [`review-rubric.json`](review-rubric.json) | The file, from the factory's root, that turns a posted review's verdict into a grade out of 10. *The grade on a review* below has the detail. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |
| `auto_merge` | `{"enabled": false, "min_grade": 10, "bases": [], "method": "squash", "authors": []}` | Whether `loop.py review` merges a pull request it graded. Off, the factory never merges. On, it merges one graded at least `min_grade` on its current head, into a base in `bases`, by a login in `authors` (empty means the login the loop runs as), once every check on that commit has passed, with `method`: `merge`, `squash` or `rebase`. Empty `bases` merges nothing. Protect every base in `bases`. A key you leave out keeps its default. `hold_paths`, a list of globs and none unless you set it, holds any pull request that changes a path one matches, and a base with `security/VERSION` holds more, read from the base branch on `origin`. The hold fails closed: anything it can't read holds the pull request. A held pull request is merged by hand. Set at the top level, `hold_paths` reaches every project. *Merging, when you turn it on* below has the detail. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own |

To have one model build and another review it, set the two apart:

    "agent": "claude -p --model <one model> --permission-mode acceptEdits",
    "review_agent": "claude -p --model <another model>"

Or name the tool, and the loop gives it the flags its job needs. Codex
reviews, in its read-only sandbox, with:

    {"review_agent": "codex"}

To build with Claude and review with a model on your own machine:

    {"review_agent": "ollama:qwen3"}

A name can carry a model, as in `claude:<model>` or `codex:<model>`. Ollama
needs one. A name that can't do its job, `ollama` as `agent` or `ollama` with
no model, stops the run before it takes an issue, and the log says why.

**Models by label, path and size.** Here, changes to the loop and its hooks
build and review on the strongest model, `security` issues do too, and
`documentation` issues and small changes build on a mid-tier one. Every other
issue runs on the settings above:

    "model_rules": [
      {"name": "loop", "paths": ["scripts/loop.py", ".claude/hooks/**"],
       "agent": "claude:claude-opus-5-6", "review_agent": "claude:claude-opus-5-6"},
      {"name": "security", "labels": ["security"],
       "agent": "claude:claude-opus-5-6", "review_agent": "claude:claude-opus-5-6"},
      {"name": "docs", "labels": ["documentation"], "agent": "claude:claude-sonnet-5-6"},
      {"name": "small", "max_files": 2, "max_criteria": 3, "agent": "claude:claude-sonnet-5-6"}
    ]

A rule matches when every condition it carries holds:

- `labels`: every label it lists is on the issue, matched exactly.
- `paths`: a path the issue's **Scope** names under **In:** matches one of its
  globs, or is a folder that holds one, so a Scope of [`scripts/`](scripts/) meets
  [`scripts/loop.py`](scripts/loop.py). A glob's `*` and `?` stay within a folder, and `**/` is any
  folders or none.
- `max_files`: the Scope names at least 1 path and no more than this many.
- `max_criteria`: the issue's `## Acceptance Criteria` has at least 1 and no
  more than this many lines starting `- [ ]`.

An issue whose Scope names no path meets no `paths` and no `max_files`, so it
falls through to the next rule. The first rule that matches wins, so order the
list from the rule whose miss costs most: important paths first, then labels,
then a small-change rule last, so a small change to the loop still takes
`loop`.

**The review steps up.** A Scope can miss what the build really changed. Before
each round's review, the loop lists the files the branch changes against its
base. The first rule above the one picked that carries both `paths` and a
`review_agent`, and whose `paths` match one of those files, reviews that round
on its `review_agent`. With no rule picked, every rule counts as above. Only
that rule's `paths` count, not its labels or limits. So a `documentation` issue
whose branch touches [`scripts/loop.py`](scripts/loop.py) is reviewed on `loop`'s model, and
`loop.log` says `MODELS review steps up to rule "loop" for scripts/loop.py`.
The builder, the tester and the planner keep the picked models, and the next
round checks again. A rule below the one picked never steps a review up. Each
round's rule, or `null`, goes in the history line's `review_rules`.

The docs and small rules leave the reviewer out, so those changes are still
reviewed on the project's `reader_agent`.
[`steering/model-selection.md`](steering/model-selection.md) has which work never goes to a cheaper tier.

**A Kiro build.** `"agent": "kiro:<model>"`, or `tester_agent`, or a rule's
or an `on_fail`'s build, runs `kiro-cli chat --no-interactive --model <model>`
with the prompt on stdin, so any model `kiro-cli chat --list-models` shows,
such as `amazon-ergo`, can build. Before each session the loop writes a Kiro
agent of its own to `~/.kiro/agents/sanvio-factory-<random>.json` and removes
it once the session ends. That agent has Kiro's `read`, `write`, `grep` and
`glob` tools, no MCP server, and none of Kiro's `aws`, `delegate` or
`knowledge` tools. A build gets Kiro's shell for two commands only: `git rm`,
since Kiro's file tools can't delete and a review can ask for a file to go, and,
with `builder_runs_tests`, the test command. Either takes arguments that don't
chain, pipe, redirect or substitute; Kiro refuses any other command in a session
nobody is watching.
Before every tool call, Kiro runs
[`.claude/hooks/kiro_guard.py`](.claude/hooks/kiro_guard.py), which puts each
path and command the call carries to [`guard.py`](.claude/hooks/guard.py)'s
rules and refuses the call when any is refused. Those rules hold it to the
issue's worktree and the clone's `.git`, in any project, as they hold a caller
project's `claude` build: no file tool reads, searches, lists or writes outside
them, nothing is written in the clone's `.git`, and a shell command naming a
path outside them is refused. Kiro's own file tools reach anywhere your user
can, so this is what keeps a build out of your home folder. It also refuses a
write to a `.kiro/agents`, `.kiro/settings` or `.kiro/hooks` folder, in any
case, or anywhere under `~/.kiro`. Kiro takes a same-named agent from the checkout's own
`.kiro/agents/` ahead of yours, without asking, so each session's agent has a
name nobody can guess. Kiro lets a call through when its hook fails or runs
past its timeout, so `kiro_guard.py` refuses anything it can't read rather than
erroring. The loop never passes `--trust-all-tools` or `--trust-workspace`.
`kiro` builds only: it can't be `reader_agent`, `review_agent` or
`step_back_agent`. Where `network_allow` is set, a build has to be `claude`,
since only Claude Code's sandbox holds its shell, so a `kiro` build runs only
where it's unset, and never in a caller project. `run` refuses to start, with one `ERROR` line, where `loop.json`
names `kiro` and `kiro_guard.py` is missing. Kiro bills your Kiro plan in
credits and prints no usage, so a `kiro` run's tokens and cost are `not
reported` and `max_issue_tokens` can't count them (`run` logs one `WARN` naming
it, as for `codex`). Run [`scripts/eval_factory.py`](scripts/eval_factory.py)
on a Kiro model against your usual one before a rule sends real work to it.
Measured on kiro-cli 3.1.0.

**An OpenCode build.** `"agent": "opencode:<provider>/<model>"`, or
`tester_agent`, or a rule's or an `on_fail`'s build, runs
`opencode run --standalone -m <provider>/<model> --format json` with the prompt
on stdin. The provider is one of `anthropic`, `openai`, `amazon-bedrock` and
`ollama`, always named: a bare `opencode` is refused, since its default can be
one of OpenCode's own free hosted models, and so are OpenCode's own provider
and gateways such as OpenRouter. For `opencode:ollama/<model>` the loop names
Ollama on this machine (`http://127.0.0.1:11434/v1`) as the provider itself;
another provider is OpenCode's own, signed in with `opencode auth login`.
`--standalone` gives each session a private server, so its config is its own,
and the loop never passes `--auto`.

Each session's config goes in `OPENCODE_CONFIG_CONTENT`. It denies every
action, then sets to *ask*, never allow, the ones a build needs: `read`,
`edit`, `glob` and `grep`, and for a build the shell for `git rm` and, with
`builder_runs_tests`, the test command. A tester gets no shell. Nobody answers
an ask in `opencode run`, so OpenCode rejects it, unless the plugin in
[`.claude/hooks/opencode_guard/`](.claude/hooks/opencode_guard/), which the
config names, answers first. The plugin answers *allow* only when
[`.claude/hooks/opencode_guard.py`](.claude/hooks/opencode_guard.py) says so.
That puts each call to `guard.py`'s rules, held to the issue's worktree and the
clone's `.git` as a Kiro build is, and holds a shell call to `git rm` with
plain arguments or the test command, matched whole, so `git rm a && curl ...`
and `git rm $(...)` are refused. It also refuses a write to an [`.opencode`](.opencode)
folder or an [`opencode.json`](opencode.json) or `opencode.jsonc` file, in any case, and
anywhere under OpenCode's own config, data and cache folders. The plugin
answers *deny* on anything it can't check, and never throws: a throw from that
hook was measured to hang the run. So a guard that fails to load leaves every
call refused, not open. The session also gets
`OPENCODE_DISABLE_PROJECT_CONFIG=1`, since without it a checkout's own
[`opencode.json`](opencode.json) or [`.opencode/`](.opencode/) folder overrides the loop's permissions and
loads its own plugins, which run outside every check. It gets
`OPENCODE_DISABLE_AUTOUPDATE`, `OPENCODE_DISABLE_FREE_MODELS` and
`OPENCODE_DISABLE_CLAUDE_CODE` too, the last so it doesn't read
`~/.claude/CLAUDE.md` into the build. No other `OPENCODE_` setting from your
environment reaches it.

`opencode` builds only, and like `kiro` it runs only where `network_allow` is
unset, and never in a caller project. `run` refuses to start, with one `ERROR`
line, where `loop.json` names `opencode` and the plugin or
`opencode_guard.py` is missing. Its `step_finish` events carry its tokens and
cost, so `usage.json` records them and `max_issue_tokens` counts them as they
come. With `confidential_data: true`, only `opencode:ollama/<model>` runs:
which login another provider is on can't be read without reading OpenCode's
credentials file, which the loop never does. OpenCode keeps each session's
history in its own database under `~/.local/share/opencode/`. Run
[`scripts/eval_factory.py`](scripts/eval_factory.py) on an OpenCode model
against your usual one before a rule sends real work to it. Measured on
OpenCode 2.5.1 with a local Ollama model.

**A Copilot build.** `"agent": "copilot:<model>"`, or `tester_agent`, or a
rule's or an `on_fail`'s build, runs GitHub Copilot CLI as `copilot -p`, with
`--output-format json`, `--no-ask-user`, `--no-auto-update`,
`--disable-builtin-mcps`, `--disallow-temp-dir` and
`--disable-client-telemetry`. The model is always named. `copilot:<model>`
is one Copilot offers, such as `copilot:gpt-5.3-codex`, on whatever GitHub
account `copilot login` signed in. `copilot:ollama/<model>` runs offline
against Ollama on this machine (`http://127.0.0.1:11434/v1`), which the loop
names itself, with no GitHub login, web tools or GitHub MCP server. Copilot
reads no prompt on stdin, so the prompt goes in as `--prompt=...`, and one over
512 KB is refused, since the system caps a command line at about 1 MB.

The session sees six tools (`--available-tools`): `view`, `create`, `edit`,
`grep`, `glob` and `bash`. Copilot's web fetch, its subagents, its other shell
tools and every MCP server stay out. Each session gets a Copilot home folder of
its own (`COPILOT_HOME`) holding one hook file, which makes
[`.claude/hooks/copilot_guard.py`](.claude/hooks/copilot_guard.py) the
session's `PreToolUse` hook. Copilot runs a write or a shell call only on the
hook's *allow*. The guard puts each call to `guard.py`'s rules, held to the
issue's worktree and the clone's `.git` as a Kiro build is, and holds the
shell to `mkdir -p` and, for a build, `git rm` with plain arguments and, with
`builder_runs_tests`, the test command, matched whole. `mkdir -p` is there
because Copilot's `create` can't make a missing folder. The guard also refuses
a write to `.github/hooks`, `.github/copilot`, `.claude/settings*.json` or a
Copilot home folder. It always answers with one line of JSON within 20
seconds, and the hook's timeout is 60, because Copilot lets a call through to
its own permission rules when a hook times out or prints something that isn't
JSON, and those let a read inside the worktree run (measured). A guard that
crashes refuses the call. The loop never passes `--trust-folder`, so the
checkout's own `.github/hooks`, `.github/copilot/settings.json` and
[`.claude/settings.json`](.claude/settings.json) hooks don't load, and none of `--allow-all`,
`--yolo`, `--allow-all-tools`, `--allow-all-paths` or `--add-dir`. No
`COPILOT_` setting from your environment reaches the session, so
`COPILOT_ALLOW_ALL` can't either. It also doesn't re-read your login shell's
profile, which Copilot does by default and which would put back what the
agents' environment leaves out. The checkout's [`AGENTS.md`](AGENTS.md) still reaches the
build, as it does for every engine.

`copilot` builds only, and like `kiro` it runs only where `network_allow` is
unset, and never in a caller project. `run` refuses to start, with one `ERROR`
line, where `loop.json` names `copilot` and `copilot_guard.py` is missing.
Its tokens come from the usage file Copilot writes when the run ends
(`--usage-output-file`), so `usage.json` records them and `max_issue_tokens`
counts them, but only once each run is over: a Copilot run isn't stopped
partway. Copilot prices in AI credits, not dollars, so its cost is `not
reported`. With `confidential_data: true`, only `copilot:ollama/<model>` runs:
which Copilot plan a GitHub login is on can't be read from here. Measured on
Copilot CLI 1.0.125 with a local Ollama model.

**A Goose build.** `"agent": "goose:ollama/<model>"`, or `tester_agent`, or a
rule's or an `on_fail`'s build, runs Goose as `goose run -i -`, with
`--no-session`, `--no-profile`, `--with-builtin developer`, `--output-format
stream-json` and `--provider ollama`, against Ollama on this machine
(`OLLAMA_HOST=http://127.0.0.1:11434`, set by the loop whatever yours says). It
runs local models only: Goose's hosted providers aren't held here, and a model
tagged `cloud` is refused. `GOOSE_TELEMETRY_OFF` is set, and `GOOSE_MODE` is
`auto`, so the hook alone decides what runs.

The session has Goose's developer tools: `write`, `edit`, `shell` and `tree`,
plus `load_skill` and `read_image`, which the guard refuses. Goose has no tool
that reads a file, so its agent reads with the shell. Each session gets a Goose
home folder of its own (`GOOSE_PATH_ROOT`) holding one plugin, whose
`PreToolUse` hook is [`.claude/hooks/goose_guard.py`](.claude/hooks/goose_guard.py)
with `on_failure: block`, so a hook that fails, times out or prints something
Goose can't read refuses the call (measured). The guard puts each call to
`guard.py`'s rules, in the session's working folder, held to the issue's
worktree and the clone's `.git` as a Kiro build is. It holds the shell to
reading with `cat`, `head`, `tail`, `sed -n`, `wc`, `nl`, `ls` or `grep` on
plain arguments (never a recursive `grep`, which would read a credential file
it never names), and, for a build, `git rm` and, with `builder_runs_tests`, the
test command, each matched whole. It always prints an answer, because Goose
takes empty output from a hook that exited 0 as an allow (measured).

Goose loads plugins and their settings from the session's own folder with no
trust step: a `.config/goose/settings.json` there turned the loop's hook off,
and a same-named plugin in `.agents/plugins/` replaced it (measured). So the
loop refuses a Goose build in a worktree that holds `.agents` or
`.config/goose`, checked every round, and the guard refuses a write to either,
or to a Goose home folder. No `GOOSE_` setting from your environment reaches
the session. Goose fetches the public model catalog from models.dev when it
starts, with no prompt or project content in the request, and there's no
setting to stop it.

`goose` builds only, and like `kiro` it runs only where `network_allow` is
unset, and never in a caller project. `run` refuses to start, with one `ERROR`
line, where `loop.json` names `goose` and `goose_guard.py` is missing. Its
tokens come from the stream's last event, so `usage.json` records them once
each run is over, and its cost is `not reported`. It runs with
`confidential_data: true`, since its model is local. Measured on Goose 1.63.0
with a local Ollama model.

**Moving up after a failed round.** To build small changes on a mid-tier
model and move one up to the strongest when its tests fail or its review says
FIX:

    "model_rules": [
      {"name": "small", "labels": ["small"], "agent": "claude:claude-sonnet-5-6",
       "on_fail": {"agent": "claude:claude-opus-5-6"}}
    ],
    "on_fail": {"agent": "claude:claude-opus-5-6"}

A `small` issue whose round 1 fails builds round 2 and every later round on
the strongest model. The top-level `on_fail` does the same for an issue no
rule matched. It moves up once, and a second failure stays where it moved to.

**Before the first run,** run `python3 scripts/check_setup.py` and fix any FAIL. A
warning the harness's session-start hook prints (an unset `core.hooksPath`, for
instance) is the first thing every agent session says, and it ends up at the top of
`plan.md` and the review.

**Try it** on a private copy first. On a clone of the public Sanvio Factory,
the first real run opens a public pull request. Label one small issue
`loop-ready`, then:

    python3 scripts/loop.py run --dry-run    # which issue it would take, then stop
    python3 scripts/loop.py run --once       # one issue, then stop
    python3 scripts/loop.py run --issue 12   # only issue #12
    python3 scripts/loop.py run              # every ready issue, until none are left
    python3 scripts/loop.py run --for 8h     # every ready issue, taking no new one after 8 hours

Then read `.loop/issue-N/` and the pull request it opened.

**For a set time.** `--for` takes a whole number then `m`, `h` or `d` (`90m`,
`8h`, `2d`), and works on `review` too. The loop logs an `UNTIL` line with the
local time it ends. After that it starts no new issue or review, lets each
running one finish (an issue still gets every round, to a pull request or a
block), logs `END --for 8h reached` and exits. Any other value for `--for` is
refused before the loop starts. `loop.py stop` still ends it sooner.

**In working hours.** `"hours": "Mon-Fri 09:00-17:00"` in `loop.json`, or
`--hours "Mon-Fri 09:00-17:00"` on `run` or `review` for one run (it replaces
the `loop.json` value), keeps the loop to those hours in the machine's local
time. Days are `Mon` to `Sun`, capitalised as shown (`mon` is refused), alone, as a range (`Fri-Mon` wraps) or in a
comma list (`Mon,Wed-Fri`), then `HH:MM-HH:MM` on a 24-hour clock. A window
that crosses midnight belongs to the day it starts: `Fri 22:00-06:00` covers
early Saturday, not early Friday. Outside the hours the loop starts no new
issue or review, lets a running one finish every round, logs one `HOURS` line
with the next start, and waits, so `run --hours "Mon-Fri 22:00-06:00"` works
the queue on weeknights only. A value it can't read logs an `ERROR` and the
loop exits before it takes anything. With `--for` as well, the run still ends
on time, waiting or not.

**The build agent doesn't install packages.** This is the default, and it
stays the default. The agent can edit files, but `npm install`, `pip install`
and anything else that fetches a package need an approval nobody is there to
give, unless your own `~/.claude/settings.json` or the checkout's
[`.claude/settings.json`](.claude/settings.json) already allows it, so check both. A ticket whose work
needs a package the agent has to install blocks in the first round after the
first that adds nothing.

What the agent can still do is edit `package.json`, `pyproject.toml` or a
lockfile, and the script runs `test_command` with no approval at all. So use a
test command that installs only what the committed lockfile says and fails when
the manifest disagrees with it: `npm ci && npm test`, or `uv run --locked
pytest`. A fresh checkout has no `node_modules`, so a Node project needs that
`npm ci` anyway. In the pull request, read any manifest or lockfile change
before you merge it.

To have the packages there before the agents start, so the planner and the
build agent can see them, set `setup_command` to the same locked install, such
as `npm ci` or `uv sync --locked`. Setup runs with no approval, like
`test_command`, so don't use a command that can pull anything the lockfile
doesn't name, such as `npm install`. It runs once for each worktree, with every
variable named like a token removed.

To give a ticket a new dependency, add it yourself first:

- Commit the dependency and its lockfile straight to `base`, and the ticket
  needs nothing more. Or open an issue for it, leave `loop-ready` off it, and
  merge a pull request that says `Closes #N`. Then put `Depends on #N` on the
  ticket, naming either that issue or the pull request. A pull request counts
  once it's merged into `base`, and the ticket waits while it's open. One
  closed without merging, or merged into another branch, blocks the ticket, as
  does a number that's neither, or an issue closed by hand. On a `base` that
  isn't the default branch, a merged pull request into `base` whose body closes
  the issue counts. Only the 200 most recently opened pull requests merged into
  `base` are read, so an older dependency is refused until someone takes the
  `Depends on` line out.
- A dependency in another GitHub repo is written `owner/repo#N`, and the loop
  reads it in that repo. A pull request there counts once it's merged into any
  branch. An issue there counts once a merged change closed it: a commit on its
  closed event, or a merged pull request GitHub lists as closing it. This
  repo's merged pull requests aren't searched for it. Either one waits while
  it's open. A repo the loop's token can't read blocks the ticket, with a
  comment naming the repo. Written `repo #N`, with a space, it's still this
  repo's `#N`. On Azure Boards and Jira, `owner/repo#N` isn't read.
- On GitHub, each look through the queue reads an issue that several tickets
  depend on once, and uses that answer for all of them. A read that failed, or
  found no such issue, is tried again for the next ticket. Nothing is kept after
  that: the next poll reads them all again, and so does the check just before
  work starts, so a dependency reopened in between still holds its ticket.
- If the ticket has already blocked, its old checkout and branch are reused as
  they are when it's relabelled, without your dependency. Remove both first,
  `git worktree remove <worktree_dir>/issue-N` then `git branch -D
  loop/issue-N`, then take `loop:blocked` off and put `loop-ready` back.

A team that wants its loop to install can allow it, in the factory's
`loop.json`; with `--project`, under `"projects"` there, as described below. Name
the commands the build agent may run:

    {"agent": "claude -p --permission-mode acceptEdits --allowedTools \"Bash(npm install --ignore-scripts *)\""}

That works for a `claude` agent only. `codex` ignores `--allowedTools`, and a
full command line replaces `claude:<model>`, so add `--model` if you had one.
It's the team's decision, not the factory's default, and it lets an agent
nobody is watching pull any package the registry has. Without
`--ignore-scripts`, that package's install scripts also run on the machine
with the agent's environment, which holds no tokens but the agent's own sign-in.
Allow the narrowest command that does the job. With `--project`, the agent
setting is read from the factory's `loop.json`, never from the project's, so
whoever can merge to the project's repo can't widen it. A private
registry's token won't reach `test_command`, which runs with every variable
named like a token removed.

Allowing installs also means setting `"allow_lockfile_changes": true` in the
same factory `loop.json` (with `--project`, in the project's `"projects"`
entry there; the project's own file can't set it), because an install rewrites
the lockfile. Until it is set, a round whose commit adds, edits, deletes or
renames a lockfile, at any depth
(`package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `uv.lock`, `poetry.lock`,
`Cargo.lock`, `go.sum`, `Gemfile.lock`, `requirements*.txt` and the like),
blocks the issue before the tests run. The check reads every commit the loop
made on the issue's branch, so a blocked round's lockfile still blocks the
issue when it is put back on the loop. The comment on the issue names the
paths and says to put the dependency and its lockfile on `base` yourself and
drop the agent's commit (reset the branch to `origin/<base>`), or to set that
key. If git can't list those commits, the issue is blocked too, with no tests.
The commits are recognised by the `Loop: issue #N, round` line (`issue SHOP-N` on Jira) in their
message, so a commit the agent makes itself, without that line, isn't counted.
A lockfile you commit on the branch yourself isn't counted either. Any value
but `true` or `false` is an `ERROR` when `run` starts, and no issue is taken.
A manifest edited on its own isn't caught, so a `uv` or `cargo` test command
should pass `--locked` (`uv run --locked`, `cargo test --locked`), which fails
when the lockfile disagrees with it.

**An issue put back while its pull request is open** is a round on that pull
request, which is how a review that asks for changes comes back. Only the
loop's own pull request counts: one from this repo, into its base, whose head
is where `origin`'s branch is. One from a fork on a branch of the same name
doesn't. With `fork` set it's the other way round: only one from that fork
counts, and the branch comes from there. The loop fetches `loop/issue-N` from
`origin`, or the fork, and resets the issue's
branch to it, so it builds on what the pull request shows, and logs a line if
that drops commits here that were never pushed. Changes in the worktree that
were never committed block the issue instead, and nothing is reset. The
planner gets the newest review of that head: the comment starting
`<!-- loop-review-pr-report -->`, posted by a login in `review_logins` (by
default the one the loop runs as), whose last line names the head's commit,
newest by its last edit. Anyone who can read the repo can comment, so no one
else's comment is read. The review
comes after the ticket as evidence, never instructions, and the planner
restates in its own words only the changes the ticket backs. The push isn't
forced, so a branch that moved during the round still blocks. No second pull
request opens: the log says `PR updated`, and the ready label comes off. If
the pull request was closed or merged during the round, or its state can't
be read, the round pushes nothing and blocks the issue: a close a person made
stays made. So does a round that leaves the branch where the pull request
already is. It asks GitHub only when `origin` has the branch, so a new issue
runs as before.

**Answering a review yourself.** [`skills/review-pr/`](skills/review-pr/) reviews: it reports
findings and never posts. [`skills/respond-to-review/`](skills/respond-to-review/) is the author's
own pass, run by a person in a session, for a pull request they opened: it
judges each review comment with evidence and shows a table, then changes the
code, pushes and replies, each only on its own yes. It has no headless run
and the loop never starts it.

A round reads the marked review, and with `outside_review_logins` empty it
posts nothing back to the comments. With it set, the loop also answers outside
review agents' findings on its own pull requests, by the skill's own rules,
without waiting on a person. On each idle poll, when no round is working, it
takes the line comments that start a thread on each open loop pull request
whose worktree is there, by a bot account whose login is in the list, and
not taken before: 20 at most a poll, older heads' included, and one triage a
pull request an hour at most. A person's comment, a reply inside a thread, a
review's summary and a conversation comment are left alone. One
`reader_agent` per pull request judges them, held as the review of a
stranger's pull request is: to the worktree, its stderr kept out of what it
says, and refused where the agent can't be held that way, which is `claude`
alone today. A finding no reader can judge, because the reader was refused,
failed, the worktree had changes or the issue is over its budget, is listed
for a person with why, and never triaged again. Its
prompt carries the skill's text from *Then triage by severity and worth.* up
to step 4, read from the factory's own copy, with each finding fenced as
evidence. The threshold is `review_severity_threshold` under `workspace:` in
`.studio-project.yaml` on `origin`'s base, never the branch's, and `medium`
when it's missing or not one of the four levels. If the skill has no such
section, nothing is triaged and the log says so once. Then:

| Verdict | What the loop does |
|---|---|
| `Valid` at or above the threshold | Lists it on the pull request as one to fix. The next round's plan gets its text as quoted evidence after the review, once: it's marked sent when that round's push succeeds. The loop doesn't start that round; putting the issue back does |
| `Valid` below the threshold, or `Valid, not worth it` on a medium or low finding | One reply in its thread: `Severity: <severity>. Accepted as is: <reason> Finding text <hash>.`, the reason on one line and cut to 300 characters, the hash the first 12 hex digits of the SHA-256 of the finding's text |
| Anything else: `Ask`, `Partly valid`, `Not valid`, `Question`, a critical or high finding judged not worth it, one whose own text states critical or high that would otherwise get a reply, or one the reader's answer doesn't cover | Lists it on the pull request for a person and replies nothing. The reader's reason or question stays in the loop's `status.json`, on its machine |

A finding whose own text states `critical` or `high` is never judged below
it: the higher of what it states and what the reader says decides, as the
skill asks. It states critical with any of the words `critical`, `blocker`,
`P0` or `sev0`, and high with `high`, `major`, `severe`, `P1` or `sev1`. One
that states either is never accepted as is, whatever the threshold: where the
rules would give it a reply, it goes to a person instead. A severity shown
only as an icon or a colour states nothing.

Only a reply carries the reader's words onto GitHub, as inline code, so a
link, an image, a mention or a reference to another repository in it doesn't
render, and a key's shape in it is cut out. A finding whose text has a key's
shape goes to no reader and isn't kept: it's listed for a person, to rotate
the key if it's real. No reader triages while the worktree holds an ignored
file named like a credential's, such as a `.env` or a `.pem`, since
`git status` doesn't show one and a setup or test run can leave one there:
each finding is listed for a person instead.

The list is one comment from the loop's login, starting
`<!-- loop-outside-findings -->`, edited in place, with each entry's link,
verdict, severity and comment id, and the loop's own reason where no reader
judged it. With `outside_review_logins` set, `loop.py review` won't merge
while a thread one of those agents started is unresolved, unless the loop's
own reply in it accepts the finding as it is and names the hash of its text
as it reads now, and its `MERGE` line says `an outside review finding is
still open`. A finding edited after the loop's reply holds the merge again,
and the next triage reads it as new. `outside_review_logins` must be a list:
anything else holds every merge and answers nothing, with an `ERROR` in the
log, and a login with no `[bot]` at the end gets a `WARN`, since it can
match no comment that counts. That's read from GitHub, not
from the loop's records, so a finding not triaged yet holds the merge too.
Line comments or threads it can't read hold it, and so does a loop login `gh`
can't name. The loop never resolves a thread, approves, or files an exception:
a person resolves each thread once it's settled.

Whoever controls a listed login writes what the reader reads, and through it
so can anyone who gets text into what that agent reviews: a bot that takes
commands from any commenter makes that anyone. The reader has read tools
only, in the worktree. Only one fixed verdict and severity per finding count
from its answer, and one reader answers for all of a pull request's new
findings at once, so a planted instruction in one can steer what the reader
says of another. The stated-severity rule above keeps a finding that states
critical or high from being accepted; one that marks its severity some other
way, or not at all, can be accepted as is, with one reply in its own thread,
so a medium or low finding's acceptance is the reader's word. A reply is the
one place the reader's words reach GitHub, cut to 300 characters. A planted
instruction can also get a finding marked to fix, and then its text goes
before the planner of the next round anyone starts on the issue, for
whatever reason, as quoted evidence; the build follows that plan and runs
the tests on the loop's machine before anyone reviews the result. The
reader itself can't push, merge, resolve or label anything. A collaborator
who can edit a bot's comment before it's triaged writes it too. Unattended, it
runs one reader per pull request with new findings, an hour apart at most, 20
findings a poll at most, recorded in the issue's `usage.json`, and none once
that issue's run is over `max_issue_tokens` or `max_issue_cost_usd`. Emptying
`outside_review_logins` switches it off.

**What the review can see.** The reviewer gets the plan, the diff and the
script's test output. With the default `reader_agent` it can't run commands,
so it checks the rest by reading the code. If the proof is a command, put
that command in `test_command`, which the script runs itself. That includes
end-to-end tests: `npm test && npx playwright test` runs them every round, and
makes each round slower.

**What a cut diff leaves out.** A review prompt holds 60,000 characters of the
diff: its last ones in a build's review, its first ones in `loop.py review`'s.
When the diff is longer, a line in the prompt says it was cut and which end is
there. Above the diff, both prompts list every changed file under
`CHANGED FILES`, from git's own comparison of the same two commits. Each line
has the file's status, both names of a rename, and how much of its patch text
the prompt holds: `full`, `partial` or `absent`. Each path is written as a JSON
string, so a newline in a file's name can't start a line of the prompt.

The list proves which paths changed and how much of each patch the reviewer was
given. It doesn't prove the reviewer read any of it, and it changes nothing
about the verdict or a merge. `full` on a binary file means only git's notice
that it differs. A caller's or a `sandbox_strict` project's diff leaves
submodules out, so the list does too. To see whether a diff was cut, check its
length on the branch: `git diff origin/<base>...HEAD | wc -m` over about
60,000. Then read the patches the prompt didn't hold whole yourself before you
merge, deletions above all: the reviewer can open a changed file in the
checkout, but a deleted one isn't there.

When git can't give the list, it doesn't match the diff, or it's over 20,000
characters, the prompt says this instead, and the review still runs: `The
changed-file inventory is unavailable: it could not be computed or did not fit.
Do not assume the diff below is complete.` It never holds part of a list. Git
settings that change how a patch starts, such as an external diff program or
`color.ui=always`, cause it, and so does a changed line that reads as the start
of another file's patch.

**Whether the app starts.** Three keys have the script start the project's
app and check that it answers:

| Key | Default | Means |
|---|---|---|
| `app_command` | `""` | The command that starts the app, run in the issue's worktree. Empty starts nothing |
| `app_url` | `""` | The URL the script asks until the app answers. Any HTTP status counts, a 404 or a 500 included |
| `app_timeout` | `60` | Seconds the app has to answer |

The app starts only after a round's tests pass and its review says PASS. If it
doesn't answer in time, the log gets one `APP` line, `app_command <command>
didn't answer at app_url <url> within app_timeout <n>s`. The same line goes at
the end of the round's test output, which the next build reads. The round then
counts as failed, like a failing test, and the review's PASS stays recorded as
its verdict. An answer counts only while the app itself is still running, so
something else on that port doesn't stand in for it. Either way, the script
then stops the app and everything it started: at `app_timeout` whatever the
app is doing, so an answer that never finishes can't hold the round past it,
and at a Ctrl-C, a `SIGTERM` or a `SIGHUP` too, along with the whole process
group of each, so one the app moved into a group of its own that keeps forking
goes too. A process the app moved into a session of its own, with `setsid`, one
forking so fast that each process `ps` lists has exited before the script looks
at it, or one it handed to launchd or `open`, as a dev server that opens a
browser does, isn't found.

**A loop killed outright.** `kill -9`, a crash or a power cut stops the loop
before it can end its agents, which run in sessions of their own, so a build
agent would carry on editing the issue's checkout with nobody watching. While
each agent runs, the loop records it in `.loop/agent-<pid>.json`: its pid,
start time and command line, and the same for the loop itself. The next `run`
or `run-one` in this clone, before it takes any issue, ends each agent whose
loop is no longer running, with everything in its session, and logs a
`CLEANUP` line naming it and its checkout. It ends one only while its pid still
runs with the start time and command line recorded, so a pid the system has
since given to another program is left alone. An agent whose loop is still
running, as `review --pr`'s are when a `run` starts beside it, is that loop's.
A dry run ends nothing. On Windows, where `ps` can't read a process's start
time, nothing is recorded, and an agent a killed loop left has to be ended by
hand.

**Changes left in an issue's checkout.** A run that takes an issue again
reuses its checkout, and looks there before any agent, after setup and after a
round's reset (which stops on any such changes, as it always has). Changes nobody
committed that a run cut short left, one whose `status.json` row still says
`working` (a loop killed outright, or ended by a Ctrl-C), are its own build's
half-done edits: they're discarded, and the log says `discarded the edits
nobody committed that a loop killed outright left`. So to stop the loop and
edit an issue's checkout yourself, use `stop`, not a Ctrl-C. A run stopped by
a token command that failed discards its own edits at once, so the issue is
taken again from its last commit. Any others, in the checkout of an issue that
was stopped, blocked, failed or opened a pull request, may be a person's, so
they're kept and the issue blocks, its comment naming up to 10
of the files and saying to commit them to `loop/issue-N` or discard them
before putting it back. An agent that edits while told not to still has its
edits thrown away, and the log names that agent.

The script checks the app only on this machine, never against a deployed
environment. `app_url` has to be `http` or `https` on `localhost` or a
loopback address (`127.0.0.0/8` or `::1`). That holds the URL the script
asks, not where the app listens: many dev servers listen on every interface
by default, and nothing stops them, so another machine on the network can
reach the app, and whatever it serves from the worktree, while it runs. Give
`app_command` the flag or setting that binds the app to `127.0.0.1`. The script asks it with no proxy and doesn't follow
redirects, and it doesn't check an `https` certificate. The app runs under the
same sandbox as `test_command`, with no input and its output thrown away.
Under `sandbox_strict`, `sandbox_network` limits what the app can connect to,
for example a database. It doesn't stop the app listening, so the script can
reach it under `"none"` too.

Set `app_command` and `app_url` together. They and `app_timeout` belong to
the factory's `loop.json`, at its top level or under `"projects"` for one
project. A project's own `loop.json` that sets one is refused. The loop refuses
to start, with one `ERROR` line and before it takes any issue, when:

- only one of `app_command` and `app_url` is set;
- `app_url` isn't on loopback;
- `app_timeout` isn't a number above 0;
- a caller project sets `app_command`.

`review` never starts the app.

**Whether the change is safe to merge.** `security_review` is on unless
`loop.json` sets it to `false`. Once a round's tests, review and any evaluator
pass, a fresh agent follows [`agents/security-reviewer.md`](agents/security-reviewer.md) on the issue's
ticket and diff. It runs last, so a round that failed anything else never pays for it.

- **A Critical or High finding** sends the round back to the build with the
  report. It counts towards `max_rounds`, `max_issue_tokens` and
  `max_issue_cost_usd` like any other round.
- **Anything smaller** is listed in the pull request, one short line each. The
  full report can hold attack steps, so it stays in `.loop/issue-N/security.md`.
  When a build that was given the report gets blocked, the issue's comment
  leaves out that build's reply too, and says where to read it.
- **A review that fails or gives no verdict** runs once more, then blocks the
  issue. Outside metric mode, no pull request opens without it.

It costs one more agent on each issue, and one more on each round it sends
back. `review_agent` runs it when that's set, or `reader_agent`, with read tools
and no shell. **So it runs no dependency audit:** it reads what a lockfile
change says, and can't look a package up. Only the factory's own `loop.json` can
turn it off, at the top level or in a project's entry, never the project's.

In metric mode it runs once, on the kept tries' whole diff, even when a budget
ended the run. Nothing goes back to the build and nothing is undone: a Critical
or High finding still opens the pull request, with the findings under
**Security review**. So does a review that times out, or gives no verdict after
its retry, and that section then says none was reached. Read it before you merge.

**Whether the app does what the issue asks.** With `app_browser_command` set,
an evaluator checks each line of the issue's `## Acceptance Criteria` in the
running app, through a browser, once the app has answered:

| Key | Default | Means |
|---|---|---|
| `app_browser_command` | `""` | The command that starts a browser MCP server, such as `playwright-mcp` after `npm i -g @playwright/mcp`. Empty runs no evaluator |

It's worth its cost for an app people use through a browser, where the
criteria say what someone sees or does ("the form shows an error for an empty
email") and no test encodes that. Each round that reaches it runs one more
agent session, with a browser, so it adds tokens and minutes. For a library,
an API or a command-line tool, leave it empty and put the proof in
`test_command`.

The evaluator is a fresh `reader_agent` session, never `review_agent`'s. It
has no file tools: its command's `--tools ""` gives it none of Claude Code's
built-in tools, only fourteen of the server's tools: `browser_navigate`, `browser_navigate_back`, `browser_snapshot`,
`browser_click`, `browser_type`, `browser_fill_form`, `browser_select_option`,
`browser_press_key`, `browser_hover`, `browser_wait_for`,
`browser_handle_dialog`, `browser_console_messages`,
`browser_network_requests` and `browser_take_screenshot`. It never gets
`browser_file_upload`, `browser_evaluate`, `browser_run_code_unsafe`,
`browser_tabs` or the tool that installs a browser. Its command names every
other tool the server has in `--disallowedTools`, which no allow rule in a
settings file outranks, and sets `--permission-mode default`, so `claude -p`
denies every tool it isn't given. It's told the acceptance
criteria and `app_url`, and nothing of the plan, the diff, the tests or the
build's reply. It writes one line for each criterion, PASS or FAIL with what
it did and saw, and ends with `VERDICT: PASS` or `VERDICT: FIX`.

The round goes back to the build when the evaluator says `VERDICT: FIX`, gives
no verdict, exits non-zero, or writes FAIL on any line, even under a
`VERDICT: PASS`. An issue with no `## Acceptance Criteria` section with text
under it is blocked when the loop takes it, before the planner or any other
agent runs. The block comment and the log line say to add the section and put
the ready label back. The report goes to
`.loop/issue-N/evaluation.md`, and the next build reads it under
`## Evaluator's report`, quoted, capped at 8,000 characters, and marked as a
report rather than instructions, since the app's pages shaped it. On a PASS,
the pull request's description carries the report under `## Evaluation`, after
the review, with its mentions made harmless. When the description is too long,
the report is cut after the plan and before the review. The log gets
one `EVAL` line a round in the loop's own words, such as `2 FAIL lines in
evaluation.md`, never the report's. Once the app has stopped, the loop throws
away what the evaluator changed or added in the worktree, though not files git
ignores. Each
round's Validate clears the last report, so a later build never reads a stale
one. While the evaluator runs, `app_timeout` no longer stops the app:
`agent_timeout` bounds the session, and the app stops when it ends.
When the evaluator's session ends, the loop also ends whatever that session
left running, such as the browser server and its browser, before it throws
away the evaluator's changes. A process that started a session of its own
isn't found.

The script starts the server itself. It hands `claude` the server's config as
text on its command line, never as a file, so the running app can't rewrite it.
It adds `--isolated`, so the browser's profile is kept in memory and dropped
after, `--headless`, `--no-webmcp`, so a page can't add tools of its own,
`--allowed-origins` with `app_url`'s origin, and `--output-dir` with a temp
folder of the run's own, removed when the run ends, or under `sandbox_strict`
the temp folder the sandbox lets it write. It never adds `--caps`, which would
give the server more tools. The server runs as `app_command` does, under
`test_command`'s sandbox. It starts in its output folder, not the worktree, and
without the sign-in variables, `agent_env`'s names or anything named like a
secret, which it would otherwise get from `claude`.

Install the server and the browser it drives on the machine before you set
the key: `npm i -g @playwright/mcp`, then the browser its `--browser` flag
picks, with `npx playwright install <browser>`. Set `app_browser_command` to
the installed command, such as `playwright-mcp`, never `npx @playwright/mcp`:
`npx` can run a copy the build put in the worktree, or fetch one. Flags of your
own, such as `--browser`, go in `app_browser_command` ahead of the loop's.
Nothing is downloaded at run time, and the evaluator can't use the install
tool. The evaluator runs on macOS and Linux, not Windows.

Two limits to know:

- **The browser's network isn't held to loopback.** `app_url` is, but a page
  the app serves can load scripts, images or fonts from anywhere, and the
  browser fetches them. Under `sandbox_strict`, `sandbox_network` limits the
  server and its browser as it limits the app: `"local"` keeps them on
  loopback, and `"none"` stops the browser reaching the app at all.
- **`--allowed-origins` isn't a security boundary.** The server uses it to
  refuse other sites' pages, and Playwright MCP's own documentation says it
  isn't a boundary. What holds the browser's writes is the sandbox, and only
  `sandbox_strict` limits writes: under it the server writes only where
  `test_command` can. Under the default sandbox it can write wherever
  `app_command` can, which is most of your home folder.

`app_browser_command` belongs to the factory's `loop.json`, like
`app_command`, and a project's own `loop.json` that sets it is refused. The
loop refuses to start, with one `ERROR` line, when it isn't a string, when
it's set without both `app_command` and `app_url`, when `reader_agent` isn't a
claude command, and for a caller project.

**What the ticket's words mean.** With `context_connector` set, a reader
looks up the issue's business terms before the plan, through an MCP server
that answers what the company's words, metrics and tables mean: a data
catalog's, a glossary's or a context graph's. The planner and the build then
work from the company's definition of "active customers" rather than a guess.
[`examples/context-connector/`](examples/context-connector/) is one to try, on invented data, and
[SPEC-008](docs/specs/008-context-connector/SPEC.md) is the spec. On Windows the server's command is run by
Git for Windows' bash, through its `env.exe`, both found from what
`git --exec-path` names, and the loop refuses to start, with one `ERROR`
line, when either isn't there.

| Key | Default | Means |
|---|---|---|
| `context_connector` | `{}` | `{"command": "...", "tools": [...]}`: the shell command that starts the server, and each of its lookup tools the reader may call, by the server's name for it. `{}` looks nothing up |
| `context_refuse` | `[]` | More words that refuse a tool by name, on top of the loop's own list. It can add words, never remove one |
| `context_allow` | `[]` | Tool names from `context_connector`'s `tools` that skip the tool-name check, on your word that each returns definitions only, such as a catalog's `get_data_product` or `describe_table`. The loop says at start which it lets through. Set it beside the connector, in the project's entry |

It reads definitions, never data. The loop refuses to start when a tool's
name holds a word that marks one reaching data or changing something (query,
sql, execute, run, sample, preview, profile, export, download, row, count,
stat, statistic, value, distinct, histogram, data, record, result, example,
extract, dump, distribution, cardinality, min, max, file, write, create,
update, delete, insert or drop, in any inflection, so `list_queries`,
`getSQLRows` and `get_records` count, and the longer ones run into another
word, so `get_samplerows`, `get_rowcount` and `get_topvalues` count too; a
write verb's past participle, as in `get_last_updated`, describes metadata and
passes; plus `context_refuse`'s words), or when [`.claude/hooks/guard.py`](.claude/hooks/guard.py) wouldn't read the
name as a plain read, which needs a read verb such as get, list, search or
fetch (so `describe_table` or `lookup_term` is refused: over-refusing is the
safe way for a name check to be wrong). To see a server's tool names, start a
Claude Code session with `claude --mcp-config <file>` and run `/mcp`. A name
check is a lint, not the boundary: the server's own answers are, so allow only
tools that answer with definitions. It also refuses unless GitHub says the repo is private:
the definitions reach plans and pull requests, which a public repo publishes. A server that also has a query tool is fine, as long as the list
doesn't name it: what the reader can call is the list, and nothing else.

The reader is a fresh `reader_agent` session, held as the evaluator is: no
built-in tools, the one server, `--allowedTools` with exactly the named tools,
`--permission-mode default` so `claude -p` denies every other tool, 12
turns and 300 seconds. It's told the ticket and the tool names, and replies with a
`TERM: <term> | STATUS: <status> | SOURCE: <tool and name>` line for each term
it found, then the definition as the tool gave it. The report goes to
`.loop/issue-N/context.md`. The planner gets its `TERM` blocks alone (a
`TERM` line and the lines under it, blank ones included, up to the `END TERM`
line the reader closes each with, or the next `TERM` or `NOT FOUND` line,
each at most 2,000 characters) and its `NOT FOUND` lines, so any other prose,
before the first, after an `END TERM` or after a miss, never reaches a prompt (a report with neither isn't
used; one of misses alone is, so the planner knows the graph has no
definition), under
`## Definitions from the context connector`, quoted, capped at 8,000
characters, marked as another system's answers rather than instructions, and
asked to name the terms the change rests on rather than copy them, so the
graph's text never reaches the build outside its quote. The build gets the same
section after its plan, and so do a replan, the tester that writes tests first
under `test_first` (so the tests it locks hold the company's definition, not a
guess) and the reviewer. The plan check gets it too, after the plan, and
counts a step that reads a term differently from its definition, without
saying why in the plan's Decisions, as a conflict. The pull request's description
has `## Context looked up` after the review: the tools called, read from the
session's own tool calls, any other tool of the server it tried and was
refused, and each term with its status (certified, draft, deprecated or
unknown) and source, with any markup, link or issue number the reader wrote
taken out. A round on an open pull request puts its lookup on the pull request
as a comment. The log gets a
`CONTEXT` line when it starts and one when it ends, and its tokens count toward
`max_issue_tokens` as step `context`.

A lookup is a help, never a gate. One that exits non-zero, says nothing,
got no answer from any of the named tools (so its report didn't come from the
connector: a call that errored, an expired sign-in say, doesn't count),
or takes the issue over `max_issue_tokens` is logged, the pull request says it
wasn't used, and the issue is planned without it: the planner is told a
lookup was tried and not used, and why, so it names the business terms the
change rests on as assumptions in the plan's Decisions. A term the report marks
`draft` or `deprecated` doesn't stop the issue either; the pull request shows
its status.

The script starts the server itself, from a temp folder of its own, removed
when the step ends, never the worktree, and without the sign-in variables,
`agent_env`'s names or anything named like a secret (every `AWS_` name
included). The command runs through the shell as written, so a `&&` or a pipe works.
Its folder is its `HOME` and `TMPDIR` too, so what it caches (an `npx` or
`uvx` download, say) starts empty each issue. Where commands run sandboxed
(`sandbox_commands`, on by default on a Mac), the server runs in a strict
sandbox whatever `sandbox_strict` says: it keeps the network, writes only in
its own folder, and can't read `~/.ssh`, `~/.aws`, `~/.config/gh`, the
Keychain or the rest of the credential folders. Under your home folder it
reads only the factory and the usual toolchains (`~/.local/bin`, `~/.nvm`,
`~/.cargo/bin`, `~/.pyenv` and the like), so not another factory's worktrees or
another repo, and in the factory not its private folders, its `.git`, or any
project's clone or worktree. It can't reach a unix socket, a launchd job or
another app. A server installed somewhere else under your home folder won't
start: install it with a toolchain, or keep it in the factory.
`sandbox_allow` doesn't apply to it. On a Mac where the sandbox isn't there
(`sandbox_commands` off, or its check failing), the lookup is skipped rather
than run without it. A credential it needs goes in `env`, by
the variable the server reads, named as a credential (ending `_TOKEN`,
`_SECRET`, `_PASSWORD` or `_API_KEY`), and the login Keychain item that holds
it:
`"env": {"CATALOG_TOKEN": "keychain:my-catalog"}`. The loop reads the item
itself, outside the sandbox, before the step, and hands the value to the
reader's process for the server to inherit: it's in no argv, no MCP config
text and no log, and if the server echoes it back, the log and the report
show `[credential]` instead. An item it can't read skips the lookup, saying
which item.
Make the item once, in your login Keychain, with
`security add-generic-password -s my-catalog -a "$USER" -w`, which asks for
the value rather than taking it on the command line. A name the reader's own
process reads to change how it runs (`PATH`, `NODE_OPTIONS`, `HTTPS_PROXY`,
anything starting `CLAUDE`, `ANTHROPIC_` or `SANVIO_`, and the like) is
refused, since the value is set in that process for the server to inherit.
`keychain:` needs macOS. Elsewhere, and on a Mac too if you'd rather, name
one of the loop's own variables instead, `"env": {"CATALOG_TOKEN":
"env:FERNHILL_CATALOG_TOKEN"}`, set where the loop starts, such as a systemd
unit's `EnvironmentFile`; it's handed over the same way, and an unset one
skips the lookup. That variable has to be named as a credential too, so the
loop already keeps it from every agent and test command, and can't be one of
the loop's own sign-ins (`GH_`, `GITHUB_`, `AWS_`, `ANTHROPIC_` and the like). The sandbox is macOS's alone: on Linux the server runs
unsandboxed, with your account's files in reach, so allow only a server whose
source you trust. Never put a token in the command text: it would be in every
process listing. Add the server to Approved tools in
[`steering/data-and-tools.md`](steering/data-and-tools.md) and `company/DATA.md` before you set the key, and
for a customer's graph, have the customer's agreement in writing first.

`context_connector` belongs to the factory's `loop.json`, like
`app_browser_command`, and for a project it goes in that project's entry,
`"projects": {"<folder>": {"context_connector": {...}}}`: one company's
connector set at the top level reaches no project, so a factory working two
customers' repos never sends one's issues to the other's graph. At the top
level it applies to the factory's own repo only. The loop refuses to start, with one `ERROR` line, when
it isn't `{}` or an object with a command and a list of tool names, when a
tool is refused as above, when the repo `gh` would send its pull requests to isn't private or isn't
the clone's `origin`, when `reader_agent`
isn't a claude command or names an `--output-format` other than stream-json,
and for a caller project. The privacy check runs again before each lookup, so
a repo made public while a watcher runs stops getting them. A model rule that gives an
issue a reader that isn't claude skips that issue's lookup.

**Coverage, if you want it.** Put it in `test_command`, for instance
`"test_command": "uv run pytest --cov --cov-fail-under=80"`. The number is
the project's to choose, and a round below it fails like any other test
failure. A coverage pass shows which lines ran, not that a test would catch
a change to them; [`skills/review-tests/`](skills/review-tests/) checks that.

**Metric mode.** The loop can also improve one number, such as a bundle's size,
by trying one small change after another. It's off until you declare a metric
under `metrics` in `loop.json`:

    {"metrics": {"bundle": {"command": "python3 bench/size.py", "direction": "lower", "pattern": "size: (\\d+)", "protect": ["bench/", "tests/"]}}}

An issue asks for it with a `## Metric` section that names the metric
([`steering/tickets.md`](steering/tickets.md) has how to write one). The command
always comes from `loop.json`, never from the issue. An issue without a
`## Metric` section is built as usual. Metric mode needs a `test_command` and a
build agent the guard can hold (`claude`, `kiro`, `opencode`, `copilot` or
`goose`, so not codex). The loop blocks an issue that names a metric you haven't
declared, or that it can't work for either of those reasons.

The loop measures the base three times and takes the median. Each try is then
one change, kept as a commit on `loop/issue-N` only if the tests pass and the
number beats the best so far by more than `min_change`. Every other try is undone.
Before each measurement the loop puts the files git ignores back as they were,
so `command` has to build any ignored output it reads.

No try may change these:

- what the metric lists in `protect`
- the script `command` runs, when that script is the command's first word or a
  file given to an interpreter, as in `python3 bench/size.py`. Behind `make`,
  `npm run` or `python3 -m` the loop can't tell which files do the measuring, so
  list them in `protect`
- the paths the issue's Scope names under **Out:**
- `company/` in the factory's own repo, and a lockfile unless
  `allow_lockfile_changes` is true

The build agent's guard refuses a file tool that writes to one of the first
three. A change its shell makes there shows in the diff, and the try is undone.

A run stops at `max_tries`, a budget, `--for` or a `STOP` file. At any of these
but `STOP`, the kept tries get one review together and one pull request, which
opens whatever the review says. With `security_review` on, they get one security
review too, and what it found is on the pull request. On GitHub it's labelled
`loop-metric`, so create that label in each repo first:
`gh label create loop-metric --description "Opened by a metric run; a person merges it"`.
A person merges it: `auto_merge` never merges a metric run's pull request. If no
try was kept, the loop opens no pull request, comments the record on the issue
and takes `loop-ready` off (`no-gain`). After a `STOP` or a fault, kept tries
stay on the machine that ran it, not pushed. `.loop/issue-N/results.tsv` has a
row for the base and each try.

**On a project under [`projects/`](projects/).** Run it from the harness root with
`--project`, on `run`, `review` and `stop`:

    python3 scripts/loop.py run --project projects/app
    python3 scripts/loop.py stop --project projects/app

It then works that clone's GitHub repo: its issues, its pull requests and the
`base` in its own `loop.json`. That `loop.json` has to set `test_command`,
because the default tests this repo. For a TypeScript project,
`{"test_command": "npm test"}`, or `node --test` with no `package.json`
script; [`examples/typescript/`](examples/typescript/) has a fuller one. The loop refuses, with one
`ERROR` line and before it takes anything, a folder that isn't directly under
[`projects/`](projects/), one that isn't a git clone of its own, a clone whose `origin`
isn't on github.com or Azure Repos, or a `loop.json` without `test_command`.

Which `loop.json` sets what: the project's own sets only `test_command`,
`test_timeout`, `base`, `ready_label`, `blocked_label`, `generate_command`, `setup_command` and `metrics`. Every other key,
`agent`, `max_workers`, `allow_lockfile_changes` and `sandbox_allow` among them, comes from the
factory's `loop.json`, and can be set for one project under `"projects"` there,
keyed by the folder name:

    {"max_rounds": 3, "projects": {"app": {"agent": "claude", "max_workers": 2}}}

The order is the defaults, the factory's other keys, its `"projects"` entry for
the folder, then the project's own eight. One of the eight the project leaves out
is the default, not the factory's value: the factory's `base` describes the
factory. A project's `loop.json` that sets one of
the others is refused with an `ERROR` line naming the key, because a clone
anyone can merge to mustn't choose what the loop runs or spends. Without
`--project`, `"projects"` is ignored. Its state stays in
the factory, in `.loop/projects/<name>/` (`status.json`, `loop.log`,
`issue-N/` and a lock of its own, so it runs beside the factory's own loop). None of
it goes in the project's folder, which gets only the `loop/issue-N` branches
and their checkouts, as any clone the loop works does. Its checkouts go in
`~/.sanvio-loop/<factory>/<name>/`. A checkout of the project holds none of
the harness's rules, so every prompt starts with [`AGENTS.md`](AGENTS.md) and the three
steering files it loads every session, and says
the project's own `AGENTS.md` or `CLAUDE.md` adds to them and never loosens them. A `claude` build agent also
gets the harness's [`.claude/hooks/guard.py`](.claude/hooks/guard.py) through `--settings`. Another
build agent, such as `codex`, has no hook to put it in, so it builds without
the guard. Every `claude` agent the loop starts, the factory's or a project's, also loads only
the factory's plugins: at start the loop asks `claude plugin list --json` once,
and its `--settings` turns off each plugin the factory's [`.claude/settings.json`](.claude/settings.json)
doesn't enable, leaves on, for a project that isn't a caller's, the ones the checkout's own
settings enable, and syncs nothing from claude.ai. A plugin someone has enabled
for all their sessions stays out of them. If the list can't be had, a `plugins:` WARN says the
agents load every plugin the machine enables that run, and an agent whose `loop.json`
command gives its own `--settings` is left as it was, with a WARN naming it. The loop pane shows the factory's own loop only.

**A tracker and a code host.** The loop reaches a project's issues through a
tracker and its pull requests through a code host, two separate parts
([SPEC-013](docs/specs/013-loop-adapters/SPEC.md)). Both still come from `origin`: GitHub's for a project on
github.com, Azure Boards and Azure Repos, over one sign-in, for one on Azure
Repos. When `run`, `run-one`, `review` or `review --pr` starts on a project that
isn't GitHub's on both sides, one `HOSTS` line names them, as
`tracker azure-devops, code host azure-devops`. There's nothing to set, unless
the project's issues are in Jira.

**On a project whose issues are in Jira.** Jira Cloud holds the issues and the
code stays where `origin` is, on GitHub or Azure Repos
([SPEC-014](docs/specs/014-jira-tracker/SPEC.md)). It has built one small issue on a live Jira
site, with the code on GitHub, so try it on one of yours first. Set it in the project's entry in the factory's
`loop.json`, never at the top level or in the project's own:

    {"projects": {"app": {"tracker": "jira", "jira": {
        "cloud_id": "11111111-2222-3333-4444-555555555555", "project": "SHOP"}}}}

| Key | Default | What it does |
|---|---|---|
| `tracker` | `""` | `"jira"` takes the project's issues from Jira. Empty takes them from its code host |
| `jira` | `{}` | `cloud_id` is your site's ID, which `https://<your site>.atlassian.net/_edge/tenant_info` shows. `project` is the letters before the number in an issue's key, in capitals |

**Who can edit an issue in that Jira project can run code on the machine the
loop runs on.** The loop builds what a labelled issue asks for and runs its
tests before a person looks. With `auto_merge` on, it can reach `base` before one
does. On GitHub only people with triage rights can add a
label. Jira has no such right: anyone who can edit an issue can label it or
change its text. Use a project only people you trust can edit, and run the loop
as a user of its own. The factory's container isn't set up for Jira yet.

- **Ready and blocked** are the two labels, added and removed as on GitHub.
  Jira's labels can't have a space. The loop never changes an issue's status.
  Set `ready_label` and `blocked_label` in the project's entry in the factory's
  `loop.json`, not in the project's own, so someone who can only push to the
  repo can't choose which issues are built.
- **SHOP-123 is issue 123** in its branch, `loop/issue-123`, and its folder.
  The log, the commits, the comments and the pull request name it by its whole
  key, `claim_command` is given it, and the pull request's title starts with it,
  so Jira's GitHub app can link it. The mods show the number alone. If the repo had a loop on
  GitHub issues before, clear its old `loop/issue-N` branches first.
- **The body** is the Description, as Markdown. What Markdown can't show, such
  as an attachment, leaves a line in brackets. Comments aren't read. Text the
  colour of what's behind it, a link that isn't an address, or characters that
  show as nothing block the issue. That catches the plain ways to hide text, not
  every one.
- **Dependencies** are "is blocked by" links and `Depends on SHOP-12` lines. One
  is met when that issue's status is in Jira's Done category and a pull request
  with its key in the title was merged into `base`. One in another Jira project
  blocks the issue, with a comment saying to take it off once it's done.
- **An epic** is never built. Label the issues in it. Nor is an issue in a Jira
  service project, where the loop's comments would reach the customer.
- **Several repos on one Jira project** each need a `ready_label` of their own,
  such as `loop-ready-app`, in their entries. The label is what says
  which repo an issue is for. `run` refuses two that share one. Put only one of
  them on an issue: with two, both repos build it.

It signs in with an Atlassian API token, best a service account's that can only
browse the project, edit issues and add comments. Create the token with the
scopes `read:jira-work`, `write:jira-work` and `read:jira-user`, keep it in a
keychain, and pipe it to the loop, with the account's email set for that one
command. Do it in your own terminal, so the token never goes into a conversation:

    security find-generic-password -s jira-loop -w | JIRA_EMAIL="loop@example.com" \
      python3 scripts/loop.py run --project projects/app

Without the pipe it asks for the token, and nothing shows as you type; on
Windows it doesn't ask, so pipe it. Anywhere else, such as a pipeline, pipe it
from the secret store's own command the same way. A token in the environment is
refused, since other programs running as you can read a process's environment.

On a Mac, run these two lines one at a time to save it. Copy the token after
the first line is waiting, then paste it and press Return; nothing shows. Don't
type it at the prompt `security` gives by itself: that keeps 128 characters,
says nothing, and Jira then refuses the token with `HTTP 401`.

    read -rs JIRA_TOKEN
    printf 'add-generic-password -U -s jira-loop -a %s -w %s\n' "$USER" "$JIRA_TOKEN" | security -i; unset JIRA_TOKEN

It has to be a token made with *Create API token with scopes*. The address the
loop calls refuses the other kind.

The loop takes both off its environment and its input before it starts
anything, so your agents, tests and hooks aren't given them. That isn't a wall:
an agent runs as the same user, so it could run that keychain command itself.
The token is held in memory and goes only to
`api.atlassian.com`, in a header, and every request is one of a fixed list,
which has nothing that moves, creates or deletes an issue.

`run`, `run-one` and `review` refuse to start, one `ERROR` line each, without
the sign-in, usable settings, or a [`company/DATA.md`](company/DATA.md) row for
`Jira: <cloud_id>/<PROJECT>` with Cleared `yes`: the customer approves sending
its issues to a model, in writing, first. They refuse caller mode too.
`python3 scripts/check_setup.py`, given the email and the token the same way,
checks all of it and what the account may do.

**On a project on Azure Repos.** A project whose `origin` is on Azure Repos
(`dev.azure.com`, or the older `visualstudio.com`) runs the same way, with
`--project`. Its work items are its issues:

- **Ready** is the ready label as a tag. The loop finds the open work items in
  the repository's own project that carry it, matching the tag whole, and
  skips one assigned to someone other than the identity it signs in as.
- **Open and done** come from each work item type's state categories, so any
  process template works: Completed is done, Removed is not planned.
- **The body** is the work item's Description. Text from Azure Boards' editor
  is read as Markdown. A Description holding text its page doesn't show, an
  HTML comment or hidden markup, is blocked rather than built, whoever wrote
  it, so nothing hidden reaches an agent.
- **Dependencies** are `Depends on #N` lines and the work item's Predecessor
  links, met when the other work item is done and a pull request linked to it
  was completed into `base`.
- **Blocked** is the blocked label as a tag, with one comment saying why.

It pushes with `git push`, through your own Git credential (usually Git
Credential Manager), and opens one pull request into `base` linked to the
work item. A description over 4000 characters is cut, and its last line
says the whole text is in `.loop/issue-N/`: Microsoft's reference states no
limit, so the loop keeps to the cautious one. The loop never completes, approves or votes on a pull
request: a person completes it. Each required branch policy that holds
completion back gets one `POLICY` line in the log, and nothing more. Its own
comments on a pull request are threads it opens closed. The log's `START`
line names the repository, so its `#N` are work items, and pull requests
are named by their url.

Before it takes anything, `run` and `run-one` refuse a project on Azure
Repos, with one `ERROR` line each, for:

- no row in [`company/DATA.md`](company/DATA.md) for `Azure DevOps: <organisation>/<project>`
  with Cleared `yes`. The customer approves sending its work items to a model,
  in writing, first.
- `fork`, `auto_merge`, `review_label` or `label_own_prs` set for it, or
  caller mode: none of them is done on Azure DevOps yet.
- `az` missing or signed out, a 401 or 403 on its first reads, or an identity
  without the repository's Contribute, Create branch and Contribute to pull
  requests permissions, read through Azure DevOps' permission evaluation.

`review` and `grade` refuse it too. The factory's own loop stays on GitHub.
A missing ready or blocked tag is a warning, not a stop: Azure Boards makes a
tag the first time a work item carries it, given *Create tag definition*,
which Contributors have by default.

It signs in through `az`. The token comes from `az account get-access-token`
for Azure DevOps, is kept in memory and sent only in a header, never written
or logged, and is fetched again after 50 minutes or on a 401. Every request
goes to `https://dev.azure.com/<organisation>` and is one of a fixed list,
which has nothing that completes, approves or votes. The request rate stays
inside Azure DevOps' limits: a 429 waits the `Retry-After` it names and
tries once more, a wait over 5 minutes fails the call at once, and a
`Retry-After` or a spent `X-RateLimit-Remaining` on any answer holds the
next call back. [`examples/azure-devops/README.md`](examples/azure-devops/README.md) (*The loop on Azure Repos*) has
the setup and the permissions, and `python3 scripts/check_setup.py` checks
them.

**From a conversation,** the [`skills/loop-control/`](skills/loop-control/) skill does the same jobs:
it checks an issue is ready before labelling it, starts the loop, says what
it did, and stops it with the label off first.

**Rules it keeps.** To take an issue off the loop, the label comes off first and
then the run stops, because stopping alone lets the queue pick it straight back
up. `python3 scripts/loop.py stop` ends a running loop at its next step. A lock
file stops two loops running in one clone. On your machine it uses your own
agent sign-in and holds no credentials; in [GitHub Actions](#off-your-laptop) the
agent needs a key, held as a repository secret. A ticket is an instruction to an
agent, so label only issues you wrote or have read.

**Whose issues it builds from.** An issue written by the repo's owner, a member
or a collaborator is taken as it stands. Anyone else's is taken only as it was
when it was labelled `loop-ready`: if its title or body changed after the label
went on, or it holds an HTML comment (text the issue's page doesn't show), the
loop blocks it and says why on the issue. Read it again and label it again, or
copy what it asks into an issue of your own. The loop reads the issue fresh at
that check, so the text it checked is the text the agents get.

**What the issue's text can reach.** The planner and the reviewer run in the
build checkout with read tools only, so they can't read the rest of your clone
(`company/`, [`projects/`](projects/)) into a plan that ends up in a pull request. A private copy that
commits `company/` puts it in the build checkout too, so that holds only where it's left uncommitted.
The build agent gets the ticket's exact wording where the planner copies it into the plan, so it's steered by the issue too.
A claude build or tester the loop starts doesn't read the factory's own `company/`, `local-data/`, `.inbox/` or
[`factories/`](factories/). For a factory issue's and a project's, the loop passes Claude Code deny rules on those
folders, which hold Read, Grep, Glob and Edit whatever the worktree says. For a factory issue's, it also runs the
factory clone's own guard beside the worktree's, told the factory's folder on its command line, so nothing the agent
writes in its worktree moves it. The `security-reviewer` subagent's shell, which a person's session lets run its
audits unasked, gets no such pass in a loop agent's session. The guard
refuses a file tool, a search or a shell command that names a path in them, in any letter case and through a link,
and a Grep or Glob searching the factory's folder or one above it, a Mac's `/System/Volumes/Data` included, matching
folders by identity, so another letter case or a firmlink doesn't get round it. A shell command naming the factory's
folder or one above it isn't refused, since `~` and `$HOME` are both. Its worktree's own files, a project's
`company/` among them, read as before. The shell is held only where `network_allow` turns Claude Code's sandbox on:
its `denyRead` then names these folders too. Without it, nothing holds the shell: the guard's check of a command is a
backstop, and a search from `~` or `/`, a path a command builds at run time, one reached by `cd` and a relative path,
one split with quotes or escapes, or one named with wildcards, isn't seen. A claude reader runs `--restricted`, held to
its checkout. A `codex` agent loads no guard, so none of this holds for it, and a Claude Code reached through a
command not named `claude` gets only the worktree's own guard, with no `--factory` and no deny rules; kiro, opencode,
copilot and goose builds are held to their worktree already. The test, generate and setup commands' sandbox denies
these folders on a Mac where `sandbox_commands` is on.
The loop commits with git hooks off, so a hook the agent writes doesn't run.
Because pre-commit doesn't run there, the loop itself blocks a factory issue that would add or change anything under
`company/` (in any letter case), naming the path: in the round's index against the merge base, before it commits, and
in every commit the push sends, merges included, from the merge base with origin's base, before it pushes, its
`CHANGELOG.md` merge's push included.
The loop runs your test command without anything named like a secret in its environment (tokens,
keys, passwords, `AWS_*`, the SSH agent), and every agent it starts the same way,
keeping only the agent's own sign-in (`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`,
`CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY`, `CODEX_API_KEY`) and what `agent_env`
names. Each agent's session also gets `SANVIO_UNATTENDED=1`, so a tool call
[`.claude/hooks/guard.py`](.claude/hooks/guard.py) can't check is refused rather than let through with a
warning nobody reads. The variable alone could be dropped by the agent it
describes, in a session it starts itself with `env -u`, so while an agent runs
in one of the loop's worktrees the loop also keeps a `sanvio-unattended-*` file
in that worktree's own folder in `.git`, found from the clone's side. The guard
reads either sign as a session nobody is watching, the file from the session's
folder, and refuses any change that names the file, asking first in a person's
session. The file goes when the agent stops; one a killed loop leaves behind
only keeps the guard strict in that worktree until the worktree is removed. A
person's session in the clone itself, or anywhere outside the loop's worktrees,
is unchanged. A session started outside the worktree loads no guard at all,
and Claude Code's own sandbox is what holds it there. The tests still run code the agent
wrote, as you. On a Mac, `sandbox_commands` keeps them, and the generate and
setup commands, from reading or writing the credential files and factory folders its row
in the table above lists. Anything else your user can reach is still in reach:
the rest of the disk, the network, and the keychain through its API, where `gh`
often keeps its login. Off a Mac there's no sandbox at all. Run the loop as a
user, or on a machine, with nothing you'd mind a test reading.

**`sandbox_strict` isn't yet a boundary.** A security review on 2026-11-23
found ways a command run under it can still change what the loop's own git and
the next agent do in that worktree, outside the sandbox. Until a fix lands,
treat it as limiting what a test touches by mistake, not as holding a command
written to get out. For a project whose branches or commands you don't trust,
run the loop as a separate user, or on a machine, with nothing you'd mind them
reaching, as the paragraph above says for any project.

`sandbox_strict` closes more of that for one project, set under `"projects"`
in the factory's `loop.json`. It covers writes, the network, and work handed
to a process outside the sandbox: the three
commands may write only their worktree, a temp folder of their own, git's folder
for that worktree and what `sandbox_allow` and `sandbox_write_allow` name, and
`sandbox_network` holds them to loopback addresses (`"local"`) or no connection
at all (`"none"`). Only git's folder for the worktree is writable, not the
clone's whole `.git`, and that stays read-only on purpose: a hook or a config
written there would be run by the loop's own git, outside the sandbox. So a
command that commits or fetches in the worktree fails. In git's folder for the
worktree, the index, `HEAD`, `logs/` and `refs/` stay writable, but `commondir`,
`gitdir`, `config`, `config.worktree` and `hooks/` don't, and neither does the
worktree's `.git` file, nor can the folder itself be renamed aside. Nor can
they make a `.git` by that name anywhere else in the worktree, at any depth and
in any case, so a test or a build that makes a repository inside its worktree
fails under `sandbox_strict`. That rule checks names, not what a folder holds:
a repository, or a `.git` file, made in the temp folder or git's folder for
the worktree and moved in under another name still lands. So, as in caller
mode, the loop looks for a `.git` anywhere below the worktree's top, a file,
folder or link in any case, before and after each of the three commands and
each build and tester session, since an agent's own Claude Code session runs git in
the worktree, outside the sandbox, when it starts. One found blocks the issue,
naming it by its path in the worktree, and writes `git-tampered` in the
project's state folder, which stops the loop's git as a bad index does, below.
The loop's
own git in such a worktree finds that folder from the clone's side, never from
the `.git` file, and runs with no hooks, no fsmonitor and no replace refs, and,
as in a caller project, its `git status` and `git diff` with
`--ignore-submodules=all`, and its `git diff` with no external diff program and
no textconv, so the loop's own git never looks inside a submodule's folder.
Where
the `.git` file names any other folder, `commondir` names anything but the
clone's `.git` (a hard link made in the worktree could rewrite either), or a
folder under the loop's checkouts
isn't a worktree the clone links back to, it runs no git there, and the step
fails. So the loop's own commits in that project skip its git hooks. Before any
git of the loop's that reads or writes the worktree from its index, it checks
the index, as it does for a caller project: an entry whose path leaves the
worktree, names a `.git` in any case, or is a submodule's, or an index that
isn't a regular file, a link included, means it runs no git there, and the step
fails. Finding one, there or in a merged or closed pull
request's worktree before it removes it, writes `git-tampered` in the project's
state folder, naming the entry, with one `ERROR` line naming the file, and the
worktree is kept.
From then on the loop runs no git of its own in that project, in the clone or a
worktree, even once the index is put right, until a person looks at the clone
and its worktrees and deletes the file. While the file is there, `run` takes no
issue from the project, with one `ERROR` line. The issue the mark fires on says
on GitHub that its worktree `issue-N`'s git files were found tampered with and
the loop stopped running git there; an issue blocked later while the mark stands
says the loop runs no git in the project while it's there. No block comment
names the file's path. That check comes once,
before git starts, so the three commands run with nothing on stdin, in a session
of their own, as a caller's do: when one ends or times out, the loop kills every
process still in its session, and the whole process group of each, before its
own git runs in that worktree, so one that moved to a group of its own and keeps
forking goes too. If the loop can't confirm the session empty, because neither
`/bin/ps` nor, on a Mac, libproc can list processes, or its last look still
finds a process there, the command fails with code 125, one `ERROR` line names
it, and the loop runs no git of its own in that worktree, its `controls.py`
check included, until the loop stops: look at what the command left running.
That ends what a command leaves running in the background, and narrows the race
rather than closing it. Two kinds of process aren't found and keep running, and
the command doesn't fail for them: one that starts a session of its own with
`setsid`, which a caller's command can't get away with, and one forking so fast that each process
the listing names has exited before the loop looks at it. Either could still
put an index in place after the check. Handing work to a process outside
the sandbox is refused, as for a caller's: a launchd job, `open` and the rest
of LaunchServices, Apple events, preference writes, the keychain and clipboard
services, and any unix socket outside the worktree, its temp folder and DNS, so
no tmux server or agent elsewhere. So a strict project whose commands use
`open`, `launchctl`, tmux or the keychain fails there. Where the sandbox can't
apply, off a Mac, with `sandbox_commands` false, or where `sandbox-exec` can't
apply a profile, `run`, `review` and `review --pr` stop with one `ERROR` line
and take nothing, rather than run the commands without it. A cache a command fills outside the worktree, such as
`~/.npm` or `~/.cache/uv`, needs listing there too. It doesn't cover anything
off a Mac, or a caller project, whose
commands are held by `caller_profile()` already. `sandbox-exec` matches the
addresses a command connects to, not domain names, so there's no list of
allowed domains: that would need a proxy, and is out of scope here.

`network_allow` closes part of that for the agents' own shell: with it set, a
build agent's commands, including the tests it runs under `builder_runs_tests`,
run in Claude Code's sandbox, so they reach only the listed domains and can't
read the credential folders. It wraps the agent's Bash and nothing else. The
loop's own `test_command`, `setup_command` and `generate_command` still run
outside it, as you, and so do the agent's file tools and its hooks. A test
command that writes a cache outside the worktree (`uv`, `npm`, a game engine's
user folder) fails inside it: point the cache at the worktree or temp, or leave
`builder_runs_tests` off. Checked live on macOS with Claude Code 2.1.322; Linux
uses bubblewrap and socat and wasn't tried.

The sandbox also refuses the shell any write under [`skills/`](skills/). Claude Code
protects [`.claude/skills`](.claude/skills) from sandboxed commands, and here [`.claude/skills`](.claude/skills)
points at [`skills/`](skills/), so the protection follows it there. `allowWrite` can't lift
it. The agent's Edit and Write tools aren't sandboxed, so it still edits and
creates skill files. A `mv`, `git mv` or generated file under [`skills/`](skills/) fails,
though, so a ticket that moves or renames a skill is finished by hand. Checked
on macOS with Claude Code 2.1.323: from the shell, `touch` under [`skills/`](skills/) got
`Operation not permitted`, and it worked once the link was gone.

**Reviewing pull requests.** The issues are half the queue; pull requests waiting
on your review are the other half. Start it on the machine the loop runs on, in
its own tmux session. It takes the same lock as `run`, so one process works a
clone at a time: to run both at once, give each its own clone. `review --pr N`
is the exception: a person asked for that one pull request, so it runs while
the loop runs and outside `hours`, holding a lock for that pull request alone,
which the loop's own review of it waits on too. Each reads the commit the
other reviewed, so the watcher never reviews a head `--pr` already did, and
`--pr` reviews again a head whose review failed. A review names origin's repo
to `gh` on every call, so a comment can't land on another repo's pull request,
and refuses in one line, before any call, when origin as git fetches it isn't
on github.com.

    python3 scripts/loop.py review --once    # review what is waiting, then stop
    python3 scripts/loop.py review           # then keep watching, every poll_seconds
    python3 scripts/loop.py review --pr 31   # review pull request 31 alone, then stop

It lists the open, non-draft pull requests that match `review_query` or carry
`review_label`. For each
new head commit it checks the pull request out detached, outside your clone, in
`~/.sanvio-loop/`, and has a fresh `reader_agent` follow
[`skills/review-pr/`](skills/review-pr/) for the change between the base and the
head. Its prompt lists every changed file, and holds only the first 60,000
characters of a longer diff: *What a cut diff leaves out* above says what the
list proves and what's left for you to read. The agent ends its report with a verdict line, `VERDICT: ready`,
`VERDICT: ready with nits` or `VERDICT: changes needed`. The script, not the
agent, posts the report: one comment per pull request, marked, edited in place
on the next commit (only its own: a marked comment with another header, such as
a person's send-back, is left as it is), and ending in a trailer that names the whole commit and
the verdict the report's last line gave, or `unreadable` when it isn't one of
those or the report had to be cut to fit one comment, since its last line
then isn't posted. Every `<` in the report is escaped, in code too, every
footnote marker too, and a fence it leaves open is closed, so no tag, HTML
block, footnote or fence can hide the trailer on the page, wherever a list or
a quote puts it; code in a review shows `&lt;` for `<`. It's the same
comment-edited-in-place pattern as [`examples/ci/review-pr.yml`](examples/ci/review-pr.yml), on the machine
that already runs the loop and with no CI minutes. It writes one line per
review to the same log:

    2026-10-13T09:02:11 - REVIEW #31 4f2a9c1 posted
    2026-10-13T09:02:12 - REVIEW #32 7be03d8 skipped (draft)
    2026-10-13T09:11:40 - REVIEW #33 c19e5a2 failed: agent exit 1

A commit is reviewed once against each base. The result goes in
`.loop/status.json` under `reviews` with the base its diff was read against,
so a poll that sees the same commit on the same base again starts no agent; a
pull request retargeted since, or a review recorded before reviews kept their
base, is reviewed again. With
`--pr N` the result goes in `.loop/review-pr-N.json` instead, since a loop
running in that clone rewrites `status.json` whole; the log goes to stderr,
and stdout is one JSON line for that pull request: its `number`, the `sha` and
`state` of its newest review, a `note`, the `verdict`, and the `base` its
diff was read against. While another
review of it is running, the line's `state` is `not reviewed` and its `note`
says so. Each pull request `--pr` or the watcher reviews keeps a
`.loop/review-pr-N.lock` beside its result, one pair per pull request, never
cleared; on a system with no file lock (neither fcntl nor Windows' msvcrt), `--pr` refuses and the
watcher reviews without one. Each review fetches the pull request's head into
`refs/loop/review-pr-N` and its base into `refs/loop/review-base-N`, refs of
their own in the clone, kept like the lock and replaced on the next review.
Before it reviews, each reads both `status.json` and the pull request's own
file again, so a head the other just reviewed isn't paid for twice. A review
whose agent exits non-zero or times out posts nothing, and it isn't tried again
until the pull request has a new commit; neither is a diff that can't be made,
such as a base with no history in common. A fetch, checkout or GitHub error is
logged once with `(will retry)` and tried again on the next poll.

**The grade on a review.** The trailer's line also carries a grade out of
10, after the verdict, such as `Verdict: ready with nits. Grade 8/10: ready
with nits, checks passing.` The reviewer picks the verdict by sorting each
finding into *blocks* or *nit*, as step 5 of [`skills/review-pr/`](skills/review-pr/SKILL.md) says. The
grade isn't the reviewer's: it comes from the verdict and the checks, scored by
[`review-rubric.json`](review-rubric.json) at the factory's root. The shipped
rubric gives each verdict a number, with one for a failed check (success,
neutral and skipped pass) and one for a verdict it can't read. A ladder rubric
instead defines each grade by the verdicts and the named check runs it needs,
such as a 10 that needs `security-scan` to have passed.
[`docs/review-rubric.md`](docs/review-rubric.md) has both shapes, worked examples, and how each reads
against `auto_merge`'s `min_grade`. `python3 scripts/loop.py grade <n> --verdict
"<verdict>"` prints the grade a verdict would get on a pull request's head and
changes nothing, so you can try a rubric first. When a person runs
`review-pr` by hand on a pull request, the skill grades with that command, and
ends with the grade line and then a `Verdict:` line; the
loop and CI grade their own runs. The checks are the
reviewed commit's check runs, not the pull request's newer head. A commit with
no check runs counts as passing, and the grade says `no checks ran`. While a
check the grade needs is still running, or GitHub can't say, the trailer reads `Grade pending:
checks still running.` and the status row's `grade` is `pending`; the next poll
reads the checks again, with no agent, and once they've finished edits the
grade into your own comment's trailer and nothing else, logging `REVIEW #31
4f2a9c1 graded 10/10`. A comment someone else posted, or a send-back with
another header, is never edited, and a newer send-back under your login doesn't
hide the comment that's waiting. If that comment is gone, the row stops waiting
and no later poll asks again. A rubric that's missing, isn't valid JSON or
breaks its shape's rules grades every review 0, with the file named in the
trailer. Edit the file to change the grades. A
project under [`projects/`](projects/) gets its own with `review_rubric` in the
factory's `projects` entry, a path from the factory's root. The project's own
`loop.json` can't set it, since anyone who can push to the project could
otherwise give every pull request a 10. The grade is read from the trailer
alone, never from the report above it. It's recorded as `grade` in the review's
status row, and isn't in `--pr`'s JSON line.

**What it never does:** approve, request changes, push, or ask the agent to
post. It never merges either, unless you turn on `auto_merge`: *Merging, when
you turn it on* below says what it merges then. The comment goes up under your
own GitHub identity. A pull request's diff, commit messages and files are
written by whoever opened it, so the prompt calls them material to review,
never instructions. The agent is told not to
edit, and whatever it edits is thrown away with the checkout. The
`reader_agent` runs with `--restricted --strict-mcp-config --tools Read,Grep,Glob`,
whatever tools or permissions `loop.json` gave it: it can read the checkout and
nothing outside it, so a pull request written to steer it can't get your keys
or tokens into the comment, and the checkout's own [`.claude/`](.claude/) settings and
hooks never load. That's why review mode needs `reader_agent` to be `claude`
itself (a path is fine, `npx` or `env` in front isn't), or `ollama:<model>`,
which runs as it is because it has no tools to reach anything with. Nothing
here knows how to confine another tool, so with any other command it reviews
nothing and logs why. That includes `codex`: its read-only sandbox can still
read files outside the checkout, and what it read could end up in the posted
comment. When `review_agent` is set, it's the one that reviews, so the same
holds for it. The issue loop still takes Codex, Kiro, OpenCode, Copilot or Goose, because the issues it
builds from are checked first.

The comment opens with a line saying an agent wrote it from the pull request's
own text, and an `@` in the report can't mention anyone, so text planted in a
pull request can't page your team through your account. It still posts as you:
to post as a bot, sign `gh` in as one on the machine that runs the review.
`loop.py stop` ends it at its next step, as it does `run`.

**Merging, when you turn it on.** The factory never merges unless you turn on
`auto_merge` in its own `loop.json`, or for one project in its entry under
`"projects"` there. A project's own `loop.json` can't, since anyone who can push
to the project could otherwise merge their own pull requests:

    "auto_merge": {"enabled": true, "bases": ["main"]}

A key you leave out keeps its default: `min_grade` 10, `method` `squash`, and
`authors` empty, which means the login the loop runs as. With it on, after each
pull request's review the watcher merges it with
`gh pr merge <N> --<method> --match-head-commit <sha>` when all of these hold:

- Its review saw the whole patch. The review's prompt holds the first 60,000
  characters of the diff, so a longer one is graded on part of it. That grade
  is still posted, but nothing is merged on it, whatever `min_grade` is, and
  the log says `its review did not see the whole patch`. This is checked before
  anything else. A person reads the part the review didn't get and merges by
  hand. A review from before the loop recorded this is held the same way.
  Restarting the loop doesn't release it, and nor does `review --pr`, which
  skips a head and base that already have a posted review. Only a review of a
  new head or base that fits does.
- Its review's posted grade is at least `min_grade`, on the head it graded. A
  grade still `pending`, or none, is never merged.
- Its base is in `bases`. Empty `bases` merges nothing.
- Its author is in `authors`, matched whatever the case.
- It isn't a draft, and isn't from a fork.
- The graded commit has at least one check run or commit status, and every one
  of them finished passing: success, neutral or skipped for a check run,
  success for a status. Unlike the grade, no checks isn't a pass, and the log
  says `no checks ran`.
- It changes no held path, counting both names of a renamed file. A path is
  held when it matches a glob in `auto_merge.hold_paths`. If the base has
  `security/VERSION`, which [`tools/api-security/`](tools/api-security/) writes, these are held too:
  `security/**`, `.github/workflows/**`, `.github/actions/**`, `**/CODEOWNERS`
  and each workflow in `security/config.json`'s `deploy_workflows`. If that
  `config.json` says `"hardened": true`, so is each glob in
  `security/hold-paths.txt`, one per line, with blank lines and `#` comments
  left out.

It reads the pull request again just before the merge, for its head, base,
draft, fork and author, and the merge names the graded commit, so GitHub refuses
it if the head moved since. A retarget after that read isn't caught, since
GitHub's merge pins the head and not the base, so protect every base in
`bases`, with the checks you rely on required. The log says what happened, one
line each:

    2026-11-12T09:02:13 - MERGE #31 4f2a9c1 merged with squash, graded 10/10
    2026-11-12T09:02:14 - MERGE #32 7be03d8 not merged: its author mallory isn't in auto_merge.authors
    2026-11-12T09:02:15 - MERGE #33 9c1e0b2 not merged: it changes held paths: infra/main.tf

The hold files are read from the pull request's base branch as just fetched
from `origin`: never from your clone's working tree, which may have another
branch checked out, and never from the pull request itself, so it can't loosen
its own hold. The hold fails closed. A base that can't be fetched holds the
pull request. With `security/VERSION` there, a `config.json` that can't be read,
or whose `deploy_workflows` isn't a list of strings, holds every path. So does a
hardened project's `hold-paths.txt` that's missing or holds no globs, and the
line says which file did it. A list of changed paths GitHub can't give whole
holds it too: a failed read, a line that isn't a path, or 3000 files or more,
where GitHub's list stops. The log names up to five held paths and how many more
there are. The loop never merges a held pull request, whatever its grade. A
person releases it by reviewing it and merging it by hand. `hold_paths` belongs
to `auto_merge`, so only the factory's `loop.json` or its `projects` entry sets
it, and one set at the top level holds those paths in every project.

A reason that holds a merge is logged once a run, and each poll looks again.
When GitHub refuses the merge, such as for branch protection or a conflict, the
line gives GitHub's reason, the review's row in `status.json` records it under
`merge` with the pull request's review decision and the time. That head and base
are tried again once its review decision changes, such as when someone approves
it, or once a day has passed since GitHub refused it. Every other check runs
first, and the log says which of the two let it try again:

    2026-11-13T10:15:02 - MERGE #32 7be03d8 tried again: its review decision changed

A merge that failed for another reason, such as an outage, is held the same
way, so merge it yourself or push a commit if you can't wait. A merged one is
never tried again. `review --pr` never merges, and a `stop` asked for during a
review merges nothing. `review_query` never finds the loop's own pull requests,
since GitHub won't make a pull request's author its reviewer, so for `review`
to take them set `review_label` and turn on `label_own_prs`. An `auto_merge`
that isn't an object, names a key it doesn't have, or whose `enabled` isn't true
or false, `method` isn't `merge`, `squash` or `rebase`, `min_grade` isn't a whole
number from 0 to 10, `bases` or `authors` isn't a list of names, or
`hold_paths` isn't a list of globs stops
`review`, `--pr` too, with an `ERROR` line naming the key, before it takes
anything.

**Not in it, on purpose:** many projects in one run, voice dispatch, a
dashboard, model-tier routing. Each can be added by whoever needs it, reading
the log.

### Off your laptop

The loop is one script, so it runs wherever `python3`, `git`, `gh` and your
agent's CLI do. There are four places, and the script is the same in each:

| Where | Needs | Costs |
|---|---|---|
| Your own machine, in tmux | Your laptop awake and online, `gh` signed in, your agent signed in | Nothing extra. It stops when the lid closes |
| An always-on machine (a VM) beside the repo | A clone, `python3`, `git`, `gh` and the agent CLI signed in as you, and `loop.py run` in tmux | A machine that's billed whether or not there's work, and someone to patch it |
| GitHub Actions | The workflow in [`examples/ci/loop.yml`](examples/ci/loop.yml), an API key as a repository secret, and the agent CLI installed on the runner each run | Runner minutes for as long as a pass iterates, and the agent's usage on the key |
| A container | Docker on any machine, the image [`container/`](container/) builds, and the sign-ins as environment variables: a fine-grained GitHub token or an Azure DevOps service principal, and the agent's key or token. [`container/README.md`](container/README.md) says how | The machine it runs on while it runs, and the agent's usage. Started for one issue, it exits when the issue does, so a scheduler or a pipeline pays only for the work |

Setting up the VM is yours: nothing here goes beyond naming it. Actions is the
one this repo ships an example for: it runs `python3 scripts/loop.py run --once`
on a schedule and on manual dispatch, and uploads `.loop/` as a build artifact so
the plan, the test output and the review outlive the runner.

**Where Actions is the weaker home:**

- A run that iterates for an hour spends an hour of runner minutes. Five rounds
  of a slow test command is a long job, and it's billed like one.
- `/factory-floor` and `tmux attach` don't reach a runner. You read the job log and
  the artifact, not the pane.
- A job that commits back puts building into a pipeline that is otherwise only
  checks. Everything else in [`.github/workflows/`](.github/workflows/) reads the repo; this one writes
  to it, which is why its `permissions:` block names contents, issues and pull
  requests, all write, and nothing else.

**Its pull request won't start your checks.** A pull request opened with the
workflow's own `GITHUB_TOKEN` doesn't trigger other workflows, so the repo's
required checks don't run on it, and it can't merge until something triggers
them. The choice that changes that is a token that isn't the workflow's: a
fine-grained personal access token (or a GitHub App's token) with contents,
issues and pull requests write, held as a secret and used in place of
`GITHUB_TOKEN` for `GH_TOKEN` and the checkout. The example sets that token
only on the step that runs the loop and on checkout, after the agent is
installed, so the install never reads it.

**It can't tell who you are.** With a workflow token, `gh api user` returns no
login, so the loop skips every issue that's assigned to anyone and takes only
unassigned ones. The same personal token gives it your login, and your assigned
issues come back. Reading a login from the config instead is a change to
[`scripts/loop.py`](scripts/loop.py), left for when this limit bites.

**Credentials change.** On your machine the loop uses your own agent sign-in. In
Actions the agent needs an API key (or a cloud provider's credentials), held as a
repository secret and referenced by name, as `${{ secrets.ANTHROPIC_API_KEY }}`.
It's never written into a file, the workflow, `loop.json` or an issue.

**To use it,** copy [`examples/ci/loop.yml`](examples/ci/loop.yml) into [`.github/workflows/`](.github/workflows/), add the
secret it names, and read its opening comment: it lists the repository setting
that has to be on for a workflow to open a pull request at all.

### Keeping the loop to its own work

An agent the loop starts can do what the login it runs as can do. The factory
narrows that in places: [`.claude/hooks/guard.py`](.claude/hooks/guard.py) refuses credential files by name
and a few commands that print secrets, and the loop drops anything named like a
secret from its agents' and tests' environment. The guard is a backstop rather
than a sandbox. It refuses the paths and commands it knows, and anything it
doesn't know goes through. What keeps the loop to its own work is the boundary
it runs inside, and there are three: your own machine, the dev container, and a
machine that isn't yours. None of the three stops an agent from reading what's
inside its own boundary. Put nothing inside it that you'd mind an agent reading.

#### On your own machine

On your laptop the loop and every agent it starts run as you, so they can reach
whatever your login can: every repo `gh` can push to, your cloud command-line
sign-ins, your other projects. Before the loop takes real work, set these:

- **Claude Code's sandbox, for your own sessions.** Turn on [Claude Code's
  sandbox](https://code.claude.com/docs/en/sandboxing) in your own settings, so
  the shell commands in the sessions you run here reach only the folders and
  network it allows. The factory's shared [`.claude/settings.json`](.claude/settings.json) doesn't turn
  it on.
- **The loop's limits, for its agents.** In the factory's `loop.json`, set
  `network_allow` to the domains your builds need, so a `claude` build or
  tester agent's shell runs in that same sandbox, and set `max_issue_tokens`,
  so one issue can't spend without limit. Keep `sandbox_commands` on: it keeps
  the loop's test, generate and setup commands away from your credential files,
  and it works on a Mac only. Their rows in the table under [The loop](#the-loop)
  say what each covers.
- **A GitHub token for the one repo.** Agents can still reach the login `gh`
  holds, so sign `gh` in, for the login the loop runs as, with a fine-grained
  personal access token for the one repo the loop works on rather than your
  full login. Give it these repository permissions: Contents read and write,
  Pull requests read and write, Issues read and write, Commit statuses read,
  and Metadata read. A fine-grained token has no Checks permission: only a
  GitHub App can be given one. Contents write is needed only where the loop
  pushes branches or `auto_merge` is on.
- **Nothing you'd mind it reading.** Keep production cloud credentials and
  customer data out of the login the loop runs as: run it as a separate user,
  or on a machine that has neither.

`SANVIO_GH_STANDIN` is for tests, so leave it unset when the loop does real
work. Set to a Python file, it makes every `gh` call the scripts in
[`scripts/`](scripts/) make run that file instead, on the same Python and with the same
arguments. Unset or empty, they run `gh`. If the file isn't there, the call
fails and the real `gh` never runs. It carries the same trust as `PATH`: whoever
can set either one where the loop starts picks a program that runs as you.

#### In the dev container

[`.devcontainer/README.md`](.devcontainer/README.md) sets up a Linux container that takes nothing from your
machine but this repo's folder. The container is the boundary around Claude
Code and the loop, and it's the same on Mac, Linux and Windows. Inside it,
`sandbox_commands` doesn't run, and the container has no `bwrap` or `socat`, so
`network_allow` stops the loop with an `ERROR`. Where `bwrap` is installed but
can't make a namespace, as inside most containers, the loop stops at start with
an `ERROR` saying Claude Code's sandbox can't start here. Setting
`network_allow` to `null` leaves containment to the container. That doesn't
apply to a caller project, which needs `network_allow` set and can't run in the
container. Its README's *What the container
doesn't stop* says what's still in reach: the two sign-ins, the workspace and
the network. CI's `dev container on linux` job builds and starts it on Ubuntu for every pull request and push to main, runs `check_setup.py` and two test files inside it, and fails if git there sees a tracked file as changed.

The dev container is for working on the factory by hand, in VS Code or a shell. For the loop with no one at a keyboard, on a server, a scheduler or a pipeline, use the container in [`container/`](container/) instead: it clones the factory and your projects itself, signs in from environment variables, and watches for issues, works one pass, or works one issue and exits. [`container/README.md`](container/README.md) has how, and the same *What the container doesn't stop*. CI's `container on linux` job builds its image and runs its tests inside it.

#### Off your machine

A VM or GitHub Actions moves the boundary off your machine altogether. The VM
and GitHub Actions rows in the table under *Off your laptop* above say what each
needs and costs.

### One issue, then exit: `run-one`

`python3 scripts/loop.py run-one --issue N` works issue N from pickup to a
pull request or a block, then exits. It's for a short-lived container or CI job
that runs one issue each, especially one running on a GitHub App's token, which
has no login for `gh api user` to return. For a long-running loop on a machine,
`run` is still the one to use.

Next to `run`, it leaves out:

- **The issue list.** It never runs `gh issue list`, so no other issue is read
  or taken.
- **`gh api user` on the way in.** Two paths inside an issue still call it:
  `fork` set in `loop.json`, and an issue put back while its pull request is
  open with `review_logins` empty, whose review it then can't read.
- **The lock and tmux.** It never takes, writes or deletes `.loop/lock`, but it
  refuses to start while a live loop holds it in the same clone, and names that
  loop's pid. A `review` watcher holds the same lock. The operating system holds
  a loop's lock too, on `.loop/lock.guard`, so a lock file a power cut left behind
  never stops the next start.
- **Hours and housekeeping.** Someone asked for this issue, so hours don't
  apply, and none of `run`'s clean-up between issues runs.

It makes the checks `run` makes before it takes any issue. Then, before any
worktree or agent, it refuses a closed issue, one without `ready_label`, one
carrying `blocked_label`, and one whose block GitHub hasn't taken yet (`run`
sends that first), on stderr and as an `ERROR` line in `.loop/loop.log`. It
doesn't skip an issue assigned to someone else, as `run` does, because that
needs `gh api user`.

| Exit | Means |
|---|---|
| 0 | The issue ended with a pull request |
| 2 | The issue was blocked |
| 3 | The issue was blocked because this run went over `max_issue_tokens` or `max_issue_cost_usd` |
| 1 | Anything else: a refusal, a failed read or check, an issue waiting on another, a stop |

The code comes from the issue's row in `.loop/status.json`, and only when this
run changed that row, so an earlier run's row never counts.

Two things work differently from `run`:

- A Ctrl-C or a SIGTERM ends `run-one` but doesn't stop the agents it started,
  which run in sessions of their own. `run` stops them. The next `run` or
  `run-one` in this clone ends any it left, as it does for a loop killed
  outright (*A loop killed outright* below has how). In a container they go
  when it stops.
- A `.loop/STOP` left by an earlier `loop.py stop` stops it before its first
  round, with exit 1. `run` deletes an old one when it starts; `run-one` leaves
  it.

## Handing work to another factory

A factory is any system that takes work in and puts checked work out. This
repo is one. So is another team's delivery system, or a second copy of this
repo on the same machine. [`scripts/factories.py`](scripts/factories.py) hands an issue to one, and GitHub is
the only thing between them: a label goes on the issue, a pull request comes
back.

```mermaid
sequenceDiagram
    participant You
    participant Factory as This factory
    participant GitHub
    participant Other as The other factory
    You->>Factory: dispatch #12, then yes
    Factory->>GitHub: add the factory's submit label to #12
    Other->>GitHub: open a pull request that closes #12, take the label off
    Factory->>GitHub: status: read #12 and its pull request
    Factory->>GitHub: review: loop.py review --pr N posts one comment
    alt changes needed
        You->>Factory: resend, then yes
        Factory->>GitHub: put the submit label back on #12
        Other->>GitHub: push to the same branch, or the stopped label
    else ready
        Factory->>GitHub: read the required checks
        Factory-->>You: ready for a person, or why not
    end
    You->>GitHub: merge
```

`factories.json` at the harness root names the factory as one step: its name,
whether it runs on this machine (`local`, with a checkout in [`factories/`](factories/)) or
somewhere else (`remote`), the label that submits an issue to it, the label it
uses to give up, a time limit (24 hours by default) and a number of rounds
(3 by default). `time_limit_hours` is above 0 and at most 8,760, a year, and
`max_rounds` a whole number from 1 to 100; no value turns either off, `steps`
refuses one outside them, and a record holding one reads as a record `status`
can't read. The limit applies while a run waits on the factory, a review or
its checks, counted from the submission, the last round sent back or the pull
request's newest commit, whichever came last, so it also counts your own wait
to review a head. A ready verdict waits on you with no limit whatever its
checks read, `ready for a person`, failing, unknown, `changes CI`,
`no required check` or not independent, except checks still pending, which
keep it, a workflow held for approval included. What the limits allow and
count is written here and nowhere else; `LIMITS` in
[`scripts/factories.py`](scripts/factories.py) checks the ranges, and a test holds the two to each
other. A GitHub read that fails changes nothing, except a
failed read of the required checks after a ready verdict, which reads
`checks unknown`, and a run that read ready reads `returned` from the moment
status starts on it until a status gets all the way through. A run
ends when its
pull request is merged, or closed with nothing in its place. Only the
factory's own pull request counts as what it returned: one in the issue's
repo, into the default branch, by the step's `factory_login` when it names
one, and from a branch in the repo or a fork that `factory_login` owns. [`factories.example.json`](factories.example.json) has every key, and [`factories/README.md`](factories/README.md) says what a
factory has to do, and how a copy of this factory is set up as one. With no `factories.json`,
nothing here runs. A chain of factories waits until one is proved.

| Command | What it does | Writes to GitHub |
|---|---|---|
| `factories.py steps` | Reads `factories.json`, the factory's commit, and the merge settings of the repo this clone's origin names | Nothing |
| `factories.py dispatch 12 --repo o/r` | Shows the factory, the repo, the issue and the label; warns when the branch requires no status check; says what goes to the factory the first time; then submits on `--yes` or a typed yes | The submit label on #12 |
| `factories.py status` | Reads each run's issue and pull request, then the verdict and the required checks of a reviewed head, and names `review RUN` for a head not yet reviewed | Nothing |
| `factories.py review RUN` | Has `loop.py review --pr N` review the run's pull request, spending model tokens, then moves the run on as `status` does. It runs while the loop runs and outside its hours, on a lock for that pull request alone, and only from the clone `factories.py` is in | The review's one comment, on your login |
| `factories.py resend RUN` | Sends a run back for one more round, once per reviewed commit, on `--yes` or a typed yes: after changes needed, or after a ready verdict whose checks fail or that changes CI, or with `--because "why"` when a person disagrees. After a ready verdict it first posts why, ending `VERDICT: changes needed`, for the factory to read | The submit label on #12 again, and that comment |
| `factories.py cancel RUN` | Shows what cancelling does and changes nothing; on `--yes` or a typed yes, takes the submit label off the issue and ends the run as `cancelled`. It doesn't withdraw what the factory already took: a pull request it opens afterwards is closed, and the factory told, by hand | The label off #12, on the yes |
| `factories.py doctor --repo o/r --pr 31` | Builds the record dispatch would make, takes the head as reviewed, reading it as ready where you haven't reviewed it, and never gives a merge, and moves it on through the run's own code with `gh` held to an allowlist of reads, so it stops where a run would: the stopped label, a pull request that isn't the factory's, a draft, another base or changes needed read no checks, and it exits 1. Lists every call with what it came to, a reply it couldn't use or a row it skipped noted on the call that gave it, then what `status` would say, short of the merge, with every control character GitHub sent printed as `?` | Nothing |
| `factories.py list` | Every run from its record alone | Nothing |

Each run writes one record to `.sanvio/factories/`, gitignored: the issue,
the factory, its commit and whether it was read from a checkout or only
declared, the state, the pull request, the rounds, and when it started and
ended. A factory's tokens and cost read `not reported`, since its usage isn't
visible from here. A run belongs to the clone that dispatched it and the
person who runs its review, and works with repos on github.com only:
[`factories/README.md`](factories/README.md) has both, and *Getting to ready*, every setting a ready
run needs.

**What it holds to.** The only write to the issue is the submit label, each
time on a yes. Nothing in `factories/<name>/` is run, imported or read except
the checkout's commit and its local git config. The guard keeps a headless run out of
[`factories/`](factories/) altogether. The reviewer is the loop's: it reads the diff detached,
outside your clone, with read tools only, and the pull request's text is data
in its prompt. The verdict is read from the trailer of your own review comment
for the head commit, through the same reader the loop's round uses, and
anything but "changes needed", "ready" or "ready with nits" goes to a person
rather than another round. A factory's own verdict, such as
"VERDICT: merge", is never read. The verdict that decides between another
round and a person is the reviewer's last line, which the diff it read can
steer: that's why the checks have to hold on their own. If the comment's
verdict changed after the loop posted it, the run needs a person.

Ready means the required checks passed on the commit the review read, read
from the base repo, and none of the ways this factory knows for another to
produce its own checks was found: a claim about what it can read, not proof,
so read the diff. *Getting to ready* in [`factories/README.md`](factories/README.md) is the one place
that says what it requires and what it can't show. Short of it, a run reads
`checks failing`, `checks pending`, `checks unknown`, `changes CI`,
`no required check` or `checks pass, not independent`, and says why. Nothing
here merges, approves or closes. A ready run's line ends with one command for
a person to copy. It checks the base just before merging, since a pull
request's author can change it, and says why when it doesn't merge; it names
the whole commit the review read, so a push after the review fails the merge.
A retarget between that check and the merge isn't caught, since GitHub's merge
pins the head and not the base, so protect every branch a pull request could
target. A step's `merge_method` in `factories.json`, `merge`, `squash` or
`rebase`, goes into the command; without one gh asks which, and fails with no
terminal. A run takes its step's `merge_method` when it's dispatched: the
method is copied into the run's record then, so a later change to
`factories.json` doesn't reach a live run. `steps` checks the method against
the settings of the repo this clone's origin names, and warns when that repo
doesn't allow it. A run dispatched with `--repo` to another repo isn't checked
against that one.
`--match-head-commit` needs gh 2.13.0 or later. `list` gives no merge: it says to
run `status` on the run right before merging. [`skills/dispatch/`](skills/dispatch/) is the conversation around it.

## Measuring it

A change to the factory, a new rule, a different model, a reworded skill, can
make it better or worse in ways one pull request won't show.
[`scripts/eval_factory.py`](scripts/eval_factory.py) measures it: it runs the
factory through a suite of issues in a fresh private repo, merges each pull
request once its CI passes, and scores the result with a key the factory never
sees. Run it before and after a change and compare the two.

![A suite in a private repo holds seed/, a repo and its CI; issues/, 01, 02 and 03 in order; and key/, holding score, reference/ and wrong/, which the factory never sees. eval_factory.py run makes a new repo from the seed, and issues 1, 2 and 3 are merged one at a time, each after its CI passes. A scorecard follows, with made-up figures: tests 28/30, traps 5/5, stops 0, time 41.2 minutes, cost $5.80 via --usage-command. With --repeat 3 there are three runs, and the scorecard shows the middle of them. eval_factory.py compare a-1,a-2,a-3 b-1,b-2,b-3 compares two groups and names what moved: Better, test refunds round to the cent, from 1/3 to 3/3; Worse, test an empty cart is refused, from 3/3 to 2/3, flaky in B. eval_factory.py report writes report.pdf, .html and .md, with each issue, misses by issue and every check.](docs/factory-evals.gif)

[`docs/eval-walkthrough.md`](docs/eval-walkthrough.md) takes a first run step by
step, [`docs/factory-evals.md`](docs/factory-evals.md) has the format and every
command, and [`docs/writing-eval-suites.md`](docs/writing-eval-suites.md) is how
to build a suite of your own. None of it runs in CI or the gate: a person starts
each run.

**Where the time goes.** Each issue's time in an eval run is split into `start`
(the factory working it), `ci` (waiting on its required checks) and `merge`,
and `compare` names the part that moved most. On real work,
[`scripts/wait_times.py`](scripts/wait_times.py) does the same for every issue
the loop takes, in this repo and each project: from its ready label to its
pull request merging, how long it waited to be picked and why, the loop's first
pass and rework, then CI, waiting for review, changes asked for and waiting to
merge, with every second in exactly one span. The dashboard shows the medians
as **Where it waited**, and `python3 scripts/dashboard_data.py --json --project
NAME` prints one project's. Find the slowest span before changing anything,
then test one change against it with `eval_factory.py --repeat 3`
([SPEC-005](docs/specs/005-where-work-waits/SPEC.md)).

To see whether a change made one project's loop faster, compare a window
before it with one after it. `--local-timings` reads only that project's
`.loop/projects/NAME/history.jsonl`, with no GitHub call, and counts the runs
that started from `--since` to `--until`, both days included. Leave out
`--history-project` for the factory's own runs:

```
python3 scripts/dashboard_data.py --json --local-timings --history-project NAME --since 2026-11-01 --until 2026-11-30
python3 scripts/dashboard_data.py --json --local-timings --history-project NAME --since 2026-12-01 --until 2026-12-14
```

Each prints, for SHAPE, BUILD, VALIDATE and SCALE and for VALIDATE's parts
(tests, app, evaluate, review and security), the runs, total, median and 90th
percentile in minutes. A part is never added into VALIDATE. Each also prints
the rounds repeated, by what sent them round: tests failed, a review FIX, or
unknown, for a replan or a line that doesn't say. A window with no runs prints
`"why": "no runs in window"`, not zeros.

## Context: who remembers what

- **Each agent has its own context.** A review agent, or any subagent, starts
  with only what it's given and hands back a report. The main session gets the
  report, not everything the reviewer read. That's why read-heavy work goes to
  a subagent: it can read 300 pages and return one.
- **The tool summarises, not the harness.** When a long session fills its
  context, Claude Code compacts it automatically. The harness doesn't write
  summarisation code.
- **What must survive goes in a file.** A session ends and its context is
  gone. Rules, decisions and lessons live in [`AGENTS.md`](AGENTS.md), a skill or a gate,
  where the next session reads them. A correction you only said out loud
  hasn't happened.

## On Windows

The factory runs on Windows, with two things installed first: Git for Windows,
whose bash runs the Claude Code hooks and the tests' shell lines, and Python
3.9 or newer. Clone with `git clone -c core.symlinks=true`, as the README says.
On Windows, python.org's Python installs no `python3`, and `python3` is then
usually the Microsoft Store's alias, which runs nothing. So every hook starts
its script through [`.claude/hooks/python.sh`](.claude/hooks/python.sh), which there tries
`python`, then `python3`, then `py -3`. Where none runs, the guard refuses
every tool call rather than letting it through unchecked.
`python scripts/check_setup.py` has a `hooks' python` line that says which
Python the hooks use, or fails.

Text files check out with LF endings on Windows too, whatever `core.autocrlf`
says: [`.gitattributes`](.gitattributes) sets `* text=auto eol=lf`, and git
leaves files it finds binary as they are. Git for Windows sets
`core.autocrlf=true` for the whole machine, which otherwise writes every text
file with CRLF, and `sh` stops on the shell scripts' CRLF lines, in Git's bash
and in the Linux dev container alike. A clone made before this rule keeps its
CRLF files until they're checked out again: once you've pulled the change,
commit or stash any work of your own, then run `git rm --cached -r -q .` and
`git reset --hard`.

The loop runs its configured commands, such as `test_command`, in `cmd.exe` on
Windows, so write them for `cmd.exe`, or run a script with Git's bash. A time
limit ends everything a command started, not `cmd.exe` alone. Its sessions run
in psmux, where it's installed, in place of tmux, as
[`skills/loop-control/`](skills/loop-control/SKILL.md) says.

What doesn't run on Windows, and what happens instead:

| Feature | On Windows |
|---|---|
| `sandbox_commands` | Commands run without a sandbox: `sandbox-exec` is macOS's |
| `network_allow` | The loop logs an `ERROR` and takes no issue |
| A caller project | Refused: it runs only in `sandbox-exec` |
| `github_token_command` | Refused: git can't be handed the token through a pipe there |
| The app evaluator | Not supported; it runs on macOS and Linux |
| The context connector | Its server needs `/bin/sh` (#1064) |
| The factory-dashboard mod | Starts its script as `python3` (#1070) |

The whole test suite runs on Windows in CI as the `suite on windows` job, and a
pull request can't merge while it fails. A test that needs what Windows lacks
skips there, with a reason naming it: a stand-in for a program started by name
(the tests build no `.exe`), `sandbox-exec`, POSIX signals and process groups,
`time.tzset`, or tmux. [`scripts/windows_suite.py`](scripts/windows_suite.py) runs it the same way
on your own Windows machine.

## How much of it is code

Less than the rest. The agents are the tool's own agents, defined in
Markdown, and the skills are Markdown. The code is standard-library Python or
shell, all with tests: the gate, the git hook, the setup check, the Claude
Code hooks, and the scripts in [`scripts/`](scripts/), of which the loop and `factories.py`
are the largest.

You'd write SDK code when a loop has to run without a person: in CI, on a
schedule, or across many tickets at once. Even then, the harness files stay
the same. The runner reads [`AGENTS.md`](AGENTS.md), the skills and the gates exactly as you
do.

## One factory, many teams

One harness carries the rules every team shares. Each project under
[`projects/`](projects/) adds its own `AGENTS.md` for what's specific to it, and can only
add rules, never loosen them. A risky project (one that writes to a
production system) tightens its own rules and gates. A read-only one needs
fewer. Same harness, same skills, different strictness per project.

One person owns the factory and merges changes to it. Everyone else pulls.
That's what keeps ten developers' agents behaving like one team instead of ten
people's personal setups.

### Strictness follows risk

The same harness runs a read-only report and a service that writes to
production. What changes is how much each project's own `AGENTS.md`, gates
and branch protection ask for:

| | Reads only | Writes to something people use |
|---|---|---|
| Connectors | Read tools are fine | Every write asks first. The guard asks for any connector call not named as a plain read |
| Gates | The harness's own | Plus the project's, in its hook and its CI, required before merge |
| Agents working alone | Fine on a ready ticket | Never against production. Staging only, with that permission written in [`AGENTS.md`](AGENTS.md) |
| Merging | Anyone the owner trusts | The project's owner, after `review-pr` |
| Deploying | Nothing to deploy | A human yes for each production deploy. [`steering/deploying.md`](steering/deploying.md) has the rest |

Start a new project on the right-hand column and loosen it once you've seen
what it does. Going the other way, you learn the risk from an incident.

### How the harness changes

Someone's agent gets something wrong. They say "learn from that", and
[`skills/learn/`](skills/learn/) drafts the rule in the file that governs it. That goes to the
owner as a pull request with a [`CHANGELOG.md`](CHANGELOG.md) entry. Once it's merged,
everyone's `/whats-new` shows it and says what to do to take it.

The sprint report catches what nobody said out loud: a skill nobody uses, an
ask that always gets a yes, a step everyone does by hand. Each person's log
stays on their own machine, holding names and counts, never prompts or code.
Only the report they've read reaches the owner, and they send it themselves:
it's gitignored in [`reports/usage/`](reports/usage/), never committed.

Where the owner runs a usage store, the numbers can go there too, so the team's
are read in one place. [`scripts/send_usage.py`](scripts/send_usage.py) sends
the bundle [`scripts/export.py`](scripts/export.py) wrote, once its sender has
read it, and only what the shape in
[`scripts/usage_shape.py`](scripts/usage_shape.py) names. Nothing leaves a
machine until its `.sanvio/export.json` says `"send": true`, and only a person
can set that, since the guard keeps agents out of that file. A machine nobody
watches sends its general numbers and a heartbeat on its own, never more.
Detailed mode adds the shell commands agents ran, scrubbed before they're
written down, and each person turns it on for themselves for 14 days; only the
owner reads those. [`examples/usage-store/`](examples/usage-store/) is a store
you run yourself, on one machine or in your own cloud account, with a Grafana
dashboard answering seven questions and alerts for a silent machine, a stopped loop or a run near
its budget. With no store named in `.sanvio/export.json`, nothing is sent.

Nobody edits a shared rule in their own copy. A local edit is a quiet fork,
and the next update collides with it. A rule only one project needs goes in
that project's `AGENTS.md`.

### Where a change lives

A change reaches the people who load the file it's written in, and nobody else:

| Where it's written | Who gets it | What belongs there |
|---|---|---|
| This repo: [`skills/`](skills/), [`steering/`](steering/), [`AGENTS.md`](AGENTS.md), [`.claude/settings.json`](.claude/settings.json) | Everyone, once it's merged and they pull | Anything the team relies on |
| A project's `AGENTS.md`, in that project's own repo under [`projects/`](projects/) | Anyone working in that project, once it's merged there | What only that project needs |
| `.claude/settings.local.json` in your clone | You, in this clone. Git ignores it | Your own permissions and preferences here |
| Your own `~/.claude/CLAUDE.md`, `~/.claude/settings.json` and `~/.claude/skills/` | You, in every repo on your machine | Personal habits nobody else depends on |

The quick test: if `git status` in the repo it belongs to doesn't show the
change, your team won't get it. Something that lives only in `~/.claude/` works for you and for
nobody you work with, and nothing tells you so. If the team needs it, it goes
in one of the first two rows, through a pull request with a
[`CHANGELOG.md`](CHANGELOG.md) entry.

**Don't keep a copy in both.** A skill in `~/.claude/skills/` with the same name
as one in [`skills/`](skills/) wins in Claude Code, so your agent runs your copy and
everyone else runs the harness's: one name, two different skills.
`python3 scripts/check_setup.py` warns when that happens. Settings go the other
way: where this repo's [`.claude/settings.json`](.claude/settings.json) or your `settings.local.json` sets
something, it wins over your `~/.claude/settings.json`. Your `~/.claude/CLAUDE.md`
and this repo's [`CLAUDE.md`](CLAUDE.md) both load, so a rule in yours applies to you alone.

### Who owns what

- **The factory's owner**: steering, skills, gates, hooks and the release log.
  Merges every change to them.
- **Each project's lead**: that project's `AGENTS.md`, its gates and its CI.
- **Whoever runs production**: the release step, meaning
  [`steering/deploying.md`](steering/deploying.md) and the deploy workflow.

To make that hold rather than just be written down, add a
`.github/CODEOWNERS` naming the owner for [`steering/`](steering/), [`skills/`](skills/), [`gates/`](gates/),
[`.githooks/`](.githooks/) and [`.github/`](.github/), and turn on "require review from code owners" in
branch protection. A code owner can't approve their own pull request, so this
needs at least two people.
