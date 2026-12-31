# How to work in this repo

This is Sanvio Factory. Its harness is what you work inside: the rules, skills,
gates and agents. You do the work. A human reviews it, and a human sends,
merges or pays. The factory never merges unless its owner turns on
`auto_merge` in `loop.json`, and you never turn it on for them.

## Steering

Standing guidance, one file per topic, in [`steering/`](steering/). These three apply to
every session. Claude Code loads them through the lines below and Kiro through
[`.kiro/steering/`](.kiro/steering/). In any other tool, read them before you start:

@steering/operating.md
@steering/response-style.md
@steering/data-and-tools.md

Read these when their moment comes:

| File | Read when |
|---|---|
| [`steering/writing.md`](steering/writing.md) | Writing anything a person outside the company will read, or a README or doc that explains how something is set up |
| [`steering/project-setup.md`](steering/project-setup.md) | Starting a new repo or project |
| [`steering/building-and-testing.md`](steering/building-and-testing.md) | Writing or changing code, or writing tests for it |
| [`steering/deploying.md`](steering/deploying.md) | Setting up infrastructure, deploying, or changing anything people use |
| [`steering/model-selection.md`](steering/model-selection.md) | Deciding which model runs what, or handing work to a subagent |
| [`steering/gates.md`](steering/gates.md) | Adding, moving or strengthening a check, or deciding whether a rule needs one |
| [`steering/tickets.md`](steering/tickets.md) | Writing an issue, putting one on the loop, commenting on one, or closing one |
| [`steering/api-security.md`](steering/api-security.md) | Writing or reviewing an API handler, raising a project's `security_level`, or setting up a project that exposes an API |
| [`steering/compliance.md`](steering/compliance.md) | Writing or reviewing a change that stores or moves personal data, adds or changes access or logging, adds a dependency or outside service, changes deployment or infrastructure, widens what an agent does unattended, lets outside text reach a prompt, changes who merges or decides, or changes the model, the provider or an agent's instructions |
| [`steering/incidents.md`](steering/incidents.md) | An agent or a person finds an exposure, or a change nobody asked for |
| [`steering/decisions.md`](steering/decisions.md) | Before a send, merge, deploy, delete or any other step a person decides, or asked what the agent can't decide alone |

Add your own the same way: one topic per file, and a row here saying when it
applies. Where a steering file and this file's rules disagree, this file wins,
and you say so. The tables here only point: where a row and the file it names
differ, the file wins.

## Who you work for

Before any company work, read `company/COMPANY.md` and `company/DATA.md` if
they exist. The first says who the company is and what it won't do. The second
says where its data lives and how you reach it. Never invent a fact about the
company: if a section is empty or a file is missing, ask, or suggest
`/orientation`. Never quote them into another tracked file, and never commit
them anywhere but a private copy.

## Where you start

Sessions start at the harness root, the folder this file is in. Code repos are
cloned into [`projects/`](projects/) and worked on from here. If your working directory is
below the root, say so before any work: the harness's skills, agents and
guards didn't load, so the rules below are unenforced. Ask the person to
restart from the root. [`projects/README.md`](projects/README.md) has why.

A project's own `AGENTS.md` or `CLAUDE.md` adds to these rules for that
project. Where the two disagree, these rules win and you say so.

## Rules

- Every input comes from a named source: a file, a connector in
  `company/DATA.md`, or the person in this session. Never invent one. If you
  don't know something, ask. Don't guess, and don't fill it with something
  plausible.
- Leave no `{{placeholder}}`, `TODO` or `TBD` in finished work.
- Never send, email or publish anything. A connector that can send, edit,
  delete or share does so only when a human says yes to that one call.
- Never read, write or print a credential, a key or a `.env` file.
  [`steering/data-and-tools.md`](steering/data-and-tools.md) has the detail.
- Before a step listed in [`steering/decisions.md`](steering/decisions.md), stop and name who decides it.

## Skills

Skills are procedures. When a request matches one, read it and follow its
steps in order.

