# Tickets: what goes in one, and how one ends

Read this when you write an issue, put one on the loop, or close one.
[`.github/ISSUE_TEMPLATE/loop-task.md`](../.github/ISSUE_TEMPLATE/loop-task.md) is the shape; this file is why.

## What goes in

A ticket says what has to be true and how anyone can tell. It doesn't say how
to write the code: the rules in [`AGENTS.md`](../AGENTS.md) and the steering already do.

The sections are Stelliad's Ticket Authoring Standard, so [`create-ticket`](../skills/create-ticket/SKILL.md)
writes this shape and [`review-ticket`](../skills/review-ticket/SKILL.md) grades it. Its checker blocks on
a missing required section, whatever else the ticket gets right.

| Section | Holds | Fails when |
|---|---|---|
| **Objective** | The outcome when it's done, in one or two sentences. At least 8 words | It describes a task or a feeling ("make the gate better") rather than a result |
| **Why** | The reason, legible to someone who wasn't there. At least 12 words | It leans on a conversation the reader didn't have |
| **Acceptance Criteria** | Flat `- [ ]` items, one observable outcome each, in order, failure behaviour included | Nobody could check one. "Works well" is not a check |
| **Scope** | **In:** what it changes, with the exact files in backticks, such as `src/app/main.py`, and folders as `dir/` or `a/b`. A bare folder name with no slash doesn't count. The loop holds a ticket that names a path a running issue named. **Out:** what it leaves alone. The [`CHANGELOG.md`](../CHANGELOG.md) entry and a folder README's row for a new file are always in scope, so neither half names them ([`AGENTS.md`](../AGENTS.md), *Changing the factory*) | The Out half is missing |
| **Risk** | Low, Medium, High or Critical, with a reason for the top two | It's missing |
| Verification, Context, Dependencies, References | Only when they carry something: a command the tests can't express, a past decision, `Depends on #N`, files to start from, a `Spec: docs/specs/<name>` line naming the spec it builds | They're there as `N/A`, or References turns into instructions for writing the code |

The standard also allows Requirements, Constraints, Assumptions and Human
Approval, on the same terms, and `create-ticket` writes them when they
apply. The title starts with a verb and names the outcome: "Make `--issue N`
exit when the issue is done", not "Loop bug".

**A `## Metric` section** asks the loop to improve one number instead of
building the ticket. It names one metric declared in `loop.json`, in backticks
(the first backticked text counts), and never a command:
[`HOW-IT-WORKS.md`](../HOW-IT-WORKS.md) (*Metric mode*) has how to declare one.
The loop blocks an undeclared name, and builds an issue without the section as
usual. In a metric ticket, the backticked paths under **Out:** are protected: a
try that changes one is undone, so name what must not move. A bare folder name
doesn't count, so write `bench/`, not `bench`. **In:** tells the agent what to
change, but only the protected paths are enforced.

Write a criterion as behaviour you can observe, and let the test prove it:
"`run --issue 12` returns once #12 has a pull request, proved by a new test in
[`tests/test_loop.py`](../tests/test_loop.py)", not "add `test_issue_exits`".

**Check a claim about a tool before a ticket rests on it.** Where Context or
Requirements says how a tool or runtime behaves (what a test runner passes
through, what a command prints, what an API allows), run it first and say in
the ticket how you checked. The loop builds on the claim with nobody watching,
and finds out it's wrong only after the rounds it took.
Learned 2026-10-28: #279 said a mod test could print, and under
`claude plugin test` its output never reached the caller. The loop spent its
whole token budget finding out.