| Skill | Use when |
|---|---|
| [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md) | Asked to review a pull request, a branch or a diff, or whether a change is ready to merge |
| [`skills/respond-to-review/SKILL.md`](skills/respond-to-review/SKILL.md) | You opened a pull request and want its review comments answered: each judged with evidence, then changes, a push and replies, each only on its own yes |
| [`skills/review-tests/SKILL.md`](skills/review-tests/SKILL.md) | Asked whether tests are any good or would catch a regression, or after tests were written by an agent |
| [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md) | Asked to install, add, try or review a skill from outside this repo |
| [`skills/learn/SKILL.md`](skills/learn/SKILL.md) | The agent got something wrong and the person wants it to stick: "learn from that", "don't do that again", "make that a rule" |
| [`skills/retro/SKILL.md`](skills/retro/SKILL.md) | Asked for a retro, why something went wrong in a session, or which sessions the retro hook kept. The hook keeps nothing unless `SANVIO_RETRO=on` |
| [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md) | Putting an issue on the loop, starting or stopping [`scripts/loop.py`](scripts/loop.py), or asked what the loop did or why an issue is blocked |
| [`skills/dispatch/SKILL.md`](skills/dispatch/SKILL.md) | Handing an issue to another factory, such as another team's delivery system or a second copy of this factory, checking what it sent back, or sending it back for changes. It never merges |
| [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md) | Someone runs `/orientation`, is new here, asks how to use this, says "get me started", or wants it set up for their own job and their company's data |
| [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md) | At the end of a sprint, or asked for a factory report, a sprint follow-up, or what to add to the factory, or how many tokens conversations here or the loop used. Its daily run, for "how did yesterday go", recommends one change for the team to vote on in pulse, and drafts a change to a workflow whose runs keep needing the same correction, held for a yes, once `SANVIO_WORKFLOW_LEARNING` is on |
| [`skills/work-report/SKILL.md`](skills/work-report/SKILL.md) | Asked for a work report, what got done or shipped over a period, which milestones were met, or a report on the team's work for a lead |
| [`skills/factory-eval/SKILL.md`](skills/factory-eval/SKILL.md) | Asked to eval the factory, run the evals, check whether a change made the factory better or worse, compare two runs, or whether the review agents still catch things. It asks before anything spends tokens or creates a repo |
| [`skills/whats-new/SKILL.md`](skills/whats-new/SKILL.md) | Asked what's new, what changed, or whether this copy is up to date with its remote |
| [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md) | Asked to "check the starter", "starter updates", "what's new in the starter", "what has the starter added", "should we take the starter's changes", or "check for Sanvio Factory updates". It asks what you want to bring over, one question at a time |
| [`skills/standup/SKILL.md`](skills/standup/SKILL.md) | Asked for a standup or a morning check, or what's on them today: reviews waiting, issues assigned, what the loop finished or blocked, today's meetings, and the workflow changes and runs waiting for their answer |
| [`skills/inbox/SKILL.md`](skills/inbox/SKILL.md) | Asked to check their email or inbox: what needs a reply, what's waiting on someone, what matters today |
| [`skills/pulse/SKILL.md`](skills/pulse/SKILL.md) | Someone runs `/pulse`, says "pulse", or asks to see or answer the team's daily question, or how the team answered yesterday, or to summarise a period's answers for leadership |
| [`skills/check-workflow/SKILL.md`](skills/check-workflow/SKILL.md) | Asked to check a workflow, or whether one in [`workflows/`](workflows/) meets the contract, or after building one |
| [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md) | Asked to understand, map or blueprint a piece of work before building a workflow for it, or to interview the person who does it. It writes `blueprints/<name>.md` and ends in build, write the standard first, or not a fit |
| [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md) | A blueprint ends in `build` and its standard is written, or asked to build a workflow from one. It writes `workflows/<name>/` and is done only when [`scripts/check_workflow.py`](scripts/check_workflow.py) prints `PASS` |
| [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md) | Asked to run a workflow by name, in chat, through the loop or on a schedule. It runs [`scripts/workflows.py`](scripts/workflows.py) first, stops at the approval lines, never sends, and records each run in a local record for [`scripts/workflow_runs.py`](scripts/workflow_runs.py) |
| [`skills/create-ticket/SKILL.md`](skills/create-ticket/SKILL.md) | Asked to write, file or split an issue. One meant for the loop also needs what [`steering/tickets.md`](steering/tickets.md) asks, then `loop-control` puts it on |
| [`skills/review-ticket/SKILL.md`](skills/review-ticket/SKILL.md) | Asked to grade an issue, whether it's ready, or whether an agent can pick it up. Reports only |
| [`skills/create-spec/SKILL.md`](skills/create-spec/SKILL.md) | Asked to spec a feature. It writes a draft `docs/specs/<NNN>-<name>/SPEC.md` and stops |
| [`skills/recover-spec/SKILL.md`](skills/recover-spec/SKILL.md) | Code already runs with no written spec, or asked to work backwards from the code to a spec. It reads only, grades every statement, and returns the undecided ones as questions for the owner |
| [`skills/plan-spec/SKILL.md`](skills/plan-spec/SKILL.md) | A spec is `ready` and needs its `PLAN.md` and `TASKS.md`. It changes no code |
| [`skills/implement-spec/SKILL.md`](skills/implement-spec/SKILL.md) | Asked to build a planned spec, or continue one, a task at a time |
| [`skills/review-spec/SKILL.md`](skills/review-spec/SKILL.md) | A spec's tasks are done and it needs an independent review before anyone marks it complete |
| [`skills/test-first/SKILL.md`](skills/test-first/SKILL.md) | Writing or changing code that a test can cover: the failing test comes first |
| [`skills/verify-done/SKILL.md`](skills/verify-done/SKILL.md) | About to say work is done, fixed, passing or ready. Run the command that proves it first |
| [`skills/run-gates/SKILL.md`](skills/run-gates/SKILL.md) | Asked whether a repo passes its gates before a merge, a deploy or a phase change, where it has a `.gates.yaml` |
| [`skills/repo-audit/SKILL.md`](skills/repo-audit/SKILL.md) | Asked to audit a repo, or whether it has what its phase needs: secrets, hooks, tests, linting, dependencies, CI, supply chain and docs. It reports and advises; a repo's own commands run only on a yes, and `--fix` writes only when asked |
| [`skills/workflow-updates/SKILL.md`](skills/workflow-updates/SKILL.md) | Asked to update a workflow, or whether one has changed in the repo it was installed from. It reads only the `source` its `workflow.json` records, copies only files unchanged here, on one yes per workflow, and never runs anything from the clone |