**A ticket that touches an endpoint**, in a project whose `security_level` is
`guided` or higher ([`api-security.md`](api-security.md)), names the declaration each route takes
in Scope (`public(reason)`, or `role(...)` with `owns` where the route names a
user's resource), and states the wrong-user check as behaviour in Acceptance
Criteria: "a request with another user's token is refused with 403", and "a
request with no token is refused with 401" for any non-public route. A ticket
that removes a feature lists the routes, tables, secrets and permissions it
leaves behind, and removes them in the same change.

**A ticket that touches personal data, access, logging, a dependency or
deployment, or that widens what an agent does unattended, lets outside text
reach a prompt, changes who merges or decides, or changes the model, the
provider or an agent's instructions**, one of the kinds in [`compliance.md`](compliance.md),
names the SP 800-53 control families that kind lists in its Context, so the
builder and the security reviewer start from the same question. For one of
the last four kinds, it also names the OWASP risk by its name and the AI RMF
and ISO 42001 references that kind's row lists.

**One change per ticket.** If the acceptance criteria hold two unrelated
outcomes, it's two tickets. If it can't fit one pull request, split it so each
part can be tested on its own.

**One type label.** Every issue carries exactly one of `bug`, `enhancement`,
`documentation` or `chore` (maintenance: dependencies, tooling, tidying). A
pull request takes its type from its own label, or else from the issue it
closes, and [`skills/work-report/`](../skills/work-report/) counts work by it. GitHub creates the
first three with a new repo; `gh label create chore --description
"Maintenance: dependencies, tooling, tidying"` adds the fourth. A `concern`
issue, from the *Raise a concern* template, takes no type label until someone
turns it into work, and that work gets its own issue with its own type label.

`create-ticket` also suggests priority and risk labels. Beyond the
type and the loop's labels Sanvio Factory ships none, so it says when one is
missing, and that's fine to leave.

## Tickets from a spec

Asked to "create tickets for this spec":

- **Check it's ready to split.** The spec's status is `ready`, it has a
  `TASKS.md`, both are on the project's `base`, or the loop can't read them, and
  `PLAN.md` has no question still waiting on a person. If not, say what's
  missing.
- **One ticket when a person could review the whole spec as one pull request,
  otherwise one per phase of `TASKS.md`.** Say which you chose and why. Never one
  per requirement, and never one per task just because it's a task.
- **Check each ticket can merge alone, in order, and leave the repo working.**
  Phases are written as a checklist, so they may not. Look at what the tasks
  change, not only their "Depends on" lines. Reorder, join or split phases where
  they need it, such as a step only a person can do. If a single task ties two
  together, propose splitting it in `TASKS.md`. Say what you changed with the
  drafts.
- **Each ticket stands on its own.** It has every section above, names its tasks
  (T001 to T003), and links the spec: a `Spec: docs/specs/<name>` line and the
  IDs it meets, never their text. A phase that meets no `AC-` names its other
  IDs. Its last criterion is that its pull request ticks those tasks in
  `TASKS.md`, the only place they're ticked.
- **More than one ticket gets a parent:** a parent issue with each ticket
  attached as a sub-issue, or an Epic in Jira. It holds the objective and a link
  to the spec, and never gets the ready label. It closes when `review-spec`
  passes and a person marks the spec complete.
- **Link what each one needs:** `Depends on #N`, or an "is blocked by" link in
  Jira. Two that don't need each other aren't linked.
- **Put them where the loop looks:** the tracker the project's entry in
  `loop.json` names, or GitHub issues when it names none. This repo's own specs
  go to its own GitHub issues. If a project isn't in `loop.json` and nobody
  said, ask.
- **Show every draft and where it will go first.** Create them on a yes. The
  ready label is a separate yes.

## Ready for the loop

Label an issue `loop-ready` only when all of these hold. The `loop-control`
skill checks them and asks before it labels.

- Someone has read the whole issue, comments included. A ticket is an
  instruction to an agent, and the loop acts on it with nobody watching.
- At least one acceptance criterion is a test that fails now and passes
  after, which the loop's `test_command` runs. If the proof is something
  else, the loop can't see it, and the reviewer only reads.
- A file the build agent can't make itself comes from `generate_command`,
  which the loop runs after each build, committing what it writes. The ticket
  says the file changes, not that the agent runs the command. A project sets
  the key in its own `loop.json`; [`HOW-IT-WORKS.md`](../HOW-IT-WORKS.md) has it.
- `review-ticket` says READY. Stelliad's own copy calls the Ready label
  `agent-ready`; the one in [`skills/`](../skills/) uses `loop-ready`, applied
  through `loop-control`.
- Any new package it needs is already on `base`, or named on a `Depends on #N`
  line, unless this loop's `agent` is allowed to install. The build agent
  can't install one by default; [`HOW-IT-WORKS.md`](../HOW-IT-WORKS.md) (*The build agent doesn't
  install packages*) has how to add it first.