The last eleven rows come from [Stelliad](https://github.com/Stelliad/stelliad-skills) (MIT), copied in at a
pinned commit and bound to this factory: specs in [`docs/specs/`](docs/specs/), the Ready
label `loop-ready`. Each `SKILL.md` names its source commit, and each folder
keeps Stelliad's licence. The Stelliad plugin stays switched on in
[`.claude/settings.json`](.claude/settings.json) for its other skills, so the same names also exist
as `stelliad:<name>`. Use the copies here.

## Done means the gate passes

Work that has a gate is done when its gate passes. Each job's skill names its
gate and the command that runs it. Run it and show the output. Never say work
is done, ready or finished while its gate fails, and never edit a gate to make
work pass.

The gates also run in [`.githooks/pre-commit`](.githooks/pre-commit), along with a check for secrets.
If a commit is blocked, fix what it names. Never commit with `--no-verify`.

In Claude Code, [`.claude/hooks/guard.py`](.claude/hooks/guard.py) also runs before every tool call: it
refuses credential files and asks the human before any connector changes
something. An OpenCode session gets the same rules through
[`.claude/hooks/opencode_session.py`](.claude/hooks/opencode_session.py). A Kiro build the loop starts gets the same rules through
[`.claude/hooks/kiro_guard.py`](.claude/hooks/kiro_guard.py), an OpenCode build through
[`.claude/hooks/opencode_guard.py`](.claude/hooks/opencode_guard.py), a Copilot build through
[`.claude/hooks/copilot_guard.py`](.claude/hooks/copilot_guard.py), and a Goose build through
[`.claude/hooks/goose_guard.py`](.claude/hooks/goose_guard.py). If it refuses, don't look for another way to do the same thing. Say
what you needed and ask.

## Changing the factory

A noticeable change (something new, something that works differently,
something that moved, or anything someone has to act on) adds an entry at the
top of [`CHANGELOG.md`](CHANGELOG.md) in the same change. Its header has what counts and the
shape of an entry. That's how the next person finds out with "what's new".

That entry, and a row in a folder's README for a file the change adds to that
folder, are part of every change. A ticket's Scope never excludes them and
never names them: **Out** can't rule them out, and naming
[`CHANGELOG.md`](CHANGELOG.md) under **In** would hold the ticket behind every running issue, since
every issue touches it.

## Agents

After the gate passes, hand the work to a reviewer before a human sees it.

| Agent | Does | Use when |
|---|---|---|
| [`agents/reviewer.md`](agents/reviewer.md) | Reads finished work as the person who receives it would and reports what's unclear or over-promised, using the job's brief if it has one. Never edits | Any finished work, before it's sent or merged |
| [`agents/security-reviewer.md`](agents/security-reviewer.md) | Reads code the way an attacker would and reports what could be exploited, each finding with its attack path, and a READY or NOT-READY verdict. Read-only; its shell runs dependency audits and a redacted secret scan, nothing else | Asked for a security review, or a change touches auth, input handling, secrets, infrastructure or dependencies |
| [`agents/ceo.md`](agents/ceo.md) | Reads finished work from the chief executive's seat and reports what it commits the company to that nobody decided, what it costs, and anything the company says it won't do. Never edits | Work that commits money, time or people, or changes what the company is for |
| [`agents/cto.md`](agents/cto.md) | Reads finished work from the chief technology officer's seat and reports what won't hold, what can't be run or undone, and technical claims it doesn't show. Sends vulnerabilities to `security-reviewer`. Never edits | Work that adds a design, a dependency or a technical claim |
| [`agents/cmo.md`](agents/cmo.md) | Reads finished work from the chief marketing officer's seat and reports claims a customer could check and find wrong, and anything at odds with how the company presents itself. Never edits | Work a customer or the public will read |
| [`agents/gc.md`](agents/gc.md) | Reads finished work from the general counsel's seat for licences, promises, other parties' names or content, and personal data, and ends with the findings that need a lawyer. Not a lawyer, not legal advice. Never edits | Work that makes a promise, uses someone else's code or content, or handles personal data |

In Claude Code they run as the `reviewer`, `security-reviewer`, `ceo`, `cto`,
`cmo` and `gc` subagents.
In other tools, run each as a separate session with its file as its
instructions.

[`scripts/eval_agents.py`](scripts/eval_agents.py) runs a review agent on known examples and says which defects it still
catches. Run it after changing an agent's file, a job's brief or the model. It starts real
sessions, so it isn't part of the gate; [`examples/proposal/evals/`](examples/proposal/evals/) has the reviewer's cases, [`examples/typescript/evals/`](examples/typescript/evals/) the security reviewer's, and [`examples/ci/evals/`](examples/ci/evals/) the review-pr skill's.

[`scripts/eval_factory.py`](scripts/eval_factory.py) runs a whole factory through a suite of jobs and prints a scorecard, and `compare` shows what a factory change did. It creates a private repo and spends model tokens, so only start a run when a person asks. [`examples/eval-suite/`](examples/eval-suite/) shows a suite's format. A private suite's `key/` never goes in this repo, or anywhere an agent working on the run can read.

## Examples

[`examples/`](examples/) holds worked jobs to read and copy. Before working in one, read its
`README.md`: it carries that job's rules, and they apply on top of these.

| Example | Shows |
|---|---|
| [`examples/proposal/`](examples/proposal/) | Drafting a client proposal: inputs, rules, a skill (`skills/draft-proposal/SKILL.md` inside it), a gate, the hook block and a review brief. Also when asked whether a proposal is ready to send or can enter Shape or Build: its README's *Ready to send, and ready for Build* |
| [`examples/typescript/`](examples/typescript/) | A TypeScript project tested with Node alone: `node --test` runs the `.ts` tests with no build step, `tsc` checks the types, and its README gives the loop's `test_command`. Read it when starting a TypeScript project or putting one on the loop |
| [`examples/context-connector/`](examples/context-connector/) | Connecting an agent to where a company keeps what its words mean (a data catalog, a glossary, a context graph) over MCP, with lookup tools only, so it reads definitions and never data. Read it when a ticket uses a business term the code doesn't define, or before adding a catalog's MCP server |
| [`examples/azure-devops/`](examples/azure-devops/) | Connecting a session to Azure DevOps through Microsoft's MCP server, pinned, signed in with `az login`, so the agent reads work items, pull requests, repository files and wiki pages itself. The guard holds the server to its lookup tools and to the projects `company/DATA.md` clears. Read it when someone works in Azure DevOps and wants the agent to read it, or before adding an Azure DevOps MCP server |
| [`examples/mods/harness-lens/`](examples/mods/harness-lens/) | A Claude Code mod that shows which layer just acted, above the prompt. On by default from [`.claude/settings.json`](.claude/settings.json); `/lens` lists the session |
| [`examples/mods/factory-floor/`](examples/mods/factory-floor/) | A Claude Code mod: `/factory-floor` opens a pane showing [`scripts/loop.py`](scripts/loop.py)'s loops, the factory's and each project's, as a List view (the queue, each issue's step and round, its tokens and estimated cost, and its pull request, and on a Mac a read-only window on the loop's tmux session) or a Crew view (a lane for each issue being worked on, with a figure working at its step), or a Workflows view (each workflow in [`workflows/`](workflows/): name, status, owner, runs, description). On by default. Until a later release, the two loop mods it replaced keep their commands as aliases that open it in the List or the Crew view; its README names them |
| [`examples/mods/github-status/`](examples/mods/github-status/) | A Claude Code mod that shows the repo's running actions, open pull requests and open issues above the prompt, read through `gh`. On by default; it writes `.sanvio/project/`, `/github` reads now, and `/project` puts one project in focus for the session |
| [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/) | A Claude Code mod: `/factory-dashboard` opens a pane with what's waiting on you, the loop's spend, throughput and rework, the saved evals and whether they're stale, Claude Code's tokens and the harness's activity, from [`scripts/dashboard_data.py`](scripts/dashboard_data.py), with a bar chart a day for the loop's spend and Claude Code's tokens, over 7, 14 or 30 days. On by default; it spends no model tokens, calls `gh` on each read and writes only the script's caches |