- Nothing outside the repo: no deploy, no message, no credentials, nothing the
  guard would refuse.
- Risk is Low or Medium, and there's no Human Approval section. The loop runs
  with nobody watching, so nothing in a ticket can make it stop and ask. A
  High-risk issue may go on when the person who owns the work says yes to that
  issue by number, knowing it's High; its pull request then gets their own
  review before it merges. Critical never does, nor anything with a Human
  Approval section.
  Ruled 2026-12-14: High-risk issues were already going on the loop by hand,
  and the rule said they couldn't.
- Its dependencies can be left to the loop. It waits until each `Depends on
  #N` line's issues, and each issue GitHub lists as blocking it, are closed
  as completed, and each pull request the line names is merged into `base`, so
  `loop-ready` can go on a dependent issue straight away. Write another
  repo's issue or pull request as `owner/repo#N`: the loop reads it there, and
  it counts once a merged change closed it, or once it merged. One closed as
  not planned, a pull request closed without merging or merged into another
  branch, a number that's neither an issue nor a pull request, a repo the
  loop's token can't read, or a cycle blocks it with a comment. The loop
  doesn't read priority: of the issues with nothing left to wait for, it takes
  the lowest-numbered.
- It isn't assigned to someone else.
- It carries exactly one type label: `bug`, `enhancement`, `documentation` or
  `chore`.

**On Azure Boards,** for a project on Azure Repos, a work item is the
ticket. Everything above holds, with these differences:

- The loop reads the **Description** field alone. A process whose work items
  have a separate *Acceptance Criteria* field, such as Agile's, needs the
  criteria in the Description too, or the loop never sees them.
- Text from Azure Boards' editor is read as Markdown, so headings, lists and
  code come through. A Description holding text its page doesn't show, an
  HTML comment or text hidden by its formatting, is blocked, not built: put
  what it asks where it shows.
- Labels are tags. `loop-ready` and the type go in the Tags field.
- Dependencies are `Depends on #N` lines and the work item's Predecessor
  links, where `#N` is a work item's id.

## While it's worked

The loop comments on the issue twice at most, so the issue tells the story
without the machine that ran it:

- **A pull request opened:** the link, how many rounds it took, and that the
  tests and review passed.
- **Blocked:** why, the round count, and that the plan, test output and review
  are in `.loop/issue-N/` on the machine that ran it.

A person commenting adds what changed: a decision, a narrowed scope, an
answer to a question the review raised. A comment that changes the
acceptance criteria changes the ticket, so edit the description too. The loop reads the
description, not the comments.

## How it ends

- **Done:** the pull request that does it says `Closes #N`, and merging it
  closes the issue. The loop writes that line itself. A pull request a person
  opens writes it too. GitHub only acts on it when the pull request merges
  into the repo's default branch; one that lands somewhere else first leaves
  the issue for a person to close.
  On Azure Repos the pull request is linked to the work item instead, and
  whoever completes it chooses whether that completes the work item too.
- **Blocked:** stays open with `loop:blocked`. Fix the ticket (usually the
  acceptance criteria), take `loop:blocked` off, put `loop-ready` back. The loop picks
  up where it left off, on its old `loop/issue-N` branch. For a clean start,
  delete that branch and its checkout under `~/.sanvio-loop/` first. A metric
  issue never picks up where it left off: if its branch has an open pull request
  or commits, close the pull request, remove the checkout and delete the branch
  before you put it back.
- **Not doing it:** close it as not planned, with one line saying why.

Never close an issue whose acceptance criteria haven't been checked.
