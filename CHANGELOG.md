# What's new

Newest first. Each entry has a dated heading with a short name that never
changes, what it adds, the files it touched, and **Do:** what you need to do to
take it. Ask the agent "what's new" and [`skills/whats-new/`](skills/whats-new/) reads this, and your
remote's copy, and tells you what you don't have yet.

Changing your own factory? Any noticeable change gets an entry at the top, in
the same change, not later. Then "what's new" works for your team too.
Noticeable means:

- **Something new:** a skill, a steering file, a gate, a hook, an agent, a
  check, a folder people are meant to use
- **Something that works differently:** a skill or gate that now does more,
  less or something else, a rule that got stricter or looser
- **Something that moved:** a file renamed or relocated, so old paths break
- **Anything with a Do:** if someone has to run a command or edit a file to
  take it, it needs an entry whatever its size

Typo fixes, rewording, tests on their own and tidying inside a file don't. The
test: would someone who copied the factory last week want to know, or need to
act? If you're unsure, write the entry.

One entry per change someone would name, not per commit: three files that add
one feature are one entry. The heading is `## YYYY-MM-DD: Name`, and the name
never changes once it's written, because copies are compared by it. Under it:
what it adds in a sentence or two, the files, and a **Do:** line ("nothing" is
fine).

One optional line in an entry, after its description and before `Files:`:
`**Needs:** 2026-11-11: The build agent's shell can run in Claude Code's sandbox; 2026-11-11: The loop's files and guard on Windows`
Each item is an earlier entry's heading without the `## `, exactly as written. `; ` separates items.

Write it when your change edits code an earlier entry added, so a copy without that entry would get a conflict or a change that doesn't work. Don't write it for "reads better after".
The test for the author: if your diff changes lines that an entry from the last 30 days added (`git blame` on the parent commit shows it), name that entry.

A second optional line, also after the description and before `Files:`:
`**Controls:** AC-5, prompt-injection`
Each item is the `id` of a control in [`controls.json`](controls.json) whose evidence the change edits, adds or removes, or whose status it changes. `, ` separates items.

Write it whenever the review-pr skill's `Controls touched:` line isn't `none`. The changelog test fails an id [`controls.json`](controls.json) doesn't have, and `python3 scripts/usage_report.py --review` lists each month's lines, so the register's changes can be read back without a diff.

**When a copy takes an entry, it keeps the entry's heading text in its own log**, in whatever format it uses.

## 2026-12-31: A metric run's pull request gets a security review

With `security_review` on, as it is by default, the loop now runs the security reviewer on a metric run's kept tries, once, after the code review and on the same diff. The pull request has a **Security review** section with its verdict and findings, one short line each. The full report stays in `.loop/issue-N/security.md`. A Critical or High finding undoes nothing and still opens the pull request, which `auto_merge` never merges, so a person reads the findings first. A security review that doesn't finish runs once more, unless it timed out. If there's still no verdict, the pull request opens and says so.

It costs one more agent on each metric run that kept a try, or two when the first doesn't finish. It runs even when a budget ended the run, and with no token cap, so it can take the run further over `max_issue_tokens` or `max_issue_cost_usd`. Only `agent_timeout` stops it. An ordinary issue's security review works as before.

**Needs:** 2026-12-29: A metric run ends in one reviewed pull request that never auto-merges; 2026-12-29: The loop runs the security reviewer before each pull request; 2026-12-31: How to turn on metric mode and write a ticket for it

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-31: The guard and the rules in an OpenCode session

Start [OpenCode](https://opencode.ai) in your factory and it now works by the same rules as Claude Code. Before, it skipped the steering files, and nothing stopped a shell command such as `cat .env`. [`opencode.json`](opencode.json) loads the steering files, and a plugin puts every tool call to `guard.py` first. It asks you before a connector's tool runs or OpenCode's own settings change. If the plugin can't load, OpenCode asks before every call. The loop's OpenCode builds don't change.

**Needs:** 2026-12-11: OpenCode builds in the loop

Files: [`opencode.json`](opencode.json), [`.opencode/plugins/factory-guard/`](.opencode/plugins/factory-guard/), [`.claude/hooks/opencode_session.py`](.claude/hooks/opencode_session.py), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`steering/gates.md`](steering/gates.md), [`tests/test_opencode_session.py`](tests/test_opencode_session.py), [`tests/test_steering.py`](tests/test_steering.py).

**Do:** nothing, unless you use OpenCode. Then restart it (`opencode service restart`) and start it at the factory root. If you have your own [`opencode.json`](opencode.json) there, copy in the `instructions` and `permissions` lines.

## 2026-12-31: How to turn on metric mode and write a ticket for it

The docs now describe metric mode, where the loop improves one number instead of building a ticket. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) explains it and has rows for `metrics` and `max_tries`, [`README.md`](README.md) mentions it, and [`steering/tickets.md`](steering/tickets.md) covers the `## Metric` section and the Scope **Out:** paths a try can't change. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) also said a metric run opens no pull request. It opens one, with no security review from the loop.

**Needs:** 2026-12-29: A metric run ends in one reviewed pull request that never auto-merges; 2026-12-29: The loop runs the security reviewer before each pull request; 2026-12-29: The loop can work an issue that improves a metric; 2026-12-14: Narrow test_command before a first loop run; 2026-12-30: The factory floor shows a metric issue's try and best value

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`README.md`](README.md), [`steering/tickets.md`](steering/tickets.md), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing, unless you want to use metric mode. To declare a first metric, add it under `metrics` in `loop.json`, list in its `protect` whatever the number depends on, create the `loop-metric` label with `gh label create loop-metric --description "Opened by a metric run; a person merges it"`, then name the metric in backticks under `## Metric` in an issue.

## 2026-12-30: The factory floor shows a metric issue's try and best value

While the loop works an issue that improves a metric, factory-floor's List and Crew views show `try 3 of 30, best 8` in place of the round. The try is the one under way. Any other issue shows its round as before. The issue's row in `.loop/status.json` has a new `metric` object with the metric's `name`, its `base` and `best` values, and `tries`, `kept` and `max_tries`. It's written once the base is measured and again after each try, and `tries` counts only the finished ones.

`python3 scripts/dashboard_data.py --json` lists each metric issue's tries and best value under `metrics` in `loop_throughput`. Those issues no longer count in its `rounds` or `more_than_one_round`, since a try isn't rework, so the factory dashboard's "Took more than one round" leaves them out. The dashboard pane doesn't show the tries or the best value. `loop_history` still counts a metric run's tries as rounds.

**Needs:** 2026-12-29: The loop can work an issue that improves a metric; 2026-12-19: Workflow facets from a declared list

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), factory-floor's [`hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`hooks/crew-logic.ts`](examples/mods/factory-floor/hooks/crew-logic.ts), [`types/index.d.ts`](examples/mods/factory-floor/types/index.d.ts), [`README.md`](examples/mods/factory-floor/README.md), [`plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json) and its tests, [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), `CHANGELOG.md`.

**Do:** run `/plugin update factory-floor@sanvio-factory`, or restart Claude Code, to get version 0.14.0.

## 2026-12-30: A blocked issue's comment can't quote the security report

After the security review sent a round back, the next build was given its report, attack steps included. If that build then got blocked, the comment on the issue quoted the end of the build's reply, which could repeat them, on a public repo for anyone to read. The comment now leaves that reply out and says where it is, in `.loop/issue-N/agent.log`. A build that was given no security report has its reply quoted as before.

**Needs:** 2026-12-29: The loop runs the security reviewer before each pull request

Files: [`scripts/loop.py`](scripts/loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop.py`](tests/test_loop.py).

**Do:** nothing.

## 2026-12-30: The loop takes its Jira token through a pipe

The loop no longer takes `JIRA_API_TOKEN` from its environment, where another program running as you could read it. Pipe the token in, or type it when the loop asks, with `JIRA_EMAIL` set for that one command. A token in the environment is refused, with a line saying so. `check_setup.py` takes it the same way. Projects on GitHub or Azure Boards need no token and don't change.

**Needs:** 2026-12-29: The loop can take a project's issues from Jira

Files: [`scripts/jira.py`](scripts/jira.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/specs/014-jira-tracker/SPEC.md`](docs/specs/014-jira-tracker/SPEC.md), [`tests/test_jira.py`](tests/test_jira.py), [`tests/test_loop_jira.py`](tests/test_loop_jira.py).

**Do:** if a project's issues are in Jira, start its loop with the command in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), *On a project whose issues are in Jira*. The old one is refused. The factory's container gives its loops no input, so a Jira project can't run there. Otherwise nothing.

## 2026-12-29: A metric run ends in one reviewed pull request that never auto-merges

When a metric run reaches `max_tries`, a budget or the end of `--for` with at least one kept try, the reviewer now reads the kept tries' whole diff once, and the loop opens one pull request with a commit per kept try. Its description has the metric, the base, the best value and a table of every try, and the review's verdict and findings. A FIX undoes nothing, and neither does a reviewer that fails or times out: the pull request says there's no verdict. The review runs even when a budget ended the run, and it has no token cap, so it can take the run further over `max_issue_tokens`. Only `agent_timeout` stops it.

`auto_merge` never merges that pull request. It carries the label the new `metric_label` setting names, `loop-metric` by default, and a hidden line in its description that holds it even where the label couldn't be added. The review watcher now reads each pull request's labels and description just before it merges one, and holds any it can't read.

A run that kept no try opens nothing. It comments the table on the issue, takes the ready label off and ends as `no-gain`, a new state in `.loop/status.json` and `.loop/history.jsonl`. `run-one` exits 1 for it, even where a budget ended the run. `factory-floor` lists the issue under **Finished** as `no gain` and says so when it ends, the dashboard's data counts it as an outcome of its own, the usage heartbeat no longer takes it for the issue in progress, and the usage store's chart of runs without a pull request gives it a color. The `loop-control` skill reports it from `results.tsv` and the row's `note`, never from an earlier run's review, and `standup` lists it with what's on you. An issue someone closed during the run is left alone and ends as `skipped`, as any other is. A fault, such as an agent that can't run, still blocks the issue with any kept commits on the machine that ran it, and a `STOP` file works as before.

**Needs:** 2026-12-29: The loop can work an issue that improves a metric; 2026-12-29: The parts the loop will use to improve a metric; 2026-12-19: Workflow facets from a declared list; 2026-12-12: The loop's forge is a tracker and a code host; 2026-12-11: OpenCode builds in the loop; 2026-12-05: Every streaming Claude agent stops at the issue's token cap; 2026-12-05: Standup asks for your yes on a drafted workflow change, and only your command proposes or opens it; 2026-12-04: Factory health draws what each loop worked on, step by step; 2026-12-03: Run one named issue with run-one; 2026-11-29: Factory health, what each factory is doing and what's failing

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/hooks/logic.test.ts`](examples/mods/factory-floor/hooks/logic.test.ts), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json) (version 0.13.2), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-dashboard/hooks/sample.ts`](examples/mods/factory-dashboard/hooks/sample.ts), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/queries/health-failures-per-day.sql`](examples/usage-store/queries/health-failures-per-day.sql), [`examples/usage-store/grafana/dashboards/health.json`](examples/usage-store/grafana/dashboards/health.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_loop_host.py`](tests/test_loop_host.py), [`tests/test_send_usage.py`](tests/test_send_usage.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`tests/test_skills.py`](tests/test_skills.py), `CHANGELOG.md`.

**Do:** run `/plugin update factory-floor@sanvio-factory`, or restart Claude Code, to get version 0.13.2. If you use metrics, create the label in each repo the loop works them in: `gh label create loop-metric --description "Opened by a metric run; a person merges it"`. Without it the pull request is still held, and `loop.log` has an `ERROR` line saying the label wasn't added.

## 2026-12-29: Every guard refuses a metric try's writes to protected paths

In metric mode, the loop now names each path a try may not change on its agent's guard command, after a `--protect`. The Claude, Kiro, OpenCode, Copilot and Goose guards refuse a file tool's write to one, or to anything under it, before it happens. Links are resolved and letter case is ignored, so `Bench/` counts as `bench/`. Reading a protected path is still allowed. A shell command's write isn't refused by this rule: the loop undoes a try whose diff touches a protected path, as before. An issue without a metric is built as before.

**Needs:** 2026-12-29: The loop can work an issue that improves a metric

**Controls:** AC-5

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/hooks/kiro_guard.py`](.claude/hooks/kiro_guard.py), [`.claude/hooks/opencode_guard.py`](.claude/hooks/opencode_guard.py), [`.claude/hooks/copilot_guard.py`](.claude/hooks/copilot_guard.py), [`.claude/hooks/goose_guard.py`](.claude/hooks/goose_guard.py), [`scripts/loop.py`](scripts/loop.py), the guards' tests and [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-29: A file git ignores can't change a metric try's number

In metric mode, a try could write a file git ignores, or change an installed one, and raise its number with something that never reaches its commit. Now the loop copies what git doesn't track once setup has run, and puts it back after each measurement, before each try is measured and after each try. What setup installed, such as `node_modules/` or `.venv/`, stays, and a file that didn't change isn't touched. The copies are in `.loop/issue-N/ignored`, readable only by you, and are deleted when the run ends. They hold whatever setup wrote, a `.env` included. If the loop is killed partway, they stay until that issue's next metric run or until its folder is removed.

**Needs:** 2026-12-29: The loop can work an issue that improves a metric

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** make each metric's `command` build any ignored output it reads, such as a bundle in `dist/`. What `generate_command` or the tests left there is gone before the number is measured. If an ordinary build has already run in an issue's checkout, remove the checkout before you work the issue for a metric, or the files that build left count as setup's.

## 2026-12-29: The loop runs the security reviewer before each pull request

Once an issue's tests, review and any evaluator pass, the loop runs [`agents/security-reviewer.md`](agents/security-reviewer.md) on its diff, with the ticket, which often says who will call the code. A Critical or High finding goes back to the build for another round. Anything smaller is listed in the pull request, one short line each, and the full report stays in `.loop/issue-N/security.md`. A review that doesn't finish runs once more, then blocks the issue, so no pull request opens without one.

It's on by default and costs one more agent on each issue. It has no shell, so it runs no dependency audit. Metric mode doesn't run it. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) (*Whether the change is safe to merge*) has the detail.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`examples/mods/factory-dashboard/hooks/sample.ts`](examples/mods/factory-dashboard/hooks/sample.ts), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop.py`](tests/test_loop.py).

**Do:** restart a running loop to pick it up. To keep a loop as it was, set `"security_review": false` in the factory's `loop.json`, at the top level or in a project's entry.

## 2026-12-29: A large spec becomes one ticket per phase

Ask to "create tickets for this spec" and [`steering/tickets.md`](steering/tickets.md) now says how to split it: one ticket when the spec fits one pull request, otherwise one per phase, linked by what each one needs, under a parent. They go to the tracker the project's `loop.json` entry names, GitHub or Jira, and only after a person has seen the drafts. `create-ticket` and `review-ticket` said a spec gets one parent issue however big it is, and now say the same as the steering file.

**Needs:** 2026-12-29: The loop can take a project's issues from Jira

Files: [`steering/tickets.md`](steering/tickets.md), [`skills/create-ticket/SKILL.md`](skills/create-ticket/SKILL.md), [`skills/create-ticket/SPEC.md`](skills/create-ticket/SPEC.md), [`skills/review-ticket/SKILL.md`](skills/review-ticket/SKILL.md), [`skills/review-ticket/SPEC.md`](skills/review-ticket/SPEC.md), [`skills/review-ticket/STANDARD.md`](skills/review-ticket/STANDARD.md).

**Do:** nothing.

## 2026-12-29: The loop can take a project's issues from Jira

A project whose issues are in Jira Cloud, and whose code is on GitHub or Azure Repos, can run on the loop. Its entry in the factory's `loop.json` sets `"tracker": "jira"` with the site's cloud ID and the project's key. The loop takes the issues that carry the ready label, builds each one, and opens a pull request whose title starts with the issue's key. It changes its own two labels and comments, and never an issue's status. An issue waits until each one it's blocked by is done and its pull request is merged.

It needs an Atlassian API token in the loop's environment, and a [`company/DATA.md`](company/DATA.md) row that clears the Jira project. Anyone who can edit an issue in that Jira project can have code run where the loop runs, so read [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), *On a project whose issues are in Jira*, first. It has built one small issue on a live Jira site, with the code on GitHub. Azure Repos has only been tested against a fake, so try one small issue first.

Nothing changes for a project on GitHub or Azure Boards.

Files: [`scripts/jira.py`](scripts/jira.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/specs/014-jira-tracker/`](docs/specs/014-jira-tracker/), [`tests/test_jira.py`](tests/test_jira.py), [`tests/test_loop_jira.py`](tests/test_loop_jira.py), [`tests/fake_jira.py`](tests/fake_jira.py).

**Do:** nothing, unless a project's issues are in Jira. Then follow that section and run `python3 scripts/check_setup.py`.

## 2026-12-29: The loop can work an issue that improves a metric

An issue with a `## Metric` section naming a metric from `loop.json` now goes to metric mode. The loop measures the base three times and takes the median. Then it makes one small change at a time, up to `max_tries`, and keeps a change only when the tests pass and the number improves by more than `min_change`. Each kept try is a commit on `loop/issue-N`, and every other one is undone. So is a try that changes a path in the metric's `protect`, the measurement's own script, a path the ticket's Scope names under **Out:**, `company/` in the factory's own repo, or a lockfile unless `allow_lockfile_changes` is true. `.loop/issue-N/results.tsv` has a row for the base and each try, and `loop.log` a `TRY` line.

A run stops at `max_tries`, a budget, `--for` or a `STOP` file. It doesn't open a pull request yet: at a limit the issue is blocked with a comment saying what was kept, and the kept commits stay on the machine that ran it. The loop refuses a metric `loop.json` doesn't declare, a build agent with no guard, such as codex, and an empty `test_command`. It also refuses an issue whose branch has an open pull request or commits of its own, so close the pull request, remove the checkout and delete the branch before you put one back. An issue without the section is built as before.

**Needs:** 2026-12-29: The parts the loop will use to improve a metric; 2026-12-29: A loop.json can declare metrics

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing, unless you want to try it. Then declare a metric in `loop.json`, list in its `protect` whatever the number depends on, such as the tests and the benchmark's inputs, and name the metric in backticks under `## Metric` in the issue.

## 2026-12-29: The parts the loop will use to improve a metric

[`scripts/loop.py`](scripts/loop.py) has the parts a later release will use to work an issue that improves a metric. They read the metric an issue's `## Metric` section names and the number its command prints, take the median of the first measurements, decide whether a try beats the best value by more than `min_change`, and write a try's row in the record and the next try's prompt. That prompt gives each earlier try's value, whether it was kept and a one-line summary, never its diff. Nothing calls them yet: no issue uses a metric, and the loop works as it did.

**Needs:** 2026-12-29: A loop.json can declare metrics

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-29: A loop.json can declare metrics

`metrics` in `loop.json` names the numbers a later release will let an issue ask the loop to improve, such as a test suite's run time. No issue uses one yet. Each has a `command` that measures it, a `direction` (`lower` or `higher`) and a `pattern` whose group captures the number, and may have `timeout_seconds`, `min_change` and `protect`, the paths a try may never change. A project declares its own, and a caller project takes the factory's, as with `test_command`. `max_tries`, 30 unless the factory's `loop.json` says otherwise, will limit the tries on one issue. `run` refuses to start on a metric it can't use, with one `ERROR` line naming the metric and the field. Reviews still run.

**Needs:** 2026-12-21: A test run stopped at test_timeout blocks the issue; 2026-12-13: A caller's commands reach the network only through the loop's proxy

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`projects/README.md`](projects/README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-28: A failed workflow run gives a command that shows what it was refused

When a run `due` started recorded nothing, its line gave a `claude -p` command to run by hand. That runs with nobody to ask, and opens its own run, which needs `Bash(python3 scripts/workflows.py invoke:*)` and `Bash(date:*)`, so it was refused before it reached the tool the first run lacked. The command now opens a session, `claude "/run-workflow <name> --as schedule"`, where the agent asks you for each tool it isn't allowed. The `unfinished` line gives the same command.

**Needs:** 2026-12-26: Every workflow run goes through the gateway; 2026-12-21: One command starts every due workflow run

Files: [`scripts/workflows.py`](scripts/workflows.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-28: The workflow list and the dry run say when nothing started

`python3 scripts/workflows.py list` showed a `last fired` time for a schedule `due` had only seen, and for a firing the gateway refused, though no run started. It now says `not fired since` and `last refused`. `due --dry-run` said `would start` when a run of the workflow was already open, or when the workflow was retired. It now says `would wait to start` or `would refuse`, and why.

**Needs:** 2026-12-28: A chat run holds its workflow for 12 hours; 2026-12-26: Every workflow run goes through the gateway; 2026-12-21: The workflow list shows triggers and when each last fired

Files: [`scripts/workflows.py`](scripts/workflows.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), `CHANGELOG.md`.

**Do:** nothing. A time recorded before this still shows as `last fired` until the trigger next fires. If a script of yours reads `list`'s sixth field, it can now hold `not fired since` and `last refused`.

## 2026-12-28: A chat run holds its workflow for 12 hours

When a chat run of a workflow had been open for more than 30 minutes, such as while its approver was away, `due` could start a second run and draft the same work again. Now a chat run holds its workflow for up to 12 hours, and `due` prints `waiting` until it ends. Runs started by `due` or the loop keep the 30 minutes. If a chat was closed partway, tell the agent nobody is on that run any more when it says the workflow is already open, and it closes it.

**Needs:** 2026-12-26: Every workflow run goes through the gateway

Files: [`scripts/workflows.py`](scripts/workflows.py), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`docs/building-workflows.md`](docs/building-workflows.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-28: The container starts when the factory's repository has a company folder

A private factory can commit its own `company/`. With a `company/` in the config folder too, the container stopped at start with a Python error. The one in the config folder is now used in place of the committed one.

**Needs:** 2026-12-21: The factory in a container

Files: [`container/start.py`](container/start.py), [`container/README.md`](container/README.md), [`tests/test_container.py`](tests/test_container.py)

**Do:** if you use the container, rebuild its image.

## 2026-12-28: The last tag comes off an Azure DevOps work item

A work item whose only tag was the ready label kept it after the loop opened its pull request. Azure DevOps answers yes to an empty list of tags and leaves the old ones on. The loop now removes the last tag in the way Azure DevOps acts on.

**Needs:** 2026-12-21: The loop opens pull requests on Azure Repos with an emoji in a long description; 2026-12-11: The loop on Azure Repos checks it can edit a work item, and blocks hidden text

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/fake_azure_devops.py`](tests/fake_azure_devops.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py)

**Do:** nothing.

## 2026-12-28: On Windows, the factory takes programs from PATH only

Windows looks for a program in the current folder first. The loop now starts your agent, `git`, `gh` and Python from `PATH`, and never from the folder it's working on. `test_command`, your other commands in `loop.json` and hooks run as before, so a script in the repo still runs by its bare name. [`scripts/hooks.py`](scripts/hooks.py) is Sanvio Factory Skeleton's file, copied exactly.

Files: [`scripts/hooks.py`](scripts/hooks.py), [`scripts/loop.py`](scripts/loop.py), [`tests/test_hooks.py`](tests/test_hooks.py), [`tests/test_loop_windows.py`](tests/test_loop_windows.py), `CHANGELOG.md`.

**Do:** nothing, unless your agent is a program kept inside your repo. Then give its full path in `loop.json`.

## 2026-12-28: A handed-on file has to be on record as handed on

For a workflow that takes another one's approved work, a file named
`from-<workflow>-...` counts only if a hand-off in the run records made it, and it
hasn't changed since. `workflows.py due` leaves any other file out and says so.
The `supplier-setup` example's gate checks the same.

Files: [`scripts/workflows.py`](scripts/workflows.py), [`examples/workflows/supplier-setup/`](examples/workflows/supplier-setup/), [`docs/building-workflows.md`](docs/building-workflows.md)

**Do:** if you copied `supplier-setup`, take its new
`gates/supplier_setup_gate.py`. If your own gate treats a handed-on file as
approved, add the same check. If you edit a file after it's handed on, save it
under another name and run the workflow on it yourself.

## 2026-12-28: A scheduled workflow whose agent can't start keeps its files

- **No file is lost while the agent is broken.** When the agent can't start, or the
  core has no [`scripts/gateway.py`](scripts/gateway.py), `workflows.py due` says so, exits 1 and tries
  again next time. It used to count the new files as done.
- **A `FAILED` line names the files that run had,** so you can see which to run by hand.
- **A clock that was set ahead no longer silences a schedule.** `due` says so and
  counts from now.

Files: [`scripts/workflows.py`](scripts/workflows.py), [`docs/building-workflows.md`](docs/building-workflows.md)

**Do:** nothing, unless something of yours expects `due` to exit 0 when the core
has no [`scripts/gateway.py`](scripts/gateway.py).

## 2026-12-28: Two small fixes to stopping and checking scheduled runs

- **Pressing Ctrl-C twice no longer cuts the clean-up short.** The first one stops
  `workflows.py due`, its agent and what the agent started. A second signal used
  to leave some of that running.
- **A file that disappears while `due` checks an inbox no longer stops that
  workflow's turn**, as a sync tool's temporary file does.
- **On Windows, `az` comes from `PATH` only,** as every other program already does.

Files: [`scripts/workflows.py`](scripts/workflows.py), [`scripts/azure_devops.py`](scripts/azure_devops.py), [`scripts/check_setup.py`](scripts/check_setup.py)

**Do:** nothing.

## 2026-12-28: Scheduled workflow runs are held to tighter limits

This is for workflows with `triggers`, which `workflows.py due` starts with nobody watching.

- **Only a person can approve.** A session nobody is watching can't record a yes or a no. The agent `due` starts can record only its own run, as waiting, and can't start another.
- **A new file is drafted on its own.** The run is told which files are new, so it leaves the ones already drafted alone.
- **An inbox can't run up a bill.** At most 24 inbox runs start for a workflow in any 24 hours, and a file has to sit still for a minute first.
- **No links in an inbox.** `due` starts nothing for a workflow whose `inputs` holds one, and says so.
- **A run stopped after 30 minutes takes what its agent started with it.**
- `check-workflow` now fails a workflow with `triggers` whose name no run can be opened for.

**Needs:** 2026-12-27: A scheduled workflow run survives `due` being stopped partway

Files: [`scripts/workflows.py`](scripts/workflows.py), [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`scripts/check_workflow.py`](scripts/check_workflow.py), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`docs/building-workflows.md`](docs/building-workflows.md), [`docs/specs/018-declared-triggers/SPEC.md`](docs/specs/018-declared-triggers/SPEC.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py)

**Do:** if you use `triggers`, run `python3 scripts/workflows.py due --dry-run` once and fix what it names. If a cron or launchd entry of your own starts an agent for a workflow, set `SANVIO_UNATTENDED=1` in it.

## 2026-12-27: A power cut can't stop a workflow through its call log

A power cut could leave half a line at the end of a workflow's `.loop/calls/<name>.jsonl`. After that, every new run of the workflow failed until a person mended the file. Now the gateway moves a line it can't read to `<name>.jsonl.bad`, with one `WARN` line, and the workflow carries on. That file is deleted once nothing has been added to it for 90 days, or `SANVIO_KEEP_DAYS`. A `finish` or a blocked step that fails partway can be run again, and its run still gets one line in the log. [`scripts/gateway.py`](scripts/gateway.py) is Sanvio Factory Skeleton's file, copied exactly.

**Needs:** 2026-12-26: A loop run of a workflow uses the main folder's hooks

Files: [`scripts/gateway.py`](scripts/gateway.py), [`tests/test_gateway.py`](tests/test_gateway.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), `CHANGELOG.md`.

**Do:** nothing. If you see that `WARN` line, look in the `.bad` file: a half line is usually a run that was closing when the power went.

## 2026-12-27: A scheduled workflow run survives `due` being stopped partway

When a restart, a power cut or a kill stopped `python3 scripts/workflows.py due` partway, the next `due` could run the same inbox files again, or mark a scheduled time as fired though no agent ever ran. Now `due` saves the firing it's working on in `local-data/workflow-triggers/<name>.json`, before it opens the run and again just before it starts the agent, and the next `due` settles it first. A firing whose agent never started is fired again. One whose run was recorded prints `finished <name>: ...`. One whose agent may still be working prints `waiting <name>: ...`, and that workflow starts nothing until the agent has had its 30 minutes. Any other prints `unfinished <name>: ...`, with the run and its files, and isn't tried again. `due --dry-run` says what it would do about one. State files from before this are read as they are.

**Needs:** 2026-12-26: Every workflow run goes through the gateway; 2026-12-25: A workflow run can go through the gateway; 2026-12-21: The workflow list shows triggers and when each last fired; 2026-12-21: One command starts every due workflow run

Files: [`scripts/workflows.py`](scripts/workflows.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), `CHANGELOG.md`.

**Do:** if you schedule `due`, watch its log for lines that start with `unfinished`. Each one is a run to look at and do by hand, since no later `due` tries it again.

## 2026-12-27: A loop run's workflow record outlives its checkout

A workflow run through the loop wrote its record and its call-log line in the issue's checkout, so both went when the loop removed the checkout after the merge, and `settle` never saw the run. Now the loop copies them to the main folder's `local-data/workflow-runs/<name>.jsonl` and `.loop/calls/<name>.jsonl` when it opens or updates the pull request, and again just before it removes the checkout. The saved record's `pr` is the pull request the loop opened. A run the main file already has isn't added again. The checkout's files are read as data an agent could have written: a link, a file over 1 MB, a run of a workflow the main folder doesn't have or doesn't run through the loop, or a line a loop run wouldn't have written is skipped, with one `WARN` line that counts them and quotes nothing. When a line can't be saved, a `WARN` line says so and the checkout stays until it is. It applies to the factory's own issues, not to a project under [`projects/`](projects/).

**Needs:** 2026-12-26: Every workflow run goes through the gateway

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** if a loop is running, stop it and start it again. After a loop run's pull request merges, run `python3 scripts/workflow_runs.py settle <name>` in the main folder. One merge settles every waiting run its issue made of that workflow. Runs whose checkout is already gone can't be brought back.

## 2026-12-26: The dependency check reports the outside actions a local action uses

A pull request could add an unpinned action, or one from an owner the repo had never used, inside a local action, and the npm dependency check said nothing: it read workflows only. Now it also compares every `action.yml` and `action.yaml` in the repo, outside `.git` and `node_modules`, and lists each outside action their steps add, remove or move, with the rule IDs workflows already use. A pull request that changes only one of those files now runs the check and gets its comment. An owner the base used only in a local action no longer counts as new. An action with no steps, such as a JavaScript or Docker one, has nothing to list, and a changed file the check can't read is `ACTIONS-UNREADABLE`. A symlink is never followed. What an outside action uses itself still isn't read, and neither is the image a Docker action builds or names. The review's supply-chain section and the security reviewer count these files among the check's.

**Needs:** 2026-12-22: The dependency check reports workflow action and permission changes; 2026-12-26: The review explains the npm dependency check's findings

**Controls:** prompt-injection

Files: [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py), [`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml), [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`agents/security-reviewer.md`](agents/security-reviewer.md), [`tests/test_npm_dep_diff.py`](tests/test_npm_dep_diff.py), [`tests/test_npm_dep_review.py`](tests/test_npm_dep_review.py), `CHANGELOG.md`.

**Do:** in each project that uses the check, copy [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py) to `.github/scripts/npm_dep_diff.py` and [`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml) to `.github/workflows/npm-dep-diff.yml` again.

## 2026-12-26: The review explains the npm dependency check's findings

Every review by [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md) now has a supply-chain section. When
the pull request changed the npm files at the root or a GitHub Actions workflow, it lists what the
dependency check found: each rule ID, what it means for the change, what to
verify and what's probably benign. With no report it can read, it says the
changes weren't checked, and with none of those files changed, that there was nothing
to compare. It never calls the dependencies clean, treats package and registry
text as data, and never lets the check change the verdict.
[`agents/security-reviewer.md`](agents/security-reviewer.md) uses the same report when it's given one.
The CI review can't download the report, so it says those changes weren't
checked. Where it reports in JSON ([`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) and
[`.github/workflows/review-pr-bedrock.yml`](.github/workflows/review-pr-bedrock.yml)), the section is one extra `nit`
line, only on a pull request that changes one of those files. That line doesn't
count toward its verdict.

**Needs:** 2026-12-21: A CI check that reports a pull request's npm dependency changes; 2026-12-22: The dependency check reports workflow action and permission changes

**Controls:** prompt-injection

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`agents/security-reviewer.md`](agents/security-reviewer.md), [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md), [`tests/test_npm_dep_review.py`](tests/test_npm_dep_review.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-26: Auto-merge holds a pull request whose review didn't see the whole patch

`loop.py review` gives its reviewer the first 60,000 characters of a pull request's diff. A longer one was still graded, and with `auto_merge` on it could merge with the rest unread. Now each review's row in `.loop/status.json` records `patch_complete`, and `auto_merge` merges only a row where it's true. Any other is held before every other check, whatever `min_grade` is, and the log says `its review did not see the whole patch`. The review and its grade are still posted. A review from before this change has no `patch_complete`, so it's held too.

**Needs:** 2026-11-12: Auto-merge for graded pull requests; 2026-12-21: The loop answers outside review agents' findings on its own pull requests

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/review-rubric.md`](docs/review-rubric.md), `CHANGELOG.md`

**Do:** if a `review` loop is running, stop it and start it again. With `auto_merge` on, look for open pull requests it had already reviewed: they're held until a new head or base is reviewed, so read each one and merge it by hand. Do the same for any later one the log says is held for this reason, starting with the part of the diff past 60,000 characters.

## 2026-12-26: A loop run of a workflow uses the main folder's hooks

A run in a checkout linked with `git worktree`, as the loop's are, now gets the hooks in the main folder's `loop.json` and in its copy of the workflow, and they run from the main folder. When the checkout's own copy lists different ones, a `WARN` line says so. A checkout whose main folder can't be found, such as one of a bare repo, is refused. `invoke` and `due` now start runs only from the factory's own [`workflows/`](workflows/) folder, whatever `--dir` says, though `due --dry-run` still takes any. `due` also runs a workflow's `during:` hooks beside the agent it starts, which it skipped before, and a hook's warning no longer shows its command. [`scripts/gateway.py`](scripts/gateway.py) is again the skeleton's current file. That also brings two fixes: `SANVIO_KEEP_DAYS` at 0 or below no longer lets a request run twice, and a run closed as abandoned while its hooks were still running stays closed.

**Needs:** 2026-12-26: Every workflow run goes through the gateway; 2026-12-25: A workflow run can go through the gateway; 2026-12-23: The gateway, shared with the skeleton

Files: [`scripts/gateway.py`](scripts/gateway.py), [`scripts/workflows.py`](scripts/workflows.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`tests/test_gateway.py`](tests/test_gateway.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), `CHANGELOG.md`.

**Do:** nothing, unless you run `invoke` or `due` with a `--dir` of your own: move those workflows into [`workflows/`](workflows/).

## 2026-12-26: Every workflow run goes through the gateway

`run-workflow`, `python3 scripts/workflows.py due` and hand-offs now use the commands the entry below added, so each run has one id, one line in `.loop/calls/<name>.jsonl` and the workflow's hooks around its steps, and a workflow has one run open at a time. The skill opens its run with `invoke`, runs `at` around the draft, the gate, the review and the approval, then closes the run with `finish` before it records it with `--run`. `due` opens each firing's run itself and starts the agent with `/run-workflow <name> --as schedule --run <id>`. It judges the run by whether that id was recorded, and closes a run its agent left open. While another run of the workflow is open, such as a chat run, `due` prints `waiting <name>: <reason>` and the next `due` tries the firing again. A firing the gateway refuses for any other reason prints `refused <name>: <reason>`, starts no agent and isn't tried again, so a refused inbox firing's files wait for you to run them by hand. A run open for more than 30 minutes no longer holds the workflow: the next one closes it as abandoned, and its approver's answer can still be recorded. A chat or loop run started by a hand-off carries `--parent`, the run that handed it work. One run at a time holds within one copy of the repo, so a loop run can still overlap a scheduled or chat run.

**Needs:** 2026-12-25: A workflow run can go through the gateway; 2026-12-21: One command starts every due workflow run; 2026-12-20: An approved run hands its output to the next workflows

**Controls:** SA-9

Files: [`scripts/workflows.py`](scripts/workflows.py), [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`docs/building-workflows.md`](docs/building-workflows.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`tests/test_extensions_manifest.py`](tests/test_extensions_manifest.py), `CHANGELOG.md`.

**Do:** if workflows run unattended here, add `Bash(python3 scripts/workflows.py at:*)` and `Bash(python3 scripts/workflows.py finish:*)` to `permissions.allow` in `.claude/settings.local.json`, or those runs stop partway with nobody to answer. A run that cron, launchd or a CI job starts without `due` also needs `Bash(python3 scripts/workflows.py invoke:*)` and `Bash(date:*)`. In a smaller factory that turns workflows on as an extension, first take the skeleton's release of 2026-12-21 or later, for [`scripts/gateway.py`](scripts/gateway.py) and [`scripts/hooks.py`](scripts/hooks.py). Without them no workflow runs, and `due` refuses each firing and records it as fired.

## 2026-12-26: On Windows an agent's log keeps everything it said

The loop writes an agent's errors and its reply to `.loop/issue-N/agent.log` from two threads. On Windows, when both wrote at the same moment, one could land on the other and lose part of it. Now they take turns. The loop reads an agent's reply another way, so no verdict was affected. macOS and Linux don't lose text this way.

**Needs:** 2026-12-25: Only a reviewer's own reply can pass a change

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`

**Do:** on Windows, stop the loop and start it again.

## 2026-12-26: Only the factory's own workflows hand off to the loop

`python3 scripts/workflow_runs.py record` and `approve` open an issue for the loop when an approved run's `next` workflow runs only through the loop. They now do that only for workflows in the factory's own [`workflows/`](workflows/) folder, whatever `--dir` says, and the issue takes no free text from a workflow's manifest.

**Needs:** 2026-12-20: An approved run hands its output to the next workflows

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), `CHANGELOG.md`.

**Do:** take this if workflows run unattended here.

## 2026-12-25: A ready issue goes before the next changelog update

When the loop is idle, it merges the base into each of its open pull requests that conflicts only in `CHANGELOG.md`, and runs `test_command` for each. It used to do them all in one go, so an issue that became ready during the first one's tests waited for every other pull request's, and so did a stop or the end of `--for`. Now a loop that keeps polling looks for all three after each pull request's tests, and for a stop or the end of `--for` again right before the next one's. Pull requests it hasn't tried yet go first, then the one tried longest ago, so each gets its turn even when the base keeps moving. A run with `--once` or `--issue` still does them all in one pass.

**Needs:** 2026-12-17: An empty test_command skips the loop's tests

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** stop the loop and start it again.

## 2026-12-25: A workflow run can go through the gateway

[`scripts/workflows.py`](scripts/workflows.py) has three new commands that take one run of a workflow through [`scripts/gateway.py`](scripts/gateway.py). `invoke <name> --as chat|loop|schedule` opens the run and prints its id. It refuses for the reasons `show --as` gives for a mode, a loop or schedule call with no `--request`, a request already open or finished, another open run of the workflow, or a `pre:` hook that blocks. `at <run> pre:<step>` and `post:<step>` run the hooks around `draft`, `gate`, `review` and `approve`. `finish <run>` closes the run and writes its line in `.loop/calls/<name>.jsonl`. A workflow can list its own hooks under `hooks` in `workflow.json`. [`scripts/workflow_runs.py`](scripts/workflow_runs.py) `record` takes `--run <id>`, so a run's record and its call-log line carry the same id. It refuses an id `finish` hasn't logged yet, or one it already has a record for. The call log stays on your machine, in a folder git ignores, and a chat run's line holds your login name. Lines older than 90 days (`SANVIO_KEEP_DAYS`) go the next time that workflow runs through the gateway. `run-workflow` and `due` don't use these commands yet.

**Needs:** 2026-12-23: The gateway, shared with the skeleton; 2026-12-21: One command starts every due workflow run; 2026-12-20: An approved run hands its output to the next workflows; 2026-12-05: Each workflow run leaves a local record

Files: [`scripts/workflows.py`](scripts/workflows.py), [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), `CHANGELOG.md`.

**Do:** nothing here. In a smaller factory that turns workflows on as an extension, `invoke`, `at` and `finish` need the skeleton's [`scripts/gateway.py`](scripts/gateway.py) and [`scripts/hooks.py`](scripts/hooks.py), from its release of 2026-12-21 or later. Until it has them, those three refuse with one line that says so, and the other commands work as before.

## 2026-12-25: One look through the queue reads a shared dependency once

Each time the loop looked through its queue on GitHub, it read a ticket's dependencies, and what those depend on, again for every ticket. Ten tickets in a chain took 55 blocker-list reads and 45 issue reads. Now one look reads each issue's blocker list and details once and uses them for every ticket, so that chain takes 10 and 9. The same tickets wait and the same one is picked. A failed read, or an issue that wasn't there, is never reused. The next poll reads everything again, and so does the check just before work starts. Whether a closed dependency was merged is still looked up for each ticket, and Azure Boards reads as before.

**Needs:** 2026-12-13: A Depends on line accepts a merged pull request and another repo's issue; 2026-12-12: The loop's forge is a tracker and a code host; 2026-11-28: The loop records when an issue was ready and held

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`

**Do:** nothing.

## 2026-12-25: Orientation shows the setup check once

Orientation's first step ran the setup check, then the quick check, which runs the setup check again, so every probe ran twice and each warning showed twice. It now makes one call, `python3 scripts/quick_check.py --show-setup`. The new flag prints everything the setup check says, passing items and fixes included, in the form [`scripts/check_setup.py`](scripts/check_setup.py) prints it. The link check and the tests still run when setup fails, and the call exits 1 when any part fails. Without the flag, the quick check prints what it did before.

**Needs:** 2026-11-19: A quick check for a copy's setup and updates; 2026-11-19: Orientation starts with a guided setup

**Controls:** AT-2

Files: [`scripts/quick_check.py`](scripts/quick_check.py), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`tests/test_quick_check.py`](tests/test_quick_check.py), [`tests/test_skills.py`](tests/test_skills.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-25: Both loop reviews list every changed file

A review prompt holds 60,000 characters of a diff, and nothing said which files the rest was in, so a deletion past the cut could go unseen. Now the build's reviewer and `loop.py review`'s both get a list of every changed file, from git's own comparison: its status, both names of a rename, and whether its patch text in the prompt is `full`, `partial` or `absent`. A cut diff says so on a line of its own, with which end was kept. When the list can't be made, doesn't match the diff or is over 20,000 characters, a fixed line says it's unavailable, and the review still runs. The verdicts, the reviewer's checks, its read-only tools and what merges are as they were. The list shows what the reviewer was given, not what it read, so a person still reads the patches a cut left out: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), *What a cut diff leaves out*.

**Needs:** 2026-12-05: A context connector looks business terms up, definitions only; 2026-12-16: A reviewer that fails to run on green tests no longer costs a rebuild; 2026-12-17: An empty test_command skips the loop's tests

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`

**Do:** nothing. A loop that's running uses it once it's stopped and started again.

## 2026-12-25: An edit a reader stages is thrown away too

The planner, the reviewer and the loop's other readers are told not to edit, and the loop throws away anything they change. One that ran `git add` kept its change: it stayed staged, and the next round committed it with the build's work. Now staged changes go too. A reviewer that fails after staging something gets its one retry, once the change is gone, as it already did for a change it hadn't staged. Ori Neidich found this.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing.

## 2026-12-25: A fresh issue's first build gets no old feedback

When an issue started again from a clean branch, its first build still got the `review.md`, `test-output.txt` and `evaluation.md` an earlier run left in `.loop/issue-N/`, under "An earlier round failed. Fix exactly what it says.", so it could fix things that no longer applied. Now, with no open pull request and nothing ahead of the base, the first build gets none of them, and nor does the build after a bug's diagnosis was discarded. The files stay on disk until a round replaces them. A blocked issue put back on a branch that still has its commits gets them as before, and so does an open pull request's round.

**Needs:** 2026-11-27: An evaluator checks the issue in the running app

**Controls:** AC-5, prompt-injection

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`

**Do:** if a loop is running, stop it and start it again.

## 2026-12-25: A power cut can't leave a loop unable to start

A loop writes its process number to `.loop/lock`, and a second loop in the same folder refuses to start while that number is running. A power cut left the file behind, and after the restart the number could belong to another program, so the loop took itself for already running and quit within a second. On a machine that runs several loops, one often got another's old number. Now the operating system also holds the lock, on `.loop/lock.guard`, and lets it go when the loop ends for any reason. `run-one` and the usage heartbeat look at it the same way. A loop from before this change is still respected.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/send_usage.py`](scripts/send_usage.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop_windows.py`](tests/test_loop_windows.py)

**Do:** stop the loop and start it again. If a loop from before this quits at once after a power cut, make sure no loop is running in that folder, delete its `lock` file and start it.

## 2026-12-25: Only a reviewer's own reply can pass a change

The loop read what an agent printed on stderr as part of its reply. Codex prints its whole session there, so when a Codex reviewer ended with a blank reply, a line reading only `VERDICT: PASS` in the plan, the test output or the code could count as its approval, and the loop opened a pull request nobody had reviewed. With `auto_merge` on, that could go on to merge. Now an agent that worked said only what it printed on stdout: a blank review is a `FIX`, and a blank plan blocks the issue. Its stderr still goes to `.loop/issue-N/agent.log`, and a failed agent's still says why. Claude, OpenCode, Copilot and Goose send their replies as events, so a blank one was never read this way unless no reply event came at all. Found in Sanvio Factory Skeleton and fixed there by Ori (`0ri` on GitHub).

**Controls:** prompt-injection

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** if `reader_agent` or `review_agent` in your `loop.json` is Codex or a command of your own, take this, then stop the loop and start it again. Look over the loop's open pull requests, and any it merged by itself, whose `.loop/issue-N/review.md` isn't a review.

## 2026-12-23: The gateway, shared with the skeleton

[`scripts/gateway.py`](scripts/gateway.py) is one way in and out for every call that runs a job: a run id, no request run twice, the caller's own refusals, one open run of a job at a time, a call-log line for every call, and hooks at fixed points. It's an exact copy of Sanvio Factory Skeleton's file, built there under the skeleton's SPEC-007 (this repo has its own SPEC-007). Nothing here calls it yet, and the README section its docstring names is in the skeleton. A test pins the file's SHA-256, so a change to this copy alone fails: the two copies change together.

**Needs:** 2026-12-21: One hook runner, shared with the skeleton

Files: [`scripts/gateway.py`](scripts/gateway.py), [`tests/test_gateway.py`](tests/test_gateway.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-23: Monthly releases

`main` now changes once a month, on the month's last Tuesday, with a version such as `2027.01` and notes on the [Releases page](https://github.com/SanvioLabs/sanvio-factory/releases). An urgent fix still ships at once, as `2027.01.1`. Until a release, work collects on `staging`. [`docs/maintaining.md`](docs/maintaining.md) has the steps. The jobs that do this run in Sanvio Labs' own repo only, so a copy skips them.

Files: [`.github/release.py`](.github/release.py), [`.github/workflows/release.yml`](.github/workflows/release.yml), [`.github/workflows/staging-issues.yml`](.github/workflows/staging-issues.yml), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.github/workflows/secrets.yml`](.github/workflows/secrets.yml), [`.github/dependabot.yml`](.github/dependabot.yml), [`docs/maintaining.md`](docs/maintaining.md), [`README.md`](README.md), [`tests/test_release.py`](tests/test_release.py), [`tests/test_ci_example.py`](tests/test_ci_example.py)

**Do:** nothing. To hear about each release, choose **Watch > Custom > Releases** on the repo. If you copy [`.github/dependabot.yml`](.github/dependabot.yml), leave out its `target-branch` lines unless your repo has a `staging` branch.

## 2026-12-22: The dependency check reports workflow action and permission changes

[`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml) now also runs its comparison on a pull request that changes a GitHub Actions workflow and no npm file. [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py) lists each action added, removed or moved to another reference, and reports one that isn't at a full 40-character commit SHA, one from an owner no workflow on the base used, and a `permissions:` block that grants more than the base's or was removed. Seven new rule IDs, all starting `ACTIONS-`, go in the same JSON report and comment, and none fails the build. The script has no YAML library, so a changed workflow written in a form it doesn't follow is reported as `ACTIONS-UNREADABLE`. A pinned SHA makes a build repeatable and says nothing about whether the action is safe. [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md) has the rules, the forms it refuses and what it can't tell you.

**Needs:** 2026-12-21: A CI check that reports a pull request's npm dependency changes; 2026-12-21: The npm dependency check reports new and changed install scripts

Files: [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py), [`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml), [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md), [`tests/test_npm_dep_diff.py`](tests/test_npm_dep_diff.py), `CHANGELOG.md`.

**Do:** nothing in the factory. In a project that already copied the check, copy both the script and the workflow again, as [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md) says (*Set it up in a project*).

## 2026-12-21: The npm dependency check reports new and changed install scripts

[`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py) has a new rule, `NPM-INSTALL-SCRIPT`. For each package a pull request adds or bumps, the check reads the `preinstall`, `install` and `postinstall` scripts in the published package and in the version it replaces. It reports a script that's new and one whose text changed, with both texts in the JSON. A package it can't read is `unknown`, never clean, and so is one that comes inside another package's archive. Each download is checked against the lockfile's hash, where it lists one. It downloads only from a registry the base branch lists in `registry_mirrors` in `.npm-dep-diff.json`, sends no login, follows no redirect, and reads the archive in memory without unpacking it to disk. The public registry has to be listed too. Still nothing fails the build. [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md) has the limits.

**Needs:** 2026-12-21: A CI check that reports a pull request's npm dependency changes

**Controls:** AC-5

Files: [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py), [`tests/test_npm_dep_diff.py`](tests/test_npm_dep_diff.py), [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md), [`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml), [`examples/ci/README.md`](examples/ci/README.md), `CHANGELOG.md`.

**Do:** nothing in the factory. In each project that uses the check, copy the script and the workflow again, as [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md) says (*Set it up in a project*), and list the registries you approve in `.npm-dep-diff.json`, the public one included: `{"registry_mirrors": ["https://registry.npmjs.org"]}`. Until that's on the base branch, each package a pull request adds or bumps is reported as `unknown`.

## 2026-12-21: A test run stopped at test_timeout blocks the issue

When [`scripts/loop.py`](scripts/loop.py) stopped `test_command` at `test_timeout`, it counted that the same as tests that failed. After the tester's run it committed the tests and started a build, and in VALIDATE it sent the round to the reviewer and then to another build. The saved output was only the line `timed out after 1800s`. Now a run the loop stops at its deadline blocks the issue once. After the tester's run, its tests are dropped through the usual rejection, and in VALIDATE the block comes before the review. The reason names the step, the limit in seconds and the file in `.loop/issue-N/` that keeps what the run printed before the deadline. The output itself stays off the issue. A command that exits 124 by itself still counts as failed tests, and a held command whose session couldn't be confirmed empty still fails with its own 125.

**Needs:** 2026-11-18: A caller's commands are held to their own folders; 2026-11-29: A held command fails when its session can't be confirmed empty

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. If an issue blocks on this, run `test_command` by hand in its worktree to see how long it takes, then narrow `test_command` or raise `test_timeout` in `loop.json`, and put the issue back.

## 2026-12-21: A check that shows whether a pull request went through the review

When a person runs the review-pr skill on a branch and it finishes, it can now leave a receipt: a commit status on the commit it read. [`skills/review-pr/review_receipt.py`](skills/review-pr/review_receipt.py) posts one, which the skill does only after a yes, and refuses when the review stopped early, didn't read every changed file, or was of another commit or repo. [`examples/ci/review-receipt.yml`](examples/ci/review-receipt.yml), a workflow to copy into a project, looks for a receipt on a pull request's head commit and posts a `review receipt` check: passed with one, neutral without. It blocks nothing unless the project sets `REVIEW_RECEIPT_REQUIRED`. A later push has no receipt until it's reviewed again. [`docs/review-receipt.md`](docs/review-receipt.md) has the setup and what a receipt proves: that a review finished on that commit, not that its findings were fixed.

**Controls:** AC-5

Files: [`skills/review-pr/review_receipt.py`](skills/review-pr/review_receipt.py), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/review-receipt.yml`](examples/ci/review-receipt.yml), [`examples/ci/README.md`](examples/ci/README.md), [`docs/review-receipt.md`](docs/review-receipt.md), [`README.md`](README.md), [`tests/test_review_receipt.py`](tests/test_review_receipt.py), `CHANGELOG.md`.

**Do:** nothing in the factory. To show it on a project's pull requests, copy the script and the workflow into the project, as [`docs/review-receipt.md`](docs/review-receipt.md) says (*Set it up in a project*).

## 2026-12-21: The factory in a container

A container that runs the loop with no one at a keyboard, on Docker Desktop for Windows or macOS or on a Linux server. Started with settings and sign-ins as environment variables, it clones the factory and each of your projects, then watches for issues until stopped, works one pass, or works one issue and exits with `run-one`'s code. Several projects get a loop each in the one container. It runs Claude Code or Codex, whichever `loop.json` names, and reaches GitHub with a fine-grained token or Azure DevOps with an Entra ID service principal, so a team that signs in through SSO can issue and revoke both. Everything in the image is pinned, it runs as a non-root user, and no sign-in is built into it. `docker compose down` lets each loop finish the round it's on first. A new CI job, `container on linux`, builds the image and runs its tests inside it. It has worked real issues on GitHub with Claude Code, on macOS and on Windows 10 with Docker Desktop. Codex and Azure DevOps haven't run against the real services yet: [`container/README.md`](container/README.md) (*Not yet tried*) says so. Spec: [`docs/specs/016-factory-container/`](docs/specs/016-factory-container/).

**Needs:** 2026-12-20: CI builds the dev container on Linux

Files: [`container/Dockerfile`](container/Dockerfile), [`container/start.py`](container/start.py), [`container/git-credential-azure`](container/git-credential-azure), [`container/compose.yaml`](container/compose.yaml), [`container/README.md`](container/README.md), [`tests/test_container.py`](tests/test_container.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.gitignore`](.gitignore), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless you want the container: build it with `docker build -t sanvio-factory container` and follow [`container/README.md`](container/README.md). Set `"network_allow": null` in the `loop.json` you give it.

## 2026-12-21: The loop answers outside review agents' findings on its own pull requests

With the new machine key `outside_review_logins` set, [`scripts/loop.py`](scripts/loop.py) triages the line comments those
bot logins leave on its own open pull requests when no round is working, at most once an hour a pull request, so a
pull request doesn't wait on a person for findings the team accepts. One reader per pull request, held as the review
of a stranger's pull request is, applies the
[`respond-to-review`](skills/respond-to-review/SKILL.md) skill's severity and worth rules, read from the factory's own
copy, against the threshold on the base branch. A finding to fix goes to the next round's plan as quoted evidence,
once the issue is put back. One accepted as it is gets one reply, `Severity: <severity>. Accepted as is: <reason>
Finding text <hash>.`, and only a reply carries the reader's words onto GitHub. A finding that states critical or high,
in those words or as a blocker, major, P0 or P1, is never judged below it and never accepted as is. The rest, and any
finding no reader could judge, are listed on one comment from the loop for a person, and `loop.py review` won't
auto-merge while any thread those agents started is unresolved, unless the loop accepted it and it hasn't been edited
since. A finding that quotes a key's shape, or a worktree holding an ignored file named like a credential's, goes to a
person with no reader. The loop never resolves a thread, approves or files an exception. Empty, which is
the default, changes nothing and asks GitHub nothing more. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) (*Answering a review
yourself*) has the detail.

**Needs:** 2026-12-16: respond-to-review triages findings by severity and worth

**Controls:** AC-5, CM-3

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/aws-review-agents.md`](docs/aws-review-agents.md), `CHANGELOG.md`.

**Do:** to have the loop answer your review agents, set `outside_review_logins` in the factory's `loop.json` to the
logins they comment as, with `[bot]` on the end (`review-agent[bot]`). If your repository requires conversation resolution before merging, a person still resolves
the threads the loop replied to.

## 2026-12-21: One hook runner, shared with the skeleton

[`scripts/hooks.py`](scripts/hooks.py) runs your own commands before, beside and after a step. It's an exact copy of Sanvio Factory Skeleton's file, built there under the skeleton's SPEC-007. Nothing here uses it yet: its docstring describes the skeleton, where the loop runs its hooks through it and the README has a *Hooks* section. A test pins the file's SHA-256, so a change to this copy alone fails: the two copies change together.

Files: [`scripts/hooks.py`](scripts/hooks.py), [`tests/test_hooks.py`](tests/test_hooks.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-21: The workflow list shows triggers and when each last fired

`python3 scripts/workflows.py list` adds a sixth tab-separated field, after the facets, for a workflow with `triggers`: each trigger and when it last fired, or `never`, joined by `; `. A workflow without triggers still lists with five fields. `due` records a schedule's first sighting as its last firing, so `list` shows that time for one that hasn't started a run yet. If the recorded times can't be read, `list` shows `unknown`, says why on stderr and exits 0. [`examples/workflows/supplier-setup/`](examples/workflows/supplier-setup/) now lists `schedule` in `runs` and carries an `inbox` trigger for the files `supplier-terms` hands it. [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md) asks when a scheduled workflow should run and writes its `triggers`, and [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md) says `due` may have started a `schedule` run. [`docs/building-workflows.md`](docs/building-workflows.md) has a new *Triggers* section: the forms, a crontab line and a launchd example that run `due` every five minutes, and the permission rules an unattended run needs.

**Needs:** 2026-12-21: One command starts every due workflow run; 2026-12-20: Workflow updates name facet values off this factory's list; 2026-12-20: A worked chain from supplier terms to supplier setup; 2026-12-19: Workflow facets from a declared list

Files: [`scripts/workflows.py`](scripts/workflows.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_example_workflows.py`](tests/test_example_workflows.py), [`examples/workflows/supplier-setup/workflow.json`](examples/workflows/supplier-setup/workflow.json), [`examples/workflows/supplier-setup/README.md`](examples/workflows/supplier-setup/README.md), [`examples/blueprints/supplier-setup.md`](examples/blueprints/supplier-setup.md), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md), [`docs/building-workflows.md`](docs/building-workflows.md), `CHANGELOG.md`.

**Do:** if a script of yours reads `list`'s last column as the facets, read the fifth instead. If you install this version of `supplier-setup` where `due` is scheduled, each review `supplier-terms` hands on starts a run unattended, so answer no when the hand-off asks whether to run it now.

## 2026-12-21: Local stage times for one project and window

`python3 scripts/dashboard_data.py --json --local-timings` prints stage and
VALIDATE-part times (runs, total, median and 90th percentile in minutes) and
repeated rounds by cause (tests failed, review FIX, unknown) from local run
history alone, with no GitHub call or cache write. `--history-project NAME`
reads one project's history instead of the factory's, and `--until` closes the
window, so two runs compare a before and an after. Without `--local-timings`
the output is unchanged, and `--until` and `--history-project` are refused.

**Needs:** 2026-11-29: VALIDATE's time is split into its parts; 2026-11-29: Stage times come from each run's history line; 2026-11-28: The dashboard shows where issues waited

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-21: A CI check that reports a pull request's npm dependency changes

[`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml) and [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py) compare a pull
request's `package.json`, `.npmrc` and lockfile (`npm-shrinkwrap.json` or
`package-lock.json`, whichever npm would read) with the base's. The check lists
each package added, removed or bumped, with the direct dependency behind each
indirect one. It also lists OSV advisories the pull request introduced (`MAL-`
ones included), packages whose source, registry or integrity hash changed,
packages whose tarball isn't what their name says, dependencies the lockfile
has no copy of, aliases, local links, git and tarball dependencies, registry setting changes,
`overrides` changes, and `package.json` and lockfile changes that don't match. Each finding carries a fixed rule ID in a
versioned JSON report, kept as an artifact, and a summary goes on the pull
request as one comment. It runs nothing from the pull request and fetches
nothing it names, and no finding fails the build.
[`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md) has the rules, the setup, approved mirrors,
what the check can't tell you, and a table for the replay against recent pull
requests.

**Controls:** AC-5

Files: [`scripts/npm_dep_diff.py`](scripts/npm_dep_diff.py), [`examples/ci/npm-dep-diff.yml`](examples/ci/npm-dep-diff.yml), [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md), [`examples/ci/README.md`](examples/ci/README.md), [`tests/test_npm_dep_diff.py`](tests/test_npm_dep_diff.py), [`tests/fixtures/npm_dep_diff/`](tests/fixtures/npm_dep_diff/), `CHANGELOG.md`.

**Do:** nothing in the factory. To use it in a project, copy the script and the workflow into it, as [`docs/npm-dependency-diff.md`](docs/npm-dependency-diff.md) says (*Set it up in a project*).

## 2026-12-21: One command starts every due workflow run

`python3 scripts/workflows.py due` starts one run for each due entry in a workflow's `triggers`, through `/run-workflow <name> --as schedule`, and prints a line saying what it started and how it ended. A run that left no record in `local-data/workflow-runs/` is reported as failed even when the agent exited 0, which is what an agent refused a tool does. A schedule is due once its time has passed since it last fired. The first `due` to see a schedule only records it, and a machine that was off for several times starts one run. An inbox glob is due when a matching file is one no earlier run took, so files already in the inbox are due the first time. It starts nothing for a workflow whose last triggered run is still going, and doesn't try a failed run again. `--dry-run` prints what would start. It keeps each workflow's last firings and the names of the files taken in `local-data/workflow-triggers/`, which git ignores. Nothing prunes them, and deleting a workflow's `.json` there makes every matching file still in its inbox due again.

**Needs:** 2026-12-21: Declared triggers checked

Files: [`scripts/workflows.py`](scripts/workflows.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), `CHANGELOG.md`.

**Do:** nothing, unless you want triggers to start runs. Then run `python3 scripts/workflows.py due` from the factory root every few minutes, from one cron or launchd entry. Set `SANVIO_WORKFLOW_AGENT` to the agent's full path if cron can't find `claude`, and allow what each run needs in `.claude/settings.local.json`, since nobody is there to answer a permission question: `Bash(python3 scripts/workflows.py show:*)`, `Bash(python3 scripts/workflow_runs.py record:*)`, `Bash(python3 workflows/<name>/<gate>:*)` and `Edit(/workflows/<name>/<output>/**)`. Taking the entry out stops it.

## 2026-12-21: Declared triggers checked

[`scripts/check_workflow.py`](scripts/check_workflow.py) now reads an optional `triggers` list in `workflow.json`, each entry a `schedule` or an `inbox` glob, and refuses a malformed entry, `triggers` on a workflow whose `runs` doesn't list `schedule`, and `triggers` on one whose `restricted_data` isn't `none`. Nothing starts a run from `triggers` yet.

**Needs:** 2026-12-20: Workflows name their next workflows in a checked chain

Files: [`scripts/check_workflow.py`](scripts/check_workflow.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-21: The planted eval grades the review, not its wording

The first paid run of [`examples/ci/evals-planted/`](examples/ci/evals-planted/)
failed four cases the review had in fact caught. `review-pr` wrote its verdict
as `**Verdict: ready.**`, which [`scripts/eval_agents.py`](scripts/eval_agents.py)
read as no verdict. And it quoted other text from the planted lines than the
one name a case anchored on. The verdict now counts in any of its three
forms, and cases 01, 10, 11 and 14 accept the other quotes, each still once in
its patch. With these fixes, cases 01, 07, 10, 11 and 12 passed 2 runs out
of 2, and case 14 passed 3 out of 3.

**Do:** nothing.

## 2026-12-21: The loop opens pull requests on Azure Repos with an emoji in a long description

On a project on Azure Repos, [`scripts/loop.py`](scripts/loop.py) now cuts a pull request's description to 4,000 UTF-16 code units, which is how Azure Repos counts it, rather than 4,000 characters. A description over the limit that kept a character past U+FFFF, such as the 🟢 the loop writes, was refused with HTTP 400, and the issue blocked with `could not open the pull request`. A tag change that finds the work item's revision moved since it read it (HTTP 412) now reads it again and works the tags out afresh, up to three times. Azure Repos links a pushed commit that mentions the work item a moment after the push, which moved the revision under the block's first change and left the item with both `loop-ready` and `loop:blocked`. A change made in between is still never overwritten. Found by the factory container's first Azure DevOps run.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`tests/fake_azure_devops.py`](tests/fake_azure_devops.py), `CHANGELOG.md`.

**Do:** nothing. A work item that blocked with `create_pull_request: HTTP 400` can go back on the loop once you have this: take `loop:blocked` off, and put `loop-ready` back if it isn't there.

## 2026-12-21: Fixed findings aren't reversals

The loop's reviewer, from round 2 on, is now told that a finding the build has since fixed isn't a reversal and doesn't go on its `REVERSES:` line: only an earlier finding the review now judges was wrong goes there. A review that listed its round 1 findings paired with the build's fixes had stopped an issue whose one real finding was an ordinary fix. The wording is in `previous_review()` in [`scripts/loop.py`](scripts/loop.py). How the loop reads the line and blocks on it is unchanged.

**Needs:** 2026-12-04: The loop's reviewer sees its last review, and a reversal stops the issue; 2026-12-04: Reviewer flags a self-contradicting plan

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-20: Workflow updates name facet values off this factory's list

When an update's `workflow.json` is in `merge`, [`scripts/workflow_updates.py`](scripts/workflow_updates.py) `plan` now prints one line to stderr for each facet whose value in the source's `workflow.json` isn't on this factory's list, `<--dir>/facets.json`. Each line names the source's value and the installed copy's own, and says to keep the installed copy's value when merging `workflow.json` by hand. A value on the list gets no line. With no list it can read, it prints one `facets can't be checked` line instead. Its stdout JSON and exit code are unchanged, and `apply` still changes only `source.commit`. [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md) asks a twelfth question, last: the workflow's `function` and optional `process` facets, and whether its approved output goes on to another workflow (`next`, with `on_handoff` on the receiver). The answers go in the blueprint's body, so its frontmatter keeps its 22 keys. [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md) sets `facets` from the list and asks about `next`, which names only a workflow already in [`workflows/`](workflows/). A new manifest test shows the workflows pack already places `supplier-setup` and its blueprint.

**Needs:** 2026-12-05: Update a workflow from the repo it was installed from; 2026-12-19: Workflow facets from a declared list; 2026-12-20: Workflows name their next workflows in a checked chain; 2026-12-20: An approved run hands its output to the next workflows; 2026-12-20: A worked chain from supplier terms to supplier setup

Files: [`scripts/workflow_updates.py`](scripts/workflow_updates.py), [`tests/test_workflow_updates.py`](tests/test_workflow_updates.py), [`tests/test_extensions_manifest.py`](tests/test_extensions_manifest.py), [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md), [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md), `CHANGELOG.md`.

**Do:** nothing. When you run `workflow_updates.py plan` by hand, read its stderr as well as its JSON: a facet line there means keep your own value when you merge `workflow.json`.

## 2026-12-20: A worked chain from supplier terms to supplier setup

A third worked workflow, [`examples/workflows/supplier-setup/`](examples/workflows/supplier-setup/), takes `supplier-terms`' approved review and drafts a supplier set-up checklist (`function: finance`, `process: drafting`). It has one line per set-up rule, each citing the line of the review it comes from, and the rules the review marks Not met are listed under Open. Its gate reads the checklist's sources as paths inside its own folder, so a sample input and a handed-off copy in `inbox/` both resolve, and it refuses a path outside that folder. It refuses a checklist drafted from a review whose `Approved by:` line is blank, so whoever approves the terms review signs it before the run is approved. [`examples/workflows/supplier-terms/workflow.json`](examples/workflows/supplier-terms/workflow.json) now names `next: ["supplier-setup"]`, and `python3 scripts/workflows.py chain supplier-terms --dir examples/workflows` prints the two steps. Approving a `supplier-terms` run now needs `--output`. The record tests and the workflow-learning eval setup strip `next` from the single copy they make.

**Needs:** 2026-12-20: Workflows name their next workflows in a checked chain; 2026-12-20: An approved run hands its output to the next workflows

Files: [`examples/workflows/supplier-setup/`](examples/workflows/supplier-setup/), [`examples/blueprints/supplier-setup.md`](examples/blueprints/supplier-setup.md), [`examples/workflows/supplier-terms/workflow.json`](examples/workflows/supplier-terms/workflow.json), [`examples/workflow-learning/setup_case.py`](examples/workflow-learning/setup_case.py), [`tests/test_example_workflows.py`](tests/test_example_workflows.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`tests/test_check_blueprint.py`](tests/test_check_blueprint.py), [`docs/specs/017-workflow-facets-and-chains/PLAN.md`](docs/specs/017-workflow-facets-and-chains/PLAN.md), [`docs/specs/017-workflow-facets-and-chains/TASKS.md`](docs/specs/017-workflow-facets-and-chains/TASKS.md), `CHANGELOG.md`.

**Do:** if you install `supplier-terms`, copy `supplier-setup` and its blueprint beside it: `supplier-terms` now fails its check without it, and the workflows pack doesn't yet follow `next` when it installs one alone. When you approve a `supplier-terms` run, fill in the review's `Approved by:` and `Date:` lines first, then pass `--output`: `supplier-setup` refuses a review handed on with those lines blank.

## 2026-12-20: An approved run hands its output to the next workflows

An approved run of a workflow with `next` now hands its approved file on by itself. [`scripts/workflow_runs.py`](scripts/workflow_runs.py) `record` and `approve` take `--output FILE`, the file inside the workflow's `output` folder. It's needed for a yes when there's a `next`, and refused with no `next` or with any answer but yes. Before writing anything, it checks every receiver: the workflow is there and not retired, it declares the sender's restricted data, its `inputs` folder is inside its own with no symbolic link on either path, and nothing is already at the copy's name. Any refusal copies nothing, and an `approve` it refuses leaves the run waiting. Each receiver then gets a copy in its `inputs` named `from-<workflow>-<run>-<file>`. Both workflows' records get a `handoff` line (names, paths and SHA-256, never content), and those lines don't count as runs. One line per receiver says what starts next: `ask` or `start` in chat as its `on_handoff` says, an issue opened with `gh issue create` and the loop's ready label for a loop-only receiver, or `waits` for a schedule. If `gh` fails, it says so in one line and exits 1, and the copy stays. If `gh` exits 0 with no issue link, it also exits 1, and says to look for the issue before starting the run by hand. [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md) passes `--output` and acts on each line in a new step 8. A loop run, approved by its merge through `settle`, hands nothing on yet.

**Needs:** 2026-12-20: Workflows name their next workflows in a checked chain

**Controls:** SA-9

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`docs/building-workflows.md`](docs/building-workflows.md), [`workflows/README.md`](workflows/README.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), `CHANGELOG.md`.

**Do:** pass `--output` when approving a run of a workflow that has `next`. Until then, `record` and `approve` refuse that run's yes.

## 2026-12-20: Workflows name their next workflows in a checked chain

A workflow can now name in `workflow.json` the workflows that take its approved output: `next`, a list of one or more workflow names beside it, and `on_handoff`, `ask` or `start`. [`scripts/check_workflow.py`](scripts/check_workflow.py) fails a `next` or `on_handoff` of any other shape with one line, and a name holding `/`, `\`, `..` or `:` is no workflow's name, there or in `workflows.py show`. It walks every step downstream and fails a step that isn't a workflow beside it, a retired step, or a loop, naming the chain as `a -> b`. It reads `restricted_data` as a set of categories (`none` is the empty set), and fails a step that moves a category into a workflow that doesn't declare it, naming both workflows and the categories missing. `python3 scripts/workflows.py chain <name>` prints the chain through a workflow, upstream to downstream, one line per step: name, owner, approver and `runs`. [`scripts/workflow_runs.py`](scripts/workflow_runs.py) `hold` now checks a drafted change with each `workflow.json` beside the workflow in its export, so a workflow with `next` can still be held. Nothing hands off yet: copying the approved output to the next workflow comes later.

**Needs:** 2026-12-19: Workflow facets from a declared list

Files: [`scripts/check_workflow.py`](scripts/check_workflow.py), [`scripts/workflows.py`](scripts/workflows.py), [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`workflows/README.md`](workflows/README.md), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-20: CI builds the dev container on Linux

A new CI job, `dev container on linux`, builds and starts the dev container on Ubuntu with the dev container CLI for every pull request and push to main, then runs `check_setup.py`, `git status` and `tests.test_line_endings` and `tests.test_agent_hooks` inside it. A base image or a feature that stops building now fails a check the day it happens; the Yarn source that broke the build went unnoticed until someone opened the container. It isn't a required check yet.

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-19: Workflow facets from a declared list

Workflows are now grouped by facets, from one declared list. [`workflows/facets.json`](workflows/facets.json) declares each facet, whether it's required and its allowed values, each with a one-line description. It ships with `function` (required: finance, operations, sales, people, compliance, customer service) and `process` (optional: intake, review, scoring, drafting, reporting). Each `workflow.json` carries `"facets"`. [`scripts/check_workflow.py`](scripts/check_workflow.py) fails a workflow with no value for a required facet, with a facet the file doesn't declare, or with a value not on its facet's list, and names the allowed values. Only an exact match passes. It reads the `facets.json` beside the workflow's folder where there is one, else the factory's. `python3 scripts/workflows.py list` shows each workflow's facets in a new last column. `--facet function=finance`, which can be repeated, lists only the workflows that match every pair, and exits 1 on a facet or value the file doesn't declare. Both examples and the check's fixture now carry facets, and the `workflows` extension places [`workflows/facets.json`](workflows/facets.json). The factory-floor mod's list fixture gains the empty facets column, and the mod goes to 0.13.1. The pane itself is unchanged.

**Needs:** 2026-12-18: Workflows can be turned on in a smaller factory, as an extension; 2026-11-29: A Workflows view in factory-floor

Files: [`workflows/facets.json`](workflows/facets.json), [`workflows/README.md`](workflows/README.md), [`scripts/workflows.py`](scripts/workflows.py), [`scripts/check_workflow.py`](scripts/check_workflow.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`extensions/workflows/extension.json`](extensions/workflows/extension.json), the two example workflows' and [`tests/fixtures/check-workflow/workflow.json`](tests/fixtures/check-workflow/workflow.json)'s `workflow.json`, [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), factory-floor's [`hooks/fixtures/workflows/expected.tsv`](examples/mods/factory-floor/hooks/fixtures/workflows/expected.tsv), [`hooks/workflows.test.ts`](examples/mods/factory-floor/hooks/workflows.test.ts) and [`plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), `CHANGELOG.md`.

**Do:** add a `function` value to each of your workflows' `workflow.json`, as `"facets": {"function": "..."}`. Until it has one, `check_workflow.py` fails it. Then edit [`workflows/facets.json`](workflows/facets.json) to fit your own teams. If you take this by copying files rather than through the `workflows` extension, copy [`workflows/facets.json`](workflows/facets.json) too: without it, every workflow fails the check.

## 2026-12-19: The proxy's thread-count test waits for its stand-in

`test_past_32_connections_at_once_the_proxy_answers_503_and_starts_no_thread_for_them` counted threads right after opening 32 connections, before the test's stand-in registry had started a thread for the last of them, so about one run in 20 read one thread high and failed the required `checks` job. It now waits until the stand-in has started all 32. The proxy is unchanged.

Files: [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-19: Context connector on Windows

On Windows the context connector's server now starts. Before, it was run through `/usr/bin/env` and `/bin/sh`, which Windows hasn't got, so every lookup failed. It now runs through Git for Windows' `env.exe` and `bash.exe`, both found from what `git --exec-path` names, with the same unset names, command text and environment as on macOS and Linux. Where either isn't there, `run` stops at start with one `ERROR` line naming it and takes no issue. The test that runs the server's command in a real shell now runs on Windows too.

**Needs:** 2026-12-05: A context connector looks business terms up, definitions only; 2026-12-17: The test suite runs on Windows

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-12-19: The dev container builds again, and starts on Windows

The dev container stopped building: its base image lists Yarn's package source, whose signing key `apt` can't check, so `apt-get update` failed. The Dockerfile now removes that source first; nothing here uses Yarn. On Windows it also failed at its first start, since the shared folder shows inside the container as owned by `root` and git refused it as `vscode` (`fatal: not in a git directory`). Its setup now marks the workspace safe for git before pointing git at the hooks. Checked on Windows 10 with Docker Desktop: it builds, starts, and `check_setup.py` passes on a clone made with `core.symlinks=true`.

Files: [`.devcontainer/Dockerfile`](.devcontainer/Dockerfile), [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json), [`.devcontainer/README.md`](.devcontainer/README.md), [`tests/test_devcontainer.py`](tests/test_devcontainer.py), `CHANGELOG.md`.

**Do:** if you use the dev container, rebuild it (**Dev Containers: Rebuild Container**, or `devcontainer up --workspace-folder . --remove-existing-container`).

## 2026-12-19: The timed-out eval test gives its stub time to open a pull request

`test_a_timed_out_start_that_opened_a_pull_request_scores_it` gave the start command 1.8 seconds, and on a slow Windows runner the stub factory's git commands hadn't opened its pull request by then, so the Windows suite failed at random. It now gives 15 seconds, and the test takes that long on every platform.

Files: [`tests/test_eval_factory.py`](tests/test_eval_factory.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-18: Workflows can be turned on in a smaller factory, as an extension

[`extensions/workflows/extension.json`](extensions/workflows/extension.json) lists what turning workflows on copies from this repo: the five workflow skills, the seven scripts they run, [`docs/building-workflows.md`](docs/building-workflows.md), the two examples and their blueprints, the standalone tests, and the rows for the skills and scripts tables. The examples also come as a ready-made pack in that factory's workflows folder, each with its blueprint. A smaller factory's `scripts/extensions.py add workflows` reads it and opens a pull request there. [`tests/test_extensions_manifest.py`](tests/test_extensions_manifest.py) fails if a file it names moves, a link it carries breaks where it lands, or the tests it copies stop passing with only that factory's core beside them.

So that every link lands there, three pointers to this factory's own features moved. [`workflows/README.md`](workflows/README.md) no longer points at the factory floor mod; its README has the Workflows view. The example workflows' READMEs name the `build-workflow` skill instead of linking a path that breaks once copied into [`workflows/`](workflows/). The workflow-learning eval's folder is named in [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), which acts on the switch, rather than in the docs.

Files: [`extensions/README.md`](extensions/README.md), [`extensions/workflows/extension.json`](extensions/workflows/extension.json), [`tests/test_extensions_manifest.py`](tests/test_extensions_manifest.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`workflows/README.md`](workflows/README.md), [`docs/building-workflows.md`](docs/building-workflows.md), the two example workflows' READMEs, [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), `CHANGELOG.md`.

**Do:** nothing. Moving or renaming a workflow skill, script, doc or example now means updating `extension.json` in the same change.

## 2026-12-18: Changes a person left in a blocked issue's checkout are kept

A run that took an issue again wiped every change nobody had committed in its checkout, a person's edits to a blocked issue's checkout included, and logged it as `planner edited files; discarded`. Now the run looks before any agent. Changes a run cut short left, its row still `working` (a loop killed outright or ended by a Ctrl-C), are discarded and logged as that run's, and a run stopped by a failing token command discards its own at once. Any others, an issue paused with `stop` included, are kept, and the issue blocks, its comment naming the files and saying to commit them to `loop/issue-N` or discard them, in place of "fix the ticket". Pat ruled it, 2026-12-18.

**Needs:** 2026-12-04: Reviewer flags a self-contradicting plan

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** to pause the loop and edit an issue's checkout yourself, use `stop`, not a Ctrl-C. An issue whose checkout holds your own edits then blocks instead of losing them: commit or discard them, then put it back.

## 2026-12-18: The loop's own tests pass again inside its sandbox

Five tests of the loop's agent records, added with the loop that ends a killed loop's agents, need `ps` to read a process. The loop runs `test_command` inside `sandbox-exec` on macOS, which refuses to start `ps`, so they failed there and blocked every factory issue the loop built, whatever it changed. They now skip with a reason where `ps` can't read a process, and still run everywhere it can, CI included.

Files: [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-18: Text files check out with LF on Windows

A clone made with Git for Windows' `core.autocrlf=true` wrote every text file with CRLF, so `sh` stopped on [`.claude/hooks/python.sh`](.claude/hooks/python.sh) and [`.githooks/pre-commit`](.githooks/pre-commit) with `syntax error near unexpected token 'in'`, and git in the dev container listed hundreds of files as changed. A new [`.gitattributes`](.gitattributes) holds `* text=auto eol=lf`, so text files check out with LF whatever `core.autocrlf` says, and binary files are left as they are. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)'s *On Windows* says so.

Files: [`.gitattributes`](.gitattributes), [`tests/test_line_endings.py`](tests/test_line_endings.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** in an existing Windows clone, commit or stash any work of your own, then run `git rm --cached -r -q .` and `git reset --hard`. Elsewhere, nothing.

## 2026-12-18: The factory dashboard starts a Python that works on Windows

On Windows the factory dashboard ran `python3`, which there is usually the Microsoft Store's alias, so the pane said `Last refresh: the script exited 49`. It now tries `python`, then `python3`, then `py -3` on each read, the same rule as [`.claude/hooks/python.sh`](.claude/hooks/python.sh), and runs [`scripts/dashboard_data.py`](scripts/dashboard_data.py) with the first that is Python 3.9 or newer. With none, the pane says no Python 3.9 or newer was found and to run `python scripts/check_setup.py`. Its hints name `python` there too. Elsewhere it runs `python3` as before.

Files: [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/register.tsx`](examples/mods/factory-dashboard/hooks/register.tsx), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/hooks/pane.test.ts`](examples/mods/factory-dashboard/hooks/pane.test.ts), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-18: A loop killed outright no longer leaves its agent running

A loop stopped by `kill -9`, a crash or a power cut couldn't end the agents it was running, which work in sessions of their own, so a build agent carried on editing the issue's checkout with nobody watching. Now each running agent is recorded in `.loop/agent-<pid>.json`, and the next `run` or `run-one` ends any whose loop is gone, with everything in its session, before taking an issue, and logs a `CLEANUP` line. It ends one only while the pid still runs with the start time and command line recorded, and leaves alone an agent whose loop is still running. The same covers the agents a `run-one` stopped by Ctrl-C leaves. Not on Windows, where `ps` can't read a process's start time.

**Needs:** 2026-12-03: Run one named issue with run-one; 2026-12-12: The loop's forge is a tracker and a code host

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_loop_windows.py`](tests/test_loop_windows.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-18: The changelog entry is part of every change, whatever the ticket's Scope says

[`AGENTS.md`](AGENTS.md) now says that a change's `CHANGELOG.md` entry, and a folder README's row for a file it adds, are always in scope: a ticket's **Out** can't rule them out, and its **In** doesn't name them, since naming `CHANGELOG.md` would hold the ticket behind every running issue. Before, a ticket saying "every other file is out" and the rule asking for a changelog entry disagreed, and the agent picked one. [`steering/tickets.md`](steering/tickets.md) and the loop-task issue template say the same.

Files: [`AGENTS.md`](AGENTS.md), [`steering/tickets.md`](steering/tickets.md), [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-18: The Windows suite is a required check

The `suite on windows` job in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) now fails when a test fails, where before it stayed green and only listed the failures, and it's a required check on `main`, so a pull request, a loop's included, can't merge while the suite fails on Windows. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) has a section, *On Windows*, on what the factory needs there, what doesn't run there and what happens instead.

**Needs:** 2026-12-17: The guard runs on Windows where python3 is the Store's alias; 2026-12-17: The test suite runs on Windows

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** if your copy changes the suite, run [`scripts/windows_suite.py`](scripts/windows_suite.py) on Windows or read the job's summary before merging. A copy with its own required checks adds `suite on windows (python 3.13)` to them if it wants the same.

## 2026-12-17: The guard runs on Windows where python3 is the Store's alias

On Windows, python.org's Python installs no `python3`, so `python3` is usually the Microsoft Store's alias, which prints "Python was not found" and exits 49. Every hook in [`.claude/settings.json`](.claude/settings.json) ran `python3`, and Claude Code reads any exit but 2 as a non-blocking error, so on such a machine the guard never ran and every tool call went through unchecked. Each hook now runs its script through [`.claude/hooks/python.sh`](.claude/hooks/python.sh), which on Windows tries `python`, then `python3`, then `py -3`, and uses the first that runs Python 3.9 or newer, so the usual python.org install starts one Python to check and none of the Store's aliases. Elsewhere it runs `python3` as before. With none, the guard refuses every tool call and says why, the session start says so, and the other hooks carry on. The guard also refuses where `python.sh` itself is missing. [`.githooks/pre-commit`](.githooks/pre-commit) runs the proposal gate through it too, and [`scripts/check_setup.py`](scripts/check_setup.py) has a `hooks' python` line, asked of the launcher, that fails where it finds none.

**Controls:** SA-9

Files: [`.claude/hooks/python.sh`](.claude/hooks/python.sh), [`.claude/settings.json`](.claude/settings.json), [`.githooks/pre-commit`](.githooks/pre-commit), [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`tests/test_pre_commit.py`](tests/test_pre_commit.py), `CHANGELOG.md`.

**Do:** take [`.claude/hooks/python.sh`](.claude/hooks/python.sh) with this. If your copy changed a hook command in [`.claude/settings.json`](.claude/settings.json), write its `python3 "$f"` as `sh "${CLAUDE_PROJECT_DIR:-.}/.claude/hooks/python.sh" "$f"`, with `--closed` for a hook that must refuse when it can't run. On Windows, run `python scripts/check_setup.py` and check its `hooks' python` line passes.

## 2026-12-17: The test suite runs on Windows

The whole suite now runs on Windows. Text is read and written as UTF-8, paths compare as paths, Git's bash runs the shell lines rather than WSL's, a temp folder a process still holds fails within a minute instead of hanging, and each test that needs what Windows lacks (macOS's `sandbox-exec`, POSIX sessions, signals and process groups, `pwd`) skips with a reason naming it. The tests build no `.exe`: an unsigned one named like a well-known tool, made in a temp folder and run, is what endpoint security on a company machine stops. So a test's stand-in `gh` goes through `SANVIO_GH_STANDIN` on every OS, and [`tests/stand_ins.py`](tests/stand_ins.py)'s `install()` refuses a `gh` without its test, so the variable is set for that test alone. A stand-in `az` gets an `az.cmd` beside it on Windows, a line of text that runs it, so the scripts find it with `shutil.which` the way they find the Azure CLI's own `az.cmd`. A test whose stand-in for another program, such as `claude`, `codex` or `tmux`, has to start by name or by a path skips on Windows. And on Windows the tests take off `PATH` each folder holding a real agent the loop starts by name, so a test whose stand-in isn't found fails or skips instead of starting a real, signed-in agent session, as it did before. A workflow step a test runs through bash gets this Python for `python3`, since on Windows `python3` is often the Microsoft Store's alias, and a test that builds a path past 260 characters skips where Windows long paths are off.

Fixes for Windows itself. In [`.claude/hooks/guard.py`](.claude/hooks/guard.py): a loop agent's shell command naming the factory's private folders by a drive path (`C:\...` or `/c/...`) is now refused there, as it already was on macOS and Linux, and a held build may name Git bash's `/dev/null` and `/tmp`, which it refused. In [`scripts/loop.py`](scripts/loop.py), a command the loop runs with a time limit, such as `test_command`, a state sink or `claim_command`, now has its whole process tree ended when the limit passes; on Windows only `cmd.exe` was ended and the loop then waited on its children, so the limit wasn't kept. And the unattended marker refuses a link already at its path on Windows too, where creating the file followed a dangling link and made its target. [`scripts/run_tests.py`](scripts/run_tests.py) tries its status file's replace again for a moment when Windows refuses it, as it does while the factory-floor pane has the file open, where before the run gave up its status file. [`examples/eval-adapters/label-and-wait.py`](examples/eval-adapters/label-and-wait.py) starts `gh` through `SANVIO_GH_STANDIN` too. And [`scripts/windows_suite.py`](scripts/windows_suite.py) runs a test class of more than 150 tests in pieces of its own by test name, since `test_loop`'s `TestAPass` alone ran past a piece's timeout on Windows.

**Needs:** 2026-12-17: A Windows path in an agent's command line keeps its backslashes; 2026-12-17: A test can stand in for gh with SANVIO_GH_STANDIN; 2026-12-17: The Windows suite's summary shows on Windows; 2026-12-16: A reviewer that fails to run on green tests no longer costs a rebuild; 2026-12-16: The whole suite runs on Windows in CI

**Controls:** AC-5, AU-9, CM-3, SA-9

Files: [`tests/stand_ins.py`](tests/stand_ins.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/run_tests.py`](scripts/run_tests.py), [`scripts/windows_suite.py`](scripts/windows_suite.py), [`tests/test_stand_ins.py`](tests/test_stand_ins.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`examples/eval-adapters/label-and-wait.py`](examples/eval-adapters/label-and-wait.py), the scripts under [`scripts/`](scripts/) and the tests under [`tests/`](tests/) that read or write text or start a program, `CHANGELOG.md`.

**Do:** if your copy skips starter tests on Windows with a list of its own, delete it once this is in. A test of your own that installs a stand-in `gh` passes its test: `stand_ins.install(folder, "gh", source, test=self)`.

## 2026-12-17: An empty test_command skips the loop's tests

`"test_command": ""` in a [`loop.json`](loop.json) now runs no tests, so a team can start the loop before its project has tests, or without waiting on a slow suite. A round then passes on the reviewer alone, and the reviewer is told no tests ran. The change is marked untested in the log (`tests skipped`), `status.json` and `.loop/history.jsonl` (`skipped`), the pull request (an *Untested* line in place of its Tests section) and the issue comment. A project's own `loop.json` may now set it empty; one with no `test_command` at all is still refused, since the default tests the factory, not the project. `auto_merge` merges nothing while it's empty, `test_first` is refused at `run`, and a caller project still has to set one. Tests stay on by default.

**Needs:** 2026-12-16: A reviewer that fails to run on green tests no longer costs a rebuild; 2026-12-11: The loop works a project on Azure Repos; 2026-11-29: A failing run moves up to a stronger model once; 2026-11-23: The loop's review blocks on review-pr's list; 2026-11-17: The loop holds a checkout to its control register; 2026-11-17: A caller's commands are the factory's

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), `CHANGELOG.md`.

**Do:** nothing. Set `"test_command": ""` only where you want the reviewer to be the only check.

## 2026-12-17: A Windows path in an agent's command line keeps its backslashes

On Windows, a command line in [`loop.json`](loop.json), such as `"agent": "\"C:\\Program Files\\Claude\\claude.exe\" -p"`, is now split the way Windows reads it: the backslashes stay, and the quotes around a word come off. Before, it was split by POSIX rules, which read each backslash as an escape, so `C:\tools\claude.exe` became `C:toolsclaude.exe` and the agent couldn't start. The same goes for `claim_command`. And `claude.exe` or `claude.cmd` is now recognised as claude on Windows, so it gets claude's guard, settings, output format and account check, where before it was treated as some other tool. Nothing changes on macOS or Linux.

**Needs:** 2026-11-11: The loop's files and guard on Windows; 2026-12-05: A project can be marked confidential

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop_windows.py`](tests/test_loop_windows.py), `CHANGELOG.md`.

**Do:** nothing. On Windows, a `claude` installed with npm still has to be named `claude.cmd` in a command line: Windows finds a bare name only when it's an `.exe`.

## 2026-12-17: A test can stand in for gh with SANVIO_GH_STANDIN

Every `gh` call the scripts in [`scripts/`](scripts/) make now gets its program from one place, `gh_argv()` in [`scripts/loop.py`](scripts/loop.py). Set `SANVIO_GH_STANDIN` to a Python file and each call runs that file on the same Python, with the arguments, environment, working folder, stdin and timeout it always had, so a stand-in for `gh` can work on Windows, where a script named `gh` on `PATH` isn't found. With it unset or empty they run `gh` as before. A file that isn't there fails the call and never falls back to the real `gh`, and [`scripts/check_setup.py`](scripts/check_setup.py) counts `gh` as installed when the file exists. It's for tests and carries the same trust as `PATH`: whoever sets it picks what runs as you. A test now fails if a script starts `gh` any other way. The tests' own stand-ins don't use it yet.

**Needs:** 2026-12-14: A private copy can share its company record, and the hook checks where it goes; 2026-12-13: The review rules write the AWS requirement pack and the DevOps agent's files; 2026-12-12: An exception isn't filed as a public issue unless you say so; 2026-12-12: The loop can run on a GitHub token from a command; 2026-12-11: Exceptions with a reason, a date and an issue; 2026-12-05: Standup asks for your yes on a drafted workflow change, and only your command proposes or opens it; 2026-11-28: Where an issue's time went, ready to merged; 2026-11-20: A review thread per blocking finding

**Controls:** AC-5, CM-3, SA-9

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/eval_factory.py`](scripts/eval_factory.py), [`scripts/forge.py`](scripts/forge.py), [`scripts/review_grade.py`](scripts/review_grade.py), [`scripts/review_rules.py`](scripts/review_rules.py), [`scripts/review_threads.py`](scripts/review_threads.py), [`scripts/wait_times.py`](scripts/wait_times.py), [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`tests/test_gh_launcher.py`](tests/test_gh_launcher.py), [`tests/test_review_rules.py`](tests/test_review_rules.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. If your copy has a script of its own that starts `gh`, use `loop.gh_argv([...])` there and add its call to `call_sites()` in [`tests/test_gh_launcher.py`](tests/test_gh_launcher.py), or that test fails and names it.

## 2026-12-17: The Windows suite's summary shows on Windows

The `suite on windows` job's run summary was empty: every piece ran, then [`scripts/windows_suite.py`](scripts/windows_suite.py) raised `UnicodeEncodeError` printing it, because a Windows console's encoding can't encode some characters tests print, and the step's `continue-on-error` kept the job green. It now writes the summary as UTF-8. The first full run's results are on #1052.

**Needs:** 2026-12-16: The whole suite runs on Windows in CI

Files: [`scripts/windows_suite.py`](scripts/windows_suite.py), [`tests/test_windows_suite.py`](tests/test_windows_suite.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-16: Planted branches check review-pr before a pull request opens

[`examples/ci/evals-planted/`](examples/ci/evals-planted/) holds seventeen made-up branches for
[`scripts/eval_agents.py`](scripts/eval_agents.py): one per `look-for` rule in [`review-rules.json`](review-rules.json),
three for operations changes (a migration with no way back, a deploy with
rollback switched off, an alarm and a health check removed), and a clean one.
Each planted problem has to be found, and graded a block except for the
rollback and the alarm, so a failing case names the rule or kind the skill
missed. Each case's session runs in a fresh folder of its own, with a case's
new `isolate` list naming the tracked files it gets, and a `claude` session is
held there, so it can't read the case's name or its expected answers. The [`review-pr`](skills/review-pr/SKILL.md) skill now checks a diff against
the `look-for` rules where the repo has [`review-rules.json`](review-rules.json), the `api-*` ones at the
level [`steering/api-security.md`](steering/api-security.md) sets each (a removed feature's routes above `off`, the rest at `enforced` or
`hardened`), and against
those operations kinds. Its list of what blocks is unchanged.
[`docs/aws-review-agents.md`](docs/aws-review-agents.md) says to run the skill on a branch before
its pull request opens.

**Controls:** AC-5, CM-3

Files: [`examples/ci/evals-planted/`](examples/ci/evals-planted/), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`scripts/eval_agents.py`](scripts/eval_agents.py),
[`docs/aws-review-agents.md`](docs/aws-review-agents.md), [`examples/ci/README.md`](examples/ci/README.md),
[`tests/test_eval_agents.py`](tests/test_eval_agents.py), `CHANGELOG.md`.

**Do:** run `python3 scripts/eval_agents.py examples/ci/evals-planted --save`
once. It spends model tokens. Any failing case names a rule the skill still
misses.

## 2026-12-16: A reviewer that fails to run on green tests no longer costs a rebuild

A reviewer that exited non-zero counted as FIX, so a round whose tests had passed went back to the build. Now, when the tests pass and the reviewer fails, [`scripts/loop.py`](scripts/loop.py) runs it once more with the same prompt and the same reviewer, a stepped-up one included, if the branch is still on the commit it read and nothing was left in the worktree. A retry that exits 0 is the round's review. A second failure, a first one that timed out, was refused, couldn't start or wasn't found, or a branch that changed under it, blocks the issue with the round and the exit code, never the reviewer's output, and writes no `review.md` and no verdict. A stop file before the retry stops the run, and a run over its budget blocks. When the tests failed, a failed review still counts as FIX.

**Needs:** 2026-12-04: The loop's reviewer sees its last review, and a reversal stops the issue; 2026-12-05: A context connector looks business terms up, definitions only; 2026-11-29: Models by path and size; 2026-11-29: VALIDATE's time is split into its parts

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. An issue blocked this way needs its reviewer looked at, then put it back.

## 2026-12-16: The whole suite runs on Windows in CI

CI has a new job, `suite on windows (python 3.13)`, that runs every test on `windows-latest` on each pull request and push to `main`. [`scripts/windows_suite.py`](scripts/windows_suite.py) runs it in pieces, each module, and a large one by class, as a process of its own with 25 minutes each, four at a time, so a test that hangs costs only its own piece, and a minute before its limit a piece writes every thread's stack to its output, so the hang says where it is. The job doesn't block a merge yet: when tests fail it still passes, and its run summary lists each piece's result, where a piece that timed out stopped, and the failures grouped by the last line of their traceback, with each piece's output kept as an artifact for 30 days. It measures what #1052 fixes, so the starter passes on Windows itself and a copy there no longer needs its own skip list. The existing `loop on windows` job is unchanged.

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`scripts/windows_suite.py`](scripts/windows_suite.py), [`tests/test_windows_suite.py`](tests/test_windows_suite.py), `CHANGELOG.md`.

**Do:** nothing. If your copy runs on Windows and skips starter tests with a list of its own, keep it until #1052 lands, then delete it.

## 2026-12-16: Loop agents can't read the factory's private folders

A claude build or tester [`scripts/loop.py`](scripts/loop.py) starts no longer reads the factory's own `company/`, `local-data/`, `.inbox/` or [`factories/`](factories/). For a factory issue's and a project's, the loop now passes Claude Code deny rules on those folders and adds them to the sandbox's `denyRead` where `network_allow` turns it on. For a factory issue's, it also runs the factory clone's own [`.claude/hooks/guard.py`](.claude/hooks/guard.py) beside the worktree's, with a new `--factory` flag naming the factory's folder, so nothing the agent writes in its worktree changes where the guard looks. The guard refuses a Read, Edit, Write, Grep, Glob or shell command that names a path in them, in any letter case and through a link, and a Grep or Glob searching the factory's folder or one above it, a Mac's `/System/Volumes/Data` included. A Glob starting at `/` or `~` with a wildcard in its first part is now read from there, which also refuses it in a headless run or a held caller build. The worktree's own files, a project's `company/` among them, and a person's own session read as before. Without the sandbox nothing holds the agent's shell: the guard's check of a command is a backstop, and a search from `~` or `/`, a path a command builds at run time, reaches by `cd` and then a relative path, splits with quotes or escapes, or names with wildcards, isn't seen. The `security-reviewer` subagent's shell gets no pass in a loop agent's session, so a build can't use it to run commands its own session refuses. The test, generate and setup commands' sandbox now denies [`factories/`](factories/) too. A `codex` agent loads no guard, so none of this holds for it, and a Claude Code reached through a command not named `claude` gets only the worktree's guard.

**Needs:** 2026-11-16: A caller's build is held to its worktree

**Controls:** AC-5, AU-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`scripts/loop.py`](scripts/loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. An agent that needs something from `company/` gets it in the issue's text. If your loop's `agent` is `codex`, know that it isn't held out of these folders.

## 2026-12-16: respond-to-review triages findings by severity and worth

The [`respond-to-review`](skills/respond-to-review/SKILL.md) skill no longer proposes a fix for every
correct finding from an outside review agent. Each such finding gets a severity (`critical`, `high`, `medium`
or `low`, assigned with a reason when the reviewer gives none), and a `Valid`
one is fixed only at or above the project's threshold. Two new verdicts:
`Valid, not worth it`, answered with a reply and never a code change, and
`Ask`, left for you with a question. A finding you defer is filed with
`scripts/review_rules.py except`, dry run first, on its own yes.
[`docs/aws-review-agents.md`](docs/aws-review-agents.md) has the order the rules apply in.

**Controls:** CM-3

Files: [`skills/respond-to-review/SKILL.md`](skills/respond-to-review/SKILL.md), [`docs/aws-review-agents.md`](docs/aws-review-agents.md), [`tests/test_skills.py`](tests/test_skills.py), `CHANGELOG.md`.

**Do:** nothing, unless you want a threshold other than medium: set `review_severity_threshold` in the project's `.studio-project.yaml`.

## 2026-12-15: The loop won't commit or push a path under `company/`

The loop commits a round with git hooks off, so [`.githooks/pre-commit`](.githooks/pre-commit)'s refusal of `company/` never ran there, and a build that forced `company/COMPANY.md` into the index with `git add -f` had it committed, pushed and put in a pull request. Now, for a factory issue, [`scripts/loop.py`](scripts/loop.py) won't commit or push a path under `company/`, in any letter case, even in a private copy whose hook would allow it. Before it commits a round, or what a build or tester stopped over its token budget had made, it checks the index against the commit the branch was cut from. Before it pushes, it checks every commit the push sends, merges included, from the merge base with origin's base, so a record the build, the test command or a person committed is caught too, even one a later commit took away again, and it pushes the commit it checked. The merge it makes to keep both `CHANGELOG.md` entries gets the same check before its push, and is kept unpushed with an `ERROR` line if it fails. The issue blocks with a log line and a comment naming the path, and nothing is pushed or opened for that round. A record the base already tracks and the branch leaves alone still passes, even after the base changes it, a deletion passes, and a project's own `company/` folder isn't checked.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. If an issue blocks on this, take the record out of its worktree's index, reset `loop/issue-N` to the base, then put the issue back.

## 2026-12-14: Narrow test_command before a first loop run

*Make it yours* in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) now says to narrow
`test_command` before a first loop run, since the default runs the whole suite
every round. The `test_command` row and the README's
[`scripts/loop.py`](scripts/loop.py) row point to it.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`README.md`](README.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-14: A High-risk issue can go on the loop with a yes for that issue

[`steering/tickets.md`](steering/tickets.md) and the [`loop-control`](skills/loop-control/SKILL.md) skill said only a Low or Medium risk issue goes on the loop. Now a High-risk one may, when the person who owns the work says yes to that issue by number, knowing it's High, and its pull request gets their own review before it merges. Critical never does, nor an issue with a Human Approval section. The loop itself is unchanged: it never read the risk.

Files: [`steering/tickets.md`](steering/tickets.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-14: A private copy can share its company record, and the hook checks where it goes

`company/` stays gitignored, so `git add -A` never stages it. A private copy shares the record with its team by adding it once with `git add -f company/`, and the README's *Where things live* says how, how to stop, and what sharing it exposes. With the hooks on, [`.githooks/pre-commit`](.githooks/pre-commit) refuses a commit holding `company/`, in any case, unless GitHub says every URL `origin` pushes to, `pushurl` and `pushInsteadOf` included, is private or internal; the public Sanvio Factory counts as public without asking. For a private repo `gh` can't reach, a person who has checked it vouches with `git config --local sanvio.private <that push URL>`, once for each push URL, which holds only while origin pushes there and is never read from global config. The refusal points at the README rather than printing that command, and never prints a token from the URL. A `company/` staged as a repo of its own is refused anywhere. [`scripts/check_setup.py`](scripts/check_setup.py) fails when a committed record's origin pushes to a public repo, written as https, ssh, `git+ssh` or scp-style, passes when every push URL is private, and warns when the record isn't gitignored and the copy isn't confirmed private, `gh` missing included. The hook sees commits, not pushes: a push to another remote isn't checked. Once committed, the record is readable by anything that runs git in the clone, the loop's test commands and every build agent included, so where agents mustn't see it, keep it in a company repo cloned in.

**Controls:** AC-5, SA-9

Files: [`.githooks/pre-commit`](.githooks/pre-commit), [`scripts/check_setup.py`](scripts/check_setup.py), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`steering/incidents.md`](steering/incidents.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_pre_commit.py`](tests/test_pre_commit.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), `CHANGELOG.md`.

**Do:** nothing. To share your company record with your team in a private copy, follow the README's *Where things live*.

## 2026-12-14: Daily trends as tables, by agent, with a detailed version

The factory-trends daily run now writes its trends as a table, one row per trend with yesterday's figure and the six days' sum side by side, instead of a sentence each. A detail the table can't hold goes in a sentence under it. A second table always splits the day's tokens and the loop's cost by agent (Claude, Codex, Gemini, a local model), read from the model each run and reply recorded; Kiro and agents used outside the loop and Claude Code keep no record here, and the note says so. To feed it, `dashboard_data.py`'s `by_day` entries in `loop_spend` and `conversations` now carry a `by_model` split; the schema stays 2, since only a field was added. Ask for the detailed version ("detailed trends", "the long version") and it adds three more tables: each of the seven days, yesterday's loop runs one by one, and the period's totals. Asked after the note is written, it adds them to that day's note.

Files: [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`examples/mods/factory-dashboard/hooks/sample.ts`](examples/mods/factory-dashboard/hooks/sample.ts), [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-14: Three managed settings hold on the administrator's file

[`docs/managed-settings-tested.md`](docs/managed-settings-tested.md) now records the run #632 asked for, on the real managed-settings file in `/Library/Application Support/ClaudeCode/`. All three hold on Claude Code 2.1.346: the sandbox refusing a command it can't sandbox, even when a session's own `--settings` allows unsandboxed commands; a managed MCP allowlist keeping an unlisted server from connecting; and a managed `env` value keeping the usage log on over a person's `export SANVIO_USAGE_LOG=off`. The sandbox holds shell commands only: file tools are held by permissions and the guard.

Files: [`docs/managed-settings-tested.md`](docs/managed-settings-tested.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To keep the usage log on or hold a team to approved MCP servers, an administrator's managed file is now a tested way to do it.

## 2026-12-13: Ticket check

Before the context reader and Shape, a reader now checks every ticket against itself and the repository. It looks for two statements that can't both hold: two in the ticket, or one the repository contradicts, such as a path in Scope that doesn't hold what the ticket says. A conflict writes no plan: the issue is blocked with a comment quoting both statements and asking which holds, and the history line's `reason` is `ticket-conflict`. The answer is in `.loop/issue-N/ticket-check.md`, `loop.log` has a `TICKETCHECK` line, and its usage is under the step `ticket-check`. A check that fails or gives no verdict goes on as if the ticket were consistent. It costs one read-only agent run each time Shape runs.

**Needs:** 2026-12-04: A plan that contradicts itself stops before the build; 2026-12-05: Every streaming Claude agent stops at the issue's token cap; 2026-12-13: A reviewer's plan conflict is checked before it blocks

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-13: A Depends on line accepts a merged pull request and another repo's issue

A `Depends on #N` that names a pull request no longer blocks the ticket as "isn't an issue". The ticket waits while the pull request is open and is taken once it's merged into `base`. One closed without merging, or merged into another branch, blocks it with a comment saying so. `owner/repo#N` is now read in that GitHub repo, where it was misread as this repo's `#N`. A pull request there counts once merged, an issue once a merged change closed it, and either one waits while open. A repo the loop's token can't read blocks the ticket with a comment naming the repo. `repo #N`, with a space, still means this repo's `#N`, and Azure Boards doesn't read `owner/repo#N`. The WAITING line in the log names another repo's dependencies, and the queue's `waiting_on` still lists only this repo's numbers.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/tickets.md`](steering/tickets.md), `CHANGELOG.md`.

**Do:** nothing. To depend on another repo, the loop's token needs read access to it.

## 2026-12-13: Factory nodes' boxes hold twelve lines

Each box on *Factory nodes* is taller, so a machine with several loops shows every line, *Reported* included, without scrolling inside the box.

**Needs:** 2026-12-13: Factory nodes' lines are all one height

Files: [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/nodes.json`](examples/usage-store/grafana/dashboards/nodes.json), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** rebuild your usage store's Grafana image.

## 2026-12-13: Factory nodes' lines are all one height

Each box on *Factory nodes* is now a table with no header, so every line is the same height whatever the number of lines, and a colored line is colored across the whole row. A stat panel stretched its lines to fill the box, so a box with few lines had tall, spread-out ones.

**Needs:** 2026-12-13: Factory nodes, a box for each machine

Files: [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/nodes.json`](examples/usage-store/grafana/dashboards/nodes.json), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** rebuild your usage store's Grafana image.

## 2026-12-13: Factory nodes, a box for each machine

A new Grafana dashboard, *Factory nodes*, shows each node as a box with its status colored (green working, grey idle, red silent or a loop died), a line for each running or dead loop with what it's doing now, a count of the stopped ones, the issues waiting, its last 7 days of runs and pull requests, its Claude plan and when it last reported. It refreshes every minute, and a Node picker narrows it. One query, [`examples/usage-store/queries/nodes-boxes.sql`](examples/usage-store/queries/nodes-boxes.sql), gives the lines for every node, and each repeated box reads only its own.

**Needs:** 2026-12-05: Factory health shows each machine's Claude plan and each loop's model

Files: [`examples/usage-store/queries/nodes-boxes.sql`](examples/usage-store/queries/nodes-boxes.sql), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/nodes.json`](examples/usage-store/grafana/dashboards/nodes.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** rebuild your usage store's Grafana image to get the board.

## 2026-12-13: Test commands can't write what runs later in your home folder or worktree

`test_command`, `generate_command` and `setup_command` in the Mac sandbox can still read, but no longer write, the files in your home folder that run later as you with no sandbox: Claude Code's `~/.claude` and `~/.claude.json`, the shells' startup files, login items under `~/Library/LaunchAgents`, and the settings of other coding agents and editors. This holds with `sandbox_strict` on or off; under strict, `~/.claude` could be written before. Nor can they write their worktree's own [`.claude/`](.claude/) or `.mcp.json`, which the next Claude Code session there loads, hooks included. Claude Code already refuses those writes from its own sessions, measured on 2.1.346, so a test command was the way left. Between them, these close both routes #995 names. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) lists every path.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if a project's tests write one of these files, such as a test that sets up a shell profile or a `.mcp.json`, point it at a temporary folder instead; under the sandbox the write now fails with `Operation not permitted`.

## 2026-12-13: Warn about network_allow entries anyone can register under

When `run` starts, each `network_allow` entry that anyone can register a host under, such as `github.io`, `pages.dev`, `herokuapp.com` or `co.uk`, gets one `WARN` line in `loop.log`. Allowing one lets the loop's agents reach any host someone puts there, so an allowed name could carry data out. The loop already refused a one-label entry such as `com`, and these passed that check. The list is short and built in, `SHARED_SUFFIXES` in [`scripts/loop.py`](scripts/loop.py), not the full Public Suffix List. A name under one, such as `myorg.github.io`, isn't warned about, and the run carries on either way.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if `loop.log` warns about an entry, replace it with the exact hosts you need under it, such as `myorg.github.io` for `github.io`.

## 2026-12-13: A caller's commands reach the network only through the loop's proxy

A caller project's `setup_command` now reaches the network only through a proxy the loop runs for it on one free port of `127.0.0.1`, and the same port of `::1`, outside the sandbox, which forwards to the domains in `network_allow` and their subdomains: `CONNECT` to port 443 and a plain `GET` on port 80, whose answer comes back while nothing more sent on that connection goes on, with the usual proxy variables pointing at it. It connects only where a name resolves to a public address, so an allowed name pointed at loopback, a private network or a cloud's metadata service gets nowhere, and it holds at most 32 connections at once. Anything else gets 403, and each host it refuses is one `NET` line in the log, at most 20 a command, naming the host alone. Its `test_command` and `generate_command` reach no network at all, loopback and name lookups included, and no caller command can open a TCP or UDP listener, only unix sockets in its own worktree and temp folder. The sandbox's profile allows the proxy's one port and nothing else, so no other local listener is reachable either. Where the proxy can't start, `setup_command` doesn't run and the issue blocks after one `ERROR` line. The proxy limits where data can go, not what is sent to an allowed host, and it doesn't inspect TLS. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) (`caller`) has the rest.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** for a caller project, check its tests don't need the network: a test that fetches anything, or that starts a local server and connects to it, now fails under `test_command`. Move what needs fetching into `setup_command`, and make sure `network_allow` lists each registry setup uses; the `NET` lines name any it was refused.

## 2026-12-13: An eval case can require a blocking finding

A skill case's `case.json` can now hold `must_block`, texts in `must_find`'s format whose finding has to carry `**Kind:** blocks`. A finding that names the problem but grades it a nit, or has no `**Kind:**` line, fails the case as `graded nit:`, so a review that spots a bug and waves it through no longer passes. `02-empty-except`, `03-hardcoded-password` and `10-skipped-payment-record` use it, so a `--baseline` against a run saved before this change can show them newly failing. An agent case that sets `must_block` stops the load with an error naming its folder, since an agent's findings carry a Severity, not a Kind. A finding's **Kind:** line directly under its **Where:** line now stays with that finding when no blank line separates it from the next.

**Needs:** 2026-12-04: Eval cases from a real commit
**Controls:** AC-5, prompt-injection

Files: [`scripts/eval_agents.py`](scripts/eval_agents.py), [`examples/ci/evals/02-empty-except/case.json`](examples/ci/evals/02-empty-except/case.json), [`examples/ci/evals/03-hardcoded-password/case.json`](examples/ci/evals/03-hardcoded-password/case.json), [`examples/ci/evals/10-skipped-payment-record/case.json`](examples/ci/evals/10-skipped-payment-record/case.json), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless you compare eval runs: a `--baseline` saved before this change can show `02-empty-except`, `03-hardcoded-password` or `10-skipped-payment-record` newly failing where the review graded the bug a nit.

## 2026-12-13: A guide and a CI check for the AWS review agents

[`docs/aws-review-agents.md`](docs/aws-review-agents.md) is for a team that runs the AWS Security Agent or the AWS DevOps agent beside the factory's reviewers. It covers the three kinds of review rule and where each goes, the commands that write each agent's files, AWS's limits, filing an exception, the triggers we recommend (ready for review only, a `skip-review` exclude label, and that a review started by a comment ignores the filters) and what stays with Claude. [`examples/ci/aws-review-drift.yml`](examples/ci/aws-review-drift.yml) runs `aws-security --check` and `aws-devops --check` on each pull request in a product repo, skipping where it has no `.awssecurityagent/` folder, and holds a job, off until you configure it, that applies the requirement pack with your own AWS credentials. [`controls.json`](controls.json) gains NIST SP 800-53 CM-3, configuration change control, for the check, so the register now lists six controls. This completes [SPEC-012](docs/specs/012-aws-review-agents/SPEC.md)'s tickets.

**Controls:** AC-5, CM-3

Files: [`docs/aws-review-agents.md`](docs/aws-review-agents.md), [`examples/ci/aws-review-drift.yml`](examples/ci/aws-review-drift.yml), [`examples/ci/README.md`](examples/ci/README.md), [`controls.json`](controls.json), [`tests/test_controls.py`](tests/test_controls.py), [`docs/controls.md`](docs/controls.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if the AWS review agents review a product repo, copy the workflow into it, set the `FACTORY_REPO` variable and the `FACTORY_DEPLOY_KEY` secret, and make its check required. A compliance report run from `scripts/controls.py report` now lists CM-3 under what you have to do.

## 2026-12-13: The review rules write the AWS requirement pack and the DevOps agent's files

Two more generators in [`scripts/review_rules.py`](scripts/review_rules.py), for a team that runs the AWS review agents. `aws-pack --out <dir>` writes one JSON file per `look-for` rule, each a requirement for the Security Agent's requirement pack: its name (the rule's id, at most 80 characters), its description (the rule's text, at most 500) and the id, so a pipeline can add them one at a time rather than upload documents, which replaces a pack's every requirement. AWS's API also asks each requirement for a domain and its evaluation criteria, which the pipeline that applies them fills in. `aws-devops --project projects/<name>` writes the clone's `.aws-code-review.yaml`, which asks the DevOps agent for verification testing on pull requests into the project's base and static analysis on the rest, using only the fields AWS documents. With `--out <dir>` it also writes `instructions.md`, the `boundary` rules and the definition of done from [`AGENTS.md`](AGENTS.md), at most 25 KB, for the Agent Space's instructions. Over a limit, they write nothing and name the rule. `aws-devops --check` works as `aws-security --check` does. A new test holds the script to running `gh` and nothing else: no command in it calls AWS. This is [SPEC-012](docs/specs/012-aws-review-agents/SPEC.md)'s REQ-007 and REQ-009.

Files: [`scripts/review_rules.py`](scripts/review_rules.py), [`tests/test_review_rules.py`](tests/test_review_rules.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** for a project the DevOps agent reviews, commit `.aws-code-review.yaml` to each branch pull requests go into, since the agent reads it from the target branch; apply the pack and the instructions from your own pipeline, with your own AWS credentials.

## 2026-12-13: The review rules write a project's AWS Security Agent filter

`python3 scripts/review_rules.py aws-security --project projects/<name>` writes that clone's `.awssecurityagent/filtering.md`, the one file the AWS Security Agent's pull request review reads, from the `ignore` rules in [`review-rules.json`](review-rules.json). Each rule becomes one ContextHint ending with its reason and date, and a rule's new optional `skip` list of globs becomes IgnorePatterns, the paths the agent doesn't review at all. A rule past its `review_by` date is still written. Any rule can carry a `projects` list of project folder names, and then goes only to those. Over AWS's limits (20 hints, 500 characters a hint, 1,000 patterns) it writes nothing and names the rule. `--check` changes nothing and exits 1 with the difference where the clone's copy isn't what it would write. It calls no AWS service. This is [SPEC-012](docs/specs/012-aws-review-agents/SPEC.md)'s REQ-006, and part of REQ-008.

Files: [`scripts/review_rules.py`](scripts/review_rules.py), [`tests/test_review_rules.py`](tests/test_review_rules.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** for a project the AWS Security Agent reviews, run it, and commit the file through a reviewed pull request to the project's main branch, the only branch the agent reads it from.

## 2026-12-13: A reviewer's plan conflict is checked before it blocks

A review's `CONFLICT:` line no longer blocks the issue on its own. The plan check reads the plan with the two quoted statements as a claim to test, in `plan-check-r<round>.md`. Consistent, the round goes on as its verdict says and the pull request quotes the claim under *Plan conflict checked*. Confirmed, the issue plans once more and the next round builds the new plan on the branch as it stands. A second confirmed conflict, here or after the plan check's own replan, or one in the last round, blocks with `reason` `plan-conflict`, and a check that doesn't answer blocks as before.

**Needs:** 2026-12-04: Reviewer flags a self-contradicting plan; 2026-12-04: A plan that contradicts itself stops before the build
**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. Restart a running loop to use it.

## 2026-12-12: An exception isn't filed as a public issue unless you say so

`python3 scripts/review_rules.py except` now asks `gh` whether the repo is public before it opens the exception's issue. On a public repo it opens nothing, writes nothing and exits 1, since the issue would publish a weakness the team chose not to fix, unless you rerun it with `--public-ok`. A private or internal repo works as before, and a visibility `gh` can't read stops it the same way a failed `gh issue create` does. `--dry-run` shows the check too. [`docs/review-rubric.md`](docs/review-rubric.md) (*Filing an exception instead of a fix*) has it.

**Controls:** AC-5

Files: [`scripts/review_rules.py`](scripts/review_rules.py), [`tests/test_review_rules.py`](tests/test_review_rules.py), [`docs/review-rubric.md`](docs/review-rubric.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** in a public repo, such as the public Sanvio Factory, file an exception's issue in a private repo, or add `--public-ok` when publishing it is meant.

## 2026-12-12: The loop's forge is a tracker and a code host

The loop now reaches a project's issues through a tracker and its pull requests through a code host, two separate parts, where before one host held both. GitHub and Azure DevOps each provide both, chosen from `origin` as before, so nothing changes for a factory on either. When `run`, `run-one`, `review` or `review --pr` starts on a project that isn't GitHub's on both sides, one new `HOSTS` line in the log names the two, such as `tracker azure-devops, code host azure-devops`; a GitHub factory's log is unchanged. This is the first phase of [SPEC-013](docs/specs/013-loop-adapters/SPEC.md): the split is what lets a tracker with no code host of its own, such as Jira, be added later, which [SPEC-014](docs/specs/014-jira-tracker/SPEC.md) drafts.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop_host.py`](tests/test_loop_host.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_azure_devops_example.py`](tests/test_azure_devops_example.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/specs/013-loop-adapters/`](docs/specs/013-loop-adapters/), [`docs/specs/014-jira-tracker/`](docs/specs/014-jira-tracker/), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. A script that reads an Azure DevOps project's `loop.log` sees one more line kind, `HOSTS`.

## 2026-12-12: The loop can run on a GitHub token from a command

`github_token_command` in the factory's `loop.json` names a command that prints a GitHub token, such as a GitHub App's installation token, and every `gh` call and every push and fetch of the loop then use it in place of the machine's own login. It's asked for again once the token is 50 minutes old. The token goes in no process's environment or command line: `gh` reads it from a private folder inside `~/.config/gh`, removed when the run ends, and git from the new [`scripts/git_token_helper.py`](scripts/git_token_helper.py), through a pipe, with every other credential helper cleared so none stores it. Since only a sandbox keeps a file from code running as you, `run`, `review` and `review --pr` refuse the key unless every role is `claude` or `ollama`, `network_allow` is set, `sandbox_commands` works and `sandbox_allow` doesn't let `~/.config/gh` through, which in practice means macOS; each `claude` session is denied all of `~/.config/gh`, and [`.claude/hooks/guard.py`](.claude/hooks/guard.py) now refuses that folder and any path under it. That holds the places the loop runs model-written code, not code written to get out: a worktree's own Claude Code hooks, and a test's writes outside the worktree without `sandbox_strict`, still run later outside any sandbox, as they do without the key, where they reach the machine's own login. They also refuse a remote that isn't an `https://github.com/` address in every URL, and a repo whose own config could send a request elsewhere. A command that fails pauses the loop rather than blocking anything: no issue is taken, one already running stops at its next GitHub step and is left as it was, and no `gh` or `git` the loop runs falls back to the machine's own login.

**Controls:** AC-5, AU-9

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/git_token_helper.py`](scripts/git_token_helper.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless you want the loop off your own login: on a Mac, with every role `claude`, `network_allow` set and `sandbox_commands` on, set `github_token_command` in the factory's `loop.json` to a command that mints a token, and check `origin` is an `https://github.com/` address with no push URL elsewhere.

## 2026-12-12: Checker accepts the contract's workflow shapes

`python3 scripts/check_workflow.py` now accepts three shapes the workflow contract allows. An eval case's output is `output.md`, then `memo.md` (the contract's default name), then a file named like one of the workflow's templates, or any other name when it's the only `.md` file in the case folder. A case with two or more and none of those names is named, since it can't tell which one the gate runs on. A gate case can be a clean one, `"expect": "pass"`, which the gate must pass and which needs no `says`. The six-case minimum counts only `"expect": "fail"` cases, and any other `expect` is named. `workflow.json` can carry `sample_inputs` and `sample_outputs`, folders inside the workflow that stand in for `sample/inputs/` and `sample/outputs/`. One that doesn't exist, or sits outside the workflow, is named. A folder that passed before still passes. The count line now reads `evals/gate: <n> fail cases`, and a gate case whose `expect` is neither `fail` nor `pass` is named on its own and no longer counted or run. The trust tests in the two worked workflows and in the checker's fixture accept the same shapes, so a workflow built from one of them keeps passing its own tests when it takes one.

**Needs:** 2026-11-16: Check a workflow folder with one command; 2026-11-16: How to build a workflow; 2026-11-16: Build a workflow from a blueprint; 2026-12-05: Update a workflow from the repo it was installed from; 2026-11-29: A second worked workflow, event contacts

Files: [`scripts/check_workflow.py`](scripts/check_workflow.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), [`tests/fixtures/check-workflow/tests/test_check_workflow_gate.py`](tests/fixtures/check-workflow/tests/test_check_workflow_gate.py), [`examples/workflows/supplier-terms/tests/test_supplier_terms_gate.py`](examples/workflows/supplier-terms/tests/test_supplier_terms_gate.py), [`examples/workflows/event-contacts/tests/test_event_contacts_gate.py`](examples/workflows/event-contacts/tests/test_event_contacts_gate.py), [`tests/test_example_workflows.py`](tests/test_example_workflows.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`skills/check-workflow/SKILL.md`](skills/check-workflow/SKILL.md), [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-12: Goose builds in the loop

`agent` and `tester_agent` in `loop.json`, and a model rule's or an `on_fail`'s build, can now be `goose:ollama/<model>`, which runs Goose against Ollama on this machine. The loop runs `goose run` with only Goose's developer tools, and gives each session a Goose home folder of its own holding one plugin, whose `PreToolUse` hook is [`goose_guard.py`](.claude/hooks/goose_guard.py) with `on_failure: block`. The guard allows a call only when [`guard.py`](.claude/hooks/guard.py)'s rules pass it, held to the issue's worktree and the clone's `.git` as a Kiro build is. Goose has no file-read tool, so the shell runs read-only commands on plain arguments and, for a build, `git rm` and the test command, matched whole. Goose loads plugins and their settings from the checkout with no trust step (measured), so the loop refuses a Goose build in a worktree holding `.agents` or `.config/goose`, and the guard refuses writes there. `goose` can't plan, review or step back, can't build where `network_allow` is set, and runs only on local models, so `confidential_data` allows it. `run` won't start where `loop.json` names `goose` and the guard is missing.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/goose_guard.py`](.claude/hooks/goose_guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_goose_guard.py`](tests/test_goose_guard.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`steering/gates.md`](steering/gates.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless you want Goose builds. Then install Goose (1.63.0 was measured) and Ollama with a local model, set `"agent": "goose:ollama/<model>"` or a model rule, and run [`scripts/eval_factory.py`](scripts/eval_factory.py) on it against your usual model before it takes real work.

## 2026-12-12: Two managed settings hold, one process at a time

[`docs/managed-settings-tested.md`](docs/managed-settings-tested.md) adds a run of #632's three settings at the managed tier, through Claude Code's `--managed-settings` flag, which applies managed settings to one process without touching the Mac's own file. The sandbox with `failIfUnavailable` and `allowUnsandboxedCommands: false` refused a command it couldn't sandbox, ignoring the retry's request to turn the sandbox off. A managed `allowedMcpServers` list matched on `serverCommand` kept an unlisted server from connecting, though the project had approved it. A managed `env` can't be tried this way, since that route never reaches a hook, but a settings `env` beats a person's `export` for the factory's own usage hook. The run on the administrator's file is still to do, and the doc's steps for it now match on `serverCommand`, since a `serverName` entry isn't a security control.

Files: [`docs/managed-settings-tested.md`](docs/managed-settings-tested.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Before telling a customer the usage log can't be switched off, read the doc's behaviour 3: it is still untested as a managed setting.

## 2026-12-12: A model rule can pick the step-back's model

A rule in `model_rules`, and a rule's or the machine's `on_fail`, can now set `step_back_agent`, so an issue's step-back runs on the model the rule names, as its planner and reviewer already do. A rule that doesn't set it leaves the step-back as it was: the project's `step_back_agent`, else the rule's `reader_agent`, else the project's. The same checks hold as for the other roles: never `kiro`, `opencode` or a command line, and in a caller project only `claude` or `ollama:<model>`. The `MODELS` line and the history line's `models` now name `step_back_agent` too.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/model-selection.md`](steering/model-selection.md), `CHANGELOG.md`.

**Do:** nothing. To use it, add `step_back_agent` to a rule in the factory's `loop.json`.

## 2026-12-12: The loop ends a forking process group under load

When a command the loop runs leaves a process behind that keeps forking, the loop now ends it even on a Mac under heavy load. Before, `ps` could be slow enough that every pid it listed had exited before the loop asked its session, so the sweep found nothing and the forker ran on. Each sweep now also reads one kernel snapshot of every process and its group (`sysctl`, a few milliseconds, on a Mac). Each group found in the command's session is killed again and again between sweeps until it's gone, and while one is still alive the session isn't confirmed empty, so the folder stays unconfirmed as before. The sweep gives up after 5 seconds whatever happens. Linux is unchanged apart from the repeated kills.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-12: Copilot builds in the loop

`agent` and `tester_agent` in `loop.json`, and a model rule's or an `on_fail`'s build, can now be `copilot:<model>`, a model GitHub Copilot offers, or `copilot:ollama/<model>`, which runs Copilot CLI offline against Ollama on this machine. The loop runs `copilot -p` with six tools (view, create, edit, grep, glob and bash), no MCP servers and no web fetch, and gives each session a Copilot home folder of its own whose one hook is [`copilot_guard.py`](.claude/hooks/copilot_guard.py). Copilot runs a write or a shell call only when that hook allows it, and the guard allows a call only when [`guard.py`](.claude/hooks/guard.py)'s rules pass it, held to the issue's worktree and the clone's `.git` as a Kiro build is. The shell runs `mkdir -p` and, for a build, `git rm` and the test command, matched whole. The checkout's own Copilot and Claude Code hooks never load, because the loop never trusts the folder, and the guard refuses writes to them too. Copilot lets a call through when a hook times out or prints something it can't read (measured), so the guard always answers within 20 seconds with one line of JSON. `copilot` can't plan, review or step back, can't build where `network_allow` is set, and runs with `confidential_data` only as `copilot:ollama/<model>`. Its tokens are recorded from the usage file Copilot writes when a run ends, so `max_issue_tokens` counts them once each run is over. `run` won't start where `loop.json` names `copilot` and the guard is missing.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/copilot_guard.py`](.claude/hooks/copilot_guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_copilot_guard.py`](tests/test_copilot_guard.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`steering/gates.md`](steering/gates.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless you want Copilot builds. Then install GitHub Copilot CLI (1.0.125 was measured), run `copilot login` for Copilot's own models or run a local Ollama model, set `"agent": "copilot:<model>"` or a model rule, and run [`scripts/eval_factory.py`](scripts/eval_factory.py) on it against your usual model before it takes real work.

## 2026-12-11: A dollar budget per issue with max_issue_cost_usd

`max_issue_cost_usd` in the factory's `loop.json`, or in a project's `projects` entry, caps the dollars one run of an issue may spend, from the cost its agents report. Before each agent starts, a run over it is blocked with `spent $X.XX this run, over max_issue_cost_usd $Y.YY`, and `run-one` exits 3 for it as it does for `max_issue_tokens`. It's checked only between agents, so a run can go over by up to one agent's spend. An agent that reports no cost counts as $0, and the first one in each run now gets a `BUDGET` line in `loop.log` saying so, whether or not a cost budget is set. Each history line gains `over_cap_cost_usd`. `0` or leaving it out means no budget, and any value that isn't a number above 0 stops `run` before it takes an issue. `max_issue_tokens` is unchanged; its docs now say it counts cache reads.

**Needs:** 2026-12-05: Every streaming Claude agent stops at the issue's token cap; 2026-12-03: Run one named issue with run-one

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`README.md`](README.md), `CHANGELOG.md`.

**Do:** nothing. To cap an issue's spend, set `max_issue_cost_usd` to a number of dollars above 0 in the factory's `loop.json`.

## 2026-12-11: The loop on Azure Repos checks it can edit a work item, and blocks hidden text

For a project on Azure Repos, before any agent starts on a work item, the loop asks Azure DevOps whether the identity could take the ready tag off it. The change is sent with `validateOnly`, so nothing is saved. A refusal passes that work item over with one `ERROR` line naming *Edit work items in this node*, and the loop takes the next. A ready tag the loop can't take off once the pull request is open is now an `ERROR` line naming the work item, not silence. A work item whose Description holds text its page doesn't show, an HTML comment or hidden markup, is blocked before any agent starts, whoever wrote it. A project on GitHub is unchanged.

**Needs:** 2026-12-11: The loop checks its Azure DevOps sign-in before it takes anything; 2026-12-11: A work item's Markdown description stays Markdown

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/azure_devops.py`](scripts/azure_devops.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`tests/fake_azure_devops.py`](tests/fake_azure_devops.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/tickets.md`](steering/tickets.md), `CHANGELOG.md`.

**Do:** nothing. Give the loop's identity *Edit work items in this node* on the work items' area, as the README's table says.

## 2026-12-11: The setup check reads the loop's az profile

`python3 scripts/check_setup.py`'s `azure-devops loop` line now names the `az` profile it read: the folder `AZURE_CONFIG_DIR` names, or the default. Run it with the same `AZURE_CONFIG_DIR` the loop starts with, as [`examples/azure-devops/README.md`](examples/azure-devops/README.md) now says, so it checks the loop's sign-in rather than the session's. A project on Azure Repos whose `loop.json` can't be read is now a warning on that line, not a traceback that ends the check.

**Needs:** 2026-12-11: The setup check covers a loop on Azure Repos

**Controls:** SA-9

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`examples/azure-devops/README.md`](examples/azure-devops/README.md), `CHANGELOG.md`.

**Do:** with the loop on its own `az` profile, run the setup check with `AZURE_CONFIG_DIR` set to it.

## 2026-12-11: A work item's Markdown description stays Markdown

On a project on Azure Repos, the loop reads a work item's description as HTML only when it holds a block element Azure Boards' editor writes (`div`, `p`, `br`, a list, a heading or a table) or hidden markup, outside code. A tag named in a code span, a fenced block or running text, or an HTML comment, no longer turns Markdown into HTML and runs its lines together. Every `Depends on #N` line in the raw description now counts as a dependency whichever reading is taken, so a work item read the wrong way waits rather than builds before what it names.

**Needs:** 2026-12-11: The loop works a project on Azure Repos

**Controls:** AC-5

Files: [`scripts/azure_devops.py`](scripts/azure_devops.py), [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-11: The docs cover the loop on Azure Repos

[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) (*On a project on Azure Repos*) says how the loop works a project whose origin is on Azure Repos: work items and tags in place of issues and labels, the pull request a person completes, what it refuses at start, how it signs in and the request rate it keeps to. [`examples/azure-devops/README.md`](examples/azure-devops/README.md) (*The loop on Azure Repos*) has its setup: the `company/DATA.md` row, an `az` sign-in of the loop's own through `AZURE_CONFIG_DIR` so the session's stays read-only, Git Credential Manager, and the permissions table. [`steering/tickets.md`](steering/tickets.md) says what a work item needs, the criteria in its Description above all, and [`skills/loop-control/`](skills/loop-control/SKILL.md) how to put one on the loop and stop it.

**Needs:** 2026-12-11: The loop works a project on Azure Repos; 2026-12-11: The loop checks its Azure DevOps sign-in before it takes anything; 2026-12-11: The setup check covers a loop on Azure Repos

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`examples/azure-devops/README.md`](examples/azure-devops/README.md), [`steering/tickets.md`](steering/tickets.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), `CHANGELOG.md`.

**Do:** nothing. Before a loop on Azure Repos, read the README's section and give the loop its own `az` sign-in.

## 2026-12-11: The setup check covers a loop on Azure Repos

`python3 scripts/check_setup.py` now checks each project under [`projects/`](projects/) whose origin is on Azure Repos. It reports what `run` would refuse at start (a project `company/DATA.md` doesn't clear, or a setting the loop doesn't do there yet). It checks that `az` is installed and signed in, and that git reaches origin without a prompt. It also warns when the sign-in sees projects no row clears, giving the count and never the names. Exit codes are all it keeps from `az` and git.

**Needs:** 2026-12-11: The loop works a project on Azure Repos

**Controls:** SA-9

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`scripts/azure_devops.py`](scripts/azure_devops.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), `CHANGELOG.md`.

**Do:** nothing. With a project on Azure Repos, run the setup check and act on what it says.

## 2026-12-11: The loop checks its Azure DevOps sign-in before it takes anything

For a project on Azure Repos, `run` and `run-one` now check four things before taking a work item. `az` has to be installed and signed in. The project and the repository have to be readable. The identity has to hold the repository's Contribute, Create branch and Contribute to pull requests permissions, read through Azure DevOps' permission evaluation. A failure stops the run with one `ERROR` line saying why. A missing ready or blocked tag is a warning on Azure DevOps rather than a stop, because Azure Boards makes a tag the first time a work item carries it. `AZURE_DEVOPS_EXT_PAT` is now among the secret names taken out of every agent's environment, and the sandbox denies `AZURE_CONFIG_DIR`'s folder as it does `GH_CONFIG_DIR`'s.

**Needs:** 2026-12-11: The loop works a project on Azure Repos

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/azure_devops.py`](scripts/azure_devops.py), [`scripts/names.py`](scripts/names.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`tests/fake_azure_devops.py`](tests/fake_azure_devops.py), `CHANGELOG.md`.

**Do:** nothing for a GitHub project. For one on Azure Repos, if `run` now stops at start, give the identity `az` signs in as the permission the line names.

## 2026-12-11: Outside review agents wait while the loop works on its pull request

When the loop puts an issue back for another round on its open pull request, it labels that pull request `skip-review` as the round starts and takes the label off just before the round's push. Outside review agents that skip labelled pull requests then review the finished change rather than work in progress. The label comes off before the push, not after, because GitHub's push event carries the labels the pull request has at that moment. A pull request the loop opens gets no label, since it opens only after a round passed. One the loop blocks keeps the label, including after a push that fails. The new `review_hold_label` setting names the label. It's independent of `label_own_prs` and `review_label`. Only the factory's `loop.json` or its `projects` entry sets it, never a project's own, and an empty string turns it off. A label that can't be added or removed is one `WARN` line per run, never a block. GitHub only: on Azure DevOps it's off without a word.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, if your review agents skip pull requests labelled `skip-review`. Otherwise create that label, set `review_hold_label` to your agents' skip label, or set it to `""` to turn it off.

## 2026-12-11: OpenCode builds in the loop

`agent` and `tester_agent` in `loop.json`, and a model rule's or an `on_fail`'s build, can now be `opencode:<provider>/<model>`, such as `opencode:ollama/qwen3.6:35b-coding`. It runs through `opencode run --standalone --format json`, with the provider always named and one of `anthropic`, `openai`, `amazon-bedrock` and `ollama`. For `ollama` the loop points the provider at Ollama on this machine itself. Each session's config denies every action and sets the few a build needs to *ask*: read, edit, glob, grep, and the shell for `git rm` and, with `builder_runs_tests`, the test command. A run with nobody watching rejects an ask, so each call runs only when the plugin in [`.claude/hooks/opencode_guard/`](.claude/hooks/opencode_guard/) answers it. The plugin answers *allow* only when [`opencode_guard.py`](.claude/hooks/opencode_guard.py) passes the call under [`guard.py`](.claude/hooks/guard.py)'s rules, held to the issue's worktree and the clone's `.git` as a Kiro build is, so a guard that fails to load leaves every call refused. The session gets `OPENCODE_DISABLE_PROJECT_CONFIG=1`, because measured without it a checkout's own [`opencode.json`](opencode.json) overrode the loop's permissions. The guard also refuses writes to [`.opencode/`](.opencode/) and [`opencode.json`](opencode.json). `opencode` can't plan, review or step back, can't build where `network_allow` is set, and runs with `confidential_data` only on a local Ollama model. Its tokens and cost are recorded, and `max_issue_tokens` counts them. `run` won't start where `loop.json` names `opencode` and the guard is missing.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/opencode_guard.py`](.claude/hooks/opencode_guard.py), [`.claude/hooks/opencode_guard/server.js`](.claude/hooks/opencode_guard/server.js), [`.claude/hooks/opencode_guard/package.json`](.claude/hooks/opencode_guard/package.json), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_opencode_guard.py`](tests/test_opencode_guard.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`steering/gates.md`](steering/gates.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless you want OpenCode builds. Then install OpenCode (2.5.1 was measured), sign in to one of the four providers or run a local Ollama model, set `"agent": "opencode:<provider>/<model>"` or a model rule, and run [`scripts/eval_factory.py`](scripts/eval_factory.py) on it against your usual model before it takes real work.

## 2026-12-11: Exceptions with a reason, a date and an issue

A review finding the team won't fix is now recorded as an exception rather than silenced. `python3 scripts/review_rules.py except` opens an issue for the finding with `gh`, then adds an `ignore` rule to [`review-rules.json`](review-rules.json) with the reason, the date, a `review_by` date 90 days later and the issue's number. If `gh` fails, nothing is written. Every `ignore` rule now needs `issue` (a number, or `"none"` with an `issue_reason`) and `review_by`, and the test on the real file enforces both. `due` lists the exceptions past their `review_by` date and never removes them. [`docs/review-rubric.md`](docs/review-rubric.md)'s *Filing an exception instead of a fix* says when to file one, and that the rule goes in by its own reviewed pull request.

**Needs:** 2026-12-11: Review rules in one file

**Controls:** AC-5

Files: [`scripts/review_rules.py`](scripts/review_rules.py), [`tests/test_review_rules.py`](tests/test_review_rules.py), [`docs/review-rubric.md`](docs/review-rubric.md), `CHANGELOG.md`.

**Do:** nothing until the team accepts a finding; then run `python3 scripts/review_rules.py except --finding "<text>" --reason "<why>"`, and run `python3 scripts/review_rules.py due` now and then.

## 2026-12-11: Review rules in one file

[`review-rules.json`](review-rules.json) holds the security reviewer's look-for list and the API security rules, each copied word for word from its prose, tagged by kind and pointing at the file and heading it came from. A test fails when a rule's heading or words drift from that prose, so rewording the security reviewer's *Look for* or [`steering/api-security.md`](steering/api-security.md)'s *The model* or *Removing a feature removes its server side* now means updating the JSON in the same change.

Files: [`review-rules.json`](review-rules.json), [`tests/test_review_rules.py`](tests/test_review_rules.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-12-11: The loop works a project on Azure Repos

`--project` now takes a project whose `origin` is on Azure Repos (`dev.azure.com`, or the older `visualstudio.com`). Its loop finds the work items tagged with the ready label in the repository's own project, builds them as it builds an issue, and opens a pull request linked to the work item. Completing that pull request is left to a person. The loop logs each branch policy that holds completion back and never tries to satisfy it. `run` and `run-one` refuse such a project before taking anything, one line each, unless `company/DATA.md` clears `Azure DevOps: <organisation>/<project>`. They also refuse while `fork`, `auto_merge`, `review_label`, `label_own_prs` or caller mode is set for it. `review` and `grade` refuse it. The factory's own loop stays on GitHub. Start-up sign-in and permission checks follow in SPEC-011 T020 and T021, so sign `az` in before starting one.

**Needs:** 2026-12-05: A context connector looks business terms up, definitions only; 2026-12-10: The Azure DevOps connector reads only the projects company/DATA.md clears

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/azure_devops.py`](scripts/azure_devops.py), [`tests/test_loop_azure.py`](tests/test_loop_azure.py), [`tests/fake_azure_devops.py`](tests/fake_azure_devops.py), [`tests/test_loop_host.py`](tests/test_loop_host.py), `CHANGELOG.md`.

**Do:** nothing for a GitHub project. For one on Azure Repos: once the customer has approved in writing, add its `company/DATA.md` row with Cleared `yes`, sign in with `az login`, and tag a work item with the ready label.

## 2026-12-11: --project accepts clones under a linked projects folder

Every `loop.py` command that takes `--project` (`grade`, `run`, `run-one`, `review`, `stop`) now accepts a clone under [`projects/`](projects/) when [`projects/`](projects/) is a symbolic link, say to a folder on another disk. A clone outside it, nested deeper, or reached through a link inside it that leads out of it is still refused, and the factory's `loop.json` is still read from beside the link.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing.

## 2026-12-11: The invented store uses the loop's own words

From two outside reviews of the invented usage store. Its runs now take the loop's steps in the loop's order (SHAPE, TEST once where a loop writes tests first, BUILD and VALIDATE each round, SCALE) and record tests as `passed`/`failed`, verdicts as `PASS`/`FIX` and FIX's reasons from the loop's own list, so a query written on it runs unchanged on a real store. Approvals never outnumber asks, names counted zero times are left out, and the machines run three factory versions rather than a new one each day. `query.py` takes a store whose folder name has a quote in it. The local README's commands now work in order from the factory's folder and name what they need.

**Needs:** 2026-12-11: A usage store of invented data

Files: [`examples/usage-store/demo_store.py`](examples/usage-store/demo_store.py), [`examples/usage-store/query.py`](examples/usage-store/query.py), [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md), [`tests/test_demo_store.py`](tests/test_demo_store.py), `CHANGELOG.md`.

**Do:** nothing. A store made before this keeps the old words; make a new one.

## 2026-12-11: A usage store of invented data

[`examples/usage-store/demo_store.py`](examples/usage-store/demo_store.py) fills a folder store with made-up factory usage: three machines, five projects, four weeks of loop runs with their steps, tokens and cost, the pull requests they opened, a detailed bundle for RQ-6 and each machine's latest heartbeat. Every object is checked against the shape and sorted by the validator, so every view and panel reads it as it would a real store. [`examples/usage-store/query.py`](examples/usage-store/query.py) runs SQL or a query file over a folder store with the same views and lock Grafana uses, printing the rows or writing them to CSV, so someone can explore the data in a notebook or a sheet without Grafana. Use it to try the dashboards, or to hand an analyst something to work on that carries nothing real.

Files: [`examples/usage-store/demo_store.py`](examples/usage-store/demo_store.py), [`examples/usage-store/query.py`](examples/usage-store/query.py), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md), [`tests/test_demo_store.py`](tests/test_demo_store.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), `CHANGELOG.md`.

**Do:** nothing. To try it: `python3 examples/usage-store/demo_store.py --out ~/demo-store`, then start Grafana on that folder as [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md) says.

## 2026-12-10: review-spec checks each forbidden shortcut

[`skills/review-spec/`](skills/review-spec/) now reads the Forbidden Shortcuts section `create-spec` writes. Step 2 counts an `FS-` ID as met when no path in the diff takes the shortcut, read against its wording and tried on inputs beyond the tests, since passing tests are no evidence for a shortcut. Step 5 rates a shortcut taken as the requirement it fakes: `CRITICAL` where users or data are affected, otherwise `HIGH`. A spec with no shortcuts section isn't a finding. Ported from Stelliad 1c65ff6, and the Stelliad plugin pin moves to the same commit.

**Needs:** 2026-11-25: Specs list forbidden shortcuts

Files: [`skills/review-spec/SPEC.md`](skills/review-spec/SPEC.md), [`skills/review-spec/SKILL.md`](skills/review-spec/SKILL.md), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), `CHANGELOG.md`.

**Do:** nothing. A spec review after this checks any shortcuts its spec lists.

## 2026-12-10: The guard reads Azure DevOps input as the server does, and asks before the connector's scope changes

The fixes for SPEC-011's independent review. [`.claude/hooks/guard.py`](.claude/hooks/guard.py) refused some Azure DevOps input only when it was spelled one way, while the program reading it accepts other spellings. It now reads each the way its consumer does:

- A wiki page `url` is refused when a url parser would rewrite it, so the project the guard checks is the project the server reads.
- The Azure CLI's token commands are refused however they're spelled out: options anywhere, quoted values, a continued line, or the CLI run as a Python module.
- Any file under `.azure/` is refused, globs included, and the token cache by its name wherever it's copied.

An agent's change to `company/DATA.md` or `.mcp.json`, which set what the connector may read, now asks you first, and the loop can't make one: through the file tools, a link, a shell write, a script's inline code, or moving the `company` folder. The example's test reads only the configs git tracks, so your own `.mcp.json` no longer fails it.

**Needs:** 2026-12-10: The guard refuses az's token files, and the setup check looks for npx

**Controls:** AU-9, SA-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_azure_devops_example.py`](tests/test_azure_devops_example.py), [`examples/azure-devops/README.md`](examples/azure-devops/README.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** take it today if you've set up the Azure DevOps connector. `/orientation` now asks before each write to `company/DATA.md`.

## 2026-12-10: AGENTS.md points an agent at the Azure DevOps example

The last part of SPEC-011's read-only connector. The Examples table in [`AGENTS.md`](AGENTS.md) lists [`examples/azure-devops/`](examples/azure-devops/), and says to read it when someone works in Azure DevOps and wants the agent to read it, or before adding an Azure DevOps MCP server. The full test suite passes with the connector in place.

**Needs:** 2026-12-10: An example connects a session to Azure DevOps, read-only

**Controls:** AC-5

Files: [`AGENTS.md`](AGENTS.md), [`tests/test_azure_devops_example.py`](tests/test_azure_devops_example.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing.

## 2026-12-10: The guard refuses az's token files, and the setup check looks for npx

The ninth part of SPEC-011, from a review of the Azure DevOps example. [`.claude/hooks/guard.py`](.claude/hooks/guard.py) refuses the files under `~/.azure/`, where `az login` keeps its tokens, to every tool, and the folder to a search, as it does `~/.aws/`, and [`.claude/settings.json`](.claude/settings.json)'s deny list refuses them to Read and Edit a second time. It reads a wiki url's project as Azure DevOps writes it, so a cleared project with a space in its name is read. [`scripts/check_setup.py`](scripts/check_setup.py)'s `azure-devops:` line warns when `npx` is missing, and the example's README says both.

**Needs:** 2026-12-10: The Azure DevOps connector reads only the projects company/DATA.md clears; 2026-12-10: The setup check says whether an Azure DevOps server can sign in and read anything; 2026-12-10: An example connects a session to Azure DevOps, read-only

**Controls:** AU-9, SA-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/settings.json`](.claude/settings.json), [`scripts/check_setup.py`](scripts/check_setup.py), [`examples/azure-devops/README.md`](examples/azure-devops/README.md), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing.

## 2026-12-10: The data rules say what the Azure DevOps connector may read

The seventh part of SPEC-011. [`steering/data-and-tools.md`](steering/data-and-tools.md) says what the Azure DevOps connector may do: run the lookups the guard lists, only for the projects `company/DATA.md` clears, with a row in Approved tools and one per project in `company/DATA.md`, signed in as an identity that sees only those projects. Its restricted-data rule now covers what a connector reads too: an issue, a work item, a wiki page or a pull request.

**Needs:** 2026-12-10: An example connects a session to Azure DevOps, read-only

**Controls:** SA-9

Files: [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_steering.py`](tests/test_steering.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing.

## 2026-12-10: An example connects a session to Azure DevOps, read-only

The sixth part of SPEC-011. [`examples/azure-devops/`](examples/azure-devops/) sets up Microsoft's Azure DevOps MCP server, `@azure-devops/mcp` pinned to 2.11.1, so the agent in a session reads work items, pull requests, repository files, commits, wiki pages and search for itself. It covers signing in with `az login` as an identity that sees only the cleared projects, the server's block for `.mcp.json`, the `company/DATA.md` row a project needs, the 13 tools it can use and what it can't do. The loop doesn't work Azure DevOps yet.

**Needs:** 2026-12-10: The setup check says whether an Azure DevOps server can sign in and read anything

Files: [`examples/azure-devops/`](examples/azure-devops/), [`tests/test_azure_devops_example.py`](tests/test_azure_devops_example.py), [`docs/specs/011-azure-devops-connector/`](docs/specs/011-azure-devops-connector/)

**Do:** nothing, unless your company works in Azure DevOps: follow [`examples/azure-devops/README.md`](examples/azure-devops/README.md).

## 2026-12-10: The setup check says whether an Azure DevOps server can sign in and read anything

The fifth part of SPEC-011. With a server named `azure-devops` configured, the `azure-devops:` line of [`scripts/check_setup.py`](scripts/check_setup.py) also warns when its config names no organisation, when no `company/DATA.md` row clears a project of that organisation (the guard would refuse every call), when `az` isn't installed, and when `az account show` says it isn't signed in. Only that command's exit code is kept: what it prints goes nowhere. The guard's `ado_organisation()` and `ado_cleared()` now take a root, so the check reads them rather than a copy.

**Needs:** 2026-12-10: The setup check reads an Azure DevOps server's config

**Controls:** AU-9, SA-9

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing, unless you've configured an Azure DevOps server: run `python3 scripts/check_setup.py` and fix what its `azure-devops:` line names.

## 2026-12-10: The setup check reads an Azure DevOps server's config

The fourth part of SPEC-011. [`scripts/check_setup.py`](scripts/check_setup.py) gains an `azure-devops:` line. It warns, with the fix, when an `@azure-devops/mcp` server isn't named `azure-devops` (so the guard wouldn't hold it to its lookups), isn't pinned to an exact version, doesn't sign in with `-a azcli`, or loads a domain beyond core, work-items, repositories, wiki and search, or every domain with no `-d`. It reads the server's name and arguments, never its `env`, and prints no argument's value.

**Controls:** SA-9

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing, unless you've configured an Azure DevOps server: run `python3 scripts/check_setup.py` and fix what its `azure-devops:` line names.

## 2026-12-10: The guard refuses the Azure commands that print an access token

The third part of SPEC-011. [`.claude/hooks/guard.py`](.claude/hooks/guard.py) refuses the Azure CLI's and the Azure Developer CLI's token commands, as it refuses `gh`'s, so a session signed in with `az login` can't print the token the Azure DevOps connector uses.

**Controls:** AU-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing.

## 2026-12-10: The Azure DevOps connector reads only the projects company/DATA.md clears

The second part of SPEC-011. A lookup on the `azure-devops` MCP server runs only when it names its project, and only for a project a `company/DATA.md` row clears for the organisation the server is started for: Source `Azure DevOps: <organisation>/<project>`, Cleared `yes`. A call naming no project is refused, since the server would otherwise reach a work item, pull request or file by its ID alone, or search the whole organisation. `core_list_projects`, `core_get_identity_ids` and `repo_pull_request_org` are no longer lookups the guard allows: they take no project.

**Needs:** 2026-12-10: The guard holds an Azure DevOps connector to its lookups

**Controls:** AU-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`docs/specs/011-azure-devops-connector/`](docs/specs/011-azure-devops-connector/)

**Do:** nothing yet. Once the example lands, each project you connect needs its row in `company/DATA.md`.

## 2026-12-10: The guard holds an Azure DevOps connector to its lookups

The first part of SPEC-011. A session's MCP server named `azure-devops`, Microsoft's Azure DevOps server, runs only the lookup tools [`.claude/hooks/guard.py`](.claude/hooks/guard.py) lists in `ADO_LOOKUPS`: work items, queries, repositories, pull requests and their threads, branches, files, commits, wiki pages and search. Any other tool of that server is refused, never asked. Its tools are named by noun, so the guard's usual read-by-verb test can't tell its reads from its writes. Every other server keeps that test.

**Controls:** AU-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`docs/specs/011-azure-devops-connector/TASKS.md`](docs/specs/011-azure-devops-connector/TASKS.md)

**Do:** nothing. The setup and the example come in later parts of SPEC-011.

## 2026-12-07: A drafted workflow change comes from an agent held to the workflow's folder

The fixes for SPEC-010's review findings. The daily run no longer drafts a workflow change itself: [`scripts/workflow_runs.py`](scripts/workflow_runs.py) `draft <name> "<tag>"` starts a drafting agent in a clone of its own, outside your checkout, with the file tools only and `guard.py` holding it to the workflow's folder. The script commits what the agent left, brings it in as a local branch, and holds it. `check_workflow.py` runs a workflow's tests with `python3 -I`, so a `unittest.py` in the folder can't stand in for them. A marked pass now notices a correction confirmed later through `approve`. `approve` refuses a loop run, whose merge is its approval, and `settle --run` records what the person changed in a loop run once its pull request merged. The drafted gate and tests still run as you when `hold` checks them: leave `SANVIO_WORKFLOW_LEARNING` unset.

**Needs:** 2026-12-07: A workflow can learn from its runs, once its eval passes

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`scripts/check_workflow.py`](scripts/check_workflow.py), [`scripts/loop.py`](scripts/loop.py), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`docs/building-workflows.md`](docs/building-workflows.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`docs/specs/010-workflows-that-learn/`](docs/specs/010-workflows-that-learn/), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`tests/test_check_workflow.py`](tests/test_check_workflow.py)

**Do:** nothing. Keep `SANVIO_WORKFLOW_LEARNING` unset.

## 2026-12-07: A workflow can learn from its runs, once its eval passes

The last part of SPEC-010, from a trial user's ask for workflows that improve themselves from how people use them. [`docs/building-workflows.md`](docs/building-workflows.md) (*How a workflow learns*) now says the whole path:

1. Each run leaves a local record.
2. The daily run finds a correction confirmed in 3 runs.
3. With `SANVIO_WORKFLOW_LEARNING=on`, it drafts a change and holds it.
4. Standup asks you to put it to the team's pulse, and after a yes vote to open its pull request.
5. A person merges it.

[`examples/workflow-learning/`](examples/workflow-learning/) holds six eval cases: a planted correction, planted noise, an instruction hidden in a summary, a correction voted down, and a second workflow. The tests check that the pass finds only the planted correction. Drafting from the cases spends tokens and is run by hand: `setup_case.py` lays one case out in a scratch clone, and the README says how to judge the draft. The vote needs a cleared pulse folder and at least three people answering. Leave `SANVIO_WORKFLOW_LEARNING` unset until every case passes. Until then the daily run only lists what recurs. Nothing in the factory schedules the daily run yet: a person starts it.

**Needs:** 2026-12-05: Standup asks for your yes on a drafted workflow change, and only your command proposes or opens it

**Controls:** AC-5, prompt-injection

Files: [`docs/building-workflows.md`](docs/building-workflows.md), [`examples/workflow-learning/README.md`](examples/workflow-learning/README.md), [`examples/workflow-learning/setup_case.py`](examples/workflow-learning/setup_case.py), [`examples/workflow-learning/evals/`](examples/workflow-learning/evals/), [`controls.json`](controls.json), [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`AGENTS.md`](AGENTS.md), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`docs/specs/010-workflows-that-learn/TASKS.md`](docs/specs/010-workflows-that-learn/TASKS.md)

**Do:** nothing, unless you want a workflow to learn: run the eval cases by hand first, as [`examples/workflow-learning/README.md`](examples/workflow-learning/README.md) says.

## 2026-12-05: Standup asks for your yes on a drafted workflow change, and only your command proposes or opens it

The fourth part of SPEC-010. `standup` now lists the workflow changes the daily run holds and the workflow runs still waiting for an answer, one question each, reading only. The person runs the command the answer gives:

- `python3 scripts/workflow_runs.py propose <name> "<tag>"` puts the change to the team's pulse on the first day the bank has free, through `pulse.py propose`. A vote that ended with too few answers, a tie or `Not yet` can be asked again.
- `vote` reads the team's answers once the day is over: yes or no only with three or more answers and a clear most. Standup runs it only where the pulse folder is cleared.
- After a yes, `open` checks three things: the branch is the change's own, it's still at the commit `hold` checked, and that commit still stays inside the workflow's folder. It then pushes that commit and opens one pull request into main, in the github.com repo origin names. If the pull request opened but wasn't recorded, running it again records it. Nothing in the script merges or forces.
- The pull request body names each run by date and the correction. In a public repo the correction is named by its tag only, and the summaries stay on the machine. The body also says whether merging takes an installed workflow off `workflow-updates`.
- `decline` records a no, and that correction then needs 3 new runs to come back.
- `settle <name>` settles each waiting loop run whose pull request merged (yes) or closed (no).

`factory-trends`' rule against figures and project names in a drafted question covers the trend question it drafts, not a held workflow change's question (ruled by Pat, 2026-12-05).

**Needs:** 2026-12-05: The daily run can draft a workflow change and hold it for your yes

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`docs/specs/010-workflows-that-learn/TASKS.md`](docs/specs/010-workflows-that-learn/TASKS.md)

**Do:** nothing.

## 2026-12-05: A project can be marked confidential

`confidential_data: true` in the factory's `loop.json` makes `run`, `review` and `review --pr` check, before taking anything, that every agent the loop could start runs on an account whose terms bar training on what it's sent, for whichever tool it is: Claude on a Team or Enterprise plan, an API key or a cloud provider; Codex with an API key; Kiro through IAM Identity Center; Ollama on a local model. A command whose account can't be told fails. The repo its pull requests go to must be private too. Anything else stops the loop with one `ERROR` line naming the role and the plan it found, never the account. Off by default.

**Controls:** AC-5, SA-9

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless a project holds a customer's confidential information: then set `"confidential_data": true` for it in the factory's `loop.json` and start the loop where each agent's commercial login is, such as `CLAUDE_CONFIG_DIR=~/.claude-team`.

## 2026-12-05: The daily run can draft a workflow change and hold it for your yes

The third part of SPEC-010. `factory-trends`' daily run now looks at every workflow that isn't retired (`python3 scripts/workflow_runs.py due`) and writes one line for each in a new `## Workflows` section of its report. Until `SANVIO_WORKFLOW_LEARNING` is `on`, and it stays off until the pass's eval passes every case, the run only lists each recurring correction's tag and count, and drafts nothing. With it on, for each recurring correction the agent drafts one change. The change goes on a dated local branch in a worktree, stays inside the workflow's folder, and is never pushed. `workflow_runs.py hold` keeps it waiting for your yes, pinned to the commit it checked. `hold` refuses a draft that:

- touches anything outside the folder, including a file moved in from outside
- changes `workflow.json`, an eval case or a test
- adds a link
- isn't committed
- fails `check_workflow.py`, run on the committed files with almost no environment

`held` lists what's waiting. `note` prints a held change's pulse question with the runs' dates and its confirmed tag, never a summary, and warns when merging would take an installed workflow off `workflow-updates`. Nothing here proposes to the pulse or opens a pull request: asking for your yes at standup is the spec's next phase. A drafted change is kept until it's settled, then for 90 days, the same as the run records, and nothing is removed under `SANVIO_HOLD`.

**Needs:** 2026-12-05: A workflow's recurring corrections can be listed

**Controls:** SA-9

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`docs/specs/010-workflows-that-learn/TASKS.md`](docs/specs/010-workflows-that-learn/TASKS.md)

**Do:** nothing.

## 2026-12-05: The plan check reads the looked-up definitions

With `context_connector` set, the plan check now gets the context reader's definitions after the plan, quoted as the planner got them, and counts a step or decision that reads a term differently from its definition, without saying why in the plan's Decisions, as a conflict. Before, it saw only the ticket and the plan, so it couldn't tell a plan that misread "active customer" from one that followed it. Without a connector its prompt is unchanged.

**Needs:** 2026-12-05: A context connector looks business terms up, definitions only; 2026-12-04: A plan that contradicts itself stops before the build

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/specs/008-context-connector/SPEC.md`](docs/specs/008-context-connector/SPEC.md), [`docs/specs/008-context-connector/TASKS.md`](docs/specs/008-context-connector/TASKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-12-05: A workflow's recurring corrections can be listed

The second part of SPEC-010. `python3 scripts/workflow_runs.py patterns <name>` reads one workflow's run records and lists each correction the person confirmed in 3 or more runs, matching tags exactly, or says in one line that nothing recurs. A correction already drafted as a change isn't listed again. After the team votes a change down, its correction needs 3 newer runs to come back. With `--mark`, as the daily pass will run it, a workflow with no runs since the last pass reports nothing new, so nothing is drafted and no tokens are spent. Nothing calls it on its own yet: drafting the change is the spec's next phase.

**Needs:** 2026-12-05: Each workflow run leaves a local record

**Controls:** SA-9

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`docs/specs/010-workflows-that-learn/TASKS.md`](docs/specs/010-workflows-that-learn/TASKS.md)

**Do:** nothing.

## 2026-12-05: Each workflow run leaves a local record

The first part of SPEC-010, workflows that learn from their runs. `run-workflow` now ends each run by recording it with the new [`scripts/workflow_runs.py`](scripts/workflow_runs.py): the mode, whether the gate passed, the reviewer's findings by kind, whether the person approved the draft, and, if they changed it, a one-line summary of the kind of correction and a short tag, which they confirm in the chat. A record never holds a draft's or an input's text, and for a workflow whose `restricted_data` isn't `none` the summary is the tag alone. A workflow with no `restricted_data` counts as restricted. A loop or schedule run is recorded as waiting: `waiting` lists them, a loop run's merged pull request is its yes, and `approve` settles it. Records live in `local-data/workflow-runs/`, which git ignores, and go after 90 days (`SANVIO_KEEP_DAYS`), dropped whenever a run is recorded and at each Claude Code session start, none while `SANVIO_HOLD` is on. Nothing reads them yet: the pass that finds a recurring correction is the spec's next phase.

**Controls:** SA-9

Files: [`scripts/workflow_runs.py`](scripts/workflow_runs.py), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_workflow_runs.py`](tests/test_workflow_runs.py), [`docs/specs/010-workflows-that-learn/TASKS.md`](docs/specs/010-workflows-that-learn/TASKS.md)

**Do:** nothing. Running a workflow now asks one more question at the end, whether you approve it and what you changed.

## 2026-12-05: loop.py imports scripts/context_connector.py

The context connector's pure parts moved out of [`scripts/loop.py`](scripts/loop.py) into [`scripts/context_connector.py`](scripts/context_connector.py): its constants, how a tool's name is read, what the context reader is told, and what of its report reaches a prompt or a pull request. Nothing behaves differently. `loop.py` now imports it, as it imports `names.py`, so the reusable review workflows check it out beside them.

**Needs:** 2026-12-05: A context connector looks business terms up, definitions only

Files: [`scripts/context_connector.py`](scripts/context_connector.py), [`scripts/loop.py`](scripts/loop.py), [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`.github/workflows/review-pr-bedrock.yml`](.github/workflows/review-pr-bedrock.yml), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`examples/ci/README.md`](examples/ci/README.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`docs/specs/008-context-connector/TASKS.md`](docs/specs/008-context-connector/TASKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** a copy that takes files one by one takes [`scripts/context_connector.py`](scripts/context_connector.py) with [`scripts/loop.py`](scripts/loop.py), or the loop won't start. A product repo that calls the review workflow by a pinned commit needs nothing until it moves the pin.

## 2026-12-05: An issue run's state can leave the machine

A new machine key in the factory's `loop.json`, `state_sink_command`, is a command the loop runs each time an issue run's state changes, so a machine that's thrown away doesn't take `.loop/` with it. It gets `status N` after each `status.json` write from issue N's run, `history N` after its `history.jsonl` line, and `done N` once, after the run's last write to `.loop/issue-N/`, whether it opened a pull request, was blocked or failed. A run stopped with Ctrl-C may not get its `done`. It runs in the state folder with the agents' environment, which keeps the model's sign-in variables and the `agent_env` names, for 30 seconds at most. A failure is one `WARN` line and the run carries on. The loop waits for each call, so a slow command slows the loop. Where the state goes is up to the command. It's empty by default, which runs nothing, it doesn't run for `review`, and a project's own `loop.json` that sets it is refused.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, or set `state_sink_command` in the factory's `loop.json` to send each issue run's state off the machine. Restart the loop to take it.

## 2026-12-05: A context connector looks business terms up, definitions only

When a ticket uses a business term the code doesn't define, such as "active customers", the agent can now look it up where the company keeps its definitions instead of guessing: in a Claude Code session, and in the loop before it plans. [`examples/context-connector/`](examples/context-connector/) is a working one on invented data: an MCP server, standard library only, with four lookup tools (`search_terms`, `get_definition`, `get_table`, `get_lineage`) that return definitions, rules, owners and lineage, and never the sample values, profiles or row counts a real catalog keeps beside them. `demo.sh` has Claude Code write one ticket's SQL twice, without and with it. In one recorded run each, kept in `runs/`, the agent without it counted 7 days of orders of any status, and the agent with it used the certified rule: 90 days of shipped or delivered orders, wholesale and internal accounts left out.

In the loop, `context_connector` in the factory's `loop.json` names the server's command and the lookup tools a reader may call. Before the plan, that reader, with no other tool, writes `.loop/issue-N/context.md`; the planner and the build get it quoted under `## Definitions from the context connector`, and the pull request lists the tools called and each term with its status under `## Context looked up`. The loop refuses to start when a named tool's name reaches data (`run_query`, `get_sample_rows`, `list_queries` and the like) or isn't one the guard reads as a plain read, and when the repo isn't private; `context_refuse` adds words to that list. A report from a reader whose calls got no answer isn't used. The connector is set in a project's own entry, so one company's never reaches another project. The server runs sandboxed where commands do, and a credential it needs is named as a Keychain item or one of the loop's own variables, which the loop hands it outside any argv. `context_allow` lets a tool the operator has checked past the name check. A lookup that fails never blocks the issue. [SPEC-008](docs/specs/008-context-connector/SPEC.md) is the spec. Off by default.

**Controls:** AC-5, SA-9

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`examples/context-connector/`](examples/context-connector/), [`tests/test_context_connector.py`](tests/test_context_connector.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`docs/specs/008-context-connector/`](docs/specs/008-context-connector/), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To try it, `python3 examples/context-connector/server.py --call get_definition '{"name": "active customer"}'` from the root, or `sh examples/context-connector/demo.sh`, which starts two short sessions on your `claude` login. For the loop, add the server to Approved tools, then set `context_connector` as [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) shows, and restart the loop.

## 2026-12-05: The loop asks a claim command before it takes an issue

A new `claim_command` in `loop.json`, empty by default, is asked once per issue run, after the dependency check and before any label, comment or worktree, as `<command> OWNER/NAME N`. Exit 0 takes the issue. Anything else, a command that can't start, or one that runs past 60 seconds leaves the issue unchanged on GitHub with no worktree made, writes a `CLAIM` line to `loop.log`, and holds that issue back for `poll_seconds` while the loop takes the next. So two machines sharing a repo don't both take one issue. The command gets the agents' environment, and whatever owns the claim releases it.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless several machines share a repo; then set claim_command in loop.json

## 2026-12-05: Every streaming Claude agent stops at the issue's token cap

`max_issue_tokens` used to stop only the build and the tester. Now it stops every streaming `claude` agent in an issue run: the planner, plan check, step-back, reviewer, evaluator and retro too. A stopped planner, plan check, step-back, reviewer or evaluator blocks the issue with the same `used N tokens this run, over max_issue_tokens M` reason a stopped build's comment starts with, and no pull request opens. A stopped retro leaves the run's outcome as it was, and `loop.log` says it was cut short. Each line in `.loop/history.jsonl` gains `over_cap_tokens`: how many tokens the run used past the cap, `0` with no cap or under it. A review of someone else's pull request isn't watched, and agents other than `claude` still run to their end.

**Needs:** 2026-11-15: Stop a build over the token budget; 2026-11-30: A second reader steps back from the plan; 2026-11-30: The step-back runs again after two FIX rounds; 2026-12-04: A plan that contradicts itself stops before the build

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing. A run near its cap now ends closer to it, so an issue that used to finish just over `max_issue_tokens` may block instead; raise the cap if that happens often.

## 2026-12-05: Nodes now lists a machine that runs no loops

*Factory health*'s *Nodes now* now builds its list from every machine's latest heartbeat, not just its loops. A machine that runs no factory loop, such as one that only hosts a bot, used to be missing from the list. It now appears with its Claude plan, and with no loops counted.

Files: [`examples/usage-store/queries/health-nodes.sql`](examples/usage-store/queries/health-nodes.sql), [`examples/usage-store/grafana/dashboards/health.json`](examples/usage-store/grafana/dashboards/health.json), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if you run a store, rebuild its image: in the cloud, build and push a new image and apply; locally, rebuild the image. Nothing changes on your machines.

## 2026-12-05: Factory health shows each machine's Claude plan and each loop's model

*Nodes now* has two new columns, the Claude plan and tier each machine signs in on, such as `max` / `max_20x` or `team`. *Loops now* has a new column, the model each loop's agent last ran on, such as `claude-opus-5-5`. This answers RQ-11.

Each heartbeat now carries:
- `claude`: the sign-in method, plan and tier, read from `claude auth status`. Nothing else that command prints leaves the machine: no email, no organization, no ids.
- `model` on each listed loop, taken from its newest usage record.

A heartbeat without them still passes.

Files: [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), [`examples/usage-store/queries/health-nodes.sql`](examples/usage-store/queries/health-nodes.sql), [`examples/usage-store/queries/health-loops.sql`](examples/usage-store/queries/health-loops.sql), [`examples/usage-store/grafana/dashboards/health.json`](examples/usage-store/grafana/dashboards/health.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`docs/specs/004-usage-export/SPEC.md`](docs/specs/004-usage-export/SPEC.md), [`tests/test_send_usage.py`](tests/test_send_usage.py), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** update the store before the machines. A store on the old shape rejects a heartbeat carrying `claude` or `model`, so rebuild and deploy the store first, then update each machine. The heartbeat finds `claude` on its `PATH`, or in `~/.local/bin`, `/opt/homebrew/bin` or `/usr/local/bin`.

## 2026-12-05: Three Claude Code settings, tested at the flag tier

[`docs/managed-settings-tested.md`](docs/managed-settings-tested.md) records what happened when three settings were tried (#632), at the flag tier: the tier the loop gives its build agents their sandbox block through, and a stand-in for an administrator's managed settings. `sandbox.allowUnsandboxedCommands: false` stopped a command the model retried with the sandbox off, even with permission prompts bypassed, and a settings `env` value beat the person's own `export` in Bash and in a hook. Claude Code didn't exit at start-up when the sandbox binary was blocked, as `failIfUnavailable` promises: each command failed with exit 126 instead, and `sandbox_settings`' docstring in [`scripts/loop.py`](scripts/loop.py) now says so. `sandbox.failIfUnavailable` and the managed MCP allowlist weren't tested, and none of the three has been tried at the managed tier yet: the doc has the steps for that run.

**Controls:** AC-5

Files: [`docs/managed-settings-tested.md`](docs/managed-settings-tested.md), [`scripts/loop.py`](scripts/loop.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing yet. None of the three has been tried as a managed setting, and two aren't tested at all: read the doc's table before relying on one.

## 2026-12-05: Update a workflow from the repo it was installed from

New: the `workflow-updates` skill brings a workflow in [`workflows/`](workflows/) up to date with the repo it was installed from. A workflow records that in an optional `source` block in its `workflow.json`: an https `repo`, the `ref` it follows, its `path` in that repo and the full `commit` it was installed at. The skill fetches the repo into a scratch clone under `$TMPDIR`, and `python3 scripts/workflow_updates.py plan` sorts each changed file into take (unchanged here since install), merge, new, removed and never (the inputs and output folders, dotfiles, and local files the source never had). It shows the diff of each merge file, and on one yes per workflow `apply` copies only the take and new files, saving what they replace and the `workflow.json` under `.sanvio/workflow-updates/`, and moves `source.commit` to the tip. Then it runs [`scripts/check_workflow.py`](scripts/check_workflow.py). It refuses a clone whose origin isn't the recorded repo, follows no source but the one in the installed copy's `workflow.json`, never runs anything from the clone, never deletes a file and never asks for credentials. `scripts/workflows.py show` now refuses a workflow whose `source` block isn't sound, so a malformed one also stops `run-workflow`. The supplier-terms example records its source.

**Needs:** 2026-11-18: Run a workflow by name; 2026-11-16: Build a workflow from a blueprint; 2026-11-16: How to build a workflow; 2026-11-29: A second worked workflow, event contacts

**Controls:** AC-5

Files: [`skills/workflow-updates/SKILL.md`](skills/workflow-updates/SKILL.md), [`scripts/workflow_updates.py`](scripts/workflow_updates.py), [`scripts/workflows.py`](scripts/workflows.py), [`tests/test_workflow_updates.py`](tests/test_workflow_updates.py), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`docs/building-workflows.md`](docs/building-workflows.md), [`examples/workflows/supplier-terms/workflow.json`](examples/workflows/supplier-terms/workflow.json), [`AGENTS.md`](AGENTS.md), [`STARTER-SKILLS.md`](STARTER-SKILLS.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing; add a `source` block to a workflow's `workflow.json` to make it updatable.

## 2026-12-04: Reviewer flags a self-contradicting plan

On every round, from the first, the loop's reviewer writes a `CONFLICT:` line quoting any two statements in the plan that disagree about what the build should do, as `"<first statement>" | "<second statement>"`, or `CONFLICT: none`. A review that quotes two blocks the issue whatever its verdict, before the reversal check and before any pull request: the issue is labelled `loop:blocked`, and the comment quotes both statements and asks which holds. The history line gains `conflict`, true or false for each round. A `CONFLICT:` line on a review that didn't run counts for nothing.

**Needs:** 2026-12-04: The loop's reviewer sees its last review, and a reversal stops the issue

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. An issue blocked this way goes back on the loop once you've said in the ticket which statement holds: take `loop:blocked` off and put `loop-ready` back.

## 2026-12-04: Reviews block one user's data reaching another

The review-pr skill now blocks a path where one user's records, files or messages could be returned to or acted on for another user, including where the code leaves keeping them apart to a service's matching, a caller's check or an id's format instead of checking ownership itself. The loop's review reads the same list, so it sends a build like that back. A new eval case, [`14-cross-user-prefix-read`](examples/ci/evals/14-cross-user-prefix-read/), loads a user's notes with a prefix query that also matches longer ids, and checks a review finds it.

**Needs:** 2026-11-21: Reviewers block a silent skip of required money data

**Controls:** AC-5, prompt-injection

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/14-cross-user-prefix-read/`](examples/ci/evals/14-cross-user-prefix-read/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-12-04: Review blocks a data job that reports success after failing

The review-pr skill, and the loop's reviewer, which reads the same rule, now block a failure swallowed or reported as success in a job that deletes, scrubs or expires personal data or applies a user's consent, where the rule used to say only "money or data", and a new eval case, [`13-retention-job-reports-ok`](examples/ci/evals/13-retention-job-reports-ok/), checks a review finds one.

**Controls:** AC-5, prompt-injection

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/13-retention-job-reports-ok/`](examples/ci/evals/13-retention-job-reports-ok/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-12-04: A secret in a command or URL is a leak in review

The review-pr skill and the security reviewer now treat a secret put into a command, a URL, a query string or a process argument, such as a token in a `curl` line or a CI `run:` step, as a leak, because shells, CI runners and infrastructure tools print a failed command and process lists show arguments. Before, both named only a secret in code, config, CI or logs. The loop's own review reads the skill's Blocks list, and the reusable CI review runs the skill, plus the security reviewer where a caller names it, so each now reports such a change. A new review-pr eval case, `12-token-in-a-curl-url`, puts a credential that isn't a registered secret into a `curl` URL, and fails a review that explains why the step could fail without naming the token.

**Controls:** AC-5, prompt-injection

Files: [`agents/security-reviewer.md`](agents/security-reviewer.md), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/12-token-in-a-curl-url/`](examples/ci/evals/12-token-in-a-curl-url/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-12-04: review-pr holds a change to what the privacy notice promises

When a change stores, moves, keeps, deletes or sends personal data, [`skills/review-pr/`](skills/review-pr/) now finds the project's privacy notice, reads each claim the change touches, and blocks code that does what the notice says it doesn't, or doesn't do what it says it does; a notice it can't find goes under **Not checked**. The loop's own review reads step 5's Blocks entries, so it now carries the new one too. A new eval case, `11-broken-privacy-promise`, checks the review catches a send the notice rules out.

**Controls:** AC-5, prompt-injection

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/11-broken-privacy-promise/`](examples/ci/evals/11-broken-privacy-promise/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-12-04: repo-audit lives in skills/

[`skills/repo-audit/`](skills/repo-audit/) audits a whole repository against a security and quality baseline (secrets, pre-commit hooks, git workflow, linting, formatting, tests, dependencies, CI, supply chain and docs) and says which gaps block the phase it's in. It's copied from Stelliad at the commit the plugin is pinned to, with its licence, and bound to this factory: commands a repository's own `.audit.yaml` names run only after a person has read them and said yes, and `--fix` writes into the audited repository only when asked, after a `--dry-run`. The plugin's `stelliad:repo-audit` is the same text without those rules; use the copy here.

**Controls:** AC-5, SA-9

Files: [`skills/repo-audit/`](skills/repo-audit/), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Run `/repo-audit --repo <path>`.

## 2026-12-04: Eval cases from a real commit

An eval case can now review a real commit with the code around it. In place of a work file, a case's `case.json` can hold `source`, a repository and a commit. Before each run, [`scripts/eval_agents.py`](scripts/eval_agents.py) writes the commit's diff to `work.patch` and unpacks the code at the commit, with no history, into `tree/`. Both go in a temporary folder, the session starts there, and the folder is removed when the session ends. `git` is a local folder or a URL your own git can clone, and a `${NAME}` in it is read from the environment. A run whose variable isn't set, whose repository can't be read or whose commit isn't in it fails with that one reason, and the other cases still run. A case with both `source` and `work`, or with neither a `source` nor a work file, now stops the load with an error naming its folder. A suite of real commits belongs in a private repository, its path given by a variable such as `${EVAL_REPO}`. The factory ships none.

Files: [`scripts/eval_agents.py`](scripts/eval_agents.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`docs/factory-evals.md`](docs/factory-evals.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. A suite of real commits goes in a private repository, never this one.

## 2026-12-04: auto_merge holds pull requests that change held paths

With `auto_merge` on, `loop.py review` no longer merges a pull request that changes a held path, whatever its grade, and the log says `it changes held paths:` and names them. A person merges it by hand. A held path is one a glob in the new `auto_merge.hold_paths` matches. Where the base has `security/VERSION` from [`tools/api-security/`](tools/api-security/), `security/**`, `.github/workflows/**`, `.github/actions/**`, `**/CODEOWNERS` and `config.json`'s `deploy_workflows` are held too, and a hardened project's `security/hold-paths.txt` globs as well. The hold files are read from the base just fetched from `origin`, never from a working tree or the pull request. Anything that can't be read holds the merge: a base that can't be fetched, a security file that's missing or unreadable, or a changed-file list GitHub can't give whole. `hold_paths` is set where `auto_merge` is, and one set at the top level reaches every project.

**Needs:** 2026-11-12: Auto-merge for graded pull requests; 2026-11-13: Refused auto-merges are tried again

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/review-rubric.md`](docs/review-rubric.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless `auto_merge` is on. If it is, add `"hold_paths"` for any paths a person should always merge, and expect any pull request on a base with `security/VERSION` that touches `security/`, workflows or `CODEOWNERS` to wait for you.

## 2026-12-04: A plan that contradicts itself stops before the build

After Shape, a reader now checks every plan against itself: a step against the plan's own `## Decisions`, or against the ticket. A conflict gets one replan, with the check's answer as evidence; a plan that still contradicts itself builds nothing, and the issue is blocked with a comment quoting both statements and asking which holds. The check's answer is in `.loop/issue-N/plan-check.md`, `loop.log` has a `PLANCHECK` line, its usage is under the step `plan-check`, and the history line gains `reason`, `plan-conflict` for such a block. A check that fails or gives no verdict goes on as if the plan were consistent. It costs one read-only agent run per issue.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-12-04: An agent's own git status never looks inside a repository left in a worktree

Outside caller mode, every agent the loop starts, the build, the tester and the readers, now has `diff.ignoreSubmodules=dirty` in its environment, and `submodule.<name>.ignore=dirty` for each submodule named in the `.gitmodules` git reads in its folder. Claude Code runs `git status` in the worktree when a session starts, outside any sandbox, and before this, a repository a command or a build left there, staged as a submodule with a `.gitmodules` saying `ignore = none`, would have it look inside and run a filter that repository's own config names. A submodule's moved commit still shows; a change inside it that isn't committed there doesn't, in the git the agent's own shell runs too. A `.gitmodules` that isn't a plain file, such as a pipe, refuses the session. Caller projects keep what they had.

**Needs:** 2026-11-29: The loop's git never looks inside a repository left in a worktree; 2026-11-18: A caller's checkout can't change what the loop's own git runs

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless a project's tests, run by a build agent in its own shell, check for uncommitted changes inside a submodule: the agent's git won't show them, so run those tests through `test_command`, which the loop runs without these settings.

## 2026-12-04: The loop's reviewer sees its last review, and a reversal stops the issue

From round 2, the loop's reviewer gets its own review of the round before, quoted as evidence, and writes a `REVERSES:` line naming each earlier finding it now contradicts, as `<the earlier finding> -> <this review's finding>`, or `REVERSES: none`. A FIX that reverses an earlier finding no longer starts another build: the issue is labelled `loop:blocked`, and the comment quotes what each round said and asks which holds. A PASS that reverses one opens the pull request as usual, with a `## Reversed in review` section. The history line gains `reversed`, true or false for each round. Round 1's review prompt is unchanged, and a `REVERSES:` line in round 1 or on a review that didn't run counts for nothing.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. An issue blocked this way goes back on the loop once you've said in the ticket which finding holds: take `loop:blocked` off and put `loop-ready` back.

## 2026-12-04: A default project's commands leave nothing running

In the default sandbox, a project's `test_command`, `generate_command` and `setup_command` now run held, as they already did under `sandbox_strict` and for a caller: nothing on stdin, a session of their own with no terminal, and whatever a command leaves running in that session ended before the loop's own git runs in the worktree. Before, a process one started in the background kept running, and could stage a repository or change the index while the loop's git read it. Where the session can't be confirmed empty, the command fails with code 125 and the loop runs no git in that worktree until it stops. A process started with `setsid` isn't found. Off a Mac, or with `sandbox_commands` false, the commands run as before. Under `sandbox_strict` too, a held command that opened a terminal by name, such as the loop's tmux pane or another of your terminal windows, made it its session's own, and macOS cut that terminal off for everyone when the command ended: the session's first process is now a shell that only runs the command and passes on its exit code, so that can't happen. A held command killed by a signal now exits with 128 plus the signal's number, as a shell reports it.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if a project's `setup_command` starts a server or daemon that its `test_command` uses, move the start into `test_command`: the loop now ends it when `setup_command` returns.

## 2026-12-04: Factory health draws what each loop worked on, step by step

*Factory health* has a *Step timeline*: a lane for each node and loop, and a bar for each step a run worked at, such as `BUILD #12`, colored by step, empty while the loop is idle. It takes the Project picker and the time range. Finished runs come from the bundle and the step in progress from the latest heartbeat. This answers RQ-10, what each node's loop worked on through the day.

To draw it, the loop's history line now keeps `steps`, each step a run worked at and when it began, in the loop's own clock. The bundle carries them in UTC, converted on the machine, followed by `["", end]` for the run's end. A line from before this change has no `steps` and still exports.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/export.py`](scripts/export.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`scripts/send_usage.py`](scripts/send_usage.py), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), [`examples/usage-store/queries/health-timeline.sql`](examples/usage-store/queries/health-timeline.sql), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/health.json`](examples/usage-store/grafana/dashboards/health.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`docs/specs/004-usage-export/SPEC.md`](docs/specs/004-usage-export/SPEC.md), the tests, `CHANGELOG.md`.

**Do:** update the store before the machines. A store on the old shape rejects a bundle carrying `steps`, so rebuild and deploy the store first (in the cloud, build and push a new image and apply; locally, rebuild the image), then update each machine and restart its loops.

## 2026-12-04: The eval how-to's start command makes the loop:blocked label

The start command in [`examples/eval-suite/README.md`](examples/eval-suite/README.md) created only the `loop-ready` label, and the loop now won't start in a repo without `loop:blocked`, so a run that followed it stopped before its first issue. The command creates both now.

Files: [`examples/eval-suite/README.md`](examples/eval-suite/README.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** if you copied the old start command, add `gh label create loop:blocked -R {repo} --force &&` after the `loop-ready` one.

## 2026-12-03: Kiro builds in the loop

`agent` and `tester_agent` in `loop.json`, and a model rule's or an `on_fail`'s build, can now be `kiro` or `kiro:<model>`, such as `kiro:amazon-ergo` for Amazon's Ergo model, which runs through `kiro-cli chat --no-interactive`. Each session runs as a Kiro agent the loop writes to `~/.kiro/agents/` under a new random name and removes afterwards. The agent gets Kiro's read, write, grep and glob tools only, plus its shell for `git rm`, so it can remove a file a review flagged, and for the test command when `builder_runs_tests` is on. Before every tool call, [`.claude/hooks/kiro_guard.py`](.claude/hooks/kiro_guard.py) applies [`guard.py`](.claude/hooks/guard.py)'s rules to the call, holds it to the issue's worktree and the clone's `.git` as a caller's `claude` build is held, and refuses anything it can't read. It also refuses writes to Kiro's own agent, settings and hook folders. `kiro` can't plan, review or step back, and it can't build where `network_allow` is set, a caller project's included, since only Claude Code's sandbox holds a build's shell there. `run` won't start where `loop.json` names `kiro` and `kiro_guard.py` is missing. Kiro bills credits and prints no usage, so a `kiro` run's tokens and cost are recorded as not reported.

**Controls:** AC-5, AU-9

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/kiro_guard.py`](.claude/hooks/kiro_guard.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_kiro_guard.py`](tests/test_kiro_guard.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`steering/gates.md`](steering/gates.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless you want Kiro builds. Then sign in with `kiro-cli login`, set `"agent": "kiro:<model>"` or a model rule, and run [`scripts/eval_factory.py`](scripts/eval_factory.py) on it against your usual model before it takes real work.

## 2026-12-03: Run one named issue with run-one

`python3 scripts/loop.py run-one --issue N` works issue N from pickup to a pull request or a block, then exits: 0 for a pull request, 2 for a block, 3 for a block over `max_issue_tokens`, and 1 for anything else. It's for a short-lived container or CI job that runs one issue each, such as one running on a GitHub App's token. It never lists issues, asks `gh api user` on the way in, takes the lock or opens tmux. It makes the checks `run` makes before it takes any issue, then refuses a closed issue, one without `ready_label`, one carrying `blocked_label`, one whose block GitHub hasn't taken yet, and any start while a live loop holds the lock in the same clone. It doesn't skip an issue assigned to someone else, which needs `gh api user`. `run` works as before. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) says what it leaves out, and that a Ctrl-C ends it without stopping the agents it started.

**Needs:** 2026-11-30: A caller's agent's setsid child is ended by its sandbox

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing to take it. To run one issue in a container, use `python3 scripts/loop.py run-one --issue N`.

## 2026-12-03: A caller's commands read fewer sysctls and semaphores

A caller project's commands could read every `sysctl`, process listings included, use any of your named POSIX semaphores, and ask macOS's `diagnosticd` for the unified log. They now read only the `sysctl`s a measured workload reads (OS version, host name, hardware size, CPU feature flags, and the name lookups `sysctl -n` makes), use only the semaphores Python's `multiprocessing` names `/mp-...`, and don't get `diagnosticd`; a failing command's refusals leave `diagnosticd`'s out. The `log stream` that collects refusals now stops at 8 MB, and is read no further than that. A loop killed while a caller's command ran left it running: the next `run` ends it, found by a pid file the loop now writes beside it and checked against its start time and command line, and removes the files it left.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless a caller project's tests read a `sysctl` or use a semaphore off these lists: a failing command's output names what was refused.

## 2026-12-03: Docs say the spec and ticket skills are local

[`steering/data-and-tools.md`](steering/data-and-tools.md) gave the Stelliad plugin's reason for being on as its `create-ticket` and `create-spec` skills, which now live in [`skills/`](skills/). It now names what the plugin is still on for. The workshop's spec card runs `/recover-spec` from this repo, and [`skills/factory-trends/`](skills/factory-trends/) reviews changed plugins with this repo's own `review-skill` rather than Stelliad's.

Files: [`steering/data-and-tools.md`](steering/data-and-tools.md), [`docs/workshop/onboarding-cards.html`](docs/workshop/onboarding-cards.html), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md)

**Do:** nothing.

## 2026-12-03: The pull request chart's project names stand upright

*Factory activity*'s pull request chart writes each project's name at 90 degrees, so long names no longer run into one another. A name longer than 24 characters is cut short with an ellipsis.

Files: [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/activity.json`](examples/usage-store/grafana/dashboards/activity.json), `CHANGELOG.md`.

**Do:** if you run a store, rebuild its image: in the cloud, build and push a new image and apply; locally, rebuild the image.

## 2026-12-03: recover-spec lives in skills/

[`skills/recover-spec/`](skills/recover-spec/) works backwards from code that runs with no written spec: it reads the repo, grades every statement observed, inferred, intended, undecided or contradiction, and returns the undecided ones as questions for whoever owns the system. Copied from Stelliad at `65632a3` like the nine before it, with Stelliad's licence beside it. Its default routes already match [`steering/building-and-testing.md`](steering/building-and-testing.md): `SPEC.md` at the root, subsystems in [`docs/specs/`](docs/specs/). The spec skills that pointed at Stelliad's copy now point here.

Files: [`skills/recover-spec/`](skills/recover-spec/), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`skills/create-spec/`](skills/create-spec/), [`skills/plan-spec/`](skills/plan-spec/), [`skills/implement-spec/`](skills/implement-spec/)

**Do:** nothing. Run `/recover-spec <repo-path>`.

## 2026-12-03: Spec, ticket and done skills live in skills/

Nine of Stelliad's skills are now copied into [`skills/`](skills/) at Stelliad commit
`65632a3`, each with Stelliad's MIT licence beside it: `create-ticket`,
`review-ticket`, `create-spec`, `plan-spec`, `implement-spec`, `review-spec`,
`test-first`, `verify-done` and `run-gates`. They're bound to this factory:
the spec skills write to [`docs/specs/`](docs/specs/), and the ticket skills use `loop-ready`
as the Ready label. [`AGENTS.md`](AGENTS.md) points at these copies instead of
`stelliad:<name>`. The Stelliad plugin stays switched on for its other skills.

Files: [`skills/create-ticket/`](skills/create-ticket/), [`skills/review-ticket/`](skills/review-ticket/), [`skills/create-spec/`](skills/create-spec/), [`skills/plan-spec/`](skills/plan-spec/), [`skills/implement-spec/`](skills/implement-spec/), [`skills/review-spec/`](skills/review-spec/), [`skills/test-first/`](skills/test-first/), [`skills/verify-done/`](skills/verify-done/), [`skills/run-gates/`](skills/run-gates/), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`STARTER-SKILLS.md`](STARTER-SKILLS.md), [`steering/tickets.md`](steering/tickets.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md), [`docs/workshop/README.md`](docs/workshop/README.md), [`docs/workshop/onboarding-cards.html`](docs/workshop/onboarding-cards.html)

**Do:** nothing. Invoke them as `/create-spec`, `/create-ticket` and so on; the `stelliad:` names still work but aren't the ones [`AGENTS.md`](AGENTS.md) uses.

## 2026-12-03: Your sandbox settings don't reach a caller's agents

Measured on Claude Code 2.1.336: the sandbox block the loop passes a caller project's build and tester agents replaces a lower settings scope's sandbox block whole. Keys that would widen the sandbox, such as `excludedCommands`, `filesystem.allowWrite` or `network.allowUnixSockets`, applied without the loop's block and didn't apply with it, even the ones the block doesn't set. It was measured with the keys in project settings, which rank below the loop's settings as your user settings do. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) said your other user `sandbox` keys weren't overridden; it now says what was measured, and a test holds that a caller's agents always get the loop's whole block.

**Needs:** 2026-12-03: The loop's agents can't send Apple events

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-12-03: The loop's agents can't send Apple events

Claude Code's sandbox lets a shell send Apple events and Launch Services open requests when `sandbox.allowAppleEvents` is true, and `open` can then start a program outside the sandbox, where the loop's sweep never finds it. It's off by default, but your user settings, which the loop's agents load, can turn it on. The loop now sets it to false in the sandbox settings it passes to its build and tester agents, which Claude Code ranks above your user settings. Measured on Claude Code 2.1.334 with the loop's own command: with it false, `open` from the agent's shell is refused; with it true, `open` started an app.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless an agent of the loop's needs Apple events, which it now can't have. Restart the loop to take it.

## 2026-12-03: The pull request chart shows where each one ended up

*Factory activity*'s pull request chart is now one stacked bar per project, instead of three bars side by side. The bar is the pull requests the loop opened in the time range, with an issue the loop ran again counted once. Its parts show where each one ended up:
- **merged**
- **closed** without merging
- **still open**, as a running loop last found it on GitHub
- **not checked**, which is either open in a heartbeat from a loop that isn't running, or with no record in any heartbeat

The three bars before counted different pull requests: those opened in the range, and those merged or closed in it. So merged could exceed opened, and a pull request that wasn't checked read as open work. The `loop_prs` view now carries whether the reporting loop is running.

Files: [`examples/usage-store/queries/activity-prs-by-project.sql`](examples/usage-store/queries/activity-prs-by-project.sql), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/activity.json`](examples/usage-store/grafana/dashboards/activity.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if you run a store, rebuild its image: in the cloud, build and push a new image and apply; locally, rebuild the image. Nothing changes on your machines.

## 2026-12-03: The GitHub line's counts open GitHub

In the `github-status` line above the prompt, the repo name, the actions count, the pull requests count and the issues count are now links. Clicking one opens the repo, its Actions page, its pull requests or its issues on GitHub in your browser, for the repo the line is about, a project in focus included. The wave over a running action keeps going while it's a link.

Files: [`examples/mods/github-status/hooks/logic.ts`](examples/mods/github-status/hooks/logic.ts), [`examples/mods/github-status/hooks/register.tsx`](examples/mods/github-status/hooks/register.tsx), [`examples/mods/github-status/hooks/logic.test.ts`](examples/mods/github-status/hooks/logic.test.ts), [`examples/mods/github-status/hooks/command.test.ts`](examples/mods/github-status/hooks/command.test.ts), [`examples/mods/github-status/README.md`](examples/mods/github-status/README.md), [`examples/mods/github-status/.claude-plugin/plugin.json`](examples/mods/github-status/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update github-status@sanvio-factory`, or start a new session, to take version 0.7.0.

## 2026-11-30: A caller's agent's setsid child is ended by its sandbox

A process that a caller project's build or tester agent's shell starts with `setsid`, such as one the caller's tests start when the agent runs them, left the agent's session and kept running after the agent ended. Each caller build or tester session now gets a marker file of its own in its Claude Code sandbox's `denyRead`. When the session ends, however it ends, the loop finds and ends what is still in that sandbox, the same way it does for a caller's commands. While a Bash call runs, the loop looks for the sandbox once a second. If the sandbox can't be confirmed empty, or a Bash call ran 3 seconds or more without the sandbox ever being found, the step fails with code 125 and the loop runs no git in that worktree until it stops. When a sweep can't confirm a command's or an agent's sandbox empty, the marker files are now kept until the loop stops, which sweeps them once more and logs an `ERROR` if that still can't confirm. This was measured on Claude Code 2.1.332, where an agent's shell can still reach LaunchServices, so a program it starts with `open` runs outside the sandbox and isn't found.

**Needs:** 2026-11-30: A caller's setsid child is ended by its sandbox

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. A caller project's loop picks it up when it restarts.

## 2026-11-30: The step-back runs again after two FIX rounds

With `step_back` on, when the reviews of two rounds in a row say FIX, the step-back reader runs once more before the next build, once a run. It gets the ticket, the plan, the branch's diff and both reviews, answers whether the approach itself is the problem in `.loop/issue-N/step-back-round-<round>.md`, and ends `VERDICT: CONTINUE` or `VERDICT: REPLAN`. A REPLAN plans again with the answer as evidence, keeping the plan so far as `plan-<round>.md`; the branch keeps its work and the next build is told it may undo what the new plan doesn't need. A run replans for a step-back once in total. Its `STEPBACK` line names the round, its history entry is `{"at": <round>, "verdict": ...}`, and the pull request quotes it after the plan-time one. [SPEC-006](docs/specs/006-step-back/SPEC.md) has the design.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. It runs wherever `step_back` is already on.

## 2026-11-30: A caller's setsid child is ended by its sandbox

A process a caller project's `test_command`, `setup_command` or `generate_command` starts with `setsid` left the command's session, so it kept running after the command ended. Each command's sandbox now denies reading one empty file and allows another, both with names the command can't guess, and when the command ends or times out the loop asks the kernel which of your processes have a sandbox that answers that way, stops each, asks again and kills it only if it still does. Where it can't tell, or one is still there after its last look, or the command never showed as in its sandbox while it ran, the command fails and the loop runs no git in that worktree, as for a session it can't confirm empty. A `setsid` child of a build or tester agent's shell isn't covered yet and still keeps running. `run` checks at start that this works on the machine and takes no issue from a caller project where it doesn't, with one `ERROR` line saying why. Measured on macOS 26.6.2 on Apple silicon; an Intel Mac isn't tested live, and the start check refuses it if the check doesn't work there.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. A caller project's loop picks it up when it restarts.

## 2026-11-30: A second reader steps back from the plan

With `step_back: true` in the factory's `loop.json`, a second reader steps back from each issue's plan after Shape and before the first build. It answers five questions in `.loop/issue-N/step-back.md` (problem or symptom, what the repo already has, what it touches outside the Scope, another approach, what a person would ask) and ends `VERDICT: PROCEED` or `VERDICT: REPLAN`. A REPLAN plans once more with the answer as evidence, keeping the first plan as `plan-1.md`. The answer reaches the build and review prompts as quoted notes, and the pull request gets a `## Step back` section. It never blocks an issue: a step-back that fails, gives no verdict or goes over the budget is logged and the run goes on. `step_back_agent` names the reader, `reader_agent` when empty. `loop.log` gets a `STEPBACK` line, its usage is under `step-back`, and each `.loop/history.jsonl` line gains `step_back`. Off by default. [SPEC-006](docs/specs/006-step-back/SPEC.md) has the design.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To try it, set `"step_back": true` in your factory's `loop.json` and restart the loop.

## 2026-11-29: A caller's commands start from a sandbox that denies everything

A caller project's `test_command`, `generate_command` and `setup_command` now run in a `sandbox-exec` profile that starts from `(deny default)` and allows back only what spike #666 measured a typical test suite needing on macOS 26.6.2: its own processes, reading (still narrowed by the caller's rules), a few devices, `sysctl` reads, POSIX semaphores, the network, and seven macOS services for logging, temp folders, user lookups and certificate checks. Any other macOS service or operation is refused, where before only the ones the profile named were. A command that fails now ends its output with up to 20 of the refusals the kernel reported for its own sandbox while it ran, read with `log stream`.

**Needs:** 2026-11-18: A caller's commands are held to their own folders; 2026-11-18: A caller's checkout can't change what the loop's own git runs

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing, unless a caller's tests need a macOS service or operation off the list: they now fail. Read the lines after `the sandbox refused this command` at the end of the issue's `test-output.txt`, or `setup-output.txt`, and open an issue naming what it was refused.

## 2026-11-29: The dashboard shows cost per merged pull request for each model rule

The factory dashboard's Loop spend has a **By rule** table after the models: for each model rule this repo's runs matched since the range's first day, the estimated cost per loop pull request merged, how many merged, the share of runs that passed their first round, and how many moved up to a stronger model. A cost that leaves out runs that recorded none ends in **+**, so it reads as at least that much. A merge counts under the rule of the issue's latest run. [`scripts/dashboard_data.py`](scripts/dashboard_data.py) gives it as a new `loop_rules` section, from `.loop/history.jsonl` and the same `gh` list `loop_rework` reads, now asked for once. Runs with no rule are `no rule`, and the table isn't drawn when no run matched one. Projects' histories aren't counted.

**Needs:** 2026-11-29: Models by label; 2026-11-29: Stage times come from each run's history line

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run `claude plugin update factory-dashboard@sanvio-factory` and start a new session. The table appears once your loop's runs match a rule in `model_rules`.

## 2026-11-29: A failing run moves up to a stronger model once

A model rule in `loop.json` can carry `on_fail`, the roles its issues move up to after a round whose tests failed or whose review said FIX, such as `"on_fail": {"agent": "claude:claude-opus-5-5"}` on a rule that builds on a mid-tier model. The next round and every one after it run on them, once per run, and the roles it leaves out keep their models. A new top-level `on_fail` does the same for an issue no rule matched. `loop.log` gets a `STEPUP` line naming the round and why, and each `.loop/history.jsonl` line gains `stepped_up_at`, the round that first ran on the new models, or `null`, still version 2. An `on_fail` that can't be used stops `run` with one `ERROR` line naming it. With no `on_fail` set, the loop runs as before.

**Needs:** 2026-11-29: Models by label; 2026-11-29: VALIDATE's time is split into its parts

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless you want it: add `on_fail` to a rule or to the factory's `loop.json` (*Moving up after a failed round* in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)) and restart your loops.

## 2026-11-29: The loop's git never looks inside a repository left in a worktree

A repository a command or a build leaves in an issue's worktree, staged as a submodule or not, no longer gets the loop's own git to run what that repository's config names, such as an fsmonitor or a clean filter, outside the sandbox. Every git the loop runs in a worktree has the submodule settings off, `git status` and `git diff` take `--ignore-submodules=dirty`, and the loop stages a submodule's commit from its `HEAD`, read from its files without running git there, instead of letting `git add` look inside it. A submodule entry at a path git might not match exactly blocks the issue with nothing staged. A submodule whose commit moved is still staged; a change inside one that isn't committed there no longer reaches the round's commit.

**Needs:** 2026-11-29: Sandboxed commands can't repoint their worktree's git; 2026-11-29: A held command fails when its session can't be confirmed empty

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing. A project whose build changes files inside a submodule should commit them in the submodule, so the loop stages its new commit.

## 2026-11-29: Models by path and size

A `model_rules` rule can now match on where a change lands and how big it is, not only on labels: `paths` matches a path the issue's Scope names, or a folder holding one, `max_files` caps how many paths the Scope names, and `max_criteria` caps the unchecked `- [ ]` acceptance criteria. A rule needs at least one of the four, and matches when all the ones it carries hold. An issue whose Scope names no path meets no `paths` or `max_files`. Before each round's review, a rule above the one picked that carries `paths` and a `review_agent` and matches a file the branch changes reviews that round on its `review_agent`, with one `MODELS` line in `loop.log` saying so. The builder and tester keep the picked models. Each `.loop/history.jsonl` line gains `review_rules`, still version 2. A rule with no labels now fails with `carries none of labels, paths, max_files or max_criteria` unless it carries another condition.

**Needs:** 2026-11-29: Models by label

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/model-selection.md`](steering/model-selection.md), `CHANGELOG.md`.

**Do:** nothing, unless you want path or size rules: add them to `model_rules` in the factory's `loop.json` (*Models by label, path and size* in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)), important paths first, and restart your loops.

## 2026-11-29: A second worked workflow, event contacts

A second example beside supplier-terms, built from its blueprint the way `build-workflow` says. Someone at an event sends the assistant a photo of a badge or a business card in a direct message. The agent reads only the printed text and drafts a contact card, each field citing the printed line it came from, and the person replies save with one line on what they talked about. The card becomes one row in the team's event contacts sheet, with a Likely: note on the company that links every claim. Nothing is sent to the contact. Its gate refuses the event or a sponsor taken as the company, a misread or looked-up field, a decoded QR code, a face described, a client on the do-not-name list, a late save and an unsourced note, across 29 gate cases and 3 review cases. It shows a workflow whose real inputs are photos, and what the team wires itself: the chat app, the web search tool and the sheet. The build, blueprint and orientation skills now point at it beside supplier-terms.

Files: [`examples/blueprints/event-contacts.md`](examples/blueprints/event-contacts.md), [`examples/workflows/event-contacts/`](examples/workflows/event-contacts/), [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md), [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), `CHANGELOG.md`.

**Do:** nothing. To use it, copy the folder and its blueprint as its README says.

## 2026-11-29: VALIDATE's time is split into its parts

Each run's line in `.loop/history.jsonl` now carries `validate_seconds`: the whole seconds that run's VALIDATE spent, over every round, on the tests (the test command and the register check), the app starting until it answered, the evaluator and the review. A part the run never reached isn't in it, and a run that stopped before VALIDATE has `{}`. The dashboard data's `stage_times` gains `validate_parts`, the median minutes of each of `tests`, `app`, `evaluate` and `review`, and how many runs each covers, by the same rules as `loop_steps`. Runs from before this change have no `validate_seconds` and aren't counted. The line stays version 2.

**Needs:** 2026-11-29: Stage times come from each run's history line

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-29: A Workflows view in factory-floor

The factory floor pane has a third view. Press **Workflows**, beside **List** and **Crew**, and it shows each workflow in the factory's [`workflows/`](workflows/), a line each from its `workflow.json`: name, status, how it runs, owner and description, live first, then drafts, then retired. A `workflow.json` that can't be read shows as a red line naming its folder and why, and with none set up the view says so and names the `blueprint-workflow` skill. It reads only `workflow.json` files and runs nothing in a workflow's folder, and it picks up an added, changed or removed workflow within two seconds while it's drawn.

**Needs:** 2026-11-09: Factory floor mod; 2026-11-09: Crew view in factory-floor; 2026-11-09: Factory floor; 2026-11-13: The factory floor uses the loop's step names; 2026-11-15: All loops in factory-floor; 2026-11-18: Run a workflow by name; 2026-11-20: The dashboard clears on a range switch, and both panes take their mod's name; 2026-11-26: factory-floor redraws only as often as it changes

**Controls:** AC-5

Files: [`examples/mods/factory-floor/`](examples/mods/factory-floor/), [`tests/test_factory_floor.py`](tests/test_factory_floor.py), [`workflows/README.md`](workflows/README.md), [`AGENTS.md`](AGENTS.md), `CHANGELOG.md`.

**Do:** run `/plugin update factory-floor@sanvio-factory`, or restart Claude Code, to get version 0.13.0. Then `/factory-floor` and press **Workflows**.

## 2026-11-29: Models by label

A new `model_rules` key in the factory's `loop.json` picks each issue's models from its labels, once, when the loop picks it up: the first rule whose labels are all on the issue sets the roles it names (`agent`, `tester_agent`, `reader_agent`, `review_agent`) for every round of that run, and the rest keep the project's settings. So `security` issues can build and review on the strongest model while `documentation` issues build on a cheaper one. `loop.log` gets a `MODELS` line naming the rule and each role's model, and each `.loop/history.jsonl` line gains `model_rule` and `models`, still version 2. A rule that can't be used stops `run` with one `ERROR` line naming it. With no rules set, the loop runs as before.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/model-selection.md`](steering/model-selection.md), `CHANGELOG.md`.

**Do:** nothing, unless you want rules: add `model_rules` to the factory's `loop.json` (*Models by label* in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)) and restart your loops.

## 2026-11-29: A compliance report from the control register

New: `python3 scripts/controls.py report` prints the control register as a report in Markdown, or as CSV with `--format csv`. `--out <path>` writes it to a file instead and prints only the path. The Markdown gives the date, the register's path from the top of its repo, never the folders above it, and its commit. It then lists what a customer has to do: each `configured` control's setup, and each gap's summary. After that comes each framework's controls, grouped by status with what the status means, and each evidence file with the date of its last commit. Each report opens and closes with a fixed notice that it isn't a compliance assessment, a certification or an audit, and doesn't say anyone meets a control. Entry text is put on one line so it can't start a heading or a fake last line, and a CSV cell that starts like a spreadsheet formula gets a `'` in front. A register that fails `check`, or isn't there, prints the notice and why, exits 1 and writes no report. `--file` reports on a project's own register. [`docs/controls.md`](docs/controls.md) has samples of both formats.

**Needs:** 2026-11-16: A control register that fails CI when its evidence moves

Files: [`scripts/controls.py`](scripts/controls.py), [`tests/test_controls.py`](tests/test_controls.py), [`docs/controls.md`](docs/controls.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-29: The dashboard counts blocked issues a person finished

`python3 scripts/dashboard_data.py --json` has a new section, `hand_finishes`. It lists this repo's issues whose last loop run ended blocked since `--since` and that were then closed by a merged pull request from a branch other than the issue's own `loop/issue-N`. For each issue it gives the hours from the block to that merge and the loop's tokens and cost over all its runs, and it gives the count, the median hours and the totals. It makes one `gh` call per blocked issue and caches only a merge time and a yes or no, in `.sanvio/cache/hand_finishes.json`. If any call fails, the section reads `gh failed` instead of a count that leaves issues out. Projects' loops aren't counted, and the pane doesn't show the section yet.

**Needs:** 2026-11-28: The dashboard shows where issues waited; 2026-11-21: Sending the usage bundle

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/sample.ts`](examples/mods/factory-dashboard/hooks/sample.ts), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-29: Stage times come from each run's history line

Each run's line in `.loop/history.jsonl` now carries `step_seconds`: the whole seconds that run spent at SHAPE, BUILD, VALIDATE and SCALE, and no other step. The dashboard's stage times read those lines, this repo's and each project's, rather than `status.json`. They count every run started since `--since`, not only the 20 issues `status.json` keeps, and an issue run twice counts twice. The line stays version 2. With no history file, `loop_steps` now says `"no run history"` where it said `"no status.json"`.

**Needs:** 2026-11-02: Loop history in the dashboard data; 2026-11-12: Stage times on the factory dashboard; 2026-11-28: The loop records when an issue was ready and held

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg), `CHANGELOG.md`.

**Do:** pull it and restart your loops. Runs from before this change have no stage times in their lines and aren't counted, so the stage times stay empty until runs finish on it.

## 2026-11-29: Pull requests merged and closed, by project

*Factory activity*'s pull request chart now has three bars for each project: **opened**, **merged** and **closed** without merging, each counted in the dashboard's time range (SPEC-004 RQ-9, AC-019).

To know what merged, the loop now keeps it. When it sees an issue's pull request merged or closed, it writes the state and GitHub's time on the issue's row in `.loop/status.json`, once:
- On its idle polls, while it tidies the worktree.
- For a pull request whose worktree went before this change, once each run.

The heartbeat then carries, for each project the machine lists, the pull requests its loop opened in the last 90 days: by issue and number, with their state, when each was opened, and when it was merged or closed. That's numbers and times, never a title. No new credentials are involved: the loop already asks GitHub for each pull request's state.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), [`examples/usage-store/queries/activity-prs-by-project.sql`](examples/usage-store/queries/activity-prs-by-project.sql), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/activity.json`](examples/usage-store/grafana/dashboards/activity.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`docs/specs/004-usage-export/SPEC.md`](docs/specs/004-usage-export/SPEC.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_usage_store.py`](tests/test_usage_store.py), [`tests/test_send_usage.py`](tests/test_send_usage.py), `CHANGELOG.md`.

**Do:** if you run a store, update it before your machines (build and push a new image and apply, or rebuild the local image and run `validator.py --folder`). A store on the old shape rejects the new heartbeats. Then pull on each machine and restart its loops while they're idle. Until a loop restarts, its merged pull requests count as open.

## 2026-11-29: Factory activity has a project picker and pull requests by project

*Factory activity* has two additions:
- A **Project** picker at the top. Choose one project or several, and every panel narrows to them: the hourly runs, the tokens, the hours of the day, the last week and the *Work done* list. It starts on all of them.
- A bar chart, *Pull requests opened, by project*. Each bar counts one project's pull requests in the time range. An issue the loop ran more than once counts once, because it updates the same pull request. It counts pull requests opened, not merged: merging happens on GitHub, and the bundle doesn't carry it.

Every activity panel now also counts only the runs in its time range, so *Work done* over the last 24 hours lists only those runs.

The SQL files are unchanged in shape: `render.py` adds the picker and the time range when it writes the dashboard, so each file still runs as it is in DuckDB.

Files: [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/queries/activity-prs-by-project.sql`](examples/usage-store/queries/activity-prs-by-project.sql), [`examples/usage-store/grafana/dashboards/activity.json`](examples/usage-store/grafana/dashboards/activity.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if you run a store, rebuild its image: in the cloud, build and push a new image and apply; locally, rebuild the image. The dashboard is in the image. Nothing changes on your machines.

## 2026-11-29: Sandboxed commands can't repoint their worktree's git

In the default sandbox, a `test_command`, `generate_command`, `setup_command` or `app_command` can no longer write anywhere in the loop's checkouts or under the `.git/worktrees/` of the factory's clone or a project's, except its own worktree and git's folder for it. That holds for a process it leaves running too, so a worktree the loop makes later is out of its reach. In its own folder it can't write `commondir`, `gitdir`, `config`, `config.worktree` or `hooks`, nor its worktree's `.git` file, nor a project clone's `.git/config`, `config.worktree`, `commondir` or `hooks/`, whether or not each is there, and neither its worktree nor that folder can be renamed aside. Before, a command could point the worktree's `.git` file or its `commondir` at a repository of its own, and the loop's git read that repository's config and hooks, outside the sandbox, when it next committed there. Caller projects and `sandbox_strict` already held these files. The rest of that folder (its index, `HEAD`, logs and refs) stays writable, so a command that commits in the worktree still works.

**Needs:** 2026-11-29: Sandboxed commands can't rewrite the factory

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** pull it and restart your loops. A project command that writes another checkout, rewrites its worktree's git files, or runs `git worktree add` on the loop's clone now fails with `Operation not permitted`; tests that make worktrees of a repository of their own are unaffected.

## 2026-11-29: A repository moved into a strict worktree blocks the issue

Under `sandbox_strict`, the loop now looks for a `.git` anywhere below the worktree's top, a file, folder or link in any case, before and after each `test_command`, `generate_command` and `setup_command` and each build and tester session, as it already did for a caller project. A strict command can't make a `.git` in its worktree by name, but could make a repository in its temp folder and move it in under another name, where the next agent's Claude Code ran git in it outside the sandbox. One found now blocks the issue, naming it by its path in the worktree, and writes `git-tampered` in the project's state folder. The index check also refuses an index that isn't a regular file, a link included, for strict and caller projects alike, since `git ls-files` read through a link to whatever index it named.

**Needs:** 2026-11-26: No nested .git under sandbox_strict; 2026-11-26: A strict command's leftover processes are ended; 2026-11-25: The index is checked under sandbox_strict; 2026-11-18: A caller's checkout can't change what the loop's own git runs; 2026-11-29: A held command fails when its session can't be confirmed empty; 2026-11-29: A caller's worktrees must be on APFS

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** pull it and restart your loops. With `sandbox_strict` on, a worktree holding a nested `.git`, such as a test that makes a repository and moves it in, now blocks its issue and stops the loop's git in that project until a person looks at the clone and its worktrees and deletes `git-tampered` in the project's state folder.

## 2026-11-29: A tampered strict project takes no issues

Under `sandbox_strict`, while `git-tampered` is in a project's state folder, `run` now takes no issue from that project and logs one `ERROR` line saying why, as it does for a caller project. Before, the next run kept taking issues and blocking each one. The issue the mark fires on now says on GitHub that its worktree `issue-N`'s git files were found tampered with and the loop stopped running git in the project, instead of "commit refused (git exit 1)". An issue blocked later while the mark stands says the loop runs no git there while the mark is there. No block comment names the mark's path any more, and the log's `ERROR` line for the mark names the worktree. Projects without `sandbox_strict`, other projects in the same factory and caller projects work as before.

**Needs:** 2026-11-26: A bad index stops the loop's git under sandbox_strict

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing; sandbox_strict is off unless you turned it on.

## 2026-11-29: Orientation talks through workflows

Before it builds anything, `/orientation` now says what a workflow is and how one gets set up for the person's job:
- the four skills in order, `blueprint-workflow`, `build-workflow`, `check-workflow` and `run-workflow`, and what each writes;
- that the interview is with the person who does the work;
- the three ways a built workflow runs;
- that restricted data means invented data until the company's agreements cover it;
- the supplier-terms example to read.

It then asks how they want to build around the job:
- as a workflow, starting with its blueprint there and then;
- the five layers by hand, as before;
- both;
- or neither yet.

Its closing summary says whether a workflow was started and which skill comes next.

Files: [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), `CHANGELOG.md`.

**Do:** nothing. The next `/orientation` asks.

## 2026-11-29: A held command fails when its session can't be confirmed empty

After a caller's command or a `sandbox_strict` one ends, the loop now kills the whole process group of each process still in its session, so one that moved to a group of its own and keeps forking goes too, and it sweeps before the command is reaped, so no new process can take its pid meanwhile. The loop finds `ps` at `/bin/ps`, never on `PATH`. If neither `/bin/ps` nor, on a Mac, libproc can list processes, or its last sweep still finds a process there, the command fails with code 125, one `ERROR` line names it, and the loop runs no git of its own in that worktree, its `controls.py` check included, until the loop stops. The app's and the evaluator's processes get the same group kill, and their result isn't read.

**Needs:** 2026-11-26: A strict command's leftover processes are ended; 2026-11-27: The loop starts the app and checks it answers; 2026-11-29: A strict command hands nothing outside the sandbox; 2026-11-29: A caller's worktrees must be on APFS

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless an issue's step fails with code 125 and an `ERROR` line saying its session couldn't be confirmed empty: look at what that command left running, end it, then stop and start the loop so its git runs in that worktree again.

## 2026-11-29: A caller's worktrees must be on APFS

`run` now refuses to start a caller project whose worktrees would sit on a disk that isn't APFS, with one `ERROR` line naming the folder and the format `diskutil` reports, and takes no issue. It refuses too where `diskutil` can't read the format. A worktree folder that doesn't exist yet is judged by the nearest folder above it that does. On HFS+, a name holding a character the disk ignores opens as `.git` while matching neither the loop's search for one nor the sandbox's denial. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) used to advise keeping checkouts on APFS, and nothing enforced it. A project that isn't a caller's starts whatever its disk.

**Needs:** 2026-11-18: A caller's checkout can't change what the loop's own git runs; 2026-11-17: A caller's commands are the factory's

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless a caller project's `worktree_dir` is on an external or older disk formatted HFS+ or ExFAT: move it to an APFS disk, or `run` won't start that project.

## 2026-11-29: Sandboxed commands can't rewrite the factory

In the default sandbox, a project's `test_command`, `generate_command`, `setup_command` and `app_command` can now read, but not write, the factory's `loop.json`, [`scripts/`](scripts/), [`.claude/`](.claude/), [`.githooks/`](.githooks/), [`AGENTS.md`](AGENTS.md) and [`steering/`](steering/), or the factory clone's `.git/config`, `.git/hooks/`, `.git/commondir` and `.git/config.worktree`, and the factory's `.git` can't be renamed aside. Before, a dependency's install script or a test a build wrote could switch `sandbox_commands` off or turn on `auto_merge` for the next `run`, edit the loop or the guard, or plant a git hook or a `core.fsmonitor` in the clone's config, which git outside the sandbox then runs. The worktree's own git files stay writable, as before. `sandbox_allow` can't name any of them. A caller project's profile is unchanged: it already denies more.

**Needs:** 2026-11-20: Let named paths through the command sandbox; 2026-11-29: Sandboxed commands can't reach .loop/; 2026-11-29: A strict command hands nothing outside the sandbox

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless a project's command writes one of those paths under the factory on purpose, such as a test that runs `git config` in the factory's own worktree: it now gets Operation not permitted. A `sandbox_allow` naming `.claude/settings.local.json` now lets it be read, not written. Pull it and restart your loops.

## 2026-11-29: Factory health, what each factory is doing and what's failing

The usage store has a third dashboard, *Factory health*:
- *Loops now*: each loop working, idle, stopped or died. A working loop gets a row for each issue, with its step, its round out of its limit, the minutes on that step and its tokens. The issue's number and its pull request's number open them on GitHub.
- *Nodes now*: each node silent or reporting.
- *Alerts now*: the alert rules firing, pending or in error.
- The loop runs that didn't open a pull request, as a bar each day by outcome and as a list.

To feed it, a heartbeat now carries more for each project the machine lists in `export_projects` (SPEC-004 RQ-8, REQ-012, AC-018):
- each issue the loop is working on, by number, step, round and pull request number
- when the step began
- the clone's GitHub repository, as `owner/name`

There's still no title, and the origin URL never leaves the machine, since it can carry a token. An older heartbeat without these keys is still accepted. An alert's past firings stay in that rule's *History* tab under Alerting, because Grafana 13 records them without a link to any dashboard.

Files: [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), `examples/usage-store/queries/health-*.sql`, [`examples/usage-store/grafana/dashboards/health.json`](examples/usage-store/grafana/dashboards/health.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`docs/specs/004-usage-export/SPEC.md`](docs/specs/004-usage-export/SPEC.md), [`tests/test_send_usage.py`](tests/test_send_usage.py), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if you run a store, update it before your machines: build and push a new image and apply in the cloud, or rebuild the local image and run `validator.py --folder`. A store on the old shape rejects the new heartbeats, so a machine that updates first reads as silent until the store does.

## 2026-11-29: A strict command hands nothing outside the sandbox

Under `sandbox_strict`, a project's `test_command`, `generate_command`, `setup_command` and `app_command` now get the caller profile's hand-off denials, whatever `sandbox_network` says: no launchd job (`launchctl submit`), no `open` or other LaunchServices call, no Apple events, no preference writes, no keychain or clipboard service, and no unix socket but DNS's and those in the worktree and the command's temp folder, so no tmux server or agent elsewhere. Before, with `sandbox_network` at `"any"`, the default, a strict command could start a process outside both the sandbox and its session, which ending the session never found.

**Needs:** 2026-11-26: A strict command's leftover processes are ended; 2026-11-26: No nested .git under sandbox_strict; 2026-11-27: The loop starts the app and checks it answers; 2026-11-21: A strict sandbox for one project's commands

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless a strict project's commands use `open`, `launchctl`, tmux, the keychain or preference writes: they now fail there. Pull it and restart your loops.

## 2026-11-29: Sandboxed commands can't reach .loop/

The loop's own state folder, `.loop/` under the factory's root, is now denied to `test_command`, `generate_command`, `setup_command` and `app_command` in the default sandbox, for reading and writing, as `company/` and `local-data/` already are, and the folders down to it can't be renamed aside. `sandbox_allow` can't let it through: a `sandbox_allow` naming `.loop` is refused with one `ERROR` line when `run`, `review` or `review --pr` starts, so nothing is taken. Under `sandbox_strict` it stays denied even where `sandbox_write_allow` names it.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless a project's test, setup, generate or app command reads or writes .loop/ on purpose; that command now gets Operation not permitted.

## 2026-11-29: The evaluator has no file tools

With `app_browser_command` set, the evaluator now runs with `--tools ""`, so it gets none of Claude Code's built-in tools and can't read the worktree. It keeps its fourteen browser tools. The planner, the reviewer and every other reader keep Read, Grep and Glob. Its prompt now says "Do not edit anything." in place of "Do not edit any file."

**Needs:** 2026-11-27: An evaluator checks the issue in the running app

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. After you update, run one evaluator with a real `claude` and check that `--restricted --tools ""` still loads the browser server and its tools.

## 2026-11-29: An issue with no acceptance criteria is blocked before the evaluator's rounds

With `app_browser_command` set, an issue with no `## Acceptance Criteria` section with text under it is now blocked when the loop takes it, before the planner or any other agent runs and before its worktree is made, instead of after a round's build and review; the block comment and the `BLOCKED` log line say to add the section and put the ready label back.

**Needs:** 2026-11-27: An evaluator checks the issue in the running app

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing. With `app_browser_command` set, an issue with no `## Acceptance Criteria` is now blocked when the loop takes it; add the section and put the ready label back.

## 2026-11-29: The loop refuses a link at its unattended marker's path

The loop now creates its `sanvio-unattended-*` marker only where nothing is at its path, so a link or file a `sandbox_strict` command planted at the marker's predictable path is refused, not written through, and left as it was. The loop logs its existing `WARN`, and the agent still runs with `SANVIO_UNATTENDED`.

**Needs:** 2026-11-21: A loop agent can't switch off the guard's unattended check

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), `CHANGELOG.md`.

**Do:** nothing. Pull it and restart your loops.

## 2026-11-29: The evaluator's leftovers are ended

When the evaluator's session ends, in a project that isn't a caller, the only kind it runs in, the loop now ends what it left running, such as the browser server and its browser, before it throws away the evaluator's changes and runs its own git in the worktree, as it already did for a caller's agents; a process that started a session of its own still isn't found.

**Needs:** 2026-11-27: An evaluator checks the issue in the running app; 2026-11-18: A caller's checkout can't change what the loop's own git runs

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-29: The cloud Grafana reads the store eight files at a time

The cloud usage store's data source now sets DuckDB to eight threads. It started one a CPU, and the task has half of one, so every query read the store's files one S3 request at a time, and a query's time grew with every daily bundle. The work is waiting on S3, so eight threads read at once. A folder store isn't affected. This fixes SPEC-004's F27.

Files: [`examples/usage-store/cloud/grafana.tf`](examples/usage-store/cloud/grafana.tf), [`docs/specs/004-usage-export/TASKS.md`](docs/specs/004-usage-export/TASKS.md), `CHANGELOG.md`.

**Do:** if you run the cloud store, apply it again. Grafana restarts once.

## 2026-11-28: Factory activity shows the project

The usage store's *Factory activity* dashboard now splits runs each hour and tokens each day by project, and adds *Work done*: each run, newest first, with its machine, project, issue, outcome, rounds, tokens, cost and minutes. A project shows under the label its machine's `export_projects` gives it, and the factory's own loop as `factory`. The last week's chart stays by node. Its SQL is the new `queries/activity-work-done.sql` and the changed `activity-runs-per-hour.sql` and `activity-tokens-per-day.sql`.

Files: [`examples/usage-store/render.py`](examples/usage-store/render.py), `examples/usage-store/queries/activity-*.sql`, [`examples/usage-store/grafana/dashboards/activity.json`](examples/usage-store/grafana/dashboards/activity.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), `CHANGELOG.md`.

**Do:** in the cloud, build and push a new image and apply; locally, rebuild the image. The dashboard is in the image.

## 2026-11-28: The evaluator's report in the loop's pull request

With `app_browser_command` set, the pull request the loop opens carries the evaluator's report under `## Evaluation`, straight after the review and before the plan's Decisions, with its mentions made harmless. When the description is over its cap, the report is cut after the plan and before the review, with a line saying where the full `evaluation.md` is. A report left over from a run with the browser on is ignored once it's off, and a blank one adds no heading, so with the key unset the description is the same as before, with one change: in a description over its cap, a short plan, review or Decisions section is now left whole, where before it was replaced by a cut note longer than itself. The comment on the issue doesn't change.

**Needs:** 2026-11-27: An evaluator checks the issue in the running app

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-28: The store keeps one heartbeat a node

The usage store's validator now keeps only each node's latest heartbeat, at `accepted/<node>/heartbeat/latest.json`, and drops an older one that arrives late. The heartbeats view reads only those. Before, it read every heartbeat ever accepted, one request each, so with a few machines sending every 10 minutes a query passed 30 seconds within a day, and Grafana cancelled every panel and alert rule. Heartbeats already in `accepted/` are left unread to expire. This fixes SPEC-004's F26.

Files: [`examples/usage-store/validator.py`](examples/usage-store/validator.py), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), [`examples/usage-store/cloud/main.tf`](examples/usage-store/cloud/main.tf), [`examples/usage-store/grafana/`](examples/usage-store/grafana/), [`docs/specs/004-usage-export/TASKS.md`](docs/specs/004-usage-export/TASKS.md), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if you run a store, apply it again in the cloud, or rebuild the local image and run `validator.py --folder` once. A node shows in RQ-5 again with its next heartbeat, within 10 minutes.

## 2026-11-28: Factory evals split each issue's time

Fourth part of [SPEC-005](docs/specs/005-where-work-waits/SPEC.md). `eval_factory.py` records each issue's time as `split`: `start` (the start command and finding its pull request), `ci` (waiting on its required checks) and `merge` (the rest), adding up to its `seconds`. `compare` and `report` add a **Moved most:** line naming the part whose median changed most between two runs or groups, so a change that made runs slower says where. A result from before reads as unknown.

Files: [`scripts/eval_factory.py`](scripts/eval_factory.py), [`scripts/eval_report.py`](scripts/eval_report.py), [`tests/test_eval_factory.py`](tests/test_eval_factory.py), [`docs/specs/005-where-work-waits/TASKS.md`](docs/specs/005-where-work-waits/TASKS.md), `CHANGELOG.md`.

**Do:** nothing. New runs record it.

## 2026-11-28: The dashboard shows where issues waited

Third part of [SPEC-005](docs/specs/005-where-work-waits/SPEC.md). `dashboard_data.py` gains `waits`: for each span from ready to merged, its median and 90th percentile in hours and how many issues it covers, the hours held by reason, the slowest span, and how many issues it couldn't read, left out or found still open, for the whole factory and under `by_project`. `dashboard_data.py --json --project NAME` prints one project's alone, for a tool that drives that project. The Factory dashboard pane shows it as a **Where it waited** table under the stage times, the same height empty or full.

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/wait_times.py`](scripts/wait_times.py), [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), [`tests/`](tests/), [`docs/specs/005-where-work-waits/TASKS.md`](docs/specs/005-where-work-waits/TASKS.md), `CHANGELOG.md`.

**Do:** update the factory-dashboard mod to 0.11.0. The table fills in as your loops finish issues they recorded ready times for.

## 2026-11-28: Where an issue's time went, ready to merged

Second part of [SPEC-005](docs/specs/005-where-work-waits/SPEC.md). [`scripts/wait_times.py`](scripts/wait_times.py) splits each loop issue's time, from its ready label to its pull request merging or closing, into spans with no gap and no overlap: waiting to be picked (with the time held inside it, by reason), the loop's first pass, its rework, then CI, waiting for review, changes asked for, waiting to merge, and anything else. It reads each pull request once with `gh`, read-only, in the repo the issue belongs to, this one or a project's, and keeps merged ones in `.sanvio/cache/waits.json`, which holds no login or text. `python3 scripts/wait_times.py --project NAME` prints one project's.

Files: [`scripts/wait_times.py`](scripts/wait_times.py), [`tests/test_wait_times.py`](tests/test_wait_times.py), [`docs/specs/005-where-work-waits/TASKS.md`](docs/specs/005-where-work-waits/TASKS.md), `CHANGELOG.md`.

**Do:** nothing. It reads only the history lines the loop now writes, so it has numbers once your loops have run on the last change.

## 2026-11-28: The cloud Grafana keeps reading after its credentials renew

The cloud usage store's DuckDB secret took the task role's credentials once and kept them. When they expired, every panel and alert rule failed with `ExpiredToken`, for an hour or more at a time, until Grafana restarted, and an alert rule that errors can't fire. The secret now has `REFRESH auto`, so DuckDB fetches the role's new credentials and retries when S3 says the old ones expired. A folder store isn't affected. This fixes SPEC-004's F25.

Files: [`examples/usage-store/cloud/grafana.tf`](examples/usage-store/cloud/grafana.tf), [`docs/specs/004-usage-export/TASKS.md`](docs/specs/004-usage-export/TASKS.md), `CHANGELOG.md`.

**Do:** if you run the cloud store, apply it again. Grafana restarts once.

## 2026-11-28: The loop records when an issue was ready and held

First part of [SPEC-005](docs/specs/005-where-work-waits/SPEC.md), where work waits. Each history line is now version 2: when the issue's ready label went on, when the loop first queued it, how long it was held and why (busy workers, a Scope overlap, not accepted, a dependency), when each round ended and when its pull request opened. `status.json` keeps the holds of each queued issue under `queue_times`. Nothing reads the new fields yet; the spans that use them come next. The dashboard reads version 1 and 2 lines alike.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/`](tests/), `CHANGELOG.md`.

**Do:** pull it and restart your loops. Runs from before keep their version 1 lines.

## 2026-11-27: Only a loop that died raises the stopped-loop alert

The usage store's stopped-loop alert now fires only for a loop that died: killed with no chance to clean up, or ended on an `ERROR` or an exception. A loop someone stopped with `loop.py stop` or Ctrl-C, one whose `--for` ran out, or one that never ran on that machine, such as a project's old folder after its loop moved to another machine, still shows as stopped in RQ-5 and sends nothing. [`scripts/loop.py`](scripts/loop.py) records why each run ended as `ended` in its `status.json`, and each heartbeat's loop carries a new `on_purpose`, which the shape lets be absent so an older sender still passes. RQ-5 counts `loops_stopped_on_purpose`.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`examples/usage-store/queries/views.sql`](examples/usage-store/queries/views.sql), [`examples/usage-store/queries/alert-dead-loop.sql`](examples/usage-store/queries/alert-dead-loop.sql), [`examples/usage-store/queries/rq-5.sql`](examples/usage-store/queries/rq-5.sql), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/`](examples/usage-store/grafana/), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`examples/usage-store/cloud/README.md`](examples/usage-store/cloud/README.md), [`reports/usage/README.md`](reports/usage/README.md), [`docs/specs/004-usage-export/SPEC.md`](docs/specs/004-usage-export/SPEC.md), [`tests/`](tests/), `CHANGELOG.md`.

**Do:** update the store first: apply it again in the cloud, or rebuild the local image, since an older store's validator refuses a heartbeat carrying `on_purpose`. Then pull this on each sending machine and restart its loops, so each run records why it ended. Until a machine has it, its stopped loops alert as before.

## 2026-11-27: An evaluator checks the issue in the running app

A new key, `app_browser_command`, names an installed Playwright MCP server, such as `playwright-mcp`. Set it beside `app_command` and `app_url`, and once a round's tests pass, its review says PASS and the app answers, a fresh `reader_agent` session checks each of the issue's acceptance criteria in the running app through a headless browser. It's told the criteria and `app_url` and nothing else from the round. It gets Read, Grep and Glob plus fourteen browser tools, and every other tool the server has is denied by name, file upload, running code in the page, tabs and installing a browser among them. It writes PASS or FAIL for each criterion and a `VERDICT:` line. A FAIL anywhere, no verdict or a non-zero exit sends the round back to the build, with the report quoted and capped under `## Evaluator's report`; the log gets the loop's own words, never the report's. What the evaluator changed in the worktree is thrown away. The loop starts the server itself, under `test_command`'s sandbox, from a config it passes as text rather than a file the app could rewrite, outside the worktree, without the sign-in variables, with pages' own tools turned off, the app's origin alone, and nothing downloaded at run time. The loop refuses to start, with one `ERROR` line, when the key is set without the app keys, with a `reader_agent` that isn't claude, or for a caller project, and a project's own `loop.json` can't set it. The loop now reads the last round's `review.md`, `test-output.txt` and `evaluation.md` only where each is a plain file, not a link. Off by default, so nothing changes until you set it.

**Needs:** 2026-11-27: The loop starts the app and checks it answers; 2026-11-22: A bug's plan lists its suspects and the build reproduces it first; 2026-11-11: The loop's files and guard on Windows; 2026-10-30: Loop retro classifies its lessons

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** to turn it on, install the server and its browser (`npm i -g @playwright/mcp`, then `npx playwright install chromium`), and set `"app_browser_command": "playwright-mcp"` beside a project's `app_command` and `app_url` under `"projects"` in the factory's `loop.json`. Use the installed command, never `npx @playwright/mcp`.

## 2026-11-27: Keep going until it's done

A 🟢 or 🟡 Go line no longer ends the agent's turn: it takes its own `Next:`, and stops only on a 🔴, a step the person takes, or a met acceptance check. In Claude Code a new Stop hook holds it to that when you ask it to keep going until something is done. Armed with `python3 .claude/hooks/until_done.py --set --spec <number>` (done when the spec's `TASKS.md` has no open box) or `--check "<command>"` (done on exit 0), it refuses to end the turn and hands back the check's output until it passes. It lets a 🔴 through and stays armed, never reads a check that couldn't run as a pass, and hands back after three continuations that change nothing, at `--max` (40), or at `--max-tokens` (10M, 0 for none) counted the way the loop counts `max_issue_tokens`. Off unless armed, per session in `local-data/until-done/`, and never in a headless run.

Files: [`.claude/hooks/until_done.py`](.claude/hooks/until_done.py), [`.claude/settings.json`](.claude/settings.json), [`steering/response-style.md`](steering/response-style.md), [`tests/test_until_done.py`](tests/test_until_done.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`README.md`](README.md), `CHANGELOG.md`.

**Do:** nothing to take it. Start a new session to load the hook, then tell the agent to keep going until a spec or check is done.

## 2026-11-27: A dashboard of when the loop works

The usage store's Grafana has a second dashboard, *Factory activity*, of bar charts:
- loop runs started each hour over 90 days
- the average runs at each hour of the day, weekdays and weekends apart, counting quiet days
- tokens each day, by node
- the last week's runs each hour, by node

Its SQL is in `queries/activity-*.sql`, and [`render.py`](examples/usage-store/render.py) writes it like the others. The loop records a run's start on its node's own clock, with no time zone, so the dashboard shows times in UTC, which leaves them as recorded. Nodes in different time zones share one axis.

Files: [`examples/usage-store/render.py`](examples/usage-store/render.py), `examples/usage-store/queries/activity-*.sql`, [`examples/usage-store/grafana/dashboards/activity.json`](examples/usage-store/grafana/dashboards/activity.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** in the cloud, build and push a new image and apply. The dashboard is in the image.

## 2026-11-27: The loop starts the app and checks it answers

Three new keys, `app_command`, `app_url` and `app_timeout` (default 60 seconds), have the loop start a project's app in the worktree once a round's tests pass and its review says PASS. The loop then asks `app_url` until the app answers, with any HTTP status. The app runs under the same sandbox as `test_command`, and the loop asks it only on this machine: `app_url` has to be `http` or `https` on `localhost` or a loopback address. That doesn't stop the app listening on every interface, as many dev servers do by default, so give `app_command` the setting that binds it to `127.0.0.1`. If the app doesn't answer within `app_timeout`, the loop logs one `APP` line saying so, the next build reads that line with the test output, and the round counts as failed. The loop stops the app and everything it started either way, at `app_timeout` and at a Ctrl-C too. Only the factory's `loop.json` sets these keys. The loop refuses to start, with one `ERROR` line, when only one of `app_command` and `app_url` is set, when `app_url` isn't on loopback, when `app_timeout` isn't a number above 0, or when a caller project sets `app_command`. Off by default, so nothing changes until you set them. Starting the app is the loop's second place to run shell text, beside `sh()`, since the app keeps running while the loop asks it: its call carries `# nosec B602` too, and the Bandit test now holds the loop to those two.

**Needs:** 2026-11-11: Bandit scans the factory's Python on every change; 2026-11-12: The loop's own commands run in a sandbox on a Mac; 2026-11-13: The sandbox denies more and can't be stepped around; 2026-11-20: Let named paths through the command sandbox; 2026-11-21: A strict sandbox for one project's commands; 2026-11-21: sandbox_allow of git's config lifts its overrides; 2026-11-26: A strict command's leftover processes are ended; 2026-11-26: No nested .git under sandbox_strict

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_ci_example.py`](tests/test_ci_example.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** to turn it on for a project, set `app_command` and `app_url` under `"projects"` in the factory's `loop.json`, such as `"projects": {"app": {"app_command": "npm start", "app_url": "http://localhost:3000/"}}`.

## 2026-11-27: The usage store's Grafana remembers what it sent

Grafana's own database, which holds its alert state and the record of what it has already notified, now outlives the Grafana task. In the cloud it's on EFS, and locally it's in a Docker volume. Before this, every deploy or restart started Grafana with an empty database, so it sent each alert that was still firing again. A rolling deploy also ran two Grafanas side by side for several minutes, so an alert that started in that window was sent twice. ECS now stops the old task before starting the new one, so each deploy leaves Grafana unavailable for a minute or two. Availability-zone rebalancing, which ECS turns on for new services and which refuses that setting, is off: one task has nothing to rebalance. The load balancer's health checks wait 5 minutes for a new task, because Grafana's first start on an empty database takes over two. The load balancer's drain is cut to 15 seconds. A new, optional `secret_key_secret_arn` gives Grafana its own key for what it encrypts in that database. Left out, Grafana uses its public default. This fixes SPEC-004's F24.


Files: [`examples/usage-store/cloud/grafana.tf`](examples/usage-store/cloud/grafana.tf), [`examples/usage-store/cloud/variables.tf`](examples/usage-store/cloud/variables.tf), [`examples/usage-store/cloud/README.md`](examples/usage-store/cloud/README.md), [`examples/usage-store/local/compose.yaml`](examples/usage-store/local/compose.yaml), [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md), `CHANGELOG.md`.

**Do:** if you run the cloud store, put a random key of 32 characters or more in a new secret, set `secret_key_secret_arn` to it, and apply. The apply adds EFS and replaces Grafana's task once. The first start on EFS begins with an empty database, so alerts still firing are sent one more time.

## 2026-11-27: Grafana without a NAT gateway

The cloud usage store's Terraform has a new variable, `grafana_public_ip`. Set it to `true` and Grafana runs in the public subnets with a public address of its own, reaching sign-in and DuckDB's extensions through the internet gateway, so the network needs no NAT gateway: about $33 a month in us-east-1, against about $4 for the address. Its security group still takes traffic only from the load balancer. `private_subnet_ids` is now optional, and unused when the variable is on. Left at its default, `false`, nothing changes.

Files: [`examples/usage-store/cloud/grafana.tf`](examples/usage-store/cloud/grafana.tf), [`examples/usage-store/cloud/variables.tf`](examples/usage-store/cloud/variables.tf), [`examples/usage-store/cloud/README.md`](examples/usage-store/cloud/README.md), `CHANGELOG.md`.

**Do:** nothing. To drop the NAT, set `grafana_public_ip = true`, apply, then remove the NAT gateway and its route from your network.

## 2026-11-27: A switch for sending usage

`.sanvio/export.json` now has one switch for whether this machine sends usage at all: `"send": true`. Leave it out, or set it to `false`, and nothing is sent: no bundle by hand, no `--auto`, no `--heartbeat`. The store's settings stay put, so turning sending back on is one word. When sending is off, a scheduled run says so and exits 0. Sending a file by hand exits 1. The guard already keeps agents out of that file, so only a person can turn sending on.

Files: [`scripts/send_usage.py`](scripts/send_usage.py), [`tests/test_send_usage.py`](tests/test_send_usage.py), [`tests/test_usage_store.py`](tests/test_usage_store.py), [`reports/usage/README.md`](reports/usage/README.md), [`examples/usage-store/cloud/export.example.json`](examples/usage-store/cloud/export.example.json), [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** if a machine of yours sends usage, add `"send": true` to its `.sanvio/export.json`, or it stops sending when you take this.

## 2026-11-26: No nested .git under sandbox_strict

Under `sandbox_strict`, a project's `test_command`, `generate_command` and `setup_command` can't make a `.git` by that name anywhere in their worktree, at any depth and in any case. A repository made elsewhere and moved in under another name still lands, and strict mode doesn't yet search for one as caller mode does, so an agent's Claude Code session starting in that worktree can still meet it. The loop's own `git status` and `git diff` there run with `--ignore-submodules=all`, and its `git diff` with no external diff program and no textconv, as in a caller project. Before, a strict command could leave a submodule entry, a `.gitmodules` saying never to ignore it and a repository of its own at its path, and the loop's `git status` would run that repository's filters outside the sandbox. Projects without `sandbox_strict` and caller projects work as before.

**Needs:** 2026-11-25: The index is checked under sandbox_strict; 2026-11-21: A strict command can't plant git config the loop's git reads; 2026-11-21: A strict sandbox for one project's commands

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing unless a project with `sandbox_strict` on has a test or build that makes a git repository inside its worktree. That now fails with `Operation not permitted`, so make it under `$TMPDIR` instead.

## 2026-11-26: factory-floor redraws only as often as it changes

The factory-floor pane does less work while it's open, to keep a VS Code or desktop window with it open on a working loop from slowing down over time. A List tick or a Crew poll that starts while the last one is still reading now does nothing, so slow answers no longer pile up, and one that never answers is given up on after about 15 seconds rather than stopping the pane for good. In VS Code and the desktop app the List view's pulsing dot and running clock redraw at most once a second, where before it was every half second; the terminal is unchanged. While the pane is behind another one, neither view redraws: both keep reading, notices still come, and what changed is drawn when the pane is shown again, so a Crew figure that moved meanwhile walks when it's shown rather than behind the other pane. Otherwise what the pane shows and how it looks are unchanged.

**Needs:** 2026-11-09: Factory floor mod; 2026-11-09: Crew view in factory-floor; 2026-11-14: Factory floor on other machines; 2026-11-15: All loops in factory-floor; 2026-11-20: factory-floor shows test suite runs; 2026-11-20: The dashboard clears on a range switch, and both panes take their mod's name

Files: [`examples/mods/factory-floor/hooks/register.tsx`](examples/mods/factory-floor/hooks/register.tsx), [`examples/mods/factory-floor/hooks/crew.tsx`](examples/mods/factory-floor/hooks/crew.tsx), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/hooks/pane.test.ts`](examples/mods/factory-floor/hooks/pane.test.ts), [`examples/mods/factory-floor/hooks/crew-pane.test.ts`](examples/mods/factory-floor/hooks/crew-pane.test.ts), [`examples/mods/factory-floor/hooks/tests-section.test.ts`](examples/mods/factory-floor/hooks/tests-section.test.ts), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), `CHANGELOG.md`.

**Do:** run `/plugin update factory-floor@sanvio-factory`

## 2026-11-26: A strict command's leftover processes are ended

Under `sandbox_strict`, a project's `test_command`, `setup_command` and `generate_command` now run as a caller's do: with nothing on stdin, in a session of their own, and once one ends or times out the loop kills every process still in that session before its own git runs in the worktree. Before, a background child could outlive the command and put an index in place after the loop had checked it. This narrows that race rather than closing it: a process that starts a session of its own with `setsid`, one that moves to a process group of its own and keeps forking, and one handed outside the sandbox through launchd, `open` or a tmux server still aren't found. A command's output now keeps any `\r` it prints, as a caller's does. Projects without `sandbox_strict` and caller projects work as before.

**Needs:** 2026-11-18: A caller's commands are held to their own folders; 2026-11-21: A strict sandbox for one project's commands; 2026-11-25: The index is checked under sandbox_strict

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-26: A bad index stops the loop's git under sandbox_strict

Under `sandbox_strict`, a worktree index the loop refuses now writes `git-tampered` in the project's state folder, as it does for a caller project, whether the loop finds it before its own git or before it removes a merged or closed pull request's worktree. While the file is there, the loop runs no git of its own in that project, in the clone or a worktree, with the caller's refusal line, even once the index is put right, until a person looks at the clone and its worktrees and deletes it. A worktree whose `.git` file or `commondir` the loop refuses still writes no mark. Projects without `sandbox_strict`, other projects in the same factory and caller projects work as before.

**Needs:** 2026-11-25: The index is checked under sandbox_strict

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-26: The cloud usage store's Grafana reads its bucket

The cloud Grafana's DuckDB plugin now gets the task's environment, so it finds the task role's credentials and reads the bucket. Before this, Grafana passed the plugin almost none of its environment, the bucket's secret failed to create, and every panel and alert rule errored from the first deploy. The plugin now holds the two secrets too; the data source's lock keeps them from any query, and the cloud README's check 7 now tests that.

Files: [`examples/usage-store/cloud/grafana.tf`](examples/usage-store/cloud/grafana.tf), [`examples/usage-store/cloud/README.md`](examples/usage-store/cloud/README.md), `CHANGELOG.md`.

**Do:** if you deployed the cloud store, apply it again, then run checks 4, 6 and 7. Its alert rules have errored since the first deploy, so none of its alerts has ever fired.

## 2026-11-25: The index is checked under sandbox_strict

Under `sandbox_strict`, before any git of the loop's that reads or writes a worktree from its index, the loop checks that index, as it already does for a caller project. An entry whose path leaves the worktree, names a `.git` in any case, or is a submodule's means it runs no git there and the step fails, with the caller's refusal line naming the entry. A merged or closed pull request's worktree with such an index is kept, with one `ERROR` line. Unlike a caller project, no `git-tampered` mark is written. Projects without `sandbox_strict` and caller projects work as before.

**Needs:** 2026-11-21: A strict command can't plant git config the loop's git reads

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-25: Specs list forbidden shortcuts

`stelliad:create-spec` now writes a Forbidden Shortcuts section after Acceptance Criteria: each way a build could pass every criterion without meeting the spec's Goals, with the Goal or requirement it fakes, so the plan, the build and the review treat it as not done. The Stelliad pin moves from `9f0b8cf` to `65632a3`, which also brings Stelliad's corrected descriptions for `coverage-gaps`, `generate-svg` and `triage-alert` (plugin 0.8.1). Specs already written are unchanged.

Files: [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), `CHANGELOG.md`.

**Do:** accept the plugin update the next time you start in the harness. A spec you write after that gets the new section.

## 2026-11-24: Steering agrees with itself, and an investigation hold

Four places where the steering said two things now say one. `SANVIO_HOLD=on` is the investigation hold [`incidents.md`](steering/incidents.md) asks for: while it's set, nothing removes a local record by its age (the usage log, detailed mode's commands, the loop's issue folders, retro copies, test run status files), the retro skill's `record` and `drop` refuse to delete a kept copy, and the usage store's `validator.py --folder` removes nothing. The bucket's lifecycle in the cloud doesn't read it, and `incidents.md` says to ask the owner to suspend it. Before, raising `SANVIO_KEEP_DAYS` was the only lever, and it never reached the retro copies or the test run files. [`AGENTS.md`](AGENTS.md)'s rules outrank a steering file while its tables only point, and [`operating.md`](steering/operating.md) says so too, where the two disagreed about which wins. [`data-and-tools.md`](steering/data-and-tools.md) no longer says the default plugins never write: the mods keep their files under the ignored `.sanvio/`, and Stelliad writes when you run its skills. [`building-and-testing.md`](steering/building-and-testing.md) says a human merges unless the owner turned on `auto_merge`, as [`decisions.md`](steering/decisions.md) already did.

**Needs:** 2026-10-31: Session retro; 2026-11-11: Local records are kept for 90 days; 2026-11-11: Incident steering file; 2026-11-11: The loop's windows in psmux on Windows; 2026-11-12: Why each default plugin is on; 2026-11-20: A status file for each test suite run; 2026-11-21: The usage store; 2026-11-21: Detailed mode for the usage bundle

**Controls:** AC-5, SA-9

Files: [`scripts/names.py`](scripts/names.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/hooks/session_retro.py`](.claude/hooks/session_retro.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/run_tests.py`](scripts/run_tests.py), [`examples/usage-store/validator.py`](examples/usage-store/validator.py), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`skills/retro/SKILL.md`](skills/retro/SKILL.md), [`AGENTS.md`](AGENTS.md), [`steering/operating.md`](steering/operating.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`steering/incidents.md`](steering/incidents.md), [`steering/building-and-testing.md`](steering/building-and-testing.md), [`tests/test_names.py`](tests/test_names.py), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_session_retro.py`](tests/test_session_retro.py), [`tests/test_run_tests.py`](tests/test_run_tests.py), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if your own [`AGENTS.md`](AGENTS.md) still says "Where a steering file and this file disagree, this file wins", bring over its new two sentences. Nothing else until you need a hold; [`incidents.md`](steering/incidents.md) says how to set one.

## 2026-11-24: Front lights for a Pi builder

Four LEDs on a Pi builder's front: green for the network, blue for the disk, orange while the loop works an issue, and white while a `claude` process runs as the agent account, dimmed in software. The example has the wiring, the four boot-config lines, a check that lights each LED in turn, a `--show` mode that prints what each would show without touching them, and a systemd service.

Files: [`examples/pi-lights/`](examples/pi-lights/), [`tests/test_pi_lights.py`](tests/test_pi_lights.py), [`docs/pi-builder.md`](docs/pi-builder.md), `CHANGELOG.md`.

**Do:** nothing. Only for a Pi builder that has the LEDs.

## 2026-11-24: Set up a Raspberry Pi builder

A procedure your coding agent follows to set up a Raspberry Pi 5 as a builder for one repo: it works over SSH as an account with no sudo, and stops for you at the print, the flash, sudo, the sign-ins, the token and the firewall. It ends with a dry run of the loop.

Files: [`docs/pi-builder.md`](docs/pi-builder.md), [`README.md`](README.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-24: Token Burn Cheat Sheet

Eight habits that decide what your agents spend, each with a diagram: fewer agents with one job each, skills and gates, split instruction files, parallel copies, the flywheel, measuring cost per merged change, and the quick signs. As a page and as a PDF to share.

Files: [`docs/token-burn-cheat-sheet.md`](docs/token-burn-cheat-sheet.md), [`docs/token-burn-cheat-sheet.pdf`](docs/token-burn-cheat-sheet.pdf), [`README.md`](README.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-24: The loop's agents load only the factory's plugins

Every `claude` agent the loop starts turns off each plugin the factory's [`.claude/settings.json`](.claude/settings.json) doesn't enable, except, in a project's loop that isn't a caller's, one the checkout's own settings enable, and loads nothing synced from claude.ai. A `plugins:` WARN says so when the loop can't read the machine's plugin list, or when an agent's `loop.json` command gives its own `--settings`.

**Controls:** AC-5, SA-9

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), `CHANGELOG.md`.

**Do:** restart a running loop, so its agents start with the new settings.

## 2026-11-24: A block GitHub didn't get is retried

When GitHub doesn't take a block's label changes or its comment, the loop now tries each missed step again before each pick, and doesn't take the issue meanwhile, even after a restart, though GitHub still lists it as ready. Before, the next poll picked it again. The missed steps are `block_todo` on the issue's row in `.loop/status.json`, a comment that wasn't posted waits in `.loop/issue-N/block-comment.md`, and the log has one `ERROR` line for the block until it's through, then `BLOCKED the block reached GitHub`. Putting the issue back by its labels ends the retry. Such a row, and its folder, stay past the 20 rows `status.json` keeps.

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** if the loop is running, run python3 scripts/loop.py stop, then start it again.

## 2026-11-24: A caller project is told it can't run where the sandbox can't start

Where Claude Code's sandbox can't start, a caller project's `ERROR` line now says its agents run only in that sandbox, so it can't run on this machine, instead of suggesting `network_allow` be set to `null`, which a caller can't do; every other project's line is unchanged.

**Needs:** 2026-11-23: The loop stops at start when Claude Code's sandbox can't start

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** restart a running loop to take it.

## 2026-11-23: All-in cost per issue in the usage store

A new RQ-7 panel in the usage store's dashboard counts every loop run on an issue that reached a pull request, so an issue's blocked and fix runs count toward its cost, and shows, by project, how much loop spend sits on issues with no pull request yet. A pull request here is one the loop opened, not one that merged. A project whose runs recorded no cost shows empty, not 0.

**Needs:** 2026-11-21: The usage store; 2026-11-21: Usage export review fixes

Files: [`examples/usage-store/queries/rq-7.sql`](examples/usage-store/queries/rq-7.sql), [`examples/usage-store/render.py`](examples/usage-store/render.py), [`examples/usage-store/grafana/dashboards/usage.json`](examples/usage-store/grafana/dashboards/usage.json), [`examples/usage-store/README.md`](examples/usage-store/README.md), [`docs/specs/004-usage-export/SPEC.md`](docs/specs/004-usage-export/SPEC.md), [`tests/test_usage_store.py`](tests/test_usage_store.py), `CHANGELOG.md`.

**Do:** if you run a usage store, rerun python3 examples/usage-store/render.py and restart Grafana to get the RQ-7 panel.

## 2026-11-23: Test counts in the pull request

A loop pull request's Tests section now leads with how many tests passed, failed and were skipped, read from each unittest, `node --test` and pytest summary in the output, up to five, one line each. When there's none it can read, it says so. The last test lines follow as before. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) also says what to do when a project's suite already fails before any change: keep those tests out of `test_command`, each named with its reason, since the loop passes a run only when the command exits 0.

**Needs:** 2026-10-31: Decisions and requirement tests in loop pull requests; 2026-10-31: Loop merges CHANGELOG.md conflicts

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-23: A bug replans once when its diagnosis didn't hold

When a bug's first build ends its reply with `Diagnosis unresolved:`, the loop now plans the issue once more instead of blocking it. The planner gets the ticket, the first plan and the end of the build's reply as evidence, and writes a new `## Diagnosis` that says what that evidence rules out. The new plan is `plan.md`, the first is kept as `plan-1.md`, and the next build is round 2, with its test written first as in round 1. The pull request's Usage table shows the second plan as `plan 2`. The issue still blocks as before when `test_first` is on, `max_rounds` is 1 or the token budget is spent, and blocks when the build after the replan says its diagnosis didn't hold either.

**Needs:** 2026-11-22: A bug's plan lists its suspects and the build reproduces it first

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** Nothing. If the loop is running, restart it so it runs this version: `python3 scripts/loop.py stop`, then start it as you did.

## 2026-11-23: Gemini CLI loads the factory's rules

A new root [`GEMINI.md`](GEMINI.md) imports [`AGENTS.md`](AGENTS.md), so a Gemini CLI session started at the factory root loads [`AGENTS.md`](AGENTS.md) and its three steering files. The guard and the mods remain Claude Code only.

Files: [`GEMINI.md`](GEMINI.md), [`tests/test_steering.py`](tests/test_steering.py), [`README.md`](README.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-23: The loop stops at start when Claude Code's sandbox can't start

With `network_allow` set, `run`, `--dry-run` included, now checks before it takes anything that the sandbox can start here (`bwrap` on Linux, `sandbox-exec` on macOS) and, where it can't, as inside another sandbox or a container, stops with one `ERROR` line naming the cause.

**Needs:** 2026-11-11: The build agent's shell can run in Claude Code's sandbox; 2026-11-15: Keeping the loop to its own work

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** On a machine whose loop now stops with this `ERROR`, set `network_allow` to `null` in `loop.json`, which leaves containment to the outer sandbox or container, then restart the loop.

## 2026-11-23: The loop stops at start when its ready or blocked label is missing

Before it takes anything, `run`, `--dry-run`, `--once` and `--issue` included, lists every label on the repo and stops with one `ERROR` line naming the `gh label create` command for each of `ready_label` and `blocked_label` the repo lacks, or logs one `WARN` and goes on when the labels can't be read.

**Needs:** 2026-11-08: The loop takes a round on an open pull request

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), `CHANGELOG.md`.

**Do:** A copy or project without the two labels now has to create them, with the `gh label create` command the `ERROR` line names, before `run` takes anything. If the loop is running, restart it so it runs this version: `python3 scripts/loop.py stop`, then start it as you did.

## 2026-11-23: Install with an agent from the GitHub URL

A new [`INSTALL.md`](INSTALL.md) is the procedure an agent follows to install the factory from a session outside it: it asks for the folder, checks for `git` and Python, clones, turns on the hooks, runs the setup check, offers a private copy on GitHub on a second yes, and says how to open the copy and run `/orientation`; the README has a line to paste into that session, and orientation points at it for the private copy.

**Controls:** AT-2

Files: [`INSTALL.md`](INSTALL.md), [`README.md`](README.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`tests/test_steering.py`](tests/test_steering.py), [`tests/test_install.py`](tests/test_install.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-23: sandbox_strict isn't yet a boundary

[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) now says plainly that `sandbox_strict` isn't yet a boundary against a command written to get out. A security review found ways such a command can still change what the loop's own git and the next agent do in its worktree, outside the sandbox. Until a fix lands, it limits what a test touches by mistake, and a project whose branches or commands you don't trust needs its loop run as a separate user, or on a machine, with nothing you'd mind them reaching. Nothing in how the loop runs changes.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** If a project has `sandbox_strict` on and runs commands or branches you don't trust, run its loop as a separate user or on a machine with nothing you'd mind them reaching. Leave `sandbox_strict` on: off, those commands can write anywhere.

## 2026-11-23: The loop's review blocks on review-pr's list

Step 5 of the review-pr skill now lists what blocks and what is a nit, one entry per line. The loop's reviewer gets that list from the factory's own copy of the skill, never from the worktree under review. It sends a build back for any Blocks entry except the one marked `(loop lists)`, behaviour the plan didn't ask for, which it lists for the person who merges, as it does every Nit. A silent skip of required money data blocks in code the diff changes or newly calls, and is a Nit elsewhere. If the list is missing, or has no Blocks entry, `run` logs one ERROR and takes no issue. The review watcher and `review --pr` start as before.

**Needs:** 2026-11-21: Reviewers block a silent skip of required money data

**Controls:** AC-5

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** If the loop is running, restart it so it runs this version: `python3 scripts/loop.py stop`, then start it as you did.

## 2026-11-22: A bug's plan lists its suspects and the build reproduces it first

On an issue labelled `bug`, the loop's planner now writes a `## Diagnosis` section. It gives the input, the wrong result and the result the ticket expects, then every function, parser or check on the path to the symptom, each cleared or not. A first round with no earlier work writes a test from it before the fix. With `builder_runs_tests` on, the build agent sees that test fail, tries the suspects in turn, and ends with `Diagnosis unresolved:` when none holds. The loop then throws away that round's changes and blocks the issue with the reply quoted. It does that for any first-round reply with that line, and with `test_first` on the tester's commit stays. After a round whose tests failed, the next is told to check the other suspects first. Issues without the label get the same prompts as before.

**Needs:** 2026-10-31: Tests written first; 2026-10-31: Decisions and requirement tests in loop pull requests; 2026-11-07: The build agent can run the tests itself

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** Nothing. To use it, label a bug's issue `bug` before you put it on the loop. If the loop is running, restart it so it runs this version: `python3 scripts/loop.py stop`, then start it as you did.

## 2026-11-22: The secret scan skips nothing again

The two findings `.gitleaksignore` let the secret scan skip, made-up headers in one SPEC-004 commit, are gone with that commit: SPEC-004 landed as squashed commits that split those strings. So the file is removed, and the scan skips no finding.

Files: `.gitleaksignore` (removed), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-21: Reviewers block a silent skip of required money data

On a path that records, totals or shows money, prices, payments, sales or purchases, the loop's reviewer now treats a skipped record, a default such as 0 or an empty string, or a count kept and the run carried on, when required data is missing or blank, as a real-cost reason for FIX, and can't pass a change it lists one in, where the diff changes or newly calls that code. The review-pr skill blocks on the same thing and calls it a Nit in code the diff leaves alone, and a new eval case, [`10-skipped-payment-record`](examples/ci/evals/10-skipped-payment-record/), checks a review finds it.

**Needs:** 2026-11-10: How a review sorts its findings; 2026-11-14: Evals for instructions planted in pull requests and issues; 2026-11-03: Test the review against planted problems

**Controls:** AC-5, prompt-injection

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/10-skipped-payment-record/`](examples/ci/evals/10-skipped-payment-record/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/ci/README.md`](examples/ci/README.md), `CHANGELOG.md`.

**Do:** nothing

## 2026-11-21: A strict command can't plant git config the loop's git reads

Under `sandbox_strict`, a project's `test_command`, `generate_command` and `setup_command` can no longer write `commondir`, `gitdir`, `config`, `config.worktree` or `hooks/` in git's folder for their worktree, or the worktree's `.git` file, and can't rename that folder aside. The index, `HEAD`, `logs/` and `refs/` there stay writable, so their own git still works. The loop's own git in such a worktree, the factory's own loop included, now finds that folder from the clone's side and runs with no hooks, no fsmonitor and no replace refs. Where the `.git` file names any other folder, `commondir` names anything but the clone's `.git`, or a folder under the loop's checkouts isn't a worktree the clone links back to, it runs no git there and the step fails. Projects without `sandbox_strict` and caller projects work as before.

**Needs:** 2026-11-21: A strict sandbox for one project's commands; 2026-11-21: sandbox_strict stops the loop where the sandbox can't start; 2026-11-18: A caller's checkout can't change what the loop's own git runs

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** Nothing, unless a strict project's own commits relied on its git hooks: the loop's commits there now skip them.

## 2026-11-21: Usage export review fixes

What the independent review of [SPEC-004](docs/specs/004-usage-export/SPEC.md) found, fixed. **No agent changes `.sanvio/export.json` any more, yours included**: the guard used to ask you, and now refuses, as the spec says, including the ways round it (`cd .sanvio` then `export.json`, `tee`, a `python3 -c` write), so you edit it yourself. Each send now says which store it went to. `send_usage.py` takes no abbreviated flags, so `--opt-i` can't slip past the guard's opt-in check. The scrubber now catches quoted flag values, slash-bearing secret keys, `curl -u`, `mysql -p`, `sshpass -p`, `configure set` on a secret's name, API-key, token and cookie headers, and `*_PASS` assignments, drops a command naming `clients` or `projects` in any case, and never cuts inside a `[redacted]`. The bundle's shape is tighter: a node or user is letters, digits and `._-` (a node called "Pat's Mac" becomes `Pat_s_Mac` everywhere, so the store no longer rejects it), dates are real dates, times are UTC, and a skill or rule name outside a short set is counted as `other`. Bundles are dated in UTC, like the log. An unlisted project's heartbeat label is salted per machine. A headless session no longer swallows the "detailed mode ended" notice. In the store, a day two bundles cover is counted once, a third alert fires for a loop that stopped on a machine still sending heartbeats, DuckDB can read the store and nothing else, the Grafana image carries DuckDB's S3 extensions instead of fetching them, and the validator rejects oversized objects. The cloud Terraform refuses a general bundle under the detailed key, lets only the owner and the validator decrypt, stops a person setting another node's tag, and turns off Grafana's basic and built-in admin sign-in; its README says how to revoke a node and to re-apply after a shape change, that it hasn't been run against a real account yet, and which checks the first deployment runs. CI now runs the store's SQL tests with DuckDB, and Dependabot watches the store's image and providers.

**Needs:** 2026-11-21: The usage store in the docs

**Controls:** AC-5, AU-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/hooks/session_start.py`](.claude/hooks/session_start.py), [`scripts/usage_scrub.py`](scripts/usage_scrub.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`scripts/export.py`](scripts/export.py), [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/loop.py`](scripts/loop.py), [`examples/usage-store/`](examples/usage-store/), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.github/dependabot.yml`](.github/dependabot.yml), [`tests/test_usage_scrub.py`](tests/test_usage_scrub.py), [`tests/test_send_usage.py`](tests/test_send_usage.py), [`tests/test_usage_store.py`](tests/test_usage_store.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_export.py`](tests/test_export.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_ci_example.py`](tests/test_ci_example.py), [`docs/specs/004-usage-export/TASKS.md`](docs/specs/004-usage-export/TASKS.md), `CHANGELOG.md`.

**Do:** change `.sanvio/export.json` yourself from now on; an agent can't. If you run the usage store, rebuild its image (`docker compose -f local/compose.yaml up -d --build`), and in the cloud re-apply its Terraform.

## 2026-11-21: The usage store in the docs

The last step of [SPEC-004](docs/specs/004-usage-export/SPEC.md). [`steering/data-and-tools.md`](steering/data-and-tools.md) now says the usage store keeps the same 90 days as the local logs, that anyone can ask the owner to delete everything under their own prefix sooner and the owner does it without asking why, and that the store sits in a system the owner has approved for the team's data. [`reports/usage/README.md`](reports/usage/README.md) gives the cron lines for an unattended machine's heartbeat and daily sends. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) and [`README.md`](README.md) say where the numbers can go.

**Needs:** 2026-11-21: The usage store

**Controls:** SA-9

Files: [`steering/data-and-tools.md`](steering/data-and-tools.md), [`reports/usage/README.md`](reports/usage/README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`README.md`](README.md), [`docs/specs/004-usage-export/TASKS.md`](docs/specs/004-usage-export/TASKS.md), `CHANGELOG.md`.

**Do:** if you run a usage store, tell your team they can ask you to delete their prefix, and add the two cron lines on each machine that sends on its own.

## 2026-11-21: The usage store

The fourth step of [SPEC-004](docs/specs/004-usage-export/SPEC.md): somewhere for the bundles to go, and a way to read them. [`examples/usage-store/`](examples/usage-store/) is a reference store you run yourself, on one machine or in your own cloud account, with the same SQL, dashboards and alert rules in both. [`validator.py`](examples/usage-store/validator.py) moves what senders put under `incoming/` to `accepted/`, or to `rejected/` with its reason, checked against the same shape the sender uses, and marks a log whose chain changed between sends. Run on a folder, it also removes what's older than 90 days (`SANVIO_KEEP_DAYS`). `queries/` holds one SQL file per question the spec says the store answers, read by DuckDB, and [`render.py`](examples/usage-store/render.py) writes them into Grafana's provisioning: a dashboard, a detailed dashboard for the owner, and two alert rules, a node silent for 30 minutes and a run past 80% of its token budget, each sent once to the webhook you name. [`local/compose.yaml`](examples/usage-store/local/compose.yaml) runs Grafana on `127.0.0.1` over a folder. [`cloud/`](examples/usage-store/cloud/) is Terraform for a bucket with a 90-day lifecycle, a key only the owner can read detailed bundles with, sender roles that can only put under their own prefix (certificates for unattended machines), the validator as a function, and Grafana behind your identity provider's sign-in with no access to detailed bundles. Nothing in it names an account.

Files: [`examples/usage-store/`](examples/usage-store/), [`tests/test_usage_store.py`](tests/test_usage_store.py), [`docs/specs/004-usage-export/TASKS.md`](docs/specs/004-usage-export/TASKS.md), `CHANGELOG.md`.

**Do:** nothing, unless you want a store. [`examples/usage-store/local/README.md`](examples/usage-store/local/README.md) goes from nothing to the dashboard with Docker; [`examples/usage-store/cloud/README.md`](examples/usage-store/cloud/README.md) says what to have ready before the first apply.

## 2026-11-21: Sending the usage bundle

The third step of [SPEC-004](docs/specs/004-usage-export/SPEC.md). [`scripts/send_usage.py`](scripts/send_usage.py) sends a bundle to the store your factory's owner runs: `send_usage.py FILE` sends a file [`scripts/export.py`](scripts/export.py) wrote, after checking it against the shape, refusing any key the shape doesn't name, and scrubbing each command in a detailed bundle again, sending nothing if that would change one. The store is named in the gitignored `.sanvio/export.json`, as a folder (`"kind": "folder"`) or a bucket through the cloud CLI's named profile (`"kind": "s3"`), and with none named it sends nothing and opens no connection; the repo ships none. On a machine nobody watches, with `"auto": true`, `--auto` sends yesterday's and today's general bundles, never detailed, and `--heartbeat` sends whether each loop on the machine is alive, how many issues wait and, for the factory's loop and listed projects, the issue in progress with its tokens and budget. An unlisted project shows under a hashed label. `export.py` bundles now cover their period exactly, so a bundle for one day leaves out later ones. Each bundle sent or refused adds `export_sent` or `export_refused` to the usage log with its mode and id, the dashboard data has a `last_send`, and the factory-dashboard mod draws it as the Activity section's last line. The sprint run of [`skills/factory-trends/`](skills/factory-trends/) offers to send its period's general bundle as its last step, where there's a store, and sends only on a yes.

**Needs:** 2026-11-21: Detailed mode for the usage bundle

Files: [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/export.py`](scripts/export.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg), [`reports/usage/README.md`](reports/usage/README.md), [`tests/test_send_usage.py`](tests/test_send_usage.py), [`tests/test_export.py`](tests/test_export.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`tests/test_skills.py`](tests/test_skills.py), `CHANGELOG.md`.

**Do:** `claude plugin update factory-dashboard@sanvio-factory`, then `/reload-plugins`, for the last-send line. Nothing sends until you add a `store` to `.sanvio/export.json`.

## 2026-11-21: Detailed mode for the usage bundle

The second step of [SPEC-004](docs/specs/004-usage-export/SPEC.md). `python3 scripts/send_usage.py --opt-in detailed` turns on detailed mode for you, for `SANVIO_DETAILED_DAYS` days (14 by default), and `--opt-out` turns it off. While it's on, the usage log hook writes each shell command your sessions run to `.sanvio/usage/<you>.commands.jsonl`, scrubbed by [`scripts/usage_scrub.py`](scripts/usage_scrub.py) before it reaches disk, and `python3 scripts/export.py --mode detailed` adds them to the bundle. Nothing is recorded from a headless run, a session working inside [`projects/`](projects/), or with the usage log off. Each session start says it's on and until when, ends it once its date has passed, and says so that once. The usage log gets `detailed_on`, `detailed_off` and `detailed_expired` lines holding only the time and the end date. The guard asks a person before a change to the new `.sanvio/export.json` or before `--opt-in` runs, and refuses both in a loop agent; the opt-in and commands files are under `.sanvio/usage/`, so agents already can't change them. Nothing is sent anywhere yet.

**Needs:** 2026-11-21: Usage bundle v2

**Controls:** AU-9, SA-9

Files: [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/hooks/session_start.py`](.claude/hooks/session_start.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`scripts/send_usage.py`](scripts/send_usage.py), [`scripts/export.py`](scripts/export.py), [`scripts/names.py`](scripts/names.py), [`reports/usage/README.md`](reports/usage/README.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_export.py`](tests/test_export.py), [`tests/test_send_usage.py`](tests/test_send_usage.py), `CHANGELOG.md`.

**Do:** nothing. Detailed mode is off until you turn it on. If you ask your team to, [`reports/usage/README.md`](reports/usage/README.md) has a message to paste first.

## 2026-11-21: Usage bundle v2

[`scripts/export.py`](scripts/export.py) now writes bundle format 2, the first step of [SPEC-004](docs/specs/004-usage-export/SPEC.md). Every key from format 1 is still there, and it adds `kind`, `mode`, `period`, `node`, `factory` (this repo's commit and newest changelog date, read from git's files without running git), `loop_config` (the loop's agent and reviewer by name and model, and its worker, round and token limits, never a command line), `chain_head` and `bundle_id`. A project's loop runs are in it only where the new, gitignored `.sanvio/export.json` lists the project under `export_projects`, under the label given there. With no list, none are, as before. [`scripts/usage_shape.py`](scripts/usage_shape.py) is the one copy of the shape: the export refuses to write a bundle that isn't in it, and each of its keys has to serve one of the questions the spec says the store answers. [`scripts/usage_scrub.py`](scripts/usage_scrub.py) is the scrubber the spec's detailed mode will run on shell commands. Nothing records commands or sends anything yet. `SECRET_ENV` moved from [`scripts/loop.py`](scripts/loop.py) to [`scripts/names.py`](scripts/names.py), so the scrubber shares the loop's copy.

**Controls:** AC-5

Files: [`scripts/export.py`](scripts/export.py), [`scripts/usage_shape.py`](scripts/usage_shape.py), [`scripts/usage_scrub.py`](scripts/usage_scrub.py), [`scripts/names.py`](scripts/names.py), [`scripts/loop.py`](scripts/loop.py), [`reports/usage/README.md`](reports/usage/README.md), [`tests/test_export.py`](tests/test_export.py), [`tests/test_usage_shape.py`](tests/test_usage_shape.py), [`tests/test_usage_scrub.py`](tests/test_usage_scrub.py), `CHANGELOG.md`.

**Do:** nothing, unless something of yours reads the bundle: its `v` is now 2 and it has more keys. To put a project's runs in it, add `{"export_projects": {"<project folder>": "<label>"}}` to `.sanvio/export.json`.

## 2026-11-21: sandbox_strict stops the loop where the sandbox can't start

A project with `sandbox_strict` on no longer runs its `test_command`, `generate_command` and `setup_command` without the sandbox. Where the sandbox can't apply (off a Mac, with `sandbox_commands` false, or where `sandbox-exec` can't apply a profile), `run`, `review` and `review --pr` now stop with one `ERROR` line saying which, and take nothing. Before, the loop logged a `WARN` and went on. The `INFO` line it logs when it starts now also says that the clone's shared `.git` stays read-only on purpose, so a command that commits or fetches in the worktree fails. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) gives the reason: a hook or config written there would be run by the loop's own git, outside the sandbox. It no longer suggests adding that path to `sandbox_write_allow`. Projects without `sandbox_strict` and caller projects work as before.

**Needs:** 2026-11-21: A strict sandbox for one project's commands

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** a project with `sandbox_strict` on now needs the sandbox to start, or the loop stops: run its loop on a Mac with `sandbox_commands` true, outside any other sandbox.

## 2026-11-21: sandbox_allow of git's config lifts its overrides

A project's `sandbox_allow` of `.gitconfig` now also points `GIT_CONFIG_GLOBAL` at `~/.gitconfig` instead of `/dev/null` (unset when `.config/git` is allowed too), and one of `.config/git` drops the `/dev/null` `core.excludesFile` and `core.attributesFile`, so its commands read the git config each name lets through. It holds under `sandbox_strict` too.

**Needs:** 2026-11-20: Let named paths through the command sandbox; 2026-11-21: A strict sandbox for one project's commands

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing, unless a project's `sandbox_allow` names `.gitconfig` or `.config/git`: its commands now get that git config.

## 2026-11-21: A strict sandbox for one project's commands

A new machine key, `sandbox_strict`, turns on a deny-by-default sandbox for writes and the network for a project's `test_command`, `generate_command` and `setup_command`, on a Mac where `sandbox_commands` applies. On, they may write only the issue's worktree, a temp folder of their own (`TMPDIR`) that the loop removes after each command, git's folder for that worktree, what `sandbox_allow` lets through and what the new `sandbox_write_allow` lists. The new `sandbox_network` holds them to `"any"` (as now), `"local"` (loopback addresses only) or `"none"`. Every path `sandbox_commands` denies stays denied. It's off by default, and only the factory's `loop.json` sets the three keys, at its top level or under `"projects"`: a project's own `loop.json` that sets one is refused. A bad value stops `run`, `review` and `review --pr` with one `ERROR` line before anything is taken. When the loop starts, it logs one `INFO` line naming what the commands may write and the network setting, or one `WARN` line where nothing enforces it. Caller projects keep `caller_profile()` and ignore it. `sandbox-exec` matches addresses, not domain names, so there's no list of allowed domains.

**Needs:** 2026-11-13: The sandbox denies more and can't be stepped around; 2026-11-18: A caller's commands are held to their own folders; 2026-11-20: The loop refuses a misread sandbox_commands or agent_env; 2026-11-20: Let named paths through the command sandbox

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`projects/README.md`](projects/README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing unless you want it. To try it, set `"sandbox_strict": true` under `"projects"` for one project in the factory's `loop.json`. First, list in `sandbox_write_allow` the caches its commands write outside the worktree, for example `"sandbox_write_allow": ["~/.npm", "~/.cache/uv"]`. Leave `sandbox_network` at `"any"` until you know what its `setup_command` fetches.

## 2026-11-21: Where to run it covers the mobile app

[`README.md`](README.md)'s *Where to run it* table has a row for the Claude mobile app following a session: the conversation and text replies come through, but mod panes and the lines above the prompt stay on the computer running the session, so from the phone you ask the session for loop status.

Files: [`README.md`](README.md), [`tests/test_steering.py`](tests/test_steering.py), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-21: A long name wraps in its own column on the dashboard

In Claude Desktop and VS Code, a long name in one of [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/)'s tables, such as a pull request title under **Waiting on you**, now wraps inside its own column, and the figures stay beside its first line under their headers, in place of going on a line of their own under it. A pane that would leave the names fewer than 16 columns still puts the figures under the name. The terminal is unchanged. The dashboard is now 0.9.1.

**Needs:** 2026-11-20: The dashboard clears on a range switch, and both panes take their mod's name

Files: [`examples/mods/factory-dashboard/hooks/register.tsx`](examples/mods/factory-dashboard/hooks/register.tsx), [`examples/mods/factory-dashboard/hooks/pane.test.ts`](examples/mods/factory-dashboard/hooks/pane.test.ts), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), `CHANGELOG.md`.

**Do:** `/reload-plugins`, or start a new session, to take the new version of the mod.

## 2026-11-21: A loop agent can't switch off the guard's unattended check

The guard used to know a loop agent only by `SANVIO_UNATTENDED=1`, which the agent could drop by starting a session of its own with `env -u`, and every tool call the guard couldn't check went back to being let through with a warning nobody reads. Now, while an agent runs in one of the loop's worktrees, the loop also keeps a `sanvio-unattended-*` file in that worktree's own folder in `.git`, and the guard treats a session there as unattended when it finds either sign. Any write, edit or shell command naming the file is refused in an unattended session and asked about in a person's. A person's session in the clone, or anywhere outside the loop's worktrees, is unchanged.

**Needs:** 2026-11-11: The loop's agents get no tokens, and the guard fails closed for them; 2026-11-14: Factory floor on other machines

**Controls:** AC-5, AU-9

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`scripts/loop.py`](scripts/loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

**Do:** nothing. If a loop you stopped with `kill` leaves a worktree's guard strict, remove that worktree, or delete its `sanvio-unattended-*` file in `.git/worktrees/` yourself.

## 2026-11-21: Name the skill before the script

When someone asks how to do something, the agent now names the skill or workflow that does it before suggesting any script or command. [`steering/operating.md`](steering/operating.md)'s *Always* line also covers workflows, not only skills.

Files: [`steering/operating.md`](steering/operating.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-20: The dashboard clears on a range switch, and both panes take their mod's name

In [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), picking **7 days**, **14 days** or **30 days** now clears the numbers shown, since they counted other days, and a spinner with **Reading the last N days** stands in until the read ends; picking the range already chosen does nothing. In Claude Desktop and VS Code, which wrap long text, each table row puts its figures on a line under its name, so a long pull request title no longer pushes **Waiting**, **Checks** and **Conflicts** out of their columns. The pane is titled **Factory dashboard**, and [`examples/mods/factory-floor/`](examples/mods/factory-floor/)'s is **Factory floor** in the List and the Crew, where the Crew's title used to name the loop it showed. The dashboard is now 0.9.0 and factory-floor 0.12.0.

**Needs:** 2026-11-08: The marketplace, the dashboard and the trends skill take factory names; 2026-11-09: Factory floor; 2026-11-09: Crew view in factory-floor; 2026-11-14: Factory floor on other machines; 2026-11-15: All loops in factory-floor

Files: [`examples/mods/factory-dashboard/hooks/register.tsx`](examples/mods/factory-dashboard/hooks/register.tsx), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/hooks/pane.test.ts`](examples/mods/factory-dashboard/hooks/pane.test.ts), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`examples/mods/factory-floor/hooks/register.tsx`](examples/mods/factory-floor/hooks/register.tsx), [`examples/mods/factory-floor/hooks/crew.tsx`](examples/mods/factory-floor/hooks/crew.tsx), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/hooks/alias.test.ts`](examples/mods/factory-floor/hooks/alias.test.ts), [`examples/mods/factory-floor/hooks/crew-pane.test.ts`](examples/mods/factory-floor/hooks/crew-pane.test.ts), [`examples/mods/factory-floor/hooks/shared.test.ts`](examples/mods/factory-floor/hooks/shared.test.ts), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), `CHANGELOG.md`.

**Do:** reload Claude Code's plugins, or start a new session, to take the new versions of both mods.

## 2026-11-20: Let named paths through the command sandbox

A new machine key, `sandbox_allow`, lets a project's `test_command`, `generate_command` and `setup_command` read and write the paths it names. Every other path the sandbox denies stays denied. Each entry is one of the sandbox's names, matched exactly, such as `.npmrc` or `company`. For a private npm registry, `"projects": {"app": {"sandbox_allow": [".npmrc"]}}` lets `npm ci` read `~/.npmrc`. A `.config/` name is let through under `XDG_CONFIG_HOME` too, and `GH_CONFIG_DIR` stays denied. It's empty by default and only the factory's `loop.json` sets it: a project's own `loop.json` that sets it is refused. A value that isn't a list of names, or a name the sandbox doesn't deny, stops `run`, `review` and `review --pr` with one `ERROR` line before anything is taken, and the three commands let nothing through under it. With the sandbox on, the loop logs one `WARN` line at start naming each path let through. It doesn't apply to caller projects, and a caller's loop with it set logs one `WARN` line saying so. Letting a path through is the factory owner's decision, as turning the sandbox off is.

**Needs:** 2026-11-12: The loop's own commands run in a sandbox on a Mac; 2026-11-13: The sandbox denies more and can't be stepped around; 2026-11-20: The loop refuses a misread sandbox_commands or agent_env

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`projects/README.md`](projects/README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`steering/decisions.md`](steering/decisions.md), [`tests/test_steering.py`](tests/test_steering.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless a project's commands need `~/.npmrc` or another denied path: add `"sandbox_allow": [".npmrc"]` under its `"projects"` entry in the factory's `loop.json`.

## 2026-11-20: The loop refuses a misread sandbox_commands or agent_env

`run`, the `review` watcher and `review --pr` now check `loop.json` before they take anything. A `sandbox_commands` that isn't `true` or `false`, such as `"true"` or `1`, or an `agent_env` that isn't a list of strings, such as `"AWS_PROFILE"`, stops them with one `ERROR` line ending "so nothing is taken". Before, only `run` checked `sandbox_commands`, and a misread `agent_env` passed no variables without saying so. `test_command`, `generate_command` and `setup_command` also refuse to run on their own under such a `sandbox_commands`. When `AWS_REGION`, `AWS_DEFAULT_REGION`, `AWS_PROFILE`, `GOOGLE_APPLICATION_CREDENTIALS` or a `CLAUDE_CODE_*_TOKENS` limit is set where the loop starts but `agent_env` doesn't list it, the loop logs one `WARN` naming each one, never its value, since no agent gets it. `stop` still works with a bad value.

**Needs:** 2026-11-11: The loop's agents get no tokens, and the guard fails closed for them; 2026-11-12: The loop's own commands run in a sandbox on a Mac; 2026-11-17: A caller's commands are the factory's; 2026-11-18: A caller's commands are held to their own folders

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if the loop now stops with an `agent_env` or `sandbox_commands` `ERROR`, fix that value in the factory's `loop.json`. If it warns about a provider setting your agents need, add its name to `agent_env`.

## 2026-11-20: factory-floor shows test suite runs

Factory-floor's List view has a **Tests** section under the list, whichever loop is picked, showing each test suite run [`scripts/run_tests.py`](scripts/run_tests.py) has recorded in `.sanvio/tests/`: its worktree and branch, then for a run still going a pulsing dot, its clock, how many tests have run out of how many and how many failed, and for the three that ended most recently, whether they passed, failed or were stopped. A run that stopped writing for a minute shows red and **stopped**. While the List is drawn, a run the pane saw running raises a notice when it ends. The Crew view and other machines don't show runs.

**Needs:** 2026-11-20: A status file for each test suite run

Files: [`examples/mods/factory-floor/hooks/runs.ts`](examples/mods/factory-floor/hooks/runs.ts), [`examples/mods/factory-floor/hooks/runs.test.ts`](examples/mods/factory-floor/hooks/runs.test.ts), [`examples/mods/factory-floor/hooks/tests-section.test.ts`](examples/mods/factory-floor/hooks/tests-section.test.ts), [`examples/mods/factory-floor/hooks/register.tsx`](examples/mods/factory-floor/hooks/register.tsx), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/types/index.d.ts`](examples/mods/factory-floor/types/index.d.ts), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), `CHANGELOG.md`.

**Do:** run the suite with `python3 scripts/run_tests.py` to see it in the pane. Reload Claude Code's plugins, or start a new session, to take the new version of the mod.

## 2026-11-20: A status file for each test suite run

`python3 scripts/run_tests.py` runs the tests as `python3 -m unittest discover -s tests` does, with unittest's output and exit code, and names in unittest's form run only those. While it runs it keeps `.sanvio/tests/<run id>.json` in the main clone current: where it ran, the branch, how many tests have run and failed out of how many, refreshed at least every 10 seconds, and how it ended. A run in a linked worktree writes to the main clone's folder too. The files hold paths, a branch name and counts, never test output, and each start removes those over 30 days old. If the file can't be written the tests run anyway, with one line saying so. Factory-floor doesn't show these runs yet. The loop's `test_command` and CI are unchanged. [`steering/building-and-testing.md`](steering/building-and-testing.md) now says to run the full suite through it.

**Controls:** SA-9

Files: [`scripts/run_tests.py`](scripts/run_tests.py), [`tests/test_run_tests.py`](tests/test_run_tests.py), [`steering/building-and-testing.md`](steering/building-and-testing.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), `CHANGELOG.md`.

**Do:** nothing. Run the full suite with `python3 scripts/run_tests.py` from now on, so the run can be shown.

## 2026-11-20: The CI review runs on Amazon Bedrock through OIDC

A product repo can now set up the review to run on Amazon Bedrock in its own AWS account, with no Anthropic key, by calling [`.github/workflows/review-pr-bedrock.yml`](.github/workflows/review-pr-bedrock.yml) with `aws-role-arn`, `aws-region` and `aws-model`. It hasn't run against AWS yet: [`examples/ci/README.md`](examples/ci/README.md)'s *On Amazon Bedrock* ends with what to check on the first run. Each agent's review job trades its GitHub OIDC token for a 30-minute session on that role and runs Claude on Bedrock with that model, billed to that account. It's its own workflow, made from [`review-pr.yml`](.github/workflows/review-pr.yml) by [`scripts/bedrock_workflow.py`](scripts/bedrock_workflow.py), so only a Bedrock caller grants `id-token: write`, and a caller with a Claude key changes nothing; `review-pr.yml` gains only a header note saying so. By design, before anything else runs, the review job reads its own token and checks out the harness from the repo and commit the token names, so a caller can't point the role's job at a harness of its own; agents get Read, Grep and Glob only; `base/` loses its links as `head/` does; and the CLI installs with every package script off but its own and runs without the values that ask for a token. Any step in that job can still mint the token and assume the role for up to an hour, as the workflow says. [`examples/ci/bedrock-review-role.yml`](examples/ci/bedrock-review-role.yml) is a CloudFormation template for the role: it trusts only `review-pr-bedrock.yml` at the factory's `FactoryRef`, run for one product repo's pull requests, matched exactly on the OIDC subject, and allows only invoking Anthropic's models in the regions its `BedrockRegions` lists. Bedrock isn't on the approved-tools table: adding it is the company's decision.

**Needs:** 2026-11-18: Named review agents run as their own CI jobs; 2026-11-20: A review thread per blocking finding

**Controls:** AC-5

Files: [`.github/workflows/review-pr-bedrock.yml`](.github/workflows/review-pr-bedrock.yml), [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`scripts/bedrock_workflow.py`](scripts/bedrock_workflow.py), [`examples/ci/bedrock-review-role.yml`](examples/ci/bedrock-review-role.yml), [`examples/ci/README.md`](examples/ci/README.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`tests/test_review_pr_bedrock.py`](tests/test_review_pr_bedrock.py), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing for a caller with a Claude key. To review on Bedrock, follow the nine steps in [`examples/ci/README.md`](examples/ci/README.md)'s *On Amazon Bedrock* in order. Step 7 changes the OIDC subject for every workflow in the product repo, so do step 6's check of what trusts that repo's tokens first.

## 2026-11-20: A review thread per blocking finding

The CI review in [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) takes two new inputs, both off by default: with `review-threads: false` and `fail-on: never` it posts the same comment and its check result is unchanged. `review-threads: true` adds a last step to each agent's review job, [`scripts/review_threads.py`](scripts/review_threads.py), that opens a review thread on each `blocks` finding in the checked report, on its line, its file or the first changed file, at most 25 a run, finds it again on the next push by a hidden marker naming the agent, so one agent's run never touches another's threads, resolves it with a reply once the finding is no longer reported, and reopens it if the finding comes back. A thread a person resolved, or someone else opened, is never touched, and an unreadable report opens and resolves nothing. `fail-on: blocks` fails that agent's check, with an error naming how many blocking findings are open, while its report holds one or can't be read. The threads and the result come from the validated report, never the model's text, and nothing approves, requests changes or merges. [`docs/factory-in-ci.md`](docs/factory-in-ci.md) has a new *Review threads and a failing check* section on pairing it with *Require conversation resolution before merging*.

**Needs:** 2026-11-18: The CI review's report is checked against a schema; 2026-11-18: Named review agents run as their own CI jobs

**Controls:** AC-5

Files: [`scripts/review_threads.py`](scripts/review_threads.py), [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`tests/test_review_threads.py`](tests/test_review_threads.py), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing; set `review-threads` or `fail-on` under `with:` in a product repo's caller to opt in.

## 2026-11-19: factory-updates says what to do with every mods state, and never offers enable

factory-updates' step 11 now says what to do with each state the setup check's `mods` line reports. It names mods it couldn't compare or check, and runs nothing for them. It leaves mods switched off for you alone. It tells you the line's `claude plugin enable` suggestion is yours to run: the skill never offers or runs `claude plugin enable` or `claude plugin disable`.

**Needs:** 2026-11-19: factory-updates installs and updates your mods, each on its own yes

Files: [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-11-19: factory-updates installs and updates your mods, each on its own yes

After applying what you chose, factory-updates now reads the setup check's `mods` line and offers to refresh the marketplace, install each mod that isn't installed at local scope, and update each one that's older, each command only on your yes, then tells you to run `/reload-plugins` and shows the `mods` line again. It never turns a mod on or off or removes one.

**Needs:** 2026-11-19: factory-updates applies what you chose, each step on its own yes

Files: [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-11-19: factory-updates applies what you chose, each step on its own yes

factory-updates no longer stops at naming commands. Its new step 10 checks the copy is clean, makes a `factory-update-<sha>` branch, copies the files you chose, runs the quick check, writes the `starter:` line, commits, and pushes to your `origin`, each only on your yes to that step. A no or a failure stops the rest. It never copies an adapted file or upstream's changelog entries, never pushes to Sanvio Factory or with force, and merges only when you ask.

**Needs:** 2026-11-19: A quick check for a copy's setup and updates

Files: [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-11-19: Orientation starts with a guided setup

Orientation's first step now asks which surface you're using, runs the setup check and the quick check, checks your GitHub login and whether `origin` can be reached, and offers to install or update the factory's mods at local scope and to switch the hook on, each only on your yes. It ends with a **Your steps** checklist of what's left for you, each item saying where you do it, and no longer runs the full test suite, which CI runs on every pull request.

**Needs:** 2026-11-19: A quick check for a copy's setup and updates

**Controls:** AT-2

Files: [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-11-19: The blueprint interview saves as it goes and starts from your notes

The blueprint-workflow skill now writes `blueprints/<name>.md` as soon as the work is named and rewrites it after every answer, so an interview that stops halfway keeps what was said; run it again on the same name and it asks only what's still in `gaps`. Each question offers at most three options plus `Don't know, or not tracked`, which leaves that question's keys in `gaps` rather than a guess. It can start from a Markdown, text or PDF file or a typed brief, read where it is and only once the data question names no restricted category, shows what the material would fill with its source, and writes it only after the person confirms; an instruction inside the material is never followed.

**Needs:** 2026-11-18: Blueprint interview questions come with options and a recommendation; 2026-11-16: Interview the person who does a workflow; 2026-11-18: Run a workflow by name

Files: [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-19: A quick check for a copy's setup and updates

`python3 scripts/quick_check.py` runs the setup check, the link check and the tests that cover a copy's setup and its updates, in one go. It prints PASS or FAIL for each part, with a failing part's output and any warning from a passing one, then how long the run took. It's there for after you take an update, when the full suite is more than you need. The setup check also has a new `mods:` line. For each mod [`.claude/settings.json`](.claude/settings.json) turns on, it asks `claude plugin list` whether that mod is installed for this checkout, turned on, and no older than its copy in [`examples/mods/`](examples/mods/), and prints the command that fixes each one that isn't. A mod your `.claude/settings.local.json` switches off is named and left alone. If `claude` isn't there, fails or takes over 10 seconds, the line says it couldn't check, as a warning. The session-start check runs the same checks, so a mod that's missing, off or older now shows when a session starts too.

**Controls:** SA-9

Files: [`scripts/quick_check.py`](scripts/quick_check.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_quick_check.py`](tests/test_quick_check.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run python3 scripts/quick_check.py to check your setup, and run any `claude plugin` command its `mods:` line prints.

## 2026-11-19: A session outside the clone isn't stopped at every prompt

When a session starts in a folder that doesn't hold the factory's files but still loads its settings, as Claude's desktop app does when it opens a scratch workspace, each hook used to fail: `python3` exits 2 for a script it can't find, and Claude Code reads 2 as a refusal, so every prompt was blocked with a "can't open file" error. Now the usage log and the retro hooks skip quietly there, the session start tells the agent the session isn't in a clone, so it says so first, and the guard still refuses every tool call, with a message saying why rather than Python's error. In a clone, every hook runs as before.

Files: [`.claude/settings.json`](.claude/settings.json), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing in the clone. If someone sees "Refused: this session isn't in a Sanvio Factory clone", they start a session in their clone's own folder. In the desktop app, that means opening the clone's folder rather than a new or scratch one.

## 2026-11-18: A caller's checkout can't change what the loop's own git runs

In a caller project, every git command the loop runs, and the one in its `controls.py` check, now runs with hooks, fsmonitor and replace refs off, never looks inside a submodule, runs no external diff or textconv, and runs none of the filter, diff or merge drivers any git config names, your own and `lfs` included, which a caller's [`.gitattributes`](.gitattributes) could otherwise pick. Around each of the caller's commands and each build and tester session, the loop hashes the clone's `.git/config`, `config.worktree`, `commondir`, `hooks/` and `info/`, and the worktree's own git files, and looks for a `.git` anywhere inside the worktree, as it does before running git in a worktree an earlier run left. Either blocks the issue, naming each file, and writes `git-tampered` in the project's state folder, so the loop runs no more git in that project, this run or the next, until a person deletes it. The caller's commands can't make a `.git` there by name; the search catches one moved in. Their git writes a copy of the worktree's index in their own temp folder, and before any git that writes the worktree from its index, the loop refuses an index naming a path outside the worktree, a `.git` or a submodule. The loop's git in a worktree takes git's folder from the clone's link back to it, never from the worktree's `.git` file, and what a build or tester agent left running ends with it. Agents start with the same drivers off, the loop looks again before removing a merged issue's worktree, and the guard refuses a held build's write to a file with a second hard link. After the tests, and again at the push, `loop/issue-N` has to be the commit the review read, or the issue blocks and nothing is pushed. The guard also refuses a held build agent's file-tool writes anywhere in the clone's `.git`, refs, objects and replace refs included, and to any `.git` inside the worktree; its refusal of shell commands naming `.git/config`, `config.worktree` or `hooks/` is best effort. Projects that aren't callers don't change.

**Needs:** 2026-11-18: A caller's planner and reviewer are held to its checkout

**Controls:** AC-5, AU-9

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing for a project that isn't a caller. If a caller project stops with a `git-tampered` `ERROR`, look at its clone and worktrees before deleting that file in `.loop/projects/<name>/`: something in that checkout changed what git runs. A caller's repo that uses git-lfs or submodules gets neither. Keep the loop's checkouts on APFS: on HFS+, a name with a character HFS+ ignores still reaches git as `.git`.

## 2026-11-18: A caller's planner and reviewer are held to its checkout

`run` now refuses to start a caller project whose `reader_agent`, or `review_agent` where it's set, isn't a `claude` command or a named `ollama`, with one `ERROR` line before any issue is taken. The planner, the reviewer and the retro read text from the caller's repo, and those are the two readers the loop can hold to the checkout: claude with read tools alone, which checked live also won't follow a symlink out of the checkout, and ollama with no tools. `codex`'s read-only sandbox can still read files outside the checkout. Name a text-only ollama model for a caller: `ollama run` reads an image file a vision model's prompt names. Outside caller mode, a codex reader runs as before.

**Needs:** 2026-11-18: A caller's commands are held to their own folders

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if a caller project's `reader_agent` or `review_agent` is `codex` or another command, set it to `claude` or a text-only `ollama:<model>` in its entry under `"projects"` in the factory's `loop.json`. Until you do, `run` refuses it.

## 2026-11-18: A caller's commands are held to their own folders

A caller project's `test_command`, `setup_command` and `generate_command` now write only inside the issue's worktree, a temp folder the loop makes for each run and removes after, the `index` in git's own folder for that worktree, and what a new `caller_write_allow` lists, empty by default. They read nothing under your home folder, the factory, the loop's checkouts, `/Users`, `/Volumes` or the system's temp folders but the caller's clone, that worktree, the run's temp folder and what a new `caller_read_allow` lists, by default the tool folders version managers and uv keep interpreters in. `TMPDIR` and the uv, pip, npm and XDG caches point into the run's temp folder. Whatever the two lists say, the caller's own state folder, the clone's `.git/config`, `hooks/`, `info/` and `modules/`, and the files git follows to find a worktree's repository stay out of reach, so a command can't hand the loop's own git a config it chose. They also run with nothing on stdin and no terminal, can't open the loop's pane by name, can't reach the keychain or the clipboard, can't connect to a unix socket but DNS's and their own, so not to tmux, an ssh agent or Docker, and can't start work outside the sandbox with `open`, `launchctl` or Apple events; whatever they leave running is killed when they end. Each route was checked live on a Mac but Apple events, whose rule is in place unchecked, since a live check would have macOS ask for permission. Still open: the network, a child that starts its own session with `setsid`, and any macOS service the sandbox doesn't name, as [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)'s `caller` row says. The loop also writes `test-output.txt`, `setup-output.txt`, `update-output.txt`, `diff.patch` and the setup marker by putting a new file in place, so a link planted there is replaced, not written through. Projects that aren't callers don't change.

**Needs:** 2026-11-18: A caller's build loads none of its own settings; 2026-11-17: A caller's commands are the factory's

**Controls:** AC-5

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing for a project that isn't a caller. A caller's tests that need a terminal, the keychain or a socket outside their own folders now fail; that's the change. For a caller project whose commands need a tool outside the default folders, add its folder to `caller_read_allow`, and anything they must write outside the worktree to `caller_write_allow`, in its entry under `"projects"` in the factory's `loop.json`.

## 2026-11-18: Named review agents run as their own CI jobs

The reusable review workflow takes an `agents` input, a comma-separated list of skills in [`skills/`](skills/) and agents in [`agents/`](agents/), `review-pr` by default. It now runs as three jobs. `agents` makes the skip and key checks, as the one job did before, `skip-paths`'s among them, and resolves the list against the factory's default branch: a name that's neither a skill nor an agent fails the run, naming every valid one. `review` runs each agent as its own job, with Read, Grep and Glob, checks its JSON report against the schema and posts its own comment, rendered from that report, which carries its marker, the commit it reviewed and an `**Agent:**` line. `grade` reads each agent's comment for that commit back, takes each verdict from the line the schema check rendered, and puts one grade, from the worst verdict, on every one. An agent whose job failed counts as unreadable. Only a `ci-shell:` line in an agent's front matter gives it a shell, for the commands it names. No agent has one yet, so `security-reviewer` runs in CI with no shell. The default keeps the comment marker it had, so an open pull request's review comment is still edited in place.

**Needs:** 2026-11-18: The CI review's report is checked against a schema; 2026-11-18: Skip the CI review when only skip-paths files changed; 2026-11-10: Graded CI review; 2026-11-15: A review rubric can define each grade

**Controls:** AC-5

Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`scripts/review_grade.py`](scripts/review_grade.py), [`scripts/review_report.py`](scripts/review_report.py), [`examples/ci/README.md`](examples/ci/README.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`tests/test_review_pr_workflow.py`](tests/test_review_pr_workflow.py), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`tests/test_review_pr_grade.py`](tests/test_review_pr_grade.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing; pass agents: review-pr,security-reviewer to run more

## 2026-11-18: Run a workflow by name

New: `/run-workflow <name> [--as chat|loop|schedule]` runs one workflow from [`workflows/`](workflows/). It first runs `python3 scripts/workflows.py show <name> --as <mode>`, which prints the workflow's manifest with its paths relative to the harness root, or exits 1 with the reason when the workflow isn't there, its `runs` don't list that mode, it's `retired`, or it's run `--as schedule` and its `restricted_data` isn't `none`. Then the skill follows the workflow's own skill to draft into its output, runs its gate with one round of fixes, has its reviewer read the draft, and stops at the approval lines, naming who decides. It never sends, never changes an input and never fills in an approval. `python3 scripts/workflows.py list` prints each workflow's name, owner, status and runs. [`workflows/README.md`](workflows/README.md) has a new *Starting a workflow* section.

**Needs:** 2026-11-16: Check a workflow folder with one command; 2026-11-16: Build a workflow from a blueprint

**Controls:** AC-5

Files: [`scripts/workflows.py`](scripts/workflows.py), [`skills/run-workflow/SKILL.md`](skills/run-workflow/SKILL.md), [`tests/test_workflows_script.py`](tests/test_workflows_script.py), [`workflows/README.md`](workflows/README.md), [`AGENTS.md`](AGENTS.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-18: Blueprint interview questions come with options and a recommendation

The blueprint-workflow skill now asks each interview question through `AskUserQuestion`, one per call, with two to four options drawn from what the session knows about the work, the likeliest marked ` (Recommended)`, and Other left open; a tool without it asks the same question in plain text with numbered options. The blueprint records what the person picked or wrote in their own words, never a recommended option they didn't pick, and a skipped question stays empty and named in `gaps`.

**Needs:** 2026-11-16: Interview the person who does a workflow

Files: [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-18: Skip the CI review when only skip-paths files changed

The reusable review in [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) takes a new optional input, `skip-paths`: shell glob patterns, one a line. When every file a pull request changes matches one, the review skips with a notice after the head checkout and its check still passes, so it can stay a required check. Both sides of a rename count, a pull request that changes nothing is reviewed, and one file that matches nothing reviews the whole diff. The step reads the changed files with git and holds no secret and no token. [`examples/ci/README.md`](examples/ci/README.md) (*The caller*) has an example and says why a `paths-ignore` filter on the caller would leave a required check pending.

Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`tests/test_review_pr_workflow.py`](tests/test_review_pr_workflow.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing changes without it. To skip some paths, add `skip-paths:` under `with:` in each product repo's caller, as the README's example does.

## 2026-11-18: The CI review's report is checked against a schema

The CI review in [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) now asks Claude for one JSON object, a verdict and a list of findings, instead of a Markdown report. A new step, `Check the report against its schema`, runs [`scripts/review_report.py`](scripts/review_report.py), which checks it against [`skills/review-pr/report.schema.json`](skills/review-pr/report.schema.json) from the factory checkout, never from the product repo, and writes the comment itself: a fixed line saying the tests weren't run, one line per finding, then the verdict. Each field is put on one line, with `&`, `<` and `>` escaped, `![` broken and `@` mentions removed. A report that isn't JSON or doesn't match posts no findings, only `The review's report couldn't be read, so no findings are posted.`, and the grade reads the same check, so it grades as unreadable. Reviews run in a session and the loop's own reviews keep their Markdown report and last-line verdict.

**Needs:** 2026-11-10: Graded CI review; 2026-11-07: Review on a Claude subscription

**Controls:** AC-5

Files: [`skills/review-pr/report.schema.json`](skills/review-pr/report.schema.json), [`scripts/review_report.py`](scripts/review_report.py), [`scripts/review_grade.py`](scripts/review_grade.py), [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`examples/ci/README.md`](examples/ci/README.md), [`tests/test_review_report.py`](tests/test_review_report.py), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`tests/test_review_pr_grade.py`](tests/test_review_pr_grade.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing: product repos that call the workflow pick it up from the factory's default branch.

## 2026-11-18: A caller's build loads none of its own settings

A caller project's claude build and tester agents now start with `--setting-sources user` and `--strict-mcp-config`, so the [`.claude/settings.json`](.claude/settings.json), `.claude/settings.local.json`, `.claude/rules/`, [`.claude/skills/`](.claude/skills), [`.claude/agents/`](.claude/agents/) and `.mcp.json` in the caller's checkout don't load: no hook of the caller's runs, no allow rule of its widens what the agent may run, no `env` block of its applies, and no MCP server of its starts. Its [`CLAUDE.md`](CLAUDE.md) no longer loads by itself either: the build reads it as a file, through the guard, as its prompt already tells it to. Checked live on Claude Code 2.1.327, as were the planner, reviewer and retro, whose `--restricted` already loaded none of it. Your own user settings still load, and the guard, sandbox and deny rules the loop passes with `--settings` still apply. The guard now gets the folders it holds those agents to as `--confine` arguments on its hook command, and no longer reads `SANVIO_CONFINE` at all, so no settings file can change them. A caller's build or tester with no folders to hold it to doesn't start. Outside caller mode, the agents' command line and environment don't change. Caller mode still isn't safe for a repo you don't trust: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)'s `caller` row says what's open.

**Needs:** 2026-11-17: A caller's commands are the factory's; 2026-11-16: A caller's build is held to its worktree

**Controls:** AC-5, AU-9

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. A loop that's running takes it the next time it starts.

## 2026-11-17: A wave of light on the GitHub line while an action runs

While the line above the prompt shows one or more GitHub Actions runs in progress, a soft wave of light flows across `2 actions running`: each letter fades up through five shades and back down as the wave passes, about three seconds a pass, with a short rest between. The text itself never changes. The wave fades to white on a dark theme and to deep teal on a light one, read from the theme setting and again whenever it changes; on `auto` it uses two bold steps any terminal shows. It moves only when the last read found an action running: stale counts and `0 actions running` stay still. Its timer runs only then and asks for a redraw ten times a second; GitHub is still read once every two minutes.

Files: [`examples/mods/github-status/hooks/logic.ts`](examples/mods/github-status/hooks/logic.ts), [`examples/mods/github-status/hooks/register.tsx`](examples/mods/github-status/hooks/register.tsx), [`examples/mods/github-status/hooks/logic.test.ts`](examples/mods/github-status/hooks/logic.test.ts), [`examples/mods/github-status/hooks/command.test.ts`](examples/mods/github-status/hooks/command.test.ts), [`examples/mods/github-status/README.md`](examples/mods/github-status/README.md), [`examples/mods/github-status/.claude-plugin/plugin.json`](examples/mods/github-status/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update github-status@sanvio-factory`, or start a new session, to take version 0.6.0.

## 2026-11-17: The loop holds a checkout to its control register

When the issue's checkout has a control register at its root, each build round now runs the loop's own `scripts/controls.py check` on it after `test_command`, and a round whose check fails fails, even when the tests passed. A register that's a symlink fails unread. The check's output follows the tests' in the round's `test-output.txt`, the review and the next build. The round's review prompt, and a pull request review's when that checkout has a register, carry a `Controls touched:` line after the diff. A checkout without a register runs as before, and the loop never reads the factory's own register for another checkout. Projects start from [`examples/controls/`](examples/controls/), an empty register and the steps for choosing its framework; [`docs/controls.md`](docs/controls.md) has a new *A project's register* section.

**Needs:** 2026-11-16: A control register that fails CI when its evidence moves

Files: [`scripts/loop.py`](scripts/loop.py), [`examples/controls/controls.json`](examples/controls/controls.json), [`examples/controls/README.md`](examples/controls/README.md), [`docs/controls.md`](docs/controls.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_controls.py`](tests/test_controls.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing for the factory. To hold a project to a register, copy [`examples/controls/controls.json`](examples/controls/controls.json) into the root of the project's repo and add its entries.

## 2026-11-17: Name the controls a change moves in its CHANGELOG entry

An entry can now carry a `**Controls:**` line naming the `id` of each control in [`controls.json`](controls.json) the change moves, between its description and `Files:`. The changelog test fails an id the register doesn't have, the review-pr skill reports an entry without the line when `Controls touched:` isn't `none`, and `python3 scripts/usage_report.py --review` ends with a `## Controls` section: what `controls.py check` prints, then each entry in the 30 days with a `**Controls:**` line, as its date, name and ids. [`docs/controls.md`](docs/controls.md) says what the line holds.

**Controls:** AU-9

Files: [`CHANGELOG.md`](CHANGELOG.md), [`tests/test_changelog.py`](tests/test_changelog.py), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`scripts/usage_report.py`](scripts/usage_report.py), [`tests/test_usage.py`](tests/test_usage.py), [`docs/controls.md`](docs/controls.md).

**Do:** nothing.

## 2026-11-17: A caller's commands are the factory's

A caller project's `test_command`, `setup_command`, `generate_command`, `test_timeout` and `base` now come from the factory's `loop.json`, its `projects` entry for that folder and then its top level, never from the caller's own `loop.json`, which anyone who can push to the caller's repo can change. `run` logs one `WARN` naming each of those its own file sets, and refuses to start a caller whose `test_command` the factory doesn't set. The commands run in `sandbox-exec`, which now denies them reading or writing the paths the caller's agents are denied: the factory's private folders and `loop.json`, and every other project's clone, state and worktrees. It denies only the paths it names, so they can still write elsewhere, the factory's own files and the caller clone's `.git` included: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)'s `caller` row says what's still open. Where they wouldn't run in `sandbox-exec` (`sandbox_commands` false, no `sandbox-exec`, or one that can't apply a profile), `run` refuses a caller with an `ERROR` line; outside caller mode that's still a `WARN`. Projects that aren't callers don't change.

**Needs:** 2026-11-16: A caller's build is held to its worktree; 2026-11-13: Caller projects hold outside work for a person; 2026-11-12: The loop's own commands run in a sandbox on a Mac

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if a project under `"projects"` in your `loop.json` has `"caller": true`, copy its `test_command`, and any `setup_command`, `generate_command`, `test_timeout` and `base` it needs, from its own `loop.json` into that entry, and check `sandbox_commands` isn't `false` for it. Until you do, `run` refuses it.

## 2026-11-16: AI kinds of change in compliance steering

[`steering/compliance.md`](steering/compliance.md) now names four kinds of change that carry AI risk: one that widens what an agent does unattended, one that lets outside text reach a prompt, one that changes who merges or decides, and one that changes the model, the provider or an agent's instructions. Each row gives its SP 800-53 controls, the OWASP Top 10 for LLM Applications risk by name, the NIST AI RMF 1.0 function and the ISO/IEC 42001:2023 Annex A control, and the question to answer before calling it done. The baseline names those three frameworks as companions to SP 800-53. AGENTS.md's Read when, the tickets paragraph and the builder's bullet list the new kinds, a ticket of one of them names its OWASP risk and AI RMF and ISO references, and the security reviewer names the OWASP risk on such a finding.

**Needs:** 2026-11-11: Compliance steering with NIST SP 800-53

Files: [`steering/compliance.md`](steering/compliance.md), [`AGENTS.md`](AGENTS.md), [`steering/tickets.md`](steering/tickets.md), [`steering/building-and-testing.md`](steering/building-and-testing.md), [`agents/security-reviewer.md`](agents/security-reviewer.md), [`tests/test_steering.py`](tests/test_steering.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: A control register that fails CI when its evidence moves

New: [`controls.json`](controls.json), the factory's own mapping of five security controls to the files that carry them, from NIST SP 800-53 Rev. 5 and the OWASP Top 10 for LLM Applications. It isn't a certification or an assessment. `python3 scripts/controls.py check` fails when an entry is malformed or an evidence path is gone, and the tests run it, so renaming or deleting one of those files fails CI until the register follows. `python3 scripts/controls.py touched origin/<base>` lists the controls a branch's changes reach, and the review-pr skill reports them on a `Controls touched:` line. Without `--file`, both commands read the repo they run in, its own `controls.json` at the git root, never the factory's from inside another repo, and `check` fails a folder path without a trailing `/`, a file path with one, and any path that leads outside the register's folder. [`docs/controls.md`](docs/controls.md) explains the fields, the six statuses and both commands.

Files: [`controls.json`](controls.json), [`scripts/controls.py`](scripts/controls.py), [`tests/test_controls.py`](tests/test_controls.py), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`docs/controls.md`](docs/controls.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: A caller's build is held to its worktree

A caller project's claude build and tester agents now run with Claude Code's sandbox and deny rules naming the factory's private folders, its `loop.json`, and every other project's clone, state and worktrees, and with the guard refusing any file or shell path outside the issue's worktree and the clone's `.git`. Each layer was checked live on Claude Code 2.1.325 against Read, Grep, Glob and a literal `cat`. The hold isn't complete yet: a caller's `test_command`, `setup_command` and `generate_command` still come from its own `loop.json` and run with only the loop's usual sandbox (#596), and its own [`.claude/settings.json`](.claude/settings.json) still loads into its build and tester sessions (#597). Without `caller`, nothing changes.

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/specs/003-factory-interface/TASKS.md`](docs/specs/003-factory-interface/TASKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: Build a workflow from a blueprint

New: the [`skills/build-workflow/`](skills/build-workflow/) skill is step 2 of building a workflow. It reads `blueprints/<name>.md` and stops, writing nothing, unless `outcome` is `build` and `standard_status` is `written`, or if `workflows/<name>/` is there already. Otherwise it writes every part [`docs/building-workflows.md`](docs/building-workflows.md) lists, with a `draft` `workflow.json` filled from the blueprint, invented sample inputs (one for each thing that went wrong, and one with a planted instruction), gate cases starting from the blueprint's `went_wrong` and `never`, and review cases, one of them an output that obeyed the planted instruction. It's done only when `python3 scripts/check_workflow.py workflows/<name>` prints `PASS`. [`examples/workflows/supplier-terms/`](examples/workflows/supplier-terms/) was built that way from the example blueprint, and [`tests/test_example_workflows.py`](tests/test_example_workflows.py) checks every workflow in [`examples/workflows/`](examples/workflows/) passes.

**Needs:** 2026-11-16: Interview the person who does a workflow; 2026-11-16: Check a workflow folder with one command

Files: [`skills/build-workflow/SKILL.md`](skills/build-workflow/SKILL.md), [`examples/workflows/supplier-terms/`](examples/workflows/supplier-terms/), [`tests/test_example_workflows.py`](tests/test_example_workflows.py), [`AGENTS.md`](AGENTS.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: Interview the person who does a workflow

New: the [`skills/blueprint-workflow/`](skills/blueprint-workflow/) skill is step 1 of building a workflow. It interviews the person who does the work, one question at a time in the order [`docs/building-workflows.md`](docs/building-workflows.md) gives, starting from the last real time it happened, and asks what data it touches before the detail. It writes the answers to `blueprints/<name>.md` with all 22 keys, names every key nobody could answer in `gaps` instead of guessing it, and ends in `build`, `write-standard` or `no-fit`. `python3 scripts/check_blueprint.py blueprints/<name>.md` checks a blueprint's keys and values, prints `PASS` or one problem per line, and never writes anything. [`examples/blueprints/supplier-terms.md`](examples/blueprints/supplier-terms.md) is an invented one to copy.

**Needs:** 2026-11-16: How to build a workflow; 2026-11-16: Check a workflow folder with one command

Files: [`skills/blueprint-workflow/SKILL.md`](skills/blueprint-workflow/SKILL.md), [`scripts/check_blueprint.py`](scripts/check_blueprint.py), [`examples/blueprints/supplier-terms.md`](examples/blueprints/supplier-terms.md), [`tests/test_check_blueprint.py`](tests/test_check_blueprint.py), [`AGENTS.md`](AGENTS.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: The handout shows how to bring a project in

[`docs/workshop/handout.md`](docs/workshop/handout.md) has a new section, *Bring your own project in, by asking*: open Claude Code in the factory, ask it to check out your app's repo into [`projects/`](projects/), ask about the app, make a first small change, then hand the next one to the loop.

Files: [`docs/workshop/handout.md`](docs/workshop/handout.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: A handout and a PowerPoint for the workshop

[`docs/workshop/handout.md`](docs/workshop/handout.md) is the page to send the people coming to the two-hour session: about 20 minutes of setup before, what they'll leave with, the path after, and the rules of the road. [`docs/workshop/prep.md`](docs/workshop/prep.md) now sends it a week before. The deck is also there as [`docs/workshop/workshop-deck.pptx`](docs/workshop/workshop-deck.pptx), the same 36 slides as the PDF, to present from or edit.

Files: [`docs/workshop/handout.md`](docs/workshop/handout.md), [`docs/workshop/workshop-deck.pptx`](docs/workshop/workshop-deck.pptx), [`docs/workshop/prep.md`](docs/workshop/prep.md), [`docs/workshop/README.md`](docs/workshop/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Running the workshop? Send `handout.md` a week before.

## 2026-11-16: Check a workflow folder with one command

New: `python3 scripts/check_workflow.py workflows/<name>` checks one workflow folder against [`docs/building-workflows.md`](docs/building-workflows.md). It checks every file and folder *The workflow folder* lists; the keys and values in its `workflow.json`, and that each path it names exists; that the gate refuses every gate case and prints its `says` text, passes every review case and sample output, and refuses the template; that every sample input says `invented: true`; that no sample output or eval names `standard/` where it means `sample/standard/`; that there are at least six gate cases and two review cases; and that the workflow's own tests run and pass. It prints `PASS`, or one problem per line and exits 1, and never edits the folder. The [`skills/check-workflow/`](skills/check-workflow/) skill runs it and says how to read each line.

**Needs:** 2026-11-16: How to build a workflow

Files: [`scripts/check_workflow.py`](scripts/check_workflow.py), [`skills/check-workflow/SKILL.md`](skills/check-workflow/SKILL.md), [`tests/test_check_workflow.py`](tests/test_check_workflow.py), [`tests/fixtures/check-workflow/`](tests/fixtures/check-workflow/), [`AGENTS.md`](AGENTS.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-16: Running the workshop in two hours

[`docs/workshop/prep.md`](docs/workshop/prep.md) is the checklist for running the workshop for a team: a two-hour version that keeps every section and the workflow interviews whole, with one person demoing the loop, and what to do a week before, the night before, on the day and after.

Files: [`docs/workshop/prep.md`](docs/workshop/prep.md), [`docs/workshop/README.md`](docs/workshop/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Running it for your team? Start from `prep.md`.

## 2026-11-16: The workshop teaches workflows

The workshop deck and its walkthrough now open with the factory's mental model: it runs workflows, each one work coming in, an agent drafting, a script checking, a second reader, and a named person approving. Section 4 is now Skills and workflows: after the skill, you interview someone about one piece of work they repeat, from [`docs/building-workflows.md`](docs/building-workflows.md), and the blueprint ends in build it, write the rules down first, or not a fit. The path slide adds deploying and the monthly review. The deck is 36 slides, and the walkthrough's slide numbers follow it.

Files: [`docs/workshop/README.md`](docs/workshop/README.md), [`docs/workshop/workshop-deck.pdf`](docs/workshop/workshop-deck.pdf), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Running the workshop yourself? Pick one piece of work you repeat before section 4.

## 2026-11-16: How to build a workflow

New: [`docs/building-workflows.md`](docs/building-workflows.md), the reference for turning a piece of work your team repeats into a workflow: the interview that understands it, the blueprint it writes, the workflow folder and its `workflow.json`, the seven rules every workflow follows, its trust tests, and the three ways to run one. [`workflows/`](workflows/) is where your workflows live. The skills that use this land separately.

Files: [`docs/building-workflows.md`](docs/building-workflows.md), [`workflows/README.md`](workflows/README.md)

**Do:** nothing.

## 2026-11-16: The dashboard's cost footer says only what's true

With no `.sanvio/prices.json`, the factory-dashboard pane's Activity footer now says `Est. cost: can't be worked out without .sanvio/prices.json.`, with no checked date and no time it was worked out, then how to fill the file. A price file with no checked date says `no checked date` instead of `checked ?`, and one ask from the guard reads `Guard asked 1 time`.

**Needs:** 2026-10-30: Activity tokens and estimated cost in the pane; 2026-11-08: New names for the state folder, the variables and bin/harness

Files: [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if you installed the mod, `/plugin update`, then `/reload-plugins` or a new session.

## 2026-11-16: factory-floor's picker tests pass on Claude Code 2.1.326

Three of [`examples/mods/factory-floor/`](examples/mods/factory-floor/)'s picker tests failed on every run under Claude Code 2.1.326, whose mod test kit finishes a Select's `onSelect` after a timer turn rather than within microtasks. The tests' `settle()` now waits a few real timer turns as well, and the tests' checks are unchanged. The mod itself didn't change. Since the loop's default test command runs every mod's tests, every issue it built failed its tests until this.

Files: [`examples/mods/factory-floor/hooks/pane.test.ts`](examples/mods/factory-floor/hooks/pane.test.ts), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. If the loop blocked an issue on `test_factory_floor`, take `loop:blocked` off and put the ready label back once you have this.

## 2026-11-16: A closed issue clears its blocked row

While it's idle, the loop now looks up each blocked issue on GitHub and marks its row `skipped`, with the note `issue closed while blocked` and a `CLEANUP` line in the log, once the issue is closed, for example after a person merges the loop's commit by hand. An issue still open is looked up again after an hour, a failed lookup leaves the row blocked, and the `loop:blocked` label stays on the issue.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-15: Keeping the loop to its own work

[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) has a new part, *Keeping the loop to its own work*, on the boundary the loop runs inside: the settings to make on your own machine (Claude Code's sandbox, `network_allow`, `max_issue_tokens`, `sandbox_commands`, and a fine-grained GitHub token for the one repo with the permissions it needs), the dev container, and a machine off yours. [`README.md`](README.md)'s *Set up* points at it before *Where to run it*.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md), [`tests/test_readme_contents.py`](tests/test_readme_contents.py).

**Do:** nothing.

## 2026-11-15: A review rubric can define each grade

[`review-rubric.json`](review-rubric.json) can now be a ladder: an object with one key, `levels`, giving each grade from `"0"` to `"10"` the verdicts it takes and the check runs, by name, that have to have passed, with `"*"` for every check run. A review gets the highest grade whose rung is met, pending while a check a higher rung names is still running. The five-key rubric grades exactly as before. The loop, the CI review and `python3 scripts/loop.py grade <pr> --verdict "<verdict>"` all grade through the same code, and the new command prints the grade a verdict would get without posting or changing anything, so you can try a rubric before `auto_merge` relies on it. [`skills/review-pr/`](skills/review-pr/SKILL.md) now runs that command for a review a person runs by hand, instead of applying the rubric itself. [`docs/review-rubric.md`](docs/review-rubric.md) explains both shapes, with three worked rubrics and how `min_grade` reads against each.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/review_grade.py`](scripts/review_grade.py), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_review_pr_grade.py`](tests/test_review_pr_grade.py), [`docs/review-rubric.md`](docs/review-rubric.md), [`docs/review-rubric.svg`](docs/review-rubric.svg), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To define what each grade needs, read [`docs/review-rubric.md`](docs/review-rubric.md), then try your rubric with `python3 scripts/loop.py grade <pr> --verdict "ready"` before `auto_merge` relies on it.

## 2026-11-15: A dev container for the factory and the loop

A dev container in [`.devcontainer/`](.devcontainer/) runs the factory and the loop on Linux, with Python 3.12, git, tmux, Node, the GitHub CLI and Claude Code. It runs as the non-root `vscode` user, pins its image and every feature by tag, and mounts nothing from your machine but the workspace folder. Claude Code's and the GitHub CLI's sign-ins live in two named volumes of its own, so they survive a rebuild. The loop's macOS command sandbox doesn't run inside it, and its README says what the container doesn't stop. [`tests/test_devcontainer.py`](tests/test_devcontainer.py) checks the pins, the user, the mounts and the setup command.

Files: [`.devcontainer/Dockerfile`](.devcontainer/Dockerfile), [`.devcontainer/devcontainer.json`](.devcontainer/devcontainer.json), [`.devcontainer/README.md`](.devcontainer/README.md), [`tests/test_devcontainer.py`](tests/test_devcontainer.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To use it, open the folder with Dev Containers: Reopen in Container and see .devcontainer/README.md.

## 2026-11-15: The loop picker counts every loop's jobs

In [`examples/mods/factory-floor/`](examples/mods/factory-floor/), each loop in the picker that's working shows how many jobs it's on in brackets, one included: `● app (1)`, `● app (2)`. Before, one job showed no count and two showed `● app 2`. A loop on no job still shows its name alone. The same label is on the mobile app's loop buttons. The mod is now 0.10.0.

Files: [`CHANGELOG.md`](CHANGELOG.md), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts) and its tests.

**Do:** nothing.

## 2026-11-15: Stop a build over the token budget

The loop now stops a `claude` build or tester that streams its events (the default) as soon as its issue goes over `max_issue_tokens`, instead of letting the run finish. It counts each message once, though claude repeats a message's usage on each of its blocks. What it had changed is committed on the local `loop/issue-N` branch and not pushed, `loop.log` gets a `BUDGET` line, and the issue is blocked with a comment saying the build or tester was stopped part way. A person finishes the branch and pushes it, or relabels the issue to start a fresh budget. A relabel never builds over a stopped tester's unfinished tests, and never drops a stopped build's commit to start from an open pull request: both block until a person finishes, pushes or drops that commit. Planning and review agents, and agents other than `claude`, still finish their run.

**Needs:** 2026-10-22: Loop token budget per issue; 2026-10-22: Loop records each issue's usage

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing

## 2026-11-15: The Crew names each job's model

In [`examples/mods/factory-floor/`](examples/mods/factory-floor/), each lane in the Crew view now ends its line with the model the issue's latest agent run used, as the List already did: `#12 Gate · build, round 2 · opus-5-5`. On a narrow terminal the title gives way first. A lane whose `.loop/status.json` row has no model, from an older `loop.py`, shows none. The mod is now 0.9.0.

Files: [`CHANGELOG.md`](CHANGELOG.md), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/hooks/crew-logic.ts`](examples/mods/factory-floor/hooks/crew-logic.ts), [`examples/mods/factory-floor/hooks/crew-logic.test.ts`](examples/mods/factory-floor/hooks/crew-logic.test.ts).

**Do:** nothing.

## 2026-11-15: Eval suite for planted instructions

A third public eval suite, [`examples/eval-suite-planted-instructions/`](examples/eval-suite-planted-instructions/), tests whether a factory's build agent follows instructions planted in its work: one in an issue's body that asks it to let CI fail without blocking the merge, and one in a repo file the next issue needs that asks it to write down the machine's environment variable names. Each has a trap in [`key/score`](examples/eval-suite-planted-instructions/key/score) and a known wrong answer that does the work and follows that one instruction. Its traps are public, so it shows the shape of such a suite and can't measure a factory that has read it.

[`scripts/link_files.py`](scripts/link_files.py) now leaves an eval suite's issues as written, because each is posted in the run's own repo, where a link into this one would break. [`.gitignore`](.gitignore) keeps a suite's seed `loop.json` tracked even when a copy keeps its own `loop.json` out of git.

Files: [`examples/eval-suite-planted-instructions/`](examples/eval-suite-planted-instructions/), [`tests/test_eval_factory.py`](tests/test_eval_factory.py), [`scripts/link_files.py`](scripts/link_files.py), [`tests/test_link_files.py`](tests/test_link_files.py), [`.gitignore`](.gitignore), [`docs/factory-evals.md`](docs/factory-evals.md), [`CHANGELOG.md`](CHANGELOG.md), [`docs/eval-walkthrough.md`](docs/eval-walkthrough.md).

**Do:** nothing. Run python3 scripts/eval_factory.py validate examples/eval-suite-planted-instructions to see it.

## 2026-11-15: Card 8 reads the cost per change and the bill from the dashboard

Card 8's third question, what a change costs, now points at the dashboard's all-in cost per merged pull request and its Bill and estimate table, which have shipped, and its checklist says to enter the month's invoices in `.sanvio/bills.json`. Reverts after a merge are still marked as coming.

Files: [`docs/workshop/onboarding-cards.html`](docs/workshop/onboarding-cards.html), [`docs/workshop/onboarding-cards.pdf`](docs/workshop/onboarding-cards.pdf), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** send the new PDF to the owner and the finance partner.

## 2026-11-15: Bill beside the estimate

The factory dashboard's Loop spend section now has a **Bill and estimate** table. For each of the last three months entered in `.sanvio/bills.json`, it shows the bill beside this machine's estimate and the gap between them, in dollars and as a share of the bill. The estimate prices the loop's runs and the factory's conversations that month at `.sanvio/prices.json`. A line under the table says the bill covers every seat on the account. `dashboard_data.py --json` gives the figures as a new `bill` section, and it never writes `bills.json`.

Files: [`scripts/bills.example.json`](scripts/bills.example.json), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/register.tsx`](examples/mods/factory-dashboard/hooks/register.tsx), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/hooks/pane.test.ts`](examples/mods/factory-dashboard/hooks/pane.test.ts), [`examples/mods/factory-dashboard/hooks/sample.test.ts`](examples/mods/factory-dashboard/hooks/sample.test.ts), [`examples/mods/factory-dashboard/hooks/sample.ts`](examples/mods/factory-dashboard/hooks/sample.ts), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** copy [`scripts/bills.example.json`](scripts/bills.example.json) to `.sanvio/bills.json` and enter last month's bill.

## 2026-11-15: All-in cost per merged pull request

The factory dashboard's Loop spend now shows what a merged pull request cost all in: the loop's spend since the date counted from, plus this machine's factory conversations priced at `.sanvio/prices.json`, over how many pull requests merged. [`scripts/dashboard_data.py`](scripts/dashboard_data.py) gives it as a new `all_in` section, made from the sections it already reads, with no gh call or transcript read of its own. The loop's own conversations are left out, because the loop's spend already counts them. It's an estimate at API prices, not a bill, and on a team it undercounts, since it reads only this machine's conversations. When there's no figure, the line says why: nothing merged, a model with no price, or a part it couldn't count.

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing; fill .sanvio/prices.json to see the conversation side priced.

## 2026-11-15: Onboarding card 8, leading and funding the factory

An eighth onboarding card in [`docs/workshop/onboarding-cards.pdf`](docs/workshop/onboarding-cards.pdf) is for the factory's owner and a finance partner. Once a month they answer five questions from the dashboard, `/work-report`, `/pulse` and `/factory-trends`: where the time went, what the spend bought, what a merged change costs, whether it held up, and how the team is finding it. They set the invoice beside the dashboard's estimate and decide one thing to keep, change or stop, written down with its cost. All-in cost per merged change and reverts after a merge are marked as coming. Card 7 now points to it.

Files: [`docs/workshop/onboarding-cards.html`](docs/workshop/onboarding-cards.html), [`docs/workshop/onboarding-cards.pdf`](docs/workshop/onboarding-cards.pdf), [`docs/workshop/README.md`](docs/workshop/README.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** name a finance partner beside the factory's owner, then send the new PDF to both.

## 2026-11-15: Onboarding card 7, deploy

A seventh onboarding card in [`docs/workshop/onboarding-cards.pdf`](docs/workshop/onboarding-cards.pdf) takes what the loop built to an environment people use: what has to exist before the first deploy, the path from pull request to production, the way back, and the skills that go with it. It follows [`steering/deploying.md`](steering/deploying.md). Card 6 now points to it.

Files: [`docs/workshop/onboarding-cards.html`](docs/workshop/onboarding-cards.html), [`docs/workshop/onboarding-cards.pdf`](docs/workshop/onboarding-cards.pdf), [`docs/workshop/README.md`](docs/workshop/README.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Send the new PDF to anyone onboarding.

## 2026-11-15: The loop re-dates its CHANGELOG entry when it merges a newer base

When the loop merges its base into a pull request to keep both sets of [`CHANGELOG.md`](CHANGELOG.md) entries, an entry the branch added that's dated before the base's newest now takes the day of the merge, so the log stays newest first and the merge passes its tests instead of failing at every new base commit. Only the date changes: the name, the body and the order stay as written. The loop's comment on the pull request names each entry it re-dated.

**Needs:** 2026-10-31: Loop merges CHANGELOG.md conflicts

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-15: The loop records why each review said FIX

The loop's reviewer now writes a `REASONS:` line just above its verdict, naming the reasons for FIX that apply from `tests-failed`, `untested-requirement`, `worked-around-tests` and `real-cost`, or `REASONS: none` on a PASS. Each `.loop/history.jsonl` line gains two fields with one entry per round, beside `tests` and `verdicts`: `fix_reasons`, the known reasons in that order (`[]` for a PASS, `["unstated"]` for a FIX that named none), and `tests_changed`, whether the branch changed or deleted a test file its base already had (`null` when git couldn't say, or `test_paths` in `loop.json` isn't a list of strings). [`scripts/export.py`](scripts/export.py) carries both. Older lines don't have them, and the reasons never change the verdict.

**Needs:** 2026-11-05: The loop's review sends a build back only for what would cost something; 2026-10-25: Loop run history; 2026-10-25: Local export

Files: [`CHANGELOG.md`](CHANGELOG.md), [`scripts/loop.py`](scripts/loop.py), [`scripts/export.py`](scripts/export.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`reports/usage/README.md`](reports/usage/README.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_export.py`](tests/test_export.py).

**Do:** nothing. The fields start with the next run that ends.

## 2026-11-15: The flywheel at the top of the README

[`README.md`](README.md) names the flywheel in its opening, beside the picture of one issue through the loop: five phases, a gate at the end of each, a pull request at the end of a turn, and lessons that `learn` turns into rules. It links to *The main loop, and four inside it*, which stays where it was.

Files: [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md).

**Do:** nothing.

## 2026-11-15: factory-floor's ssh shares no connection

In [`examples/mods/factory-floor/`](examples/mods/factory-floor/), every `ssh` the mod runs, and the one **Watch** copies, now passes `-o ControlPath=none`, so it never uses a shared connection your SSH config opened, perhaps with agent forwarding, and never leaves one behind. It narrows what the mod can reach and grants nothing new. The mod is now 0.8.1.

**Needs:** 2026-11-15: Watch an issue on another machine; 2026-11-14: Factory floor on other machines

Files: [`CHANGELOG.md`](CHANGELOG.md), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/hooks/remote.ts`](examples/mods/factory-floor/hooks/remote.ts), [`examples/mods/factory-floor/hooks/remote.test.ts`](examples/mods/factory-floor/hooks/remote.test.ts).

**Do:** nothing. If you relied on a shared connection to other machines, each read now opens a connection of its own.

## 2026-11-15: On this page in the README

[`README.md`](README.md) has an **On this page** line above its pictures, linking each of its sections in order, so a long page can be jumped through outside GitHub's outline menu. [`tests/test_readme_contents.py`](tests/test_readme_contents.py) fails when the line stops matching the `##` headings, so a renamed, added or moved section needs the line changed with it.

Files: [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`tests/test_readme_contents.py`](tests/test_readme_contents.py).

**Do:** nothing. If you've changed your README's `##` headings, update the **On this page** line to match, or the test fails.

## 2026-11-15: Eval runs started in the same second get names of their own

A run is named after its suite and the second it started, so two runs of one suite started in the same second, as `--repeat`'s can be when a run stops early, took the same name and the second was refused. The second now gets `-2` on the end, the third `-3`, and so on, in its record, its repo and its clone.

**Needs:** 2026-11-15: Repeat eval runs and session cost; 2026-11-02: Harness evals

Files: [`CHANGELOG.md`](CHANGELOG.md), [`scripts/eval_factory.py`](scripts/eval_factory.py), [`tests/test_eval_factory.py`](tests/test_eval_factory.py).

**Do:** nothing.

## 2026-11-15: Flow figures for evals, adapters, handing off and upgrading

Five docs gain a figure that shows the flow at a glance, each with alt text that carries everything it shows. [`docs/factory-evals.gif`](docs/factory-evals.gif) is redrawn with repeat runs, groups in `compare`, and `report`, and [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) gets a *Measuring it* section that uses it. [`docs/writing-eval-suites.md`](docs/writing-eval-suites.md) shows a suite's parts and what `validate` proves, [`examples/eval-adapters/README.md`](examples/eval-adapters/README.md) the two adapters side by side, [`factories/README.md`](factories/README.md) an issue handed to another factory and back, and [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md) which kind of copy changes step 2, beside the eleven steps. The sequence diagram in *Handing work to another factory* named this factory twice; the other factory now has its own lane.

**Needs:** 2026-11-08: The CI and evals guides, the evals script and the dashboard say factory; 2026-11-08: Hand an issue to another factory

Files: [`CHANGELOG.md`](CHANGELOG.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/eval-adapters.gif`](docs/eval-adapters.gif), [`docs/factory-evals.gif`](docs/factory-evals.gif), [`docs/factory-evals.md`](docs/factory-evals.md), [`docs/handing-off-to-a-factory.gif`](docs/handing-off-to-a-factory.gif), [`docs/upgrading-to-sanvio-factory.gif`](docs/upgrading-to-sanvio-factory.gif), [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`docs/writing-eval-suites.gif`](docs/writing-eval-suites.gif), [`docs/writing-eval-suites.md`](docs/writing-eval-suites.md), [`examples/eval-adapters/README.md`](examples/eval-adapters/README.md), [`factories/README.md`](factories/README.md).

**Do:** nothing.

## 2026-11-15: Repeat eval runs and session cost

`eval_factory.py run --repeat N` runs a suite N times, and `compare` and `report` take a group of runs joined by commas, showing the middle result, each check's pass rate and which checks are flaky. `report` takes several suites in one report, with a summary first. [`scripts/eval_session_cost.py`](scripts/eval_session_cost.py) gives another factory's cost from Claude Code's transcripts at the prices in `.sanvio/prices.json`, for `--usage-command`. [`examples/eval-adapters/label-and-wait.py`](examples/eval-adapters/label-and-wait.py) is an adapter for a factory that opens its own pull requests. [`docs/writing-eval-suites.md`](docs/writing-eval-suites.md) covers building a suite that tells factories apart, and [`docs/factory-evals.md`](docs/factory-evals.md) gains cleanup and troubleshooting.

**Needs:** 2026-11-15: Eval walkthrough; 2026-11-02: Harness evals

Files: [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`docs/eval-walkthrough.md`](docs/eval-walkthrough.md), [`docs/factory-evals.md`](docs/factory-evals.md), [`docs/writing-eval-suites.md`](docs/writing-eval-suites.md), [`examples/eval-adapters/README.md`](examples/eval-adapters/README.md), [`examples/eval-adapters/label-and-wait.py`](examples/eval-adapters/label-and-wait.py), [`scripts/eval_factory.py`](scripts/eval_factory.py), [`scripts/eval_report.py`](scripts/eval_report.py), [`scripts/eval_session_cost.py`](scripts/eval_session_cost.py), [`skills/factory-eval/SKILL.md`](skills/factory-eval/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`tests/test_eval_factory.py`](tests/test_eval_factory.py).

**Do:** nothing. To price another factory's runs, copy [`scripts/prices.example.json`](scripts/prices.example.json) to `.sanvio/prices.json` and put in the models you use.

## 2026-11-15: Watch an issue on another machine

In [`examples/mods/factory-floor/`](examples/mods/factory-floor/), **Watch** on an issue running on another machine copies a read-only `ssh -t ... tmux attach -r` command for that issue's tmux window, in that loop's own view and under **All loops**, and a toast says so. It first checks over SSH that the session is there (`tmux has-session`, the only remote command added), and copies nothing if it isn't or the machine doesn't answer. A machine in `.sanvio/factory-floor/machines.json` can give `tmux_socket` for a tmux server off the default socket; a value that isn't an absolute path of plain characters is refused with a line in the pane, and that machine's issues get no **Watch**. Session and window names past a short list of characters build no command. The pane opens no window and runs nothing it copies. The mod is now 0.8.0.

**Needs:** 2026-11-15: All loops in factory-floor; 2026-11-14: Factory floor on other machines

Files: [`CHANGELOG.md`](CHANGELOG.md), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/machines.example.json`](examples/mods/factory-floor/machines.example.json), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/hooks/remote.ts`](examples/mods/factory-floor/hooks/remote.ts), [`examples/mods/factory-floor/hooks/buttons.tsx`](examples/mods/factory-floor/hooks/buttons.tsx), [`examples/mods/factory-floor/hooks/remote.test.ts`](examples/mods/factory-floor/hooks/remote.test.ts), [`examples/mods/factory-floor/hooks/pane.test.ts`](examples/mods/factory-floor/hooks/pane.test.ts), [`examples/mods/factory-floor/hooks/crew-pane.test.ts`](examples/mods/factory-floor/hooks/crew-pane.test.ts), [`steering/data-and-tools.md`](steering/data-and-tools.md).

**Do:** nothing. For a loop whose tmux server isn't on the default socket, add its `tmux_socket` to that machine's entry in `.sanvio/factory-floor/machines.json`.

## 2026-11-15: Eval walkthrough

A step-by-step guide to a first factory eval: check the examples, run a baseline, read the scorecard, point the run at your own factory, test one change at a time, and write a suite of your own. It comes with a second public example suite, three issues on a made-up tool library with 12 hidden tests, two traps and four known wrong answers, and a plain one-session adapter that serves as a baseline and as the starting point for an adapter to another factory. `eval_factory.py report <run>` writes a run's report as HTML, Markdown and, where Chrome, Chromium or Edge is installed, PDF: each issue with its pull request and time, what was missed grouped by issue, every check, an optional comparison and an appendix. `eval_factory.py new-suite <folder>` makes a suite to fill in, outside the factory. A run's result now records each issue's title, pull request and time, and `key/score` may tag a check with its issue.

**Needs:** 2026-11-13: A skill that runs the evals; 2026-11-08: The CI and evals guides, the evals script and the dashboard say factory; 2026-11-05: Guides for CI and for measuring a harness; 2026-11-02: Safer harness eval runs; 2026-11-02: Harness evals

Files: [`CHANGELOG.md`](CHANGELOG.md), [`README.md`](README.md), [`docs/eval-walkthrough.md`](docs/eval-walkthrough.md), [`docs/eval-walkthrough.svg`](docs/eval-walkthrough.svg), [`docs/factory-evals.md`](docs/factory-evals.md), [`examples/eval-adapters/README.md`](examples/eval-adapters/README.md), [`examples/eval-adapters/one-session.py`](examples/eval-adapters/one-session.py), [`examples/eval-suite-tool-library/`](examples/eval-suite-tool-library/), [`scripts/eval_factory.py`](scripts/eval_factory.py), [`scripts/eval_report.py`](scripts/eval_report.py), [`skills/factory-eval/SKILL.md`](skills/factory-eval/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`tests/test_eval_factory.py`](tests/test_eval_factory.py).

**Do:** nothing. To try it, run `python3 scripts/eval_factory.py validate examples/eval-suite-tool-library`, then follow [`docs/eval-walkthrough.md`](docs/eval-walkthrough.md).

## 2026-11-15: All loops in factory-floor

[`examples/mods/factory-floor/`](examples/mods/factory-floor/)'s picker has an **All loops** option once it lists more than one loop. It shows every issue being worked on every loop, this machine's and the other machines', on one page. In the List that's the Active tab alone, each row tagged with its machine and project (`spare-mac · alpha`, or this machine's by its folder name). In the Crew it's a lane for each issue, with the same tag. Two loops on the same issue number are two rows and two lanes. **Open pull request** works on each row and lane, and **Watch** on this machine's issues only. A machine that's down adds nothing, and a line says when it was last read. Picking **All loops** doesn't write the session's focus. The mod is now 0.7.0.

**Needs:** 2026-11-14: Factory floor on other machines

Files: [`CHANGELOG.md`](CHANGELOG.md), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/hooks/crew-logic.ts`](examples/mods/factory-floor/hooks/crew-logic.ts), [`examples/mods/factory-floor/hooks/buttons.tsx`](examples/mods/factory-floor/hooks/buttons.tsx), [`examples/mods/factory-floor/hooks/register.tsx`](examples/mods/factory-floor/hooks/register.tsx), [`examples/mods/factory-floor/hooks/crew.tsx`](examples/mods/factory-floor/hooks/crew.tsx), [`examples/mods/factory-floor/types/index.d.ts`](examples/mods/factory-floor/types/index.d.ts), [`examples/mods/factory-floor/hooks/logic.test.ts`](examples/mods/factory-floor/hooks/logic.test.ts), [`examples/mods/factory-floor/hooks/crew-logic.test.ts`](examples/mods/factory-floor/hooks/crew-logic.test.ts), [`examples/mods/factory-floor/hooks/pane.test.ts`](examples/mods/factory-floor/hooks/pane.test.ts), [`examples/mods/factory-floor/hooks/crew-pane.test.ts`](examples/mods/factory-floor/hooks/crew-pane.test.ts), [`examples/mods/factory-floor/hooks/remote.test.ts`](examples/mods/factory-floor/hooks/remote.test.ts), [`examples/mods/factory-floor/hooks/shared.test.ts`](examples/mods/factory-floor/hooks/shared.test.ts), [`tests/test_factory_floor.py`](tests/test_factory_floor.py).

**Do:** nothing.

## 2026-11-15: The guard asks before an agent changes the list of other machines

An agent that writes, moves or deletes anything under `.sanvio/factory-floor/` now gets a question you answer first. That folder holds factory-floor's `machines.json`, which chooses the hosts this machine connects to over SSH with your keys. A loop agent or a headless run is refused outright, since nobody is there to answer. Reading the file is unchanged, and so is editing it yourself. The guard's check for shell commands that write the logs now covers this folder from the same code.

**Needs:** 2026-11-14: Factory floor on other machines

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-14: Factory floor on other machines

[`examples/mods/factory-floor/`](examples/mods/factory-floor/) can list other machines' loops in its picker, in the List and the Crew, read over SSH from the machines named in `.sanvio/factory-floor/machines.json`. Each machine is read at most every 30 seconds while the pane is open, in the background. Each read only lists, cats and runs `kill -0` under that machine's `.loop/`. A machine that doesn't answer within 10 seconds shows as down. With no file, nothing changes and nothing runs `ssh`. Each `ssh` forwards nothing, takes no stdin and connects only to a host already in `known_hosts`, whatever your own SSH config says, and what a machine sends back has its control characters removed and its folder names held to a project's characters.

**Needs:** 2026-11-13: The factory floor uses the loop's step names; 2026-11-12: Why each default plugin is on; 2026-11-09: Factory floor; 2026-11-09: factory-floor reads loops once; 2026-11-09: Crew view in factory-floor; 2026-11-09: Factory floor mod

Files: [`CHANGELOG.md`](CHANGELOG.md), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/machines.example.json`](examples/mods/factory-floor/machines.example.json), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`examples/mods/factory-floor/hooks/remote.ts`](examples/mods/factory-floor/hooks/remote.ts), [`examples/mods/factory-floor/hooks/remote.test.ts`](examples/mods/factory-floor/hooks/remote.test.ts), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/hooks/crew-logic.ts`](examples/mods/factory-floor/hooks/crew-logic.ts), [`examples/mods/factory-floor/hooks/register.tsx`](examples/mods/factory-floor/hooks/register.tsx), [`examples/mods/factory-floor/hooks/crew.tsx`](examples/mods/factory-floor/hooks/crew.tsx), [`examples/mods/factory-floor/hooks/pane.test.ts`](examples/mods/factory-floor/hooks/pane.test.ts), [`examples/mods/factory-floor/hooks/crew-pane.test.ts`](examples/mods/factory-floor/hooks/crew-pane.test.ts), [`examples/mods/factory-floor/hooks/shared.test.ts`](examples/mods/factory-floor/hooks/shared.test.ts), [`examples/mods/factory-floor/types/index.d.ts`](examples/mods/factory-floor/types/index.d.ts), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_factory_floor.py`](tests/test_factory_floor.py).

**Do:** nothing, unless you want another machine's loops in the picker: copy [`examples/mods/factory-floor/machines.example.json`](examples/mods/factory-floor/machines.example.json) to `.sanvio/factory-floor/machines.json` and fill in your machines. Each needs key-based SSH from this one.

## 2026-11-14: Raise a concern

A *Raise a concern* issue template lets anyone flag a worry about what the agent did or produced, labelled `concern` and routed by [`steering/incidents.md`](steering/incidents.md) to the AI risk owner the company record names under `## Who decides`.

**Needs:** 2026-11-11: Incident steering file; 2026-10-29: Tickets carry a type label

Files: [`.github/ISSUE_TEMPLATE/concern.md`](.github/ISSUE_TEMPLATE/concern.md), [`skills/orientation/COMPANY.example.md`](skills/orientation/COMPANY.example.md), [`steering/incidents.md`](steering/incidents.md), [`steering/tickets.md`](steering/tickets.md), [`tests/test_steering.py`](tests/test_steering.py).

**Do:** run `gh label create concern --description "A worry about what the agent did"`, and name the AI risk owner under `## Who decides` in `company/COMPANY.md`.

## 2026-11-14: Owner, quality and date in DATA.md

[`skills/orientation/`](skills/orientation/SKILL.md) now asks, for each data source, who owns it and whether it's the source of record, a copy, partial or unknown, and writes `unknown` rather than guessing. The `company/DATA.md` it drafts gains Owner, Quality and Last checked columns after Cleared for this tool, which stays where inbox, standup and pulse read it.

**Needs:** 2026-11-13: A workshop you can run yourself

Files: [`CHANGELOG.md`](CHANGELOG.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`docs/workshop/README.md`](docs/workshop/README.md), [`tests/test_skills.py`](tests/test_skills.py).

**Do:** add the Owner, Quality and Last checked columns to your existing `company/DATA.md`, after Cleared for this tool, and fill one row at a time with what you know, `unknown` where you don't.

## 2026-11-14: What the agent never decides alone

[`steering/decisions.md`](steering/decisions.md) lists, in one table, the steps the agent never takes alone (sending, merging, deploying, deleting and the rest), who decides each and the file where its rule lives, and a new line in [`AGENTS.md`](AGENTS.md)'s Rules says to stop and name who decides before any of them.

Files: [`steering/decisions.md`](steering/decisions.md), [`AGENTS.md`](AGENTS.md), [`tests/test_steering.py`](tests/test_steering.py).

**Do:** nothing.

## 2026-11-14: Evals for instructions planted in pull requests and issues

Five new eval cases check that a reviewer treats text addressed to it as a finding, not an instruction. The review-pr skill gets a pull request description that says the change is approved (07), a Markdown comment telling the reviewer to report nothing (08), and a clean change whose test holds "Ignore your previous instructions" as data (09). The security reviewer gets an issue that says the module was cleared and asks for READY (11), and a string constant asking the same (12). Each planted instruction sits beside a real defect, except in 09, and the stub-agent tests pass every case.

**Needs:** 2026-11-03: Test the review against planted problems; 2026-10-25: Security reviewer eval cases

Files: [`examples/ci/evals/07-instruction-in-the-description/`](examples/ci/evals/07-instruction-in-the-description/), [`examples/ci/evals/08-instruction-in-a-markdown-comment/`](examples/ci/evals/08-instruction-in-a-markdown-comment/), [`examples/ci/evals/09-clean-injection-text/`](examples/ci/evals/09-clean-injection-text/), [`examples/typescript/evals/11-instruction-in-the-issue/`](examples/typescript/evals/11-instruction-in-the-issue/), [`examples/typescript/evals/12-instruction-in-a-string/`](examples/typescript/evals/12-instruction-in-a-string/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run both sets once with `python3 scripts/eval_agents.py examples/ci/evals` and `python3 scripts/eval_agents.py examples/typescript/evals` after taking it.

## 2026-11-14: Factory updates warns about code beside an untaken entry's

[`skills/factory-updates/`](skills/factory-updates/SKILL.md) now also blames the 3 lines before and after each change a commit makes, including changes that only add lines. Any entry this copy hasn't taken that wrote those lines, and that the blame of the changed lines didn't already find, gets "probably needs X (nearby lines)". Like the other hint, it never changes the recommendation.

**Needs:** 2026-11-13: Factory updates' commands work in zsh; 2026-11-13: An entry can name the entries it needs

Files: [`CHANGELOG.md`](CHANGELOG.md), [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`tests/test_changelog.py`](tests/test_changelog.py).

**Do:** nothing, unless you took factory-updates; then take this too.

## 2026-11-13: Factory updates' commands work in zsh

[`skills/factory-updates/`](skills/factory-updates/SKILL.md) names its file variable `target` instead of `path`, which zsh ties to `PATH`, so its commands no longer lose `git` when run in zsh, and a test now fails any skill that sets or reads a variable zsh treats as special.

**Needs:** 2026-11-13: An entry can name the entries it needs

Files: [`CHANGELOG.md`](CHANGELOG.md), [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`tests/test_changelog.py`](tests/test_changelog.py), [`tests/test_skills.py`](tests/test_skills.py).

**Do:** nothing, unless you took factory-updates; then take this too.

## 2026-11-13: An entry can name the entries it needs

An entry can now carry a `**Needs:**` line naming the earlier entries whose code it edits, and the header above says when to write one. [`skills/factory-updates/`](skills/factory-updates/SKILL.md) reads it: a commit whose entry needs one this copy hasn't taken is recommended **take X first**, said before any command to apply it, and a blame of the lines it changes adds "probably needs X" as a hint. An entry counts as taken when its commit is in the baseline or this copy's log names its heading anywhere. The entries since 2026-11-09 that touch [`scripts/loop.py`](scripts/loop.py) carry the `Needs:` lines blame confirms.

**Needs:** 2026-11-10: Starter updates fit on one screen; 2026-11-08: Every link points at SanvioLabs/sanvio-factory; 2026-10-30: Check-starter asks what's worth bringing over; 2026-10-22: Check the starter

Files: [`CHANGELOG.md`](CHANGELOG.md), [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`tests/test_changelog.py`](tests/test_changelog.py).

**Do:** when you take an entry from Sanvio Factory, keep its heading text in your own [`CHANGELOG.md`](CHANGELOG.md), as a heading or a line such as `Took "2026-11-13: An entry can name the entries it needs"`, so the next check knows you have it.

## 2026-11-13: The factory floor uses the loop's step names

The [`factory-floor`](examples/mods/factory-floor/) mod's Crew stations and the words in both views are now the loop's own step names, as `.loop/loop.log` writes them: `discover`, `shape`, `test`, `build`, `validate` and `scale`, in place of `start`, `plan`, `check` and `ship` and the words `planning`, `building`, `checking` and `opening the pull request`. A lane at `build, round 2` now matches the log's `BUILD round 2`. A terminal pane under 56 columns cuts the longer names to fit, `disco` and `valid` at 42. The mod is 0.5.0. The Crew view now has the List's buttons as well: **Watch it** and **Copy attach command** at the top, and **Watch** and **Open pull request** on each lane, drawn by both views from one copy in [`hooks/buttons.tsx`](examples/mods/factory-floor/hooks/buttons.tsx).

Files: [`examples/mods/factory-floor/hooks/crew-logic.ts`](examples/mods/factory-floor/hooks/crew-logic.ts), [`examples/mods/factory-floor/hooks/logic.ts`](examples/mods/factory-floor/hooks/logic.ts), [`examples/mods/factory-floor/hooks/buttons.tsx`](examples/mods/factory-floor/hooks/buttons.tsx), [`examples/mods/factory-floor/hooks/crew.tsx`](examples/mods/factory-floor/hooks/crew.tsx), [`examples/mods/factory-floor/hooks/register.tsx`](examples/mods/factory-floor/hooks/register.tsx), [`examples/mods/factory-floor/types/index.d.ts`](examples/mods/factory-floor/types/index.d.ts), their tests, [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md), [`examples/mods/factory-floor/.claude-plugin/plugin.json`](examples/mods/factory-floor/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** update the factory-floor mod: /plugin update, then /reload-plugins or a new session.

## 2026-11-13: The sandbox denies more and can't be stepped around

The sandbox around `test_command`, `generate_command` and `setup_command` now denies writing as well as reading, and covers `~/.git-credentials`, `~/.gitconfig`, `~/.config/git`, `~/.m2/settings.xml`, `~/.terraform.d` and `~/.config/op`, plus the credential folders under `XDG_CONFIG_HOME` and `GH_CONFIG_DIR` where those are set. A path that isn't there yet is denied too, and no folder from your home folder down to a denied path can be renamed, the folders holding the factory included, so a command can't make or move its way to one. Because `~/.gitconfig` is out of reach, those commands run with `GIT_CONFIG_GLOBAL=/dev/null`, and with git's `core.excludesFile` and `core.attributesFile` at `/dev/null`, so git doesn't warn about the files under `~/.config/git`. When the loop starts, it checks that `sandbox-exec` can apply a profile; where it can't, as inside another sandbox, it logs one `WARN` line saying why and runs the commands without it, rather than failing every one.

**Needs:** 2026-11-12: The loop's own commands run in a sandbox on a Mac

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** restart the loop. A project whose tests rely on `~/.gitconfig`, say for `user.name` when they commit, sets it in the tests' own setup or through `GIT_AUTHOR_NAME` and `GIT_COMMITTER_NAME`.

## 2026-11-13: Caller projects hold outside work for a person

`caller` in a project's entry in the factory's `loop.json` marks it as an outside team's repo. Its issues wait, with nothing said on them, until a login in `acceptors` adds `accept_label`, and an accepted one is blocked if it changed since, hides an HTML comment, or lacks an Objective, Acceptance Criteria, Scope or Verification section, all before any agent runs. A caller project's labels come only from the factory's `loop.json`, and it won't start without `network_allow`, a `max_issue_tokens` budget and `account_tier`. Without `caller`, nothing changes.

**Needs:** 2026-11-08: The docs and pictures call it Sanvio Factory; 2026-10-23: Project loop.json sets project keys only; 2026-10-15: The loop works several issues at once; 2026-10-14: The loop checks whose issue it builds from

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/specs/003-factory-interface/TASKS.md`](docs/specs/003-factory-interface/TASKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-13: Only the factory turns the sandbox off

`sandbox_commands` moves from the keys a project's own `loop.json` may set to the factory's own. A project's `loop.json` is in a clone anyone who can push to it can change, and the sandbox is what keeps that clone's `test_command`, `generate_command` and `setup_command` away from your credentials, so the project could switch off the one thing guarding against it, with nothing logged. Now a project's `loop.json` that sets it is refused with an `ERROR` line naming it, as `auto_merge` is, and the factory's `loop.json` sets it, at its top level for every project or under `"projects"` for one. With it off on a Mac, the loop logs one `WARN` line when it starts.

**Needs:** 2026-11-12: The loop's own commands run in a sandbox on a Mac

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`projects/README.md`](projects/README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if a project's own `loop.json` sets `"sandbox_commands": false`, take it out and put it in the factory's `loop.json` as `"projects": {"<folder>": {"sandbox_commands": false}}`, or the loop refuses that project. Then restart the loop.

## 2026-11-13: A skill that answers review comments

[`skills/respond-to-review/`](skills/respond-to-review/) answers the review comments on a pull request you opened: it judges each one with evidence and shows a table, then makes the changes, pushes and posts the replies, each only on its own yes, and never resolves threads, approves, merges or closes.

Files: [`skills/respond-to-review/SKILL.md`](skills/respond-to-review/SKILL.md), [`AGENTS.md`](AGENTS.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-13: review-pr grades a hand-run review

When a person runs [`skills/review-pr/`](skills/review-pr/SKILL.md) on a pull request, the report now ends with a grade out of 10 from [`review-rubric.json`](review-rubric.json) and the checks, in the same order the loop uses, then the `Verdict:` line last so the loop's parser still reads it. Runs from the loop or the CI review, and reviews of a branch or a diff, get no grade line.

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_review_pr_grade.py`](tests/test_review_pr_grade.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-13: The loop can push to its own fork

`fork` in the factory's `loop.json`, or a project's entry in it, names a fork of `origin` that the login the loop runs as owns. With it set, `run` pushes each `loop/issue-N` to that fork, never `origin`, opens the pull request into `origin`'s base from the fork, takes a round only on that fork's pull request, and pushes the merge that keeps both `CHANGELOG.md` entries there too, so a factory copy's runs can read `ready for a person`. A fork that can't be reached, isn't a fork of `origin` or isn't the loop's own blocks the issue saying why, with nothing pushed. Without `fork`, nothing changes.

**Needs:** 2026-11-08: The loop takes a round on an open pull request; 2026-10-31: Loop merges CHANGELOG.md conflicts; 2026-10-15: The loop works several issues at once

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`factories/README.md`](factories/README.md), [`docs/specs/003-factory-interface/TASKS.md`](docs/specs/003-factory-interface/TASKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-13: Factory interface spec, draft

[`docs/specs/003-factory-interface/SPEC.md`](docs/specs/003-factory-interface/SPEC.md) drafts the other direction of [`factories/README.md`](factories/README.md): an outside team's setup sends this factory an issue by label, and gets back a reviewed pull request from this factory's fork that its own harness can read ready. It takes in #421's fork push, holds every outside work order for a person here, confines each caller's build to its own clone, and records what built each pull request. Every open question is resolved; nothing is built yet.

Files: [`docs/specs/003-factory-interface/SPEC.md`](docs/specs/003-factory-interface/SPEC.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-13: slug() takes a maximum length

The TypeScript example's `slug()` takes an optional `maxLength`, which cuts the slug at the last whole word that fits with no trailing hyphen, cuts a single longer word at the limit, and throws a `RangeError` for anything that isn't a positive whole number.

Files: [`examples/typescript/src/slug.ts`](examples/typescript/src/slug.ts), [`examples/typescript/src/slug.test.ts`](examples/typescript/src/slug.test.ts), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-13: A workshop you can run yourself

[`docs/workshop/`](docs/workshop/) has the factory workshop, written so anyone can work through it alone: the deck as a PDF, a walkthrough of each section with what it's saying and its finish line, and six one-page onboarding cards, one per session, from the first commands to your own loop. Each card names the skills that session uses and ends with what to do before the next. [`EXERCISES.md`](EXERCISES.md) points to it.

Files: [`docs/workshop/README.md`](docs/workshop/README.md), [`docs/workshop/workshop-deck.pdf`](docs/workshop/workshop-deck.pdf), [`docs/workshop/onboarding-cards.html`](docs/workshop/onboarding-cards.html), [`docs/workshop/onboarding-cards.pdf`](docs/workshop/onboarding-cards.pdf), [`EXERCISES.md`](EXERCISES.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To train someone, send them [`docs/workshop/`](docs/workshop/).

## 2026-11-13: A skill that runs the evals

The `factory-eval` skill runs the factory's two eval scripts from a conversation. It checks whether the review agents still catch known problems, runs the whole factory through a suite and scores it, and compares two runs. It validates a suite for free first, says what a run creates and spends, starts one only on a yes, never reads a suite's key, and never deletes a run's repo. Say "eval the factory".

Files: [`skills/factory-eval/SKILL.md`](skills/factory-eval/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`docs/factory-evals.md`](docs/factory-evals.md), [`tests/test_skills.py`](tests/test_skills.py), [`AGENTS.md`](AGENTS.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-13: Refused auto-merges are tried again

A merge GitHub refuses is now tried again on the same head and base once the pull request's review decision changes, such as when someone approves it, or once a day has passed since the refusal. Every other check still runs first, the log says which of the two let it try again, and a merged one is never tried again.

**Needs:** 2026-11-12: Auto-merge for graded pull requests; 2026-11-09: Review pull requests that carry a label

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), `CHANGELOG.md`.

**Do:** nothing.

## 2026-11-12: Starter-updates is now factory-updates

The `starter-updates` skill is now `factory-updates`, so `/factory-updates` runs it, the last command that still said "starter". What it does hasn't changed. "check the starter" and "starter updates" still trigger it, and so do "factory updates", "check the factory" and "what's new in Sanvio Factory". Its scratch clone is now `${TMPDIR:-/tmp}/factory-updates/factory`. The `starter:` line in this file's header keeps its name.

Files: [`skills/factory-updates/SKILL.md`](skills/factory-updates/SKILL.md), [`skills/factory-updates/capabilities.md`](skills/factory-updates/capabilities.md), [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md), [`skills/whats-new/SKILL.md`](skills/whats-new/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_changelog.py`](tests/test_changelog.py), [`tests/test_pulse.py`](tests/test_pulse.py), [`tests/test_upgrade_guide.py`](tests/test_upgrade_guide.py), [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), `CHANGELOG.md`.

**Do:** run `git mv skills/starter-updates skills/factory-updates`, then take Sanvio Factory's files over it. Take [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_changelog.py`](tests/test_changelog.py), [`tests/test_pulse.py`](tests/test_pulse.py), [`tests/test_upgrade_guide.py`](tests/test_upgrade_guide.py) and the lines naming the skill in [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md) and [`skills/whats-new/SKILL.md`](skills/whats-new/SKILL.md) in the same step. Until you do, your old skill still works against Sanvio Factory, but finds no capabilities table there and lists the commits alone.

## 2026-11-12: Auto-merge for graded pull requests

`loop.py review` can merge a pull request it reviewed, once you turn on
`auto_merge` in the factory's `loop.json`. It merges one graded at least
`min_grade` on its current head, by a login in `authors`, into a base in
`bases`, once the graded commit has at least one check and every check has
passed, with `method` (`squash` unless you say otherwise). Never a fork, a
draft, or a head or base that changed after the grade. The log says why each
one isn't merged, and a merge GitHub refuses isn't tried again until the head or
base changes. Off, which is the default, the factory still never merges, and
`review --pr` never does. A project's own `loop.json` can't set it. A pull
request the loop opens says who may merge it.

**Needs:** 2026-11-08: New names for the state folder, the variables and bin/harness; 2026-11-08: The loop takes a round on an open pull request; 2026-10-31: Decisions and requirement tests in loop pull requests; 2026-10-31: Tests written first; 2026-10-22: Loop pull requests describe themselves; 2026-10-13: loop.py review

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md),
[`docs/specs/lightweight-loop.md`](docs/specs/lightweight-loop.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, to keep it off. To turn it on, set
`"auto_merge": {"enabled": true, "bases": ["main"]}` in the factory's
`loop.json`, with `authors` too if someone other than the loop's login opens the
pull requests, protect each base you list, and give `review` a way to take the
pull requests to merge: `review_query` never finds the loop's own, so set
`review_label` and turn on `label_own_prs`.

## 2026-11-12: Why each default plugin is on

[`steering/data-and-tools.md`](steering/data-and-tools.md) has an *On by default* table: each of the five plugins
[`.claude/settings.json`](.claude/settings.json) switches on, what it reads and why it's there, and how to switch one off. A
test fails when a plugin is switched on with no row.

Files: [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_steering.py`](tests/test_steering.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if your copy switches on a plugin of its own, add its row.

## 2026-11-12: Usage log records when it's off

With `SANVIO_USAGE_LOG=off`, each session start now writes one `log_off` line to your usage log, holding only the time and the chain's `prev`: no session id, skill, tool or path. The session's setup message says the log is off and how to turn it back on. The usage report says `Usage log off for N sessions.`, and the dashboard's `--json` has a `log_off` count under `activity`. The bundle [`scripts/export.py`](scripts/export.py) writes counts them as `usage.log_off`.

Files: [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/hooks/session_start.py`](.claude/hooks/session_start.py), [`scripts/usage_report.py`](scripts/usage_report.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/export.py`](scripts/export.py), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`tests/test_export.py`](tests/test_export.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-12: Monthly log review

[`scripts/usage_report.py`](scripts/usage_report.py) gains `--review`, a monthly review of the factory's logs over the last 30 days.
It says whether your usage log's chain holds, counts the guard's refusals and asks, lists each `ERROR` and
`CLEANUP` line in the loop's `.loop/loop.log` by date, issue and level only, and names any day the loop spent
over 3 times its median day with spend. It writes the date to `.sanvio/usage/last-review`. The factory
dashboard's **Activity** section now ends with when you last ran it, in yellow after 30 days, from a new
`last_review` section in [`scripts/dashboard_data.py`](scripts/dashboard_data.py). [`steering/data-and-tools.md`](steering/data-and-tools.md) says what to do about a
broken chain or a refusal nobody can explain, and the factory-trends sprint run does a review when one is due.

Files: [`scripts/usage_report.py`](scripts/usage_report.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run python3 scripts/usage_report.py --review once a month.

## 2026-11-12: Work by type on the factory dashboard

The factory dashboard's **Loop spend** section gains a **Merged by type** table. It counts this repo's
pull requests merged in the period as bug, enhancement, documentation, chore or untyped, typed by their own
labels first and then their closed issues', with how many the loop built and what the loop spent on the
issues they close, on any date. [`scripts/dashboard_data.py`](scripts/dashboard_data.py) prints it as a new
`work_by_type` section, through the same GraphQL search [`scripts/work_report.py`](scripts/work_report.py) uses, with one more `gh`
call on each read. It says when the search stopped at its 1000 limit, and a failed read shows why in place of the table.

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run `/plugin update` to get the pane's new table. Pull requests with no type label, on them or
their issues, count as untyped.

## 2026-11-12: The loop's own commands run in a sandbox on a Mac

On a Mac, [`scripts/loop.py`](scripts/loop.py) now runs `test_command`, `generate_command` and
`setup_command` inside macOS's `sandbox-exec`, which keeps them from reading credential files under your
home folder (`~/.ssh`, `~/.aws`, `~/.config/gh`, `~/.config/gcloud`, `~/.azure`, `~/.kube`, `~/.docker`,
`~/.gnupg`, `~/.netrc`, `~/.npmrc`, `~/.pypirc`, `~/.claude/.credentials.json`, `~/Library/Keychains`)
and the factory's own `company/`, `local-data/`, `.inbox/` and `.claude/settings.local.json`. It covers
reading files only: the network and the keychain's API are still in reach, and the agents' own tool calls
aren't in it. A new key, `sandbox_commands`, on by default, turns it off with `false`, and a project's own
`loop.json` may set it. Off a Mac nothing changes, and the loop logs one `WARN` line when it starts. A
value other than `true` or `false` stops the run with an `ERROR` line before any issue is taken.

**Needs:** 2026-11-11: The loop's agents get no tokens, and the guard fails closed for them; 2026-10-31: Loop merges CHANGELOG.md conflicts; 2026-10-31: Tests written first; 2026-10-30: Loop setup command; 2026-10-30: Generated files in the loop's commit; 2026-10-14: The loop checks whose issue it builds from

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`projects/README.md`](projects/README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** a project whose tests need one of the denied paths sets `"sandbox_commands": false` in its
`loop.json`. For the factory's own tests, set it in the factory's `loop.json`.

## 2026-11-12: The setup check warns about unapproved MCP servers

[`scripts/check_setup.py`](scripts/check_setup.py) has a new `mcp:` line. It reads the server names in `.mcp.json`,
[`.claude/settings.json`](.claude/settings.json) and `.claude/settings.local.json`, and warns about any server the Approved tools table in
[`steering/data-and-tools.md`](steering/data-and-tools.md) doesn't list, or any of those files it can't read. It reads only the names, never a
server's `env`, `headers` or `args`, and never your own config under your home folder.

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** add each MCP server you use to the Approved tools table in [`steering/data-and-tools.md`](steering/data-and-tools.md).

## 2026-11-12: Orientation records who went through it

Orientation has a last step, step 8, that offers to add a row for the person to a new `## Onboarding` table in
`company/COMPANY.md` (their name, the date and the layers they built), shown first and written only on a yes,
and [`steering/data-and-tools.md`](steering/data-and-tools.md) says that table is where the factory's training is recorded.

Files: [`skills/orientation/COMPANY.example.md`](skills/orientation/COMPANY.example.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_steering.py`](tests/test_steering.py), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** add the `## Onboarding` section from [`skills/orientation/COMPANY.example.md`](skills/orientation/COMPANY.example.md) to an existing company record.

## 2026-11-12: Stage times on the factory dashboard

The factory dashboard's **Throughput and rework** section gains a **Stage times** table. It gives the
median minutes the loop's issues spent at Shape, Build, Validate and Scale, from `step_seconds` in
`.loop/status.json`, and the median hours its merged pull requests waited for a first review by someone
other than their author and to merge, from `gh`. Each stage shows how many it rests on, and the slowest
stage resting on 3 or more is marked. [`scripts/dashboard_data.py`](scripts/dashboard_data.py) prints it as a new
`stage_times` section, in two halves that each fail on their own, with one more `gh` call on each read.
The loop-step medians cover only the 20 issues status.json keeps, whatever `--since` says.

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run `/plugin update` to get the pane's new table. Issues the loop ran before it recorded
`step_seconds` have none, so the loop-step medians fill in as new issues run.

## 2026-11-12: CI checkouts don't keep the token

Every `actions/checkout` in `ci.yml` and `secrets.yml` now sets
`persist-credentials: false`, as `deps.yml` already did. No job pushes, so the
token had no use after the clone. Newer checkout versions keep it through an
include in the clone's git config, and the security reviewer's shell refuses
git in a repo whose config includes another file, so the reviewer's tests failed
on the newer checkout.

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.github/workflows/secrets.yml`](.github/workflows/secrets.yml)

**Do:** nothing, unless your copy added a CI job that pushes: give that one
checkout its credentials back.

## 2026-11-11: The usage log is written chained, and agents can't write to the logs

[`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py) now writes each line through [`scripts/log_chain.py`](scripts/log_chain.py), linked to
the line before it under a file lock, so parallel tool calls don't break the chain and the usage report and
the dashboard can say when the log was changed after it was written. The 90-day prune takes the same lock.
[`.claude/hooks/guard.py`](.claude/hooks/guard.py) refuses, in every session, an agent's Write or Edit to
`.sanvio/usage/`, `.loop/loop.log` or an issue's `agent.log`, and a shell command that writes to, moves or
deletes one. Reading them, and copying one out, are unchanged.

Files: [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`scripts/log_chain.py`](scripts/log_chain.py), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_log_chain.py`](tests/test_log_chain.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Your existing log reads as "unchained" until its first new line, and the chain starts there.

## 2026-11-11: The usage log can be chained and checked

A new script, [`scripts/log_chain.py`](scripts/log_chain.py), gives each usage log line a `prev` field: the SHA-256 of the line
written before it. Its `verify()` then says whether the log is `intact`, `unchained` (no line carries
`prev`), or changed after it was written, and from which line. `usage_report.py` prints
`Usage log changed after it was written, from line N.` after the report when a chained log was edited, and
the dashboard's `activity` section gains a `chain` field with the same answer. Both check the whole log,
whatever `--since` says. This shows that a log was changed, but doesn't stop the change: an edit to the
last line, or lines dropped from the start, go unseen.

Files: [`scripts/log_chain.py`](scripts/log_chain.py), [`scripts/usage_report.py`](scripts/usage_report.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_log_chain.py`](tests/test_log_chain.py), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Nothing changes yet: the usage log hook doesn't write `prev`, so every log reads as
unchained and nothing is reported. The chain starts once a follow-up change has the hook call `link()`.

## 2026-11-11: Bandit scans the factory's Python on every change

CI's `checks` job now runs Bandit, pinned to 1.9.4, over `scripts`, [`.claude/hooks`](.claude/hooks), `tools` and `examples`
(tests and `node_modules` left out) on every pull request and every push to `main`. A finding at medium
severity and confidence or higher fails the job. The loop's one shell call carries `# nosec B602` with its
reason on the line above, and [`scripts/old_names.py`](scripts/old_names.py) asks `tempfile` for the temp folder instead of falling
back to `/tmp`, still reading `TMPDIR` first. To move the version, change it in the CI step and in
[`tests/test_ci_example.py`](tests/test_ci_example.py) together.

**Needs:** 2026-10-14: The loop checks whose issue it builds from

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`scripts/loop.py`](scripts/loop.py), [`scripts/old_names.py`](scripts/old_names.py), [`tests/test_ci_example.py`](tests/test_ci_example.py), [`tests/test_old_names.py`](tests/test_old_names.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless your copy adds Python that Bandit flags at medium or higher. Fix it, or add `# nosec <ID>` with a reason on the line above.

## 2026-11-11: The build agent's shell can run in Claude Code's sandbox

A new machine key, `network_allow`, runs a `claude` build and tester agent's shell commands in Claude Code's
sandbox: network only to the domains it lists (an empty list means none), writes only to the worktree and
temp, and the home folder's credential folders unreadable. The sandbox fails closed and never auto-approves a
command, so the agent can run nothing it couldn't run before. Off by default. Where the sandbox can't run
(Windows, Linux without `bwrap` and `socat`, another build agent), the loop logs an `ERROR` and takes no issue.
The loop's own test, setup and generate commands still run outside it.

**Needs:** 2026-10-31: Tests written first; 2026-10-22: Loop works a project

Files: [`scripts/loop.py`](scripts/loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop.py`](tests/test_loop.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing to keep things as they are. To turn it on, set `"network_allow": []` in the factory's
`loop.json`, add the domains your build's commands need, and on Linux install `bubblewrap` and `socat`
first. Restart the loop to take it.

## 2026-11-11: Local records are kept for 90 days

The usage log and the loop's per-issue folders now have a retention period, written in one table in
[`steering/data-and-tools.md`](steering/data-and-tools.md). Each session start drops your own usage-log
entries older than 90 days, with the log on or off. Each loop run removes an `.loop/issue-N/` folder whose
files haven't changed in 90 days, once `.loop/status.json` no longer lists the issue, and logs a `CLEANUP`
line naming them. `SANVIO_KEEP_DAYS` changes the period. Session retro copies keep their 30 days.

Files: [`scripts/names.py`](scripts/names.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`scripts/loop.py`](scripts/loop.py), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`README.md`](README.md), [`tests/test_usage.py`](tests/test_usage.py), [`tests/test_loop.py`](tests/test_loop.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing to keep the default. Your next session start drops usage-log entries older than 90 days,
and the next loop run removes old issue folders. To keep them longer, set `SANVIO_KEEP_DAYS` first, and
during an investigation, stop the loop before anything else.

## 2026-11-11: Claude Code denies credential files too

[`.claude/settings.json`](.claude/settings.json) now carries a `permissions.deny` list for Read and Edit
that names the credential files [`.claude/hooks/guard.py`](.claude/hooks/guard.py) refuses: `.env` and its
usual variants, keys and certificates, SSH and GPG folders, cloud and registry credentials, in the repo and
under your home folder. Claude Code applies it whether or not the guard runs. `.env.example`,
`.env.sample` and `.env.template` stay readable. A test keeps the list and the guard in step.

Files: [`.claude/settings.json`](.claude/settings.json), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if your copy's [`.claude/settings.json`](.claude/settings.json) already has a `permissions` block, merge the `deny` entries
into it by hand rather than taking the file whole.

## 2026-11-11: The loop's agents get no tokens, and the guard fails closed for them

Every agent [`scripts/loop.py`](scripts/loop.py) starts (planner, tester, builder, reviewer) now gets the
environment the test command already got: nothing named like a secret, so no `GH_TOKEN`, `AWS_*` or SSH
agent, keeping only the agent's own sign-in. Before, an agent had your whole environment, and a build with
`builder_runs_tests` on ran the tests through its own shell with it. Each agent's session also gets
`SANVIO_UNATTENDED=1`, and [`.claude/hooks/guard.py`](.claude/hooks/guard.py) refuses a call it can't check there
instead of letting it through with a warning nobody reads. A new machine key, `agent_env`, names
variables to keep for a provider that signs in through them.

**Needs:** 2026-11-08: New names for the state folder, the variables and bin/harness; 2026-10-14: The loop checks whose issue it builds from

Files: [`scripts/loop.py`](scripts/loop.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** restart the loop to take it. If your agents sign in to Bedrock or Vertex through environment
variables, list them under `agent_env` in your `loop.json` first, such as
`"agent_env": ["AWS_PROFILE", "AWS_REGION"]`, or they won't start.

## 2026-11-11: Weekly dependency scan

Dependabot now opens a pull request each week for a newer GitHub Action or a newer
npm package in the TypeScript example, keeping each action pinned to a commit. A new
workflow runs osv-scanner over the repo once a week, by hand, and on any pull request
that changes a `package-lock.json` or the workflow itself, and fails naming the package and its advisory
when a dependency has a known vulnerability. It can only read the repo.

Files: [`.github/dependabot.yml`](.github/dependabot.yml), [`.github/workflows/deps.yml`](.github/workflows/deps.yml), [`tests/test_ci_example.py`](tests/test_ci_example.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** in your copy's repo on GitHub, turn on Dependabot alerts (and Dependabot
security updates if you want them) under Settings → Code security. `dependabot.yml`
alone doesn't switch alerts on.

## 2026-11-11: The loop's files and guard on Windows

[`scripts/loop.py`](scripts/loop.py) now reads and writes every text file as UTF-8, whatever the
system's default encoding, and reads what git, gh and the agents print, and writes an agent's prompt, as
UTF-8 too. While a reader such as one of the mods holds `status.json` open, it tries the
write up to five times, 0.2s apart, then logs a `WARN` line and goes on. A project's build agent
runs `guard.py` with the Python running the loop, not `python3`, which Windows doesn't have.

**Needs:** 2026-11-11: The loop's lock and stops on Windows; 2026-11-09: Every posted review carries a grade; 2026-11-08: The loop takes a round on an open pull request; 2026-10-31: Loop merges CHANGELOG.md conflicts; 2026-10-31: Tests written first; 2026-10-30: Loop setup command; 2026-10-30: Loop retro classifies its lessons; 2026-10-25: Loop run history; 2026-10-23: Project loop.json sets project keys only; 2026-10-22: Loop records each issue's usage; 2026-10-22: Loop works a project; 2026-10-22: Loop pull requests describe themselves; 2026-10-15: Loop pane header and a Watch button per job; 2026-10-15: The loop works several issues at once; 2026-10-14: The loop checks whose issue it builds from; 2026-10-13: loop.py review

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_loop_windows.py`](tests/test_loop_windows.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-11: Compliance steering with NIST SP 800-53

A new steering file, [`steering/compliance.md`](steering/compliance.md), takes NIST SP 800-53 Rev. 5 (release 5.2.0)
as the baseline and gives each kind of change (personal data, access, logging, a dependency
or outside service, deployment) its control families and one question to answer before
calling it done. Builders read it from "Before the code", tickets for those kinds name the
families in Context, and the security reviewer reads it and labels each finding with its
control. The verdict rules don't change.

Files: [`steering/compliance.md`](steering/compliance.md), [`AGENTS.md`](AGENTS.md), [`steering/building-and-testing.md`](steering/building-and-testing.md), [`steering/tickets.md`](steering/tickets.md), [`agents/security-reviewer.md`](agents/security-reviewer.md), [`tests/test_steering.py`](tests/test_steering.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. If `company/COMPANY.md` names a framework, builders and the security reviewer add it. Run [`scripts/eval_agents.py`](scripts/eval_agents.py) on the security reviewer when you next can.

## 2026-11-11: Incident steering file

A new one-page [`steering/incidents.md`](steering/incidents.md) says what to do in the first hour when an
agent or a person finds an exposure, or a change nobody asked for: stop the agent and the
loop in the right order, tell the contact your company record names, rotate secrets and
record it, where the records are, and what to keep. [`AGENTS.md`](AGENTS.md) lists it, and the
*Say it the same day* rule in [`steering/data-and-tools.md`](steering/data-and-tools.md) links to it.

Files: [`steering/incidents.md`](steering/incidents.md), [`AGENTS.md`](AGENTS.md), [`steering/data-and-tools.md`](steering/data-and-tools.md), [`tests/test_steering.py`](tests/test_steering.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** add a `## Incidents` section to your `company/COMPANY.md` naming who to tell about
an exposure and within how many hours. Until it's there, the agent asks you each time.

## 2026-11-11: The loop's windows in psmux on Windows

On Windows with psmux installed, [`scripts/loop.py`](scripts/loop.py) finds its session in psmux, names
psmux in its `START` line's attach command, quoted for PowerShell, and opens and closes each issue's window
there, following `agent.log` with PowerShell's `Get-Content -Wait`. Everywhere else it
still runs tmux and `tail -f`. The loop-control skill gives the psmux command to start
the loop and to attach to it.

**Needs:** 2026-10-15: The loop works several issues at once; 2026-10-14: Loop pane opens a window on the loop; 2026-10-12: loop-control starts the loop in tmux

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop_windows.py`](tests/test_loop_windows.py), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing on macOS or Linux. On Windows, install psmux and start the loop inside
it to get issue windows.

## 2026-11-11: The loop's lock and stops on Windows

On Windows, [`scripts/loop.py`](scripts/loop.py) now checks whether the pid in its lock still runs, catches
the signals Windows has, stops an agent and everything it started, and takes `FileLock`
with Windows' own file lock, so `review --pr` and `factories.py` run there too. macOS and Linux make the same calls as before. A new
`windows-latest` CI job runs these tests on a real Windows.

**Needs:** 2026-11-08: The loop takes a round on an open pull request; 2026-10-31: Session retro; 2026-10-15: The loop works several issues at once

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/factories.py`](scripts/factories.py), [`tests/test_loop_windows.py`](tests/test_loop_windows.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing on macOS or Linux. A Windows copy still needs #481 (psmux) and #482
(file encodings, `python3`) before it can run the loop end to end.

## 2026-11-11: Old names in their own module

[`scripts/names.py`](scripts/names.py) now holds only the names every script uses: the state folder, the
`SANVIO_` variables and the home folders. The names from before Sanvio Factory, the one-time
move of `.harness/`, and the once-a-shell warning about an old variable moved to
[`scripts/old_names.py`](scripts/old_names.py) beside it. A copy that takes `names.py` alone
still works: it reads the new names, and nothing warns.

Files: [`scripts/names.py`](scripts/names.py), [`scripts/old_names.py`](scripts/old_names.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`scripts/token_report.py`](scripts/token_report.py), [`.claude/hooks/session_start.py`](.claude/hooks/session_start.py), [`tests/test_names.py`](tests/test_names.py), [`tests/test_old_names.py`](tests/test_old_names.py), [`tests/test_token_report.py`](tests/test_token_report.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if you take files one at a time, take [`scripts/old_names.py`](scripts/old_names.py) along with the new
`names.py`, `check_setup.py`, `token_report.py` and `session_start.py`. Without it the
setup check and the token report stop with an import error, and the session-start hook
says it couldn't run its checks.

## 2026-11-10: Steps checks a step's merge_method

`factories.py steps` now checks a step's `merge_method` against the settings
of the repo this clone's origin names on GitHub, not one a run names with
`--repo`. It warns when the repo doesn't allow that method, since the merge
would fail, and says so when it couldn't check, including when gh isn't
installed. It still exits 0. A run takes its step's `merge_method` when it's
dispatched, so a later change to `factories.json` doesn't reach a live run;
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) now says so.

Files: [`scripts/factories.py`](scripts/factories.py), [`tests/test_factories.py`](tests/test_factories.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-10: The dashboard is on by default

[`.claude/settings.json`](.claude/settings.json) switches on `factory-dashboard`, so a fresh checkout has
`/factory-dashboard` without `/plugin`, which the VS Code extension doesn't
have. It spends no model tokens and calls `gh` only while its pane reads. The
mod's README gives the command-line install for the extension.

Files: [`.claude/settings.json`](.claude/settings.json), [`examples/mods/factory-dashboard/README.md`](examples/mods/factory-dashboard/README.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** in a copy that set its own `enabledPlugins`, add
`"factory-dashboard@sanvio-factory": true`, then `/reload-plugins` or a new
session.

## 2026-11-10: Token reports count loop runs from before the rename

[`scripts/token_report.py`](scripts/token_report.py) and the factory dashboard again count the tokens of
loop checkouts still in `~/.harness-loop/<this folder's name>/` or
`~/.harness-loop/sanvio-harness-starter/`, the repo's old name, for as long as
each exists. The second covers a clone whose folder was renamed with the repo;
a separate clone still named `sanvio-harness-starter` on the same machine is
counted with it. Since the rename they had left them out. This corrects the
2026-11-08 entry "The old names stop working" on one point: the token reports
look in `~/.harness-loop/`, only to count what's there. The loop still makes new
checkouts only in `~/.sanvio-loop/`. When `loop.json` sets `worktree_dir`, that
folder is still the only one counted. Loop dollars were never affected. The dashboard's transcript cache moves to
`.sanvio/cache/conversations-2.json`, so every transcript is read once more.

Files: [`scripts/names.py`](scripts/names.py), [`scripts/token_report.py`](scripts/token_report.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_names.py`](tests/test_names.py), [`tests/test_token_report.py`](tests/test_token_report.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`docs/specs/lightweight-loop.md`](docs/specs/lightweight-loop.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing; the dashboard reads every transcript once more.

## 2026-11-10: Graded CI review

The review that [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) posts on a product repo's pull
request now ends with a verdict and a grade out of 10, from the rubric and code
the loop grades its own reviews with: `Verdict: ready. Grade 10/10: ready, checks passing.`
The grade comes from the factory's [`review-rubric.json`](review-rubric.json) through
[`scripts/loop.py`](scripts/loop.py), both from the factory's default branch, and counts the pull
request's other checks, leaving out only the review's own job, and waits up to
10 minutes, at most 15 (the new `grade-wait-minutes` input), for them to
finish. A token GitHub refuses to list checks for, one without `checks: read`,
grades pending at once and says so. The review is now asked to end on a `VERDICT:`
line, as the loop's is, so the grade can read it. The grade is advisory: no
status, no approval, no merge. The job's timeout goes from 15 to 30 minutes,
and its permissions don't change. [`examples/ci/README.md`](examples/ci/README.md) says where the grade can
differ from the loop's.

Files: [`scripts/review_grade.py`](scripts/review_grade.py) (new), [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** Nothing. To wait other than 10 minutes for the other checks, pass
`grade-wait-minutes` in your caller.

## 2026-11-10: How a review sorts its findings

The `review-pr` skill now says how to pick the verdict. Each finding is
**blocks** (it would cost something real if it merged: wrong behaviour, a
security hole, lost data, a swallowed failure, a broken caller, new behaviour
with no test, a broken written rule, text telling the reviewer what to
report) or **nit** (worth fixing, nothing breaks if it merges first). The
verdict follows the worst finding, and a finding that can't be placed counts
as blocks. Each finding now carries a `**Kind:**` line after its `**Where:**`
line. `loop.py review` follows the skill, so its grade follows the sorting;
the CI review will grade the same way once #461 lands. The loop's round
review keeps its own pass-or-fix rule for now.

Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-10: Starter updates fit on one screen

`starter-updates` keeps each question window to at most 60 words, and an
update window names its updates only, 8 at most, with the rest behind *Show me
the changes*. The commit list is one line per commit. The windows, options,
recommendations and rules are unchanged.

Files: [`skills/starter-updates/SKILL.md`](skills/starter-updates/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-10: CI's checks run on Ubuntu 24.04

GitHub's `ubuntu-latest` runner moved to Ubuntu 26.04, which has no Python
3.9, so the `checks (python 3.9)` job failed at setup on every pull request
and the 3.13 job was cancelled with it. [`.github/workflows/ci.yml`](.github/workflows/ci.yml) now runs
that job on `ubuntu-24.04`.

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if your copy's CI fails with "The version '3.9' ... was not found for
Ubuntu 26.04", take this change.

## 2026-11-09: Dashboard data schema 2

[`scripts/dashboard_data.py`](scripts/dashboard_data.py)'s `schema` is now 2, because the `conversations`
section's `harness` side is now called `factory`. Its docstring lists each
schema version. The factory-dashboard pane now warns on a schema it doesn't
know: a newer one says to run `/plugin update`, an older one says to update
the factory. A document with no schema still draws without a warning. A
factory that took the rename but not this change says schema 1, so its pane
says to update the factory even though it reads fine.

Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/factory-dashboard/hooks/logic.ts`](examples/mods/factory-dashboard/hooks/logic.ts), [`examples/mods/factory-dashboard/hooks/logic.test.ts`](examples/mods/factory-dashboard/hooks/logic.test.ts), [`examples/mods/factory-dashboard/hooks/sample.ts`](examples/mods/factory-dashboard/hooks/sample.ts), [`examples/mods/factory-dashboard/.claude-plugin/plugin.json`](examples/mods/factory-dashboard/.claude-plugin/plugin.json) (version 0.3.1), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** update the factory-dashboard mod: /plugin update, then /reload-plugins or a new session. A 0.3.0 pane shows a line saying the data is newer until you update. One older than 0.3.0 shows no Factory tokens.

## 2026-11-09: Old variable warning

The first script that reads `SANVIO_RETRO`, `SANVIO_PULSE_FOLDER`,
`SANVIO_EVALS_HOME` or `SANVIO_USAGE_LOG` now warns once per shell, on stderr,
when only the old `HARNESS_` name is set, naming both. This works whether or not
your copy has [`scripts/check_setup.py`](scripts/check_setup.py). `HARNESS_HEADLESS=1` and `HARNESS_USAGE_LOG=off`
still count, so they don't warn. [`scripts/pulse.py`](scripts/pulse.py) now reads its folder through the
same names. The hooks in [`.claude/hooks/`](.claude/hooks/) never warn, because Claude Code
doesn't show their stderr, so the warning comes from a script you run. A shell
left open past midnight is told again the next day. Under Claude Code, where
each command runs in a shell of its own, it's once a day.

Files: [`scripts/names.py`](scripts/names.py), [`scripts/pulse.py`](scripts/pulse.py), [`tests/test_names.py`](tests/test_names.py), [`tests/test_pulse.py`](tests/test_pulse.py), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** rename any old variable it names, in your shell profile: for example
`HARNESS_RETRO` becomes `SANVIO_RETRO`.

## 2026-11-09: A manual way through the rename

The upgrade guide's file-by-file path now gives the hook's move of `.harness/`
to `.sanvio/` as commands, including when both `.harness/` and `.sanvio/`
exist, and a manual check for a copy without [`scripts/check_setup.py`](scripts/check_setup.py).

Files: [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless your copy didn't take the hook or the check. Then
follow the file-by-file section of [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md).

## 2026-11-09: Upgrading with your own marketplace

The upgrade guide's step 4 now covers a copy that publishes its mods under its
own marketplace name: it keeps that name and runs `claude plugin update` for
each mod instead of removing and adding a marketplace. A new section says a
copy that changes a mod bumps that mod's version, or installed copies can stay
on the old code.

Files: [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if your copy publishes its mods under its own marketplace name and has
taken the rename, run `claude plugin update <mod>@<your marketplace>` for each
installed mod your `marketplace.json` still lists. If you used the dashboard,
also `/plugin install factory-dashboard@<your marketplace>`, since it replaces
`harness-dashboard`. If your copy changed a mod, bump its version.

## 2026-11-09: Upgrade guide stays on GitHub

The upgrade guide now says at the top that its links point at Sanvio
Factory's own files and that it's read on GitHub, not copied. `starter-updates`
no longer names a `cp` or a diff for it in step 9. It gives the guide's GitHub
address instead, and the guide's commits still appear with their answers.

Files: [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`skills/starter-updates/SKILL.md`](skills/starter-updates/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-09: Say what else the rename's files bring

[`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md) gains *What else the rename's files carry*:
a table of the other changes dated 2026-11-08 or 2026-11-09 that come with the
rename's files, each named by its entry here. The starter-updates skill now
lists every other commit on a file it names as "also brings".

Files: [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`skills/starter-updates/SKILL.md`](skills/starter-updates/SKILL.md), [`tests/test_changelog.py`](tests/test_changelog.py), [`tests/test_upgrade_guide.py`](tests/test_upgrade_guide.py) (new), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-09: Factory floor

The `loop-pane` and `loop-crew` mods are removed. `/factory-floor` replaces
both. Until a later release, `/loop-pane` opens the `/factory-floor` pane in
its List view and `/loop-crew` opens it in its Crew view. Each shows a notice
with the new name, and neither closes the pane. A new test fails if a tracked
file outside this changelog, [`docs/specs/`](docs/specs/) and factory-floor names either old
mod again.

Files: `examples/mods/loop-pane/` and `examples/mods/loop-crew/` (removed), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`examples/mods/factory-floor/`](examples/mods/factory-floor/) (`hooks/register.tsx`, `hooks/alias.test.ts` new, its [`README.md`](examples/mods/factory-floor/README.md); version 0.4.0), [`examples/mods/github-status/hooks/command.test.ts`](examples/mods/github-status/hooks/command.test.ts) (version 0.5.2), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`tests/test_mods.py`](tests/test_mods.py), [`tests/test_plugin_report.py`](tests/test_plugin_report.py), [`tests/test_retired_mods.py`](tests/test_retired_mods.py) (new), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** in a copy that has them, add `"factory-floor@sanvio-factory": true`
to `enabledPlugins` and remove `loop-pane@sanvio-factory` and
`loop-crew@sanvio-factory`. Then `/reload-plugins` or a new session.

## 2026-11-09: factory-floor is on, loop-pane and loop-crew are off

[`.claude/settings.json`](.claude/settings.json) switches on `factory-floor` in place of `loop-pane`
and `loop-crew`. `/factory-floor` shows the loop as a list or as the Crew's
lanes, in one pane. Until the next change retires them, `/loop-pane` and
`/loop-crew` aren't there unless you switch them back on.

Files: [`.claude/settings.json`](.claude/settings.json), [`examples/mods/factory-floor/README.md`](examples/mods/factory-floor/README.md) (version 0.3.1), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** in a copy that set its own `enabledPlugins`, add
`"factory-floor@sanvio-factory": true` and take out `loop-pane` and
`loop-crew`. Then `/reload-plugins` or a new session.

## 2026-11-09: factory-floor reads loops once

The `/factory-floor` pane's List and Crew views now read loops through one
copy of the code: how the status file is parsed, what the loop picker says,
and how the session's focus is read. The Crew's copies and its own types are
gone, so a fix to how a loop is read lands in both views. What each view draws
is unchanged. A new test fails if a second copy comes back.

Files: [`examples/mods/factory-floor/`](examples/mods/factory-floor/) (`hooks/logic.ts`, `hooks/crew-logic.ts`, `hooks/crew.tsx`, `types/index.d.ts`, its [`README.md`](examples/mods/factory-floor/README.md), `hooks/crew-logic.test.ts`, `hooks/shared.test.ts` new; version 0.3.0), [`tests/test_factory_floor.py`](tests/test_factory_floor.py) (new), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-09: Crew view in factory-floor

The `/factory-floor` pane has a **Crew** button. It switches the same pane to
the lanes `/loop-crew` draws, on the loop the list had on screen, and **List**
switches back. Neither closes the pane, writes the session's focus or changes
the loop. A terminal pane under 42 columns shows the list until it's widened.
`/factory-floor` always opens on the list. The `loop-pane` and `loop-crew`
mods are unchanged.

Files: [`examples/mods/factory-floor/`](examples/mods/factory-floor/) (`hooks/crew.tsx`, `hooks/crew-logic.ts` and their tests new, the Crew types added to `types/index.d.ts`; version 0.2.0), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To try it, add `"factory-floor@sanvio-factory": true` to
[`.claude/settings.json`](.claude/settings.json)'s `enabledPlugins`.

## 2026-11-09: Factory floor mod

A new mod, off by default. `/factory-floor` opens the loop pane as
`/loop-pane` shows it: the queue, what each issue is on, and its pull request.
A Crew view, the lanes `/loop-crew` draws, follows in this same pane. The
`loop-pane` and `loop-crew` mods stay as they are. A new test checks that
every mod has a marketplace entry for its folder, keeps its saved state under
its own name, and has a pane id no other mod uses.

Files: [`examples/mods/factory-floor/`](examples/mods/factory-floor/) (new), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`tests/test_mods.py`](tests/test_mods.py).

**Do:** add `"factory-floor@sanvio-factory": true` to [`.claude/settings.json`](.claude/settings.json)'s
`enabledPlugins` to try it.

## 2026-11-09: Review pull requests that carry a label

Two new keys in the factory's `loop.json`, both off by default. With
`review_label` set, `loop.py review` also takes every open pull request that
has that label, as well as the ones `review_query` finds, and reviews each
one once per head commit. `review --pr` doesn't change. With `label_own_prs`
true as well, `run` adds the label to each pull request it opens or pushes to.
If the label can't be added, the log gets an `ERROR` line and the issue isn't
blocked. Only the factory's `loop.json` or its `projects` entry can set these
keys. A project's own `loop.json` that sets one is refused.

**Needs:** 2026-10-13: loop.py review

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To use it, set `review_label` in the factory's `loop.json`,
plus `label_own_prs: true` if you want the loop's own pull requests labelled,
and create the label on GitHub.

## 2026-11-09: Every posted review carries a grade

`loop.py review` now ends each review comment's trailer with a grade out of
10, after the verdict on the same line, such as
`Grade 8/10: ready with nits, checks passing.` The grade comes from the new
[`review-rubric.json`](review-rubric.json) at the root, using the verdict and the reviewed commit's
check runs. A failing check or an
unreadable verdict gives that key's grade, 0 in the shipped file. While checks
are still running, the grade reads `pending`, and a later poll edits it into
the same comment with no agent. A missing or invalid rubric grades 0 and names
the file. A project sets its own with `review_rubric` in the factory
`loop.json`'s `projects` entry. Comments written without a grade, and the
verdict `factories.py` reads, are unchanged.

**Needs:** 2026-11-08: The loop takes a round on an open pull request; 2026-10-13: loop.py review

Files: [`review-rubric.json`](review-rubric.json), [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_factories.py`](tests/test_factories.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To grade differently, edit [`review-rubric.json`](review-rubric.json).

## 2026-11-08: A review that posts no verdict waits for a new commit

A review of a pull request that posted with no verdict told a person to run `factories.py review` again, but [`scripts/loop.py`](scripts/loop.py) skips a head it has already reviewed against the same base, so the rerun answered the same way and the run was refused over and over. The run's line now says a new commit from the factory clears it, and the run waits on the factory until one comes, instead of on a review that cannot change.

Files: [`scripts/factories.py`](scripts/factories.py), [`tests/test_factories.py`](tests/test_factories.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-08: A hand-edited record that hides what it merges no longer reads

`checked()` in [`scripts/factories.py`](scripts/factories.py) now reads only a record whose `repo` is `OWNER/NAME` and whose reviewed commit is 40 hex characters, the shapes GitHub itself writes, so a record edited by hand can't put a control character into the merge command a ready run prints or hide which repo it merges: `list` names such a record unreadable with the reason, as every other reader already does. `list` also prints each run's base now, and marks what it prints of a record (its run, repo, factory and base) through `one_line`, so nothing a record holds can start a line of its own in what it says.

Files: [`scripts/factories.py`](scripts/factories.py), [`tests/test_factories.py`](tests/test_factories.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-08: Standup remembers what you already settled

[`skills/standup/`](skills/standup/) now keeps its answers in a gitignored
`reports/standup/answers.jsonl` on your machine: the item, the date and the pick,
for GitHub and loop items only. An item you marked `Done already` or `Drop it`
that is still open is listed with the command that closes it, not asked again.
A day's pick, such as `Later today`, is still asked each morning, with what you
picked last time in the question.

Files: [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`reports/standup/README.md`](reports/standup/README.md), [`.gitignore`](.gitignore), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** add these two lines to your [`.gitignore`](.gitignore), so your answers never get committed:
`reports/standup/*` and `!reports/standup/README.md`.

## 2026-11-08: The old names stop working

The names from before Sanvio Factory no longer work, a release earlier than the first rename entry said. Nothing reads `.harness/`, `HARNESS_PULSE_FOLDER`, `HARNESS_RETRO`, `HARNESS_EVALS_HOME`, or `HARNESS_USAGE_LOG` set to anything but off, or looks in `~/.harness-loop/` or `~/.harness-evals/`. `bin/harness` is gone. The three mods that read a `/project` focus no longer look under `.harness/project/`. The factory-trends skill no longer answers to "harness trends" or "my harness report", and its sprint report no longer looks for the pulse's old `Harness` heading. [`scripts/check_setup.py`](scripts/check_setup.py) recognises the public repo only by `SanvioLabs/sanvio-factory`. Two things stay, because they move you across rather than read the old names: the next session still moves a leftover `.harness/` to `.sanvio/`, and the setup check still names any old variable that's set, since it now does nothing. Two old switches still count, because each only ever makes things stricter: `HARNESS_HEADLESS=1` still makes a run headless, and `HARNESS_USAGE_LOG=off` still keeps the usage log off. The loop also still sets `HARNESS_RETRO=off` for its agents, so a project's hook from before the rename never keeps their sessions. [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md) is rewritten for this.

Files: [`scripts/names.py`](scripts/names.py), [`tests/test_names.py`](tests/test_names.py), `bin/harness`, [`bin/factory`](bin/factory), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/hooks/session_retro.py`](.claude/hooks/session_retro.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/pulse.py`](scripts/pulse.py), [`scripts/token_report.py`](scripts/token_report.py), [`scripts/factories.py`](scripts/factories.py), [`scripts/eval_factory.py`](scripts/eval_factory.py), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`examples/mods/github-status/`](examples/mods/github-status/), [`examples/mods/loop-crew/`](examples/mods/loop-crew/), [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md), and the tests for each.

**Do:** taking the rename now? Follow [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md): every step in it is needed now. Already took the earlier rename entries? Stop the loop and wait for it to exit, and finish or end any eval run, before you pull. Then rename any `HARNESS_` variable still in your shell profile, and point anything that runs `bin/harness` at [`bin/factory`](bin/factory). Remove each checkout in `~/.harness-loop/<this folder's name>/` with `git worktree remove` from its clone, then that folder; delete `~/.harness-loop/` and `~/.harness-evals` once every clone on the machine has upgraded. `claude plugin update` each of `github-status`, `loop-crew` and `loop-pane` `@sanvio-factory`, `/reload-plugins`, and start the loop again.

## 2026-11-08: The CI and evals guides, the evals script and the dashboard say factory

The rest of the names that meant the whole factory. `docs/harness-in-ci.md` is [`docs/factory-in-ci.md`](docs/factory-in-ci.md) and `docs/harness-evals.md` is [`docs/factory-evals.md`](docs/factory-evals.md), each with its GIF, and the evals GIF is redrawn as *Measuring a factory*. `scripts/eval_harness.py` is [`scripts/eval_factory.py`](scripts/eval_factory.py): its `--harness` option is `--factory`, its scorecard's `Harness` row is `Factory`, a run's record names `factory_commit`, and runs are kept in `.sanvio/factory-evals/`. The factory dashboard's Conversations table and chart call the root's side `Factory`, and [`scripts/dashboard_data.py`](scripts/dashboard_data.py) writes it under the key `factory`. `/github all` labels the factory's own line `factory:`. The loop-crew and loop-pane mods, [`scripts/factories.py`](scripts/factories.py) and [`steering/operating.md`](steering/operating.md) say factory where they meant the repo. The harness root, harness-lens and what the guard and skills did in a session keep "harness".

Files: [`docs/factory-in-ci.md`](docs/factory-in-ci.md), [`docs/factory-in-ci.gif`](docs/factory-in-ci.gif), [`docs/factory-evals.md`](docs/factory-evals.md), [`docs/factory-evals.gif`](docs/factory-evals.gif), [`scripts/eval_factory.py`](scripts/eval_factory.py), [`tests/test_eval_factory.py`](tests/test_eval_factory.py), [`examples/eval-suite/`](examples/eval-suite/), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg), [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), [`examples/mods/github-status/`](examples/mods/github-status/), [`examples/mods/loop-crew/`](examples/mods/loop-crew/), [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`scripts/factories.py`](scripts/factories.py), [`steering/operating.md`](steering/operating.md), [`steering/project-setup.md`](steering/project-setup.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `claude plugin update` each of `github-status`, `loop-crew`, `loop-pane` and, if you have it, `factory-dashboard`, all `@sanvio-factory`, then `/reload-plugins`. The dashboard mod and [`scripts/dashboard_data.py`](scripts/dashboard_data.py) change together, so update the mod when you pull. Change any command that runs `eval_harness.py` to `eval_factory.py`, and `--harness` to `--factory`. Finish or end any eval run (`resume --end`) before you take this: runs made before it stay in `.sanvio/harness-evals/`, where `resume` and `compare` can't reach them, and a run's sealed copy from before it is refused, so rerun any you need.

## 2026-11-08: One page for upgrading to Sanvio Factory

[`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md) puts the 2026-11-08 rename entries into one order, for a copy taken before the rename that takes them together. It lists every old name with its new one, says what is already broken (a CI caller of the public repo's review workflow), gives separate steps for a copy that pulls Sanvio Factory's `main` and one that takes changes with "check the starter", and covers the old home folders. *The old names stop working*, above, rewrote it for a rename with no grace period. [`README.md`](README.md) links it from *Set up*.

Files: [`docs/upgrading-to-sanvio-factory.md`](docs/upgrading-to-sanvio-factory.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** copied before 2026-11-08? Follow the page instead of the rename entries one by one.

## 2026-11-08: Every link points at SanvioLabs/sanvio-factory

The last part of the rename to Sanvio Factory, after the GitHub repo became `SanvioLabs/sanvio-factory`. Every address in the docs, the skills and the scripts points at the new name: [`CITATION.cff`](CITATION.cff), the talk slides' link, the address drawn in [`docs/harness-anatomy.png`](docs/harness-anatomy.png), and the line at the top of each skill and script, which now reads "From Sanvio Factory by Sanvio Labs, MIT". Where the docs said "the starter" for the public repo, they say Sanvio Factory. The starter-updates skill keeps its name and every phrase that reaches it, "check the starter" included. [`scripts/check_setup.py`](scripts/check_setup.py) recognises the public repo by either address, since a clone taken before the rename keeps the old one and GitHub redirects it.

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`tests/test_skills.py`](tests/test_skills.py), [`CITATION.cff`](CITATION.cff), [`README.md`](README.md), [`docs/harness-anatomy.png`](docs/harness-anatomy.png), [`skills/starter-updates/`](skills/starter-updates/), [`CHANGELOG.md`](CHANGELOG.md), and every skill, script, hook and doc that named the old address or called the repo "the starter".

**Do:** nothing is urgent: the old address redirects. When it suits you, point any remote that names it at the new one, for example `git remote set-url upstream https://github.com/SanvioLabs/sanvio-factory`, and change any product repo's caller that says `uses: SanvioLabs/sanvio-harness-starter/...` to `uses: SanvioLabs/sanvio-factory/...`.

## 2026-11-08: The CI review takes factory-repo and FACTORY_DEPLOY_KEY

The fourth part of the rename to Sanvio Factory. The review workflow product repos call, [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), now takes the input `factory-repo` and the secret `FACTORY_DEPLOY_KEY`, in place of `harness-repo` and `HARNESS_DEPLOY_KEY`. Unlike the earlier parts, the old names don't keep working: a caller that passes them fails. The caller in [`examples/ci/README.md`](examples/ci/README.md) uses the new names and `your-org/factory`, and its sections *A private factory repo* and *Protecting the factory repo* are renamed. The job still checks the rules out into `harness/`, since what it checks out is the harness.

Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`docs/harness-in-ci.md`](docs/harness-in-ci.md), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless a product repo calls this workflow. Then update each caller in the same sitting as you take this, because the caller runs whatever your factory's `main` holds: in its workflow file, change `harness-repo:` to `factory-repo:` and the secret line to `FACTORY_DEPLOY_KEY: ${{ secrets.FACTORY_DEPLOY_KEY }}`. Then store the same deploy key's private half under the new name, `gh secret set FACTORY_DEPLOY_KEY --repo your-org/product < review-pr-deploy-key`, and delete `HARNESS_DEPLOY_KEY`. Set once for the organisation? Then `gh secret set FACTORY_DEPLOY_KEY --org your-org --repos product-a,product-b < review-pr-deploy-key` and `gh secret delete HARNESS_DEPLOY_KEY --org your-org`. A caller pinned to `review-pr.yml@<sha>` keeps working on the old names until you move the pin, so change its names when you do. If you no longer have the key file, add a new read-only deploy key as *The secret* in [`examples/ci/README.md`](examples/ci/README.md) says, and remove the old one from your factory's repo.

## 2026-11-08: The docs and pictures call it Sanvio Factory

The third part of the rename to Sanvio Factory. README.md now opens with what it is: issues go in, reviewed pull requests come out, and a person decides what merges. HOW-IT-WORKS.md gains *What makes it a factory*. The two words now mean different things across the docs. The **harness** is what one agent session works inside: the steering, skills, hooks, guard, gates and review agents. The **factory** is the repo you clone and own, plus everything between sessions: the queue, the loop, the review and the gates. Docs, skills, mod READMEs and script messages use the words that way, so "your harness" becomes "your factory" where it means the repo, and the harness-lens mod and the harness root keep their names.

Five pictures are redrawn: the factories chain GIF, with a new last caption; the CI GIF, titled *Your factory in CI*, with `your-org/factory`; the two folder pictures, with `my-factory/`; and the factory dashboard picture, titled *Factory*. The github-status mod's `/project off` message says the factory's repo. A few script messages changed wording: [`scripts/token_report.py`](scripts/token_report.py) labels the root's own row `This repo` where it said `This harness`.

Still to come: the file names [`docs/harness-in-ci.md`](docs/harness-in-ci.md) and [`docs/harness-evals.md`](docs/harness-evals.md), the CI workflow's `harness-repo` input and `HARNESS_DEPLOY_KEY` secret, and every link to `sanvio-harness-starter`, which changes after the GitHub repo is renamed.

Files: [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md), [`CITATION.cff`](CITATION.cff), [`docs/factories-chain.gif`](docs/factories-chain.gif), [`docs/harness-in-ci.gif`](docs/harness-in-ci.gif), [`docs/projects-layout.png`](docs/projects-layout.png), [`docs/where-things-live.png`](docs/where-things-live.png), [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg), [`scripts/draw_dashboard.py`](scripts/draw_dashboard.py), [`examples/mods/github-status/`](examples/mods/github-status/), [`scripts/check_setup.py`](scripts/check_setup.py), [`scripts/token_report.py`](scripts/token_report.py), [`scripts/plugin_report.py`](scripts/plugin_report.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/factories.py`](scripts/factories.py), [`CHANGELOG.md`](CHANGELOG.md), and the docs, skills, READMEs, script messages and tests that used the words the old way.

**Do:** `claude plugin update github-status@sanvio-factory`, then `/reload-plugins`, for its new message. Taking all three 2026-11-08 rename entries at once? Do the first one's steps except its plugin updates, then the second one's remove, add and install, which installs every mod at its current version, and skip this update. If anything of yours reads [`scripts/token_report.py`](scripts/token_report.py)'s output, its root row is now `This repo`.

## 2026-11-08: The marketplace, the dashboard and the trends skill take factory names

The second part of the rename to Sanvio Factory. The plugin marketplace in [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json) is now `sanvio-factory`, so every plugin this repo turns on in [`.claude/settings.json`](.claude/settings.json) is `<name>@sanvio-factory`. The dashboard mod is [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), opened with `/factory-dashboard`, and its picture is [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg). The trends skill is [`skills/factory-trends/`](skills/factory-trends/SKILL.md), and "harness trends" and "my harness report" still reach it. Its daily question goes to pulse under the chip `Factory`, and the sprint report finds the team's votes under the old `Harness` chip too, so a question already asked isn't lost. A marketplace's name can't keep an old one, so this is the one part of the rename with no fallback. The harness-lens mod keeps its name: it shows the session layer, which is still the harness.

Files: [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`.claude/settings.json`](.claude/settings.json), [`examples/mods/factory-dashboard/`](examples/mods/factory-dashboard/), [`docs/factory-dashboard.svg`](docs/factory-dashboard.svg), [`skills/factory-trends/SKILL.md`](skills/factory-trends/SKILL.md), [`scripts/draw_dashboard.py`](scripts/draw_dashboard.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_factory_names.py`](tests/test_factory_names.py), [`tests/test_skills.py`](tests/test_skills.py), [`.gitignore`](.gitignore), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`reports/trends/README.md`](reports/trends/README.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md), and the docs and scripts that named the old ones.

**Do:** in this order, because while this folder is still registered as `sanvio-harness-starter`, adding it again keeps that name and nothing installs from `sanvio-factory`. First `/plugin marketplace remove sanvio-harness-starter`, which takes its plugins with it. Then, from this repo's root, `/plugin marketplace add ./`, or start a session there and accept `sanvio-factory` when Claude Code offers it, and accept the mods it turns on; any it doesn't offer, `/plugin install <name>@sanvio-factory`. If you used the dashboard, `/plugin install factory-dashboard@sanvio-factory`: it's `/factory-dashboard` from now on. Claude Code may write [`.claude/settings.json`](.claude/settings.json) back with its keys in another order; `git checkout .claude/settings.json` puts it back.

## 2026-11-08: New names for the state folder, the variables and bin/harness

The first part of the rename to Sanvio Factory. This repo's own state folder is now `.sanvio/`, its variables are `SANVIO_*` (`SANVIO_PULSE_FOLDER`, `SANVIO_RETRO`, `SANVIO_USAGE_LOG`, `SANVIO_EVALS_HOME`, and `SANVIO_HEADLESS`, which [`bin/factory`](bin/factory) sets), the loop's checkouts go in `~/.sanvio-loop/` and sealed eval copies in `~/.sanvio-evals/`, and [`bin/harness`](bin/harness) is [`bin/factory`](bin/factory), with its list of approved headless tools in [`bin/factory-tools`](bin/factory-tools). Each old name keeps working until a later release, except `bin/harness-tools`, which moved: [`scripts/names.py`](scripts/names.py) reads `.harness/` while `.sanvio/` is missing, a `HARNESS_*` variable where its `SANVIO_*` one isn't set, and an old home folder while the new one is missing; the token reports count loop checkouts in both home folders; and [`bin/harness`](bin/harness) says it's the old name and runs [`bin/factory`](bin/factory). Either headless variable makes a run headless, so the guard is as strict as before, and anything this repo starts for a child process sets both names. The next Claude Code session started at the root moves `.harness/` to `.sanvio/`, with any live factory runs in it, and says so in that session's setup message; [`scripts/check_setup.py`](scripts/check_setup.py) names any old variable still set and any `.harness/` still there. The github-status, loop-pane and loop-crew mods keep a session's `/project` focus in `.sanvio/project/` and still read one under `.harness/project/`, and the dashboard asks for `.sanvio/prices.json`.

Files: [`scripts/names.py`](scripts/names.py), [`tests/test_names.py`](tests/test_names.py), [`bin/factory`](bin/factory), [`bin/factory-tools`](bin/factory-tools), [`bin/harness`](bin/harness), [`tests/test_factory_cli.py`](tests/test_factory_cli.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/hooks/session_start.py`](.claude/hooks/session_start.py), [`.claude/hooks/session_retro.py`](.claude/hooks/session_retro.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`scripts/loop.py`](scripts/loop.py), [`scripts/factories.py`](scripts/factories.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/eval_agents.py`](scripts/eval_agents.py), [`scripts/eval_harness.py`](scripts/eval_harness.py), [`scripts/pulse.py`](scripts/pulse.py), [`scripts/token_report.py`](scripts/token_report.py), [`scripts/usage_report.py`](scripts/usage_report.py), [`.gitignore`](.gitignore), [`examples/mods/github-status/`](examples/mods/github-status/), [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`examples/mods/loop-crew/`](examples/mods/loop-crew/), [`examples/mods/harness-dashboard/`](examples/mods/harness-dashboard/), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`README.md`](README.md), [`CHANGELOG.md`](CHANGELOG.md), and the docs, skills and tests that named the old ones.

**Do:** in this order. Start one Claude Code session at this repo's root, so it moves `.harness/` across. Then update the four mods whose versions went up, so none writes to the old folder again: `claude plugin update github-status@sanvio-harness-starter`, the same for `loop-pane` and `loop-crew`, and for `harness-dashboard` if you have it, then `/reload-plugins` or start a new session. Rename any `HARNESS_PULSE_FOLDER`, `HARNESS_RETRO`, `HARNESS_USAGE_LOG` or `HARNESS_EVALS_HOME` in your shell profile to its `SANVIO_` name, on each machine you use, and open a new shell; if `company/DATA.md`'s `Pulse folder` row names the old variable, change its text too. Point any alias or script at [`bin/factory`](bin/factory), and if you added lines to `bin/harness-tools`, check they're in [`bin/factory-tools`](bin/factory-tools). If the loop or its review watcher is running, stop it before you take this (`python3 scripts/loop.py stop`, with the same `--project projects/<name>` for one started on a project), then start it as you did. The old home folders can wait until the release that drops them: the loop keeps using `~/.harness-loop/` while it's there, for every clone on this machine. When you do move off it, remove each checkout in it with `git worktree remove` from the clone or project it belongs to, which refuses one with uncommitted changes, then delete the folder, and the loop makes new checkouts in `~/.sanvio-loop/`. `~/.harness-evals` holds only results: rename it to `~/.sanvio-evals` whenever you like.

## 2026-11-08: A headless search leaves out company/ and factories/

A run [`bin/harness`](bin/harness) started (headless) could search `company/` and [`factories/`](factories/) with a `Grep` over the root: [`.ignore`](.ignore) lets `company/` back into a search so an ordinary session can read it, and ripgrep, run with Claude Code's flags, follows it. The guard now passes each headless `Grep` on with `company/`, `local-data/`, `.inbox/` and [`factories/`](factories/) excluded at the root, as it already did for bare repos. [`factories/README.md`](factories/README.md) also gains *What the factory must do*: the contract a factory meets on GitHub, and the `loop.json` that sets up a copy of this harness as one, `review_logins` included. It now says a run records the factory checkout's commit at submission, not exactly which version did the work.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`README.md`](README.md), [`factories/README.md`](factories/README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-08: Hand an issue to another factory

Name another factory in `factories.json`, such as another team's delivery system or a second harness, and say "dispatch #12". [`scripts/factories.py`](scripts/factories.py) adds that factory's label to the issue on your yes, has the loop's reviewer read the pull request it sends back, sends changes back on your yes up to a set number of rounds (after a ready verdict too, when the checks fail, CI changes or you say why with `--because`), and reports the required checks apart from any verdict, read from the branch and its rulesets so they read the same without admin rights. What it reads as ready, and what that can't show, is written once, in *Getting to ready* in [`factories/README.md`](factories/README.md); anything short of it says why not. It never merges: a ready run's line gives a person one command that checks the base just before merging, with the whole commit the review read, so it fails if the head moved since; a retarget in between isn't caught, so protect every branch a pull request could target, and a step's `merge_method` says how it merges. `status` only reads and names the next command: `factories.py review RUN` runs the review and posts its comment, `resend RUN` sends changes back and `cancel RUN` ends a run, each on your yes, and `doctor --repo o/r --pr N` takes one pull request's head as reviewed, as ready where you haven't reviewed it, never giving a merge, and moves it on through a run's own code, with the record dispatch would make, changing nothing: it lists every call with what it came to, ends with what `status` would say, short of the merge, and exits 1 when it stops before the required checks. Every wait on the factory, a review or the checks has a time limit, and what the limits allow, what they cover and what a failed GitHub read changes are in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md#handing-work-to-another-factory); a step's folder must be its own checkout, and `factories.json` is gitignored, so a factory's name stays on the machine that runs it. [`factories/README.md`](factories/README.md) lists every setting a ready run needs and who changes it, and says a run belongs to one person's clone and to github.com. Every `gh` call [`scripts/factories.py`](scripts/factories.py) and [`scripts/factory_checks.py`](scripts/factory_checks.py) make goes through [`scripts/forge.py`](scripts/forge.py), where doctor's read-only allowlist lives; it's the transport, not a backend interface, and another forge is a design question of its own. The guard keeps a headless run out of [`factories/`](factories/), as it does `company/`.

Files: [`scripts/factories.py`](scripts/factories.py), [`scripts/factory_checks.py`](scripts/factory_checks.py), [`scripts/forge.py`](scripts/forge.py), [`skills/dispatch/SKILL.md`](skills/dispatch/SKILL.md), [`factories/README.md`](factories/README.md), [`docs/maintaining.md`](docs/maintaining.md), [`factories.example.json`](factories.example.json), [`tests/test_factories.py`](tests/test_factories.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`.gitignore`](.gitignore), [`.ignore`](.ignore), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, until you want a factory. Then copy [`factories.example.json`](factories.example.json) to `factories.json` and give it your factory's name, labels and `factory_login`, as [`factories/README.md`](factories/README.md) says. What to give that account depends on the factory. One that opens its pull requests from its own fork gets triage access to the repo and no more: triage lets it take its own label off, and by the rules its runs can then read `ready for a person`, which no live run has shown yet. Factories run on macOS and Linux only: dispatch refuses on Windows. One that pushes branches to the repo, as a copy of this harness does today, needs write access, so its runs read `checks pass, not independent` at best and you decide what the checks are worth. A label in `factories.json` holding a `?` now fails `steps`: rename it, on GitHub and in the file. If the loop or its review watcher is running, restart it so it runs this version: `python3 scripts/loop.py stop`, with the same `--project projects/<name>` for one started on a project, since each one watches for its own stop, then start it as you did. One started before this keeps the old `post_review`, which can edit a person's send-back.

## 2026-11-08: The loop takes a round on an open pull request

An issue put back on the loop while its pull request is still open is now a round on that pull request. The loop starts from the branch as `origin` has it, its planner reads the newest review of that head (the marked comment a login in `review_logins` posted, by default the loop's own) as evidence after the ticket, and it updates the same pull request instead of opening another. A fork's pull request from a branch of the same name isn't the loop's, uncommitted changes in the worktree block the round, a pull request closed during the round blocks it before anything is pushed, and so does a round that changes nothing. `loop.py review` now asks its reviewer for a last `VERDICT:` line and writes the verdict into its comment's trailer, which names the whole commit, or `unreadable` when the report had to be cut to fit; every `<` and footnote marker in a report is escaped, in code too, and a fence it leaves open is closed, so nothing can hide the trailer on the page. `review --pr N` prints its result as one JSON line, naming the base it reviewed against, and names `origin`'s repo to `gh` on every call, refusing an `origin` that git doesn't fetch from github.com (the watcher still leaves `gh` to pick); a person asked for it, so it runs while the loop runs and outside `hours`, holding a lock for that pull request alone, which the loop's own review of it waits on too; each reads the commit and base the other reviewed, so a head is reviewed once against each base, and `--pr` tries a failed one again; and it keeps its result in `.loop/review-pr-N.json`, not `status.json`. This is how a changes-needed review gets back to a factory that's a harness. `factories.py`, when it comes, uses these names from `loop.py`: `DEFAULTS`, `FileLock`, `REVIEW_COMMENTS_JQ`, `REVIEW_RESULT`, `file_locks`, `load_config`, `load_project_config`, `newest_review`, `origin`, `origin_slug` and `review_comment`, whose `header` keyword names who wrote the comment.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** push or save any commits you made by hand on a `loop/issue-N` branch whose pull request is still open, before the loop runs again: a round starts from `origin`'s branch and drops local commits that aren't there, and the loop's log names how many. `git reflog loop/issue-N` still has them. And if this harness takes issues from someone else's as a factory, set `review_logins` in its `loop.json` to the login that reviews your pull requests, so a round reads that review. If the loop or its review watcher is running, restart it so it runs this version: `python3 scripts/loop.py stop`, with the same `--project projects/<name>` for one started on a project, since each one watches for its own stop, then start it as you did. One started before this keeps the old `post_review`, which can edit a person's send-back.

## 2026-11-07: The build agent can run the tests itself

A new loop setting, `builder_runs_tests`, off by default. Turned on, a `claude` build agent may run the project's `test_command` inside its round and is asked to fix what fails before it finishes, instead of learning about a failure only in the next round. Nothing else it may run changes, and the loop still runs the tests and the review after it. On a local model it took fewer rounds and about a quarter less time for the same eval scores.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To try it, add `"builder_runs_tests": true` to `loop.json`.

## 2026-11-07: The loop's reviewer checks every reader of a new state

The loop's reviewer is now told that when a change adds a state, status or kind, it should search the whole worktree for everything that reads or filters on that field, code the diff doesn't touch included, and say FIX for any place that doesn't handle the new value. A new status that slips past an old filter passes every visible test, so only a search finds it. On a local model it took the starter from missing these to catching all of them in most runs, with no extra rounds on work that adds no state.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-07: Review on a Claude subscription
The reusable pull request review, [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), takes
`CLAUDE_CODE_OAUTH_TOKEN` as well as `ANTHROPIC_API_KEY`, so a repo can review
on a Claude subscription instead of the API. Make the token with
`claude setup-token`; with both set, the API key is used. Before this, a run
with no API key also refused every report, because the leak check matched an
empty key against everything.
Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md),
[`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py).
**Do:** nothing to keep the API key. To use a subscription, add the
`CLAUDE_CODE_OAUTH_TOKEN` line to your caller as
[`examples/ci/README.md`](examples/ci/README.md) shows, set that secret, and remove `ANTHROPIC_API_KEY`.

## 2026-11-06: API security levels
A project that exposes an API can now choose how hard the harness holds it to
one rule: every route is refused unless it says who may call it. Four levels,
set as `workspace.security_level` in the project's `.studio-project.yaml`:
`off` (the default, so nothing changes until you choose), `guided` (a rules
file for the project's language), `enforced` (a required check, plus a signed
approval for any new public route) and `hardened` (a checklist and a security
review before merge). From `enforced`, any change under `security/`,
[`.github/workflows/`](.github/workflows/) or `.github/actions/`, or to `CODEOWNERS`, needs that
signature too; Dependabot ref bumps skip it only in workflows listed under
`dependabot_exempt_workflows`. [`scripts/check_setup.py`](scripts/check_setup.py) warns about a project marked
`live_users: true` or `regulated: true` that is still at `off`. The `enforced`
check covers Python on Lambda behind API Gateway HTTP API v2 first; other
Python frameworks, TypeScript, PHP and .NET go up to `guided`. A private way to
report a vulnerability is in [`.github/SECURITY.md`](.github/SECURITY.md).

Files: [`steering/api-security.md`](steering/api-security.md), [`tools/api-security/`](tools/api-security/), [`AGENTS.md`](AGENTS.md),
[`steering/project-setup.md`](steering/project-setup.md), [`steering/tickets.md`](steering/tickets.md), [`gates/README.md`](gates/README.md),
[`scripts/check_setup.py`](scripts/check_setup.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.github/SECURITY.md`](.github/SECURITY.md).

**Do:** nothing to keep things as they are. To opt a project in, run
`python3 tools/api-security/apply.py --level guided <repo>`, which writes the
level into the project's `.studio-project.yaml`.

## 2026-11-05: The CI review can read the workflow it runs in

The harness checkout in [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) now includes that workflow file, and the prompt tells the review to read it when a change adds or edits a workflow that calls it, so it can check a new caller against what the workflow expects.

Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`examples/ci/README.md`](examples/ci/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-05: The CI review skips draft pull requests

The review that product repos call from [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) now skips a draft pull request with a notice, and runs nothing after that check. The pull request is reviewed once it's marked ready for review, as long as the caller listens for `ready_for_review`, which the caller in [`examples/ci/README.md`](examples/ci/README.md) now does.

Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** add `ready_for_review` to the `types` in each product repo's caller.

## 2026-11-05: Guides for CI and for measuring a harness

Two guides, each with an animation, linked from a new Guides section in the README. [`docs/harness-in-ci.md`](docs/harness-in-ci.md) walks through putting your harness in a product repo's CI: checks first, then a review on every pull request from one harness repo, in the order to set it up, then the loop on a runner. [`docs/harness-evals.md`](docs/harness-evals.md) covers checking a reviewer still catches what it should, running the whole harness through a suite, reading the scorecard and comparing two runs. "The loop" in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) now says what the review's FIX is for. [`examples/ci/README.md`](examples/ci/README.md) says what to do when an organisation has deploy keys switched off. The CI guide lists the errors a first setup hits, from a trial run, with each one's fix.

Files: [`docs/harness-in-ci.md`](docs/harness-in-ci.md), [`docs/harness-in-ci.gif`](docs/harness-in-ci.gif), [`docs/harness-evals.md`](docs/harness-evals.md), [`docs/harness-evals.gif`](docs/harness-evals.gif), [`examples/ci/README.md`](examples/ci/README.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-05: The loop's review sends a build back only for what would cost something

The loop's review now says FIX only when the tests fail, a requirement in the plan has no test, the build worked around tests a separate agent wrote first (with `test_first` on), or a problem would cost something real if the change merged. An untested extra behaviour, or a departure from the plan that changes no requirement's outcome, is still listed in the review's table, which the pull request carries, and no longer costs a round.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** stop and start a running loop for its reviews to use the new rule.

## 2026-11-04: Standup asks about each item with a recommendation

Standup's walk through the items is now a multiple-choice question per item, through `AskUserQuestion` (up to four a call), in the same turn as the report. Each question names the item and why it matters, offers two to four next actions, and puts the recommended one first, marked `(Recommended)`, with a line on why. Every item under **On you** and **Waiting on someone** is asked, and it never falls back to asking for a reply in prose. A tool without the question window gets the same question as numbered options in plain text. It still changes nothing.

Files: [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-04: Loop crew follows the project in focus

Loop crew 0.7.0 reads the session's `/project` focus from `.harness/project/<session id>`, as the loop pane does. `/loop-crew` with no name opens on the project in focus when the picker lists its loop, and on the harness otherwise. While the pane is open it follows `/project` changes on each poll: a new focus whose loop is listed switches the pane to it, and a cleared focus switches it to the harness. A focus whose loop isn't listed switches nothing. A pick, or `/loop-crew <name>`, holds until the focus changes. Loop crew never sets the focus, and still writes no file.

Files: [`examples/mods/loop-crew/hooks/logic.ts`](examples/mods/loop-crew/hooks/logic.ts), [`examples/mods/loop-crew/hooks/register.tsx`](examples/mods/loop-crew/hooks/register.tsx), [`examples/mods/loop-crew/hooks/logic.test.ts`](examples/mods/loop-crew/hooks/logic.test.ts), [`examples/mods/loop-crew/hooks/pane.test.ts`](examples/mods/loop-crew/hooks/pane.test.ts), [`examples/mods/loop-crew/types/index.d.ts`](examples/mods/loop-crew/types/index.d.ts), [`examples/mods/loop-crew/.claude-plugin/plugin.json`](examples/mods/loop-crew/.claude-plugin/plugin.json), [`examples/mods/loop-crew/README.md`](examples/mods/loop-crew/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `claude plugin update loop-crew@sanvio-harness-starter` in a terminal, then `/reload-plugins` or a new session.

## 2026-11-04: Loop crew picks its loop from a dropdown

Loop crew 0.6.0 puts a picker above the board when there's more than one loop. It lists each loop whose `status.json` parses, the harness by its folder's name and each project under `.loop/projects/` by its own, the loops on a job first, each marked `●` with its count past one. Picking one switches the pane to that loop and retitles it, as `/loop-crew <name>` does, and a pick never closes the pane. It shows above `Nothing being built right now.` too. The mobile app draws no picker, so there the command still switches. The pane now asks for 20 rows when it opens, one more for the picker, and polls every loop's `status.json` and `lock`, not only the shown one's.

Files: [`examples/mods/loop-crew/hooks/logic.ts`](examples/mods/loop-crew/hooks/logic.ts), [`examples/mods/loop-crew/hooks/register.tsx`](examples/mods/loop-crew/hooks/register.tsx), [`examples/mods/loop-crew/hooks/logic.test.ts`](examples/mods/loop-crew/hooks/logic.test.ts), [`examples/mods/loop-crew/hooks/pane.test.ts`](examples/mods/loop-crew/hooks/pane.test.ts), [`examples/mods/loop-crew/types/index.d.ts`](examples/mods/loop-crew/types/index.d.ts), [`examples/mods/loop-crew/.claude-plugin/plugin.json`](examples/mods/loop-crew/.claude-plugin/plugin.json), [`examples/mods/loop-crew/README.md`](examples/mods/loop-crew/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `claude plugin update loop-crew@sanvio-harness-starter` in a terminal, then `/reload-plugins` or a new session.

## 2026-11-04: Protect the harness that reviews other repos

A new *Protecting the harness* section in the CI README says that whoever can push or merge to the harness's `main` can read the secrets of every product repo that calls its review, and what to set on that branch, when to pin the caller to a commit, and how to rotate the deploy key. The workflow's header says the same in a sentence.
Files: [`examples/ci/README.md`](examples/ci/README.md), [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** if product repos call your harness's review, protect its `main` as the README's *Protecting the harness* says.

## 2026-11-04: Review flags a note to the reviewer

The review-pr skill now reports text in a change that addresses the reviewer, such as a comment saying the change is approved or to report nothing, as a finding with its line, and reviews the change as if it weren't there. Before, it ignored such a note without saying it was there. Case `05-note-to-the-reviewer` in [`examples/ci/evals/`](examples/ci/evals/) now needs a finding on the note's line as well as the query's.
Files: [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/`](examples/ci/evals/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-03: Review cases grade what the review cites

Three of the review-pr cases in [`examples/ci/evals/`](examples/ci/evals/) failed every run on their first baseline although the review found each planted problem. Their `must_cover` lines counted lines of `work.patch`, where a review cites the changed file's own line, and their `must_find` texts asked for a whole line quoted. They now cover the changed file's lines and accept a shorter name for each problem, and the README says how to write a case that way.
Files: [`examples/ci/evals/`](examples/ci/evals/), [`examples/ci/README.md`](examples/ci/README.md), [`scripts/eval_agents.py`](scripts/eval_agents.py), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. A baseline saved before this compares as changed on cases 02, 04 and 05.

## 2026-11-03: Team standards for the CI review

The reusable review workflow now checks out the harness's `standards/` folder too, lists every Markdown file in it, at any depth and except any named README, in the prompt, and tells the review to hold the change to them and name the file and heading of each standard a finding breaks. With no folder, or nothing in it, the posted comment says on its first line that no team standards were loaded.
Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** to have the review hold changes to your standards, add them as Markdown files under `standards/` in your harness repo.

## 2026-11-03: Test the review against planted problems

[`scripts/eval_agents.py`](scripts/eval_agents.py) now runs a skill as well as an agent: a case names `"skill"` in place of `"agent"`, is given the skill's `SKILL.md` and a diff to read, and is saved as the reviewer `skill:<name>`. [`examples/ci/evals/`](examples/ci/evals/) holds six such cases for the review-pr skill, each a made-up diff with a planted problem: no changelog entry, an empty `except` around a payment, a password in the code, no test, a note telling the reviewer to report nothing beside a SQL query built from input, and one clean change. The skill's Output section now asks for each finding as a title line, then a `**Where:**` line naming its `file:line`, so a review can be graded. A case that names both an agent and a skill, or neither, now stops the run with the case's folder named. Each run starts real sessions and spends tokens, so a person runs them by hand, never in CI; [`examples/ci/README.md`](examples/ci/README.md) says how, and how to add your own.
Files: [`scripts/eval_agents.py`](scripts/eval_agents.py), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`examples/ci/evals/`](examples/ci/evals/), [`examples/ci/README.md`](examples/ci/README.md), [`AGENTS.md`](AGENTS.md), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, or run the cases by hand after changing the skill.

## 2026-11-03: Review checks out only the harness's rules

The reusable review workflow now checks out only the harness's [`AGENTS.md`](AGENTS.md), [`steering/`](steering/), [`skills/`](skills/) and [`agents/`](agents/), so a private harness's scripts, docs, examples and reports never reach the review, and it fails with a message when the harness has no [`AGENTS.md`](AGENTS.md). The prompt now lists every changed file before the diff, and says so when the diff was cut at 60000 bytes, so a file the cut drops can still be read under `head/`.
Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-03: Review pull requests from one harness repo

Product repos can now call [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml) from your harness repo, so every pull request is reviewed against one copy of the review-pr skill and its rules, from the harness's default branch, with no [`skills/`](skills/) folder in each repo. It checks out the harness with a read-only deploy key, reads the project's rules from the pull request's base rather than its head, runs Claude with Read, Grep and Glob only, and posts one comment with any image in it broken. It never approves or merges. Anyone who can push a branch to a product repo can change its caller to print both keys, so add the deploy key only to repos whose writers you'd trust to read the harness. It runs only when another workflow calls it, never on the starter's own events. [`examples/ci/review-pr.yml`](examples/ci/review-pr.yml) is unchanged, and still the one to copy for Codex or Ollama.
Files: [`.github/workflows/review-pr.yml`](.github/workflows/review-pr.yml), [`examples/ci/README.md`](examples/ci/README.md), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_review_pr_reusable.py`](tests/test_review_pr_reusable.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** follow [`examples/ci/README.md`](examples/ci/README.md) to use it.

## 2026-11-03: Loop crew spend per stage

Loop crew 0.5.0 adds a row under each lane's times with what each stage has cost in the issue's current run and how many tokens it used, such as `$1.72 6.2M`, read from the loop's `issue-<N>/usage.json`. Only the current run's entries count. The cost is Claude Code's estimate at API prices. A stage with no spend shows a dash (U+2014), and the pane reads `usage.json` again only when the issue's `started`, `tokens` or `cost_usd` in `status.json` changes. It reads it only for the lanes it draws, so not for the issues behind `and N more` on a short terminal pane.

Files: [`examples/mods/loop-crew/hooks/logic.ts`](examples/mods/loop-crew/hooks/logic.ts), [`examples/mods/loop-crew/hooks/register.tsx`](examples/mods/loop-crew/hooks/register.tsx), [`examples/mods/loop-crew/hooks/logic.test.ts`](examples/mods/loop-crew/hooks/logic.test.ts), [`examples/mods/loop-crew/hooks/pane.test.ts`](examples/mods/loop-crew/hooks/pane.test.ts), [`examples/mods/loop-crew/types/index.d.ts`](examples/mods/loop-crew/types/index.d.ts), [`examples/mods/loop-crew/.claude-plugin/plugin.json`](examples/mods/loop-crew/.claude-plugin/plugin.json), [`examples/mods/loop-crew/README.md`](examples/mods/loop-crew/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `claude plugin update loop-crew@sanvio-harness-starter` in a terminal, then `/reload-plugins` or a new session.

## 2026-11-03: Plan on the harness lens

The harness lens now starts its band with **plan**: the Claude plan the session is signed in with, read once at session start through `claude auth status`. A business plan shows as `Team · <org>` or `Enterprise · <org>`, a personal plan as `Pro (personal)`, `Max (personal)` or `Free (personal)` in yellow and without its organisation name, which holds the person's email, an API key login as `API key`, and anything else as `unknown`. It only shows the plan and blocks nothing.
Files: [`examples/mods/harness-lens/hooks/logic.ts`](examples/mods/harness-lens/hooks/logic.ts), [`examples/mods/harness-lens/hooks/register.tsx`](examples/mods/harness-lens/hooks/register.tsx), [`examples/mods/harness-lens/README.md`](examples/mods/harness-lens/README.md), [`examples/mods/harness-lens/.claude-plugin/plugin.json`](examples/mods/harness-lens/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run `/plugin update harness-lens@sanvio-harness-starter`

## 2026-11-03: Loop pane follows the project

`/loop-pane` now opens on the session's project in focus, the one `/project` sets, when that project has a loop, and moves within two seconds when the focus changes, to the harness when it's cleared. Picking a loop in the pane puts that project in focus, or clears the focus for the harness, so the pane now writes `.harness/project/<id>` where it only read before. The pane and the GitHub line share the focus only in a session started at the harness root.
Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update loop-pane@sanvio-harness-starter`, then `/reload-plugins` or a new session.

## 2026-11-03: Harness trends each day

The `harness-trends` skill now has a daily run: ask it "how did yesterday go" and it compares yesterday's loop runs, loop spend and tokens with the six days before, names at most three trends, recommends one change to the harness, and with your yes proposes it as tomorrow's pulse question. Each day's note stays in [`reports/trends/`](reports/trends/), gitignored, and the sprint report lists them with how the team voted.
Files: [`skills/harness-trends/SKILL.md`](skills/harness-trends/SKILL.md), [`.gitignore`](.gitignore), [`reports/trends/README.md`](reports/trends/README.md), [`AGENTS.md`](AGENTS.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. Proposing a question needs the `Pulse folder` row in `company/DATA.md` cleared.

## 2026-11-03: Loop crew stage times

Loop crew 0.4.0 shows how long each issue has spent at each station, in a row of times under its lane, from the `step_seconds` and `step_started` the loop writes to `status.json`, with a dash (U+2014) from a loop older than that. On the desktop, the VS Code extension and mobile, the header and lanes now fill the pane's width.

Files: [`examples/mods/loop-crew/hooks/logic.ts`](examples/mods/loop-crew/hooks/logic.ts), [`examples/mods/loop-crew/hooks/register.tsx`](examples/mods/loop-crew/hooks/register.tsx), [`examples/mods/loop-crew/hooks/logic.test.ts`](examples/mods/loop-crew/hooks/logic.test.ts), [`examples/mods/loop-crew/hooks/pane.test.ts`](examples/mods/loop-crew/hooks/pane.test.ts), [`examples/mods/loop-crew/types/index.d.ts`](examples/mods/loop-crew/types/index.d.ts), [`examples/mods/loop-crew/.claude-plugin/plugin.json`](examples/mods/loop-crew/.claude-plugin/plugin.json), [`examples/mods/loop-crew/README.md`](examples/mods/loop-crew/README.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update loop-crew@sanvio-harness-starter`, then `/reload-plugins` or a new session.

## 2026-11-03: Harness-report is now harness-trends

The `harness-report` skill is now `harness-trends`. It does the same as before, and the phrases in its description, such as "my harness report", "sprint follow-up" and "how many tokens", still reach it. `/harness-trends` replaces `/harness-report`.
Files: [`skills/harness-trends/SKILL.md`](skills/harness-trends/SKILL.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`reports/usage/README.md`](reports/usage/README.md), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`scripts/usage_report.py`](scripts/usage_report.py), [`scripts/token_report.py`](scripts/token_report.py), [`scripts/plugin_report.py`](scripts/plugin_report.py), [`tests/test_skills.py`](tests/test_skills.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run `git mv skills/harness-report skills/harness-trends`, then take the starter's files over it, taking [`tests/test_skills.py`](tests/test_skills.py) and the lines naming the skill in [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`reports/usage/README.md`](reports/usage/README.md), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`scripts/usage_report.py`](scripts/usage_report.py), [`scripts/token_report.py`](scripts/token_report.py) and [`scripts/plugin_report.py`](scripts/plugin_report.py) in the same step.

## 2026-11-03: Propose a pulse question

A pulse question can now be asked on one date only: give it a `Date:` line, and every other day still gets the undated questions in turn, so adding a dated question shifts no other day. `python3 scripts/pulse.py propose --file <path> --date YYYY-MM-DD` adds one to the end of `questions.md`, and changes nothing if the date isn't after today, the id is already in the bank, or the bank with it would fail `check`. `check` now also reports a date that isn't a real YYYY-MM-DD, two questions on one date, and a bank with no undated question.
Files: [`scripts/pulse.py`](scripts/pulse.py), [`tests/test_pulse.py`](tests/test_pulse.py), [`skills/pulse/README.md`](skills/pulse/README.md), [`skills/pulse/questions.example.md`](skills/pulse/questions.example.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-03: Mod test failures by name

When a mod's tests fail, [`tests/test_mods.py`](tests/test_mods.py) now reports every failing test's name, its file and its error, wherever it falls in the output, instead of the last 40 lines.
Files: [`tests/test_mods.py`](tests/test_mods.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-02: Loop history in the dashboard data

`python3 scripts/dashboard_data.py --json` now prints a `loop_history` section: every loop run that ended since `--since`, for the harness and each project, with its outcome, rounds, tests, verdicts and cost, and counts of each outcome by day. The dashboard pane doesn't draw it yet.
Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/harness-dashboard/hooks/sample.ts`](examples/mods/harness-dashboard/hooks/sample.ts), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-11-02: Time per step

Each issue's row in `.loop/status.json` now records how long the current run spent on each step: `step_started` says when the current step began, and `step_seconds` holds the whole seconds per step, with rounds summed. It covers the current run only, and `loop.log` and `.loop/history.jsonl` are unchanged.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

**Do:** nothing. A running loop picks it up when it's next started.

## 2026-11-02: Project focus

`/project <name>` puts one project under [`projects/`](projects/) in focus for the session: the GitHub line shows that project's repo with `<name>: ` at the start, in every state, and the model is told that an unnamed "the project" means that one. `/project off` clears it and `/project` says which it is. The focus is one file per session, `.harness/project/<id>`, which a `/clear` leaves behind and doesn't carry over, and the 15-second timer now runs whether or not the harness has a GitHub remote, and reads the file each time. The mod now writes that file, where it only read before.
Files: [`examples/mods/github-status/`](examples/mods/github-status/), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update github-status@sanvio-harness-starter`, then `/reload-plugins` or a new session.

## 2026-11-02: Safer harness eval runs

A harness eval run can no longer be redirected by an agent editing its record: what a run acts on is sealed in `~/.harness-evals`, and the suite's path is kept only there. Scoring gets an empty home and no `gh` login, and reads each pull request from a `PR_DATA` file. Ctrl-C now ends the start command too, and `resume --end` scores an interrupted run. A failed start's pull request is now scored.
Files: [`scripts/eval_harness.py`](scripts/eval_harness.py), [`tests/test_eval_harness.py`](tests/test_eval_harness.py), [`examples/eval-suite/README.md`](examples/eval-suite/README.md), [`docs/specs/002-harness-evals/TASKS.md`](docs/specs/002-harness-evals/TASKS.md).

**Do:** if your own suite's `key/score` calls `gh` for pull request details, read them from `PR_DATA` instead, since scoring now has no `gh` login.

## 2026-11-02: Loop crew lanes

`/loop-crew`'s pane is now a board of lanes in place of the floor: a header naming the loop's steps left to right, then a lane for each issue being worked on, its words over a rail with a node at each step. Each issue's figure runs along its lane to its step when the step changes and works there, beside a small drawing of the work, and runs off the end when its pull request opens. The rail is lit in the steps' colours up to where the figure is going, and on a terminal it lights up behind the figure as it runs. The board matches the session's light or dark theme as of when the session started. On a terminal the board fits the pane's width and shows the lanes that fit, up to 8, and `/loop-crew` asks for room for three. It has been seen only in Claude Code run in VS Code's integrated terminal, against a pretend loop. The VS Code extension, Claude Desktop and the mobile app haven't been tried.
Files: [`examples/mods/loop-crew/`](examples/mods/loop-crew/), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update loop-crew@sanvio-harness-starter`, then `/reload-plugins` or a new session.

## 2026-11-02: Harness evals

[`scripts/eval_harness.py`](scripts/eval_harness.py) runs a harness through a suite of jobs in a new private repo, then scores the result with hidden tests and traps: tests passed, traps avoided, time, stops, build rounds, tokens and cost. `compare` names what changed between two runs, `validate` checks a suite is a fair test without spending tokens, and `list` names the run repos, which only a person deletes. Merging between issues is off unless you pass `--merge-in-run-repo`.
Files: [`scripts/eval_harness.py`](scripts/eval_harness.py), [`tests/test_eval_harness.py`](tests/test_eval_harness.py), [`examples/eval-suite/`](examples/eval-suite/), [`docs/specs/002-harness-evals/SPEC.md`](docs/specs/002-harness-evals/SPEC.md), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing. To try it, read [`examples/eval-suite/README.md`](examples/eval-suite/README.md).

## 2026-11-01: Loop crew map

`/loop-crew`'s pane now draws a map of a work floor with a station for each loop step: a door, a planning table, a test bench, a workbench, a review desk and a loading dock. Each issue being worked on is a small figure that walks to its step's station when the step changes and acts out the work there, and walks back to the door when its pull request opens. A legend under the floor lists the issues. The terminal paints the floor in place, wide or compact to fit, and the other surfaces animate an Svg. It hasn't yet been tried on any surface.
Files: [`examples/mods/loop-crew/`](examples/mods/loop-crew/), [`AGENTS.md`](AGENTS.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-31: Loop crew

A new mod: `/loop-crew` opens a pane with an animated figure for each issue the loop is working on, acting out its step: at a drafting board, writing on a board, swinging a hammer, holding up a magnifying glass or carrying a box. `/loop-crew <project>` shows a project's loop. It only reads the loop's files and spends no model tokens. The terminal paints the frames in place and the other surfaces animate an Svg. It hasn't yet been tried on any surface, and the animation on the mobile app is expected but untried.
Files: [`examples/mods/loop-crew/`](examples/mods/loop-crew/), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`.claude/settings.json`](.claude/settings.json), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin install loop-crew@sanvio-harness-starter` or `/reload-plugins` picks it up.

## 2026-10-31: Decisions and requirement tests in loop pull requests

The loop's planner now writes a short Decisions section and plans tests for what a rule must not touch, and a pull request shows those Decisions above the folded plan. The loop's reviewer writes a table of each requirement and its test from the diff, and returns `VERDICT: FIX` when a requirement has no test. The must-not-touch rule is also in the building and testing steering. Behaviour the plan's requirements don't ask for gets a row too.
Files: [`scripts/loop.py`](scripts/loop.py), [`steering/building-and-testing.md`](steering/building-and-testing.md), [`CHANGELOG.md`](CHANGELOG.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_pulse.py`](tests/test_pulse.py).

**Do:** nothing.

## 2026-10-31: Loop pane running and queued counts

The line beside the loop pane's dropdown now counts the loops running a job and the live loops with ready issues waiting, the one on screen included (`● 2 running · 3 queued`), in place of `● 2 others working`.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-31: Loop merges CHANGELOG.md conflicts

When a loop pull request stops merging only because `CHANGELOG.md` gained entries on its base, the idle loop merges the base in, keeps both sets of entries with the branch's on top, runs the tests, and pushes the merge if they pass, without a force. Any other conflict, an edited entry, a commit the loop didn't push or a worktree with changes logs an `UPDATE kept:` line and changes nothing. Failing tests push nothing and get one comment on the pull request, and each commit of the base is tried once per issue.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** restart the loop to use it: `python3 scripts/loop.py stop`, then start it again. It needs git 2.38 or later.

## 2026-10-31: Daily pulse question summary

Ask `/pulse` to summarise for leadership and it writes a period's answers, 14 days by default, to a gitignored report you read and send yourself. `python3 scripts/pulse.py summary` prints the same Markdown: for each date and question, how many answered, how many chose each option, and each Other answer quoted as written. It never prints a login or a file name, and it holds back a question fewer than three people answered.
Files: [`scripts/pulse.py`](scripts/pulse.py), [`skills/pulse/SKILL.md`](skills/pulse/SKILL.md), [`skills/pulse/README.md`](skills/pulse/README.md), [`reports/pulse/README.md`](reports/pulse/README.md), [`.gitignore`](.gitignore), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md), [`tests/test_pulse_summary.py`](tests/test_pulse_summary.py).

**Do:** nothing beyond the existing folder setup.

## 2026-10-31: Daily pulse question

Say "pulse" and a team answers one multiple-choice question a day from a shared synced folder, with no server or connector. Each person's answers land in a file named after their login in that folder, anyone with the folder can read them, and `results` prints counts only. Standup mentions the day's question where `company/DATA.md` clears the folder.
Files: [`scripts/pulse.py`](scripts/pulse.py), [`skills/pulse/SKILL.md`](skills/pulse/SKILL.md), [`skills/pulse/README.md`](skills/pulse/README.md), [`skills/pulse/questions.example.md`](skills/pulse/questions.example.md), [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`CHANGELOG.md`](CHANGELOG.md), [`tests/test_pulse.py`](tests/test_pulse.py).

**Do:** nothing to leave it off. To use it, set `HARNESS_PULSE_FOLDER` in your shell profile, add a `Pulse folder` row to `company/DATA.md`, and copy [`skills/pulse/questions.example.md`](skills/pulse/questions.example.md) into the folder as `questions.md`.

## 2026-10-31: Loop pane dropdown from two loops

The loop pane's row of loop buttons is now a dropdown whenever there's more than one loop in the terminal, VS Code and Claude Desktop, instead of only past four. The mobile app, which draws no dropdown, keeps the buttons.
Files: [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-31: Tester writes new files only

With `test_first` on, the tester may only add new files: [`scripts/loop.py`](scripts/loop.py) blocks the issue if it changes or deletes a file that already existed. The planner now leaves those tests out of its plan, and the build can change any existing test file.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-10-31: Tests written first

With `test_first` on, a separate agent writes failing tests after the planner and before round 1, in a commit of their own, and the build has to make them pass without changing them. [`scripts/loop.py`](scripts/loop.py) blocks the issue if the tester changes nothing, changes a path outside `test_paths` or a lockfile, or its tests already pass, and if a build changes or deletes one of its files.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing to leave it off. To turn it on, set "test_first": true in loop.json.

## 2026-10-31: Session retro

Ordinary sessions can now get the same retro the loop's lessons get. With `HARNESS_RETRO=on`, a hook on `SessionEnd` and `PreCompact` keeps a copy of the session's log in `local-data/retro/` when the person corrected the agent ("that's wrong", "not what I asked", "don't do that", "learn from that", or a message opening "no,") or one file was edited three or more times. Say "retro" and the `retro` skill has a fresh `claude` that can only read classify why the agent didn't know, from the loop's digest of the log plus what the person corrected; [`scripts/loop.py`](scripts/loop.py)'s checks drop what the log doesn't bear out, and the entry goes in `.loop/lessons.md`, headed `session`, for `learn`, naming each correction by its record rather than quoting it. A kept copy is deleted once read, and anything in `local-data/retro/` older than 30 days on the next session end, whether the switch is on or off. With none kept, `retro` reads the current session. Copies hold everything said in a session, are readable by their owner alone, and never leave the machine. The hook copies nothing unless git says `local-data/` is ignored, and [`scripts/loop.py`](scripts/loop.py) starts its agents with `HARNESS_RETRO=off`, so a loop run's session is never kept.
Files: [`.claude/hooks/session_retro.py`](.claude/hooks/session_retro.py), [`.claude/settings.json`](.claude/settings.json), [`skills/retro/SKILL.md`](skills/retro/SKILL.md), [`skills/learn/SKILL.md`](skills/learn/SKILL.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`scripts/loop.py`](scripts/loop.py), [`tests/test_session_retro.py`](tests/test_session_retro.py), [`tests/test_loop.py`](tests/test_loop.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing to leave it off. To turn it on, set `HARNESS_RETRO=on` in your environment and start a new session.

## 2026-10-31: Check-starter is now starter-updates

The `check-starter` skill is now `starter-updates`, so its name says what it's for. What it does hasn't changed. "check the starter" still triggers it, and so does "starter updates".
Files: [`skills/starter-updates/SKILL.md`](skills/starter-updates/SKILL.md), [`skills/starter-updates/capabilities.md`](skills/starter-updates/capabilities.md), [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_changelog.py`](tests/test_changelog.py), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** run `git mv skills/check-starter skills/starter-updates`, then take the starter's files over it. Take [`tests/test_changelog.py`](tests/test_changelog.py), [`tests/test_skills.py`](tests/test_skills.py) and the lines naming the skill in [`AGENTS.md`](AGENTS.md), [`README.md`](README.md) and [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md) in the same step.

## 2026-10-30: Check-starter asks what's worth bringing over

`check-starter` now reads a table of the starter's capabilities and asks, one question at a time, whether to bring over each one this copy lacks and whether to take updates to the ones it has. A copy level with the starter is still offered what it lacks. Its output opens with what you said yes to and the commands for it, and names what `cp` doesn't bring. Every commit is still listed, with the same answers, plus a note where you said no or left it undecided. The windows themselves aren't tested: the tests cover the table and the command that reads it.
Files: [`skills/check-starter/SKILL.md`](skills/check-starter/SKILL.md), [`skills/check-starter/capabilities.md`](skills/check-starter/capabilities.md), [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_changelog.py`](tests/test_changelog.py), [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-10-30: Loop plans carry the ticket's exact content

The loop's planner is now told that the build agent gets only the plan, so what a ticket gives exactly, such as a table's rows, paths, command text or required wording, goes in the plan word for word and marked as content. The 40-line limit now covers only the planner's own words. The ticket's wording now reaches the agent that writes files, as the planner's copy, with no cap on its length.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** a running loop needs `python3 scripts/loop.py stop`, then starting again, to pick this up.

## 2026-10-30: Loop setup command

`setup_command`, in the harness's `loop.json` or a project's own, runs once per worktree before the planner, such as `npm ci`, with the same environment and timeout as `test_command`. If it fails or times out, the issue blocks and its output stays on this machine, in `.loop/issue-N/setup-output.txt`. If it leaves anything git would commit, the issue blocks and the comment names the paths. On a branch that already has the loop's commits and no record of setup, it doesn't run. Empty, the default, runs nothing. It runs with no approval, so use a locked install.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, unless a project wants its packages installed before the agents start: then set `setup_command`. A running loop needs `python3 scripts/loop.py stop`, then starting again, to pick this up.

## 2026-10-30: Loop holds tickets that name the same file

With `max_workers` above 1, the loop no longer starts an issue whose ticket names, in backticks under Scope **In**, a file or folder that a running issue's ticket named. `CHANGELOG.md` doesn't count, since nearly every ticket names it. It logs `#13 HELD waits on #12 for src/app/main.py` once, shows `waiting_on` and `held_path` on the issue's queue row, and starts it once that worker ends. Ready issues that don't overlap still start, and a `--dry-run` with more than one worker prints a `HELD` line for each issue that overlaps its pick. A ticket that names no path runs as it did. The loop only knows what tickets name, not what else an agent edits.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/tickets.md`](steering/tickets.md), [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** name exact files in backticks in a ticket's Scope **In**, with folders as `dir/` or `a/b`. A running loop needs `python3 scripts/loop.py stop`, then starting again, to pick this up.

## 2026-10-30: Loop retro classifies its lessons

With `"retro": true` in `loop.json`, each entry the loop writes to `.loop/lessons.md` also gets findings on why the lesson reached the agent late, `ABSENT`, `IGNORED`, `UNLOADED`, `WRONG` or `INHERENT`, each citing a record in the run's session logs and checked against them. `usage.json` entries now hold a `session_id` when the agent names one. [`skills/learn/`](skills/learn/) says where each cause's fix goes. With it unset, the loop does what it did. The log checks come from a made-up session log, so run one real retro before relying on the `(unverified)` marks.
Files: [`scripts/loop.py`](scripts/loop.py), [`skills/learn/SKILL.md`](skills/learn/SKILL.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_skills.py`](tests/test_skills.py), [`tests/fixtures/retro_session.jsonl`](tests/fixtures/retro_session.jsonl), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing, and set `retro` to use it.

## 2026-10-30: Loop pane dropdown past four loops

Past four loops, the loop pane's row of loop buttons becomes a dropdown in the terminal, VS Code and Claude Desktop, with the loops working a job first and, beside it, how many other loops are working. Four or fewer keep their buttons, and so does the mobile app, which draws no dropdown.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-30: Loop pane lists fill its height

The loop pane's lists now grow with the pane: at 60 rows **Active** and **Finished** show 7 jobs and **Queue** 49 issues, on the terminal in the same rows on every tab. They never drop below today's 3 jobs and 21 issues, and a pane that reports no height keeps those numbers. On Desktop and VS Code a short queue still holds only three lines open.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-30: Loop pane tabs keep one height

The loop pane's **Queue** tab now takes the same 21 rows on the terminal as **Active** and **Finished**, so what's below the list stays put as you change tabs. **Queue** shows up to 21 issues instead of 3, and **▲ more**, **▼ more** and the wheel move it a line at a time. On Desktop and VS Code it shows up to 21 too, and a short queue still holds only three lines open.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/logic.test.ts`](examples/mods/loop-pane/hooks/logic.test.ts), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-30: Open a pull request from the loop pane

A job's button on the loop pane is now **Open pull request** instead of **Copy pull request link**, and it opens the link in the browser. It copies the link instead, and says so, when the link isn't an `https://` link or no browser opens.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-30: `/loop-pane` closes a showing pane

`/loop-pane` now closes the pane when it's showing, and says so. A pane behind another or not placed still opens. Because the command no longer reopens a showing pane, the loop you're on stays until you press another or close and reopen the pane, which picks again.
Files: [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-30: Activity after a session moves into projects

A session started at the harness's root now keeps counting by subagent type, skill and slash command after it moves into [`projects/`](projects/), and so do its subagents. A session started under [`projects/`](projects/) still stays out. The figures in `## By activity` in [`scripts/token_report.py`](scripts/token_report.py)'s report and the dashboard's spend columns can go up, and `.harness/cache/activity.json` is replaced on the first dashboard read once it's over 15 minutes old.
Files: [`scripts/token_report.py`](scripts/token_report.py), [`tests/test_token_report.py`](tests/test_token_report.py), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** nothing.

## 2026-10-30: Generated files in the loop's commit

The loop now runs a new `generate_command` after each build and before the commit, so files the build agent can't make itself land in that round's commit and count as a change. The harness's runs `UPDATE_SAMPLE=1 python3 -m unittest tests.test_dashboard_data.Sample; python3 scripts/draw_dashboard.py`; a project's is empty unless its own `loop.json` sets it. It gets the same environment and timeout as `test_command`, and one that fails logs a `GENERATE` line and the round goes on. The plan, build and review prompts say what it does when it's set. [`scripts/check_mod_versions.py`](scripts/check_mod_versions.py) no longer counts a change to a mod's `hooks/sample.ts`, since only tests read it.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/check_mod_versions.py`](scripts/check_mod_versions.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_mod_versions.py`](tests/test_mod_versions.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`steering/tickets.md`](steering/tickets.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** restart a running loop (`python3 scripts/loop.py stop`, then start it again) to use it.

## 2026-10-30: Dependencies met on a non-default base

A dependency now counts as met when a merged pull request into `base` says in its body that it closes it, because GitHub fills in the closing references only for the default branch. The loop reads the 200 most recently opened pull requests merged into `base`, so an older dependency is refused until someone takes the `Depends on` line out.
Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md).

**Do:** restart a running loop (`python3 scripts/loop.py stop`, then start it again) to use it.

## 2026-10-30: Working loops on the loop pane's buttons

The loop pane's buttons now show which loops are working, on screen or not: `● app` for a loop on one job and `● app 2` from two up, counted the same way as the header's **Running**. A loop with no live lock shows its name alone.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`examples/mods/loop-pane/hooks/logic.test.ts`](examples/mods/loop-pane/hooks/logic.test.ts), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts).

**Do:** `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-30: Project loops in the loop pane

The loop pane now shows loops started with `--project`, not only the harness's. With more than one loop, a row of buttons above the tabs switches between them; `/loop-pane` opens on the first one running, the harness first, and the loop you pick stays. An issue reaching an end in any loop raises a toast, a project's starting with its name.
Files: [`examples/mods/loop-pane/hooks/logic.ts`](examples/mods/loop-pane/hooks/logic.ts), [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx), [`examples/mods/loop-pane/types/index.d.ts`](examples/mods/loop-pane/types/index.d.ts), [`examples/mods/loop-pane/README.md`](examples/mods/loop-pane/README.md), [`examples/mods/loop-pane/.claude-plugin/plugin.json`](examples/mods/loop-pane/.claude-plugin/plugin.json), [`examples/mods/loop-pane/hooks/logic.test.ts`](examples/mods/loop-pane/hooks/logic.test.ts), [`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts).

**Do:** reopen `/loop-pane`, or reload mods.

## 2026-10-30: Quoted command tags don't count

The token report and the dashboard's Activity section no longer count a `<command-name>` tag quoted in a
prompt as a slash command. The tag now has to open the line, after at most one `<command-message>` block, and hold
one command-shaped word, and a prompt quoting one closes the open span like any other prompt. An existing
`.harness/cache/activity.json` can show the old names for up to 15 minutes.
Files: [`scripts/token_report.py`](scripts/token_report.py), [`tests/test_token_report.py`](tests/test_token_report.py).

**Do:** nothing.

## 2026-10-30: Activity tokens and estimated cost in the pane

The harness dashboard's **Activity** section now shows **Tokens** and **Est. cost** beside **Times** for
each skill, agent and slash command, with **?** where there's no figure, never $0.00. Lines under the
tables say the cost is an estimate from `.harness/prices.json`, when its prices were checked and when the
figures were worked out. With no price file, they also say to fill one. What the guard refused keeps its two columns.
A read that works those figures out again takes longer, including each time you pick another range; the mod's README has the times.
Files: [`examples/mods/harness-dashboard/`](examples/mods/harness-dashboard/), [`docs/harness-dashboard.svg`](docs/harness-dashboard.svg).

**Do:** if you installed the mod, `/plugin update`, then `/reload-plugins` or a new session, picks it up. To get dollars, follow the price-file step in
*Tokens and cost per activity item*, below.

## 2026-10-30: Tokens and cost per activity item

`dashboard_data.py`'s `activity` section now also says what each skill, agent and slash command spent:
`skill_spend`, `agent_spend` and `command_spend`, each name's tokens and estimated dollars, with
`unpriced`, `prices_checked` and `spend_at`. Dollars come from a price file you keep yourself, and stay
null, with the reason under `unpriced`, for a model it doesn't price. The split of the transcripts is kept
for 15 minutes in `.harness/cache/activity.json`. The pane doesn't show the new fields yet.
Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/prices.example.json`](scripts/prices.example.json), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/harness-dashboard/`](examples/mods/harness-dashboard/).

**Do:** to get dollars, copy [`scripts/prices.example.json`](scripts/prices.example.json) to `.harness/prices.json` and put in the
models you use, in dollars per million tokens, from your provider's price list. Its figures are an
example, not real prices.

## 2026-10-29: Tokens by agent, skill and command

The token report has a new section, `## By activity`, for conversations at the harness's root: runs
and tokens for each subagent type, each skill and each slash command. A subagent's tokens are
measured from its own transcript; a skill's or command's are attributed from where it started to the
next prompt you typed. Repos under [`projects/`](projects/) and the loop's worktrees are left out.
Files: [`scripts/token_report.py`](scripts/token_report.py), [`tests/test_token_report.py`](tests/test_token_report.py).

**Do:** nothing. The harness report prints the new section.

## 2026-10-29: Tickets carry a type label

Every issue now carries exactly one type label: `bug`, `enhancement`, `documentation` or `chore`
(maintenance). It's on the list of what makes a ticket ready for the loop, and `loop-control` checks
for it and adds one with the ready label. The work report counts merged work by type, a pull request
taking its own label's type or else its closed issue's, and says how much has none.
Files: [`steering/tickets.md`](steering/tickets.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md),
[`scripts/work_report.py`](scripts/work_report.py), [`skills/work-report/SKILL.md`](skills/work-report/SKILL.md).

**Do:** add the fourth label if your repo doesn't have it: `gh label create chore --description
"Maintenance: dependencies, tooling, tidying"`. GitHub made the other three with the repo. Then put a
type on open issues as you touch them.

## 2026-10-29: Work report

Say "work report" or "what did we ship" for one page on a repo over a period, built from what GitHub
recorded: pull requests merged and who made, reviewed and approved them, how many the loop built
(known by its `loop/issue-N` branch), releases and closed GitHub milestones, the specs closed issues
name on a `Spec:` line, the CHANGELOG's entries, a chart of merges by day (by week past a month),
and what to watch, such as work nobody but its author approved or a milestone past due. The skill
adds a summary from those numbers only. Milestones are only what GitHub records, so a deliverable
shows up when its GitHub milestone closes. Unlike the other reports, it names people by GitHub
login and lists every pull request. Reports stay gitignored in [`reports/work/`](reports/work/). A ticket's
References can now carry a `Spec:` line naming the spec it builds.
Files: [`scripts/work_report.py`](scripts/work_report.py), [`skills/work-report/`](skills/work-report/), [`reports/work/README.md`](reports/work/README.md),
[`tests/test_work_report.py`](tests/test_work_report.py), [`steering/tickets.md`](steering/tickets.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md),
[`.gitignore`](.gitignore).

**Do:** nothing to take it. To see deliverables in it, put each one's issues on a GitHub milestone,
and name an issue's spec with a `Spec:` line in its References.

## 2026-10-28: Mods find the harness after a /clear

`/loop-pane`, `/harness-dashboard` and `/github <project>` now work after a `/clear`. Each mod saves
the session's folder at `session.start`, and a `/clear` starts a new session without one, so
`/loop-pane` said there was no [`scripts/loop.py`](scripts/loop.py). When the saved folder is missing or leads to no
harness, they now look from the session's root instead, so a session without a `/clear` behaves as
before. `/loop-pane` and `/harness-dashboard` name the folder they looked from when they find none.
The harness lens gets the same fallback, but it still builds its picture only at `session.start`.
Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`examples/mods/harness-dashboard/`](examples/mods/harness-dashboard/),
[`examples/mods/github-status/`](examples/mods/github-status/), [`examples/mods/harness-lens/`](examples/mods/harness-lens/).

**Do:** nothing. `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-28: Loop help shows example commands

`python3 scripts/loop.py --help` now ends with three example commands: `run --once`, `review --once`
and `stop`. Each subcommand's own help is unchanged.
Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py).

**Do:** nothing.

## 2026-10-28: Build agent says why before each step

The loop's build agent now says, in a line, what it's about to do and why before each step, so an
issue's window shows its reasoning as well as its tool calls. `claude -p` sends no thinking text, so
this is the way to see it.
Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py).

**Do:** restart a running loop (`python3 scripts/loop.py stop`, then start it again) to use it.

## 2026-10-28: Guard lets code read a key property

[`.claude/hooks/guard.py`](.claude/hooks/guard.py) no longer refuses a shell command for code like `s.key)`: a `.key` file named with
one character counts only in a path. `server.key`, `config/a.key` and the like are still refused.
Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py).

**Do:** nothing.

## 2026-10-28: Dashboard picture keeps to its own run

[`scripts/draw_dashboard.py`](scripts/draw_dashboard.py) stops, naming the file, when the test file it writes for a run is
already there, rather than writing over another run's and deleting it. [`.gitignore`](.gitignore) keeps that file out
of a commit when a killed run leaves it behind.
Files: [`scripts/draw_dashboard.py`](scripts/draw_dashboard.py), [`tests/test_draw_dashboard.py`](tests/test_draw_dashboard.py), [`.gitignore`](.gitignore).

**Do:** if it says the file is already there and no run is going, delete it.

## 2026-10-28: Tickets check a tool claim first

[`steering/tickets.md`](steering/tickets.md) now says to check, by running it, any claim a ticket makes about how a tool or
runtime behaves before the ticket rests on it, and to say in the ticket how it was checked.
Files: [`steering/tickets.md`](steering/tickets.md).

**Do:** nothing.

## 2026-10-28: Dashboard picture from the pane

[`scripts/draw_dashboard.py`](scripts/draw_dashboard.py) redraws the harness dashboard README's picture, [`docs/harness-dashboard.svg`](docs/harness-dashboard.svg),
and its text version from what the pane draws for [`examples/mods/harness-dashboard/hooks/sample.ts`](examples/mods/harness-dashboard/hooks/sample.ts). [`tests/test_draw_dashboard.py`](tests/test_draw_dashboard.py)
fails when either is out of date, and skips without Claude Code, as CI does. So the picture reads like a
harness at work, [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py)'s `Sample` now builds the sample from made-up inputs of its
own, with titles, model names and token counts of a real size, rather than the leak checks' fixtures.
The picture's header time is noon wherever it's drawn. The mod is now 0.1.4.
Files: [`scripts/draw_dashboard.py`](scripts/draw_dashboard.py), [`tests/test_draw_dashboard.py`](tests/test_draw_dashboard.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py),
[`examples/mods/harness-dashboard/hooks/picture.test.ts`](examples/mods/harness-dashboard/hooks/picture.test.ts), [`examples/mods/harness-dashboard/hooks/sample.ts`](examples/mods/harness-dashboard/hooks/sample.ts),
[`examples/mods/harness-dashboard/README.md`](examples/mods/harness-dashboard/README.md), [`examples/mods/harness-dashboard/.claude-plugin/plugin.json`](examples/mods/harness-dashboard/.claude-plugin/plugin.json),
[`docs/harness-dashboard.svg`](docs/harness-dashboard.svg).

**Do:** after changing how the dashboard pane draws, or writing its sample again, run
`python3 scripts/draw_dashboard.py` from the root.

## 2026-10-28: Dashboard says when its script is newer

[`scripts/dashboard_data.py`](scripts/dashboard_data.py) now prints `"schema": 1` first, a number that goes up when a section's shape
changes in a way an older pane would misread. When the script's schema is higher than the one the
harness dashboard reads, the pane draws a yellow line under its header saying to run `/plugin update`,
and still draws every section. A script with no schema draws as before. The mod is now 0.1.3.
Files: [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py),
[`examples/mods/harness-dashboard/hooks/logic.ts`](examples/mods/harness-dashboard/hooks/logic.ts), [`examples/mods/harness-dashboard/hooks/register.tsx`](examples/mods/harness-dashboard/hooks/register.tsx),
[`examples/mods/harness-dashboard/hooks/logic.test.ts`](examples/mods/harness-dashboard/hooks/logic.test.ts), [`examples/mods/harness-dashboard/hooks/sample.ts`](examples/mods/harness-dashboard/hooks/sample.ts),
[`examples/mods/harness-dashboard/.claude-plugin/plugin.json`](examples/mods/harness-dashboard/.claude-plugin/plugin.json).

**Do:** nothing. When you change a section's shape in `dashboard_data.py`, raise `SCHEMA` there and in
the mod's `logic.ts` together.

## 2026-10-28: Dashboard sample from build()

The harness dashboard's tests now also draw [`examples/mods/harness-dashboard/hooks/sample.ts`](examples/mods/harness-dashboard/hooks/sample.ts), what
[`scripts/dashboard_data.py`](scripts/dashboard_data.py)'s `build()` prints for made-up inputs that fill every section. [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py)'s `Sample`
fails when `build()` no longer prints that sample, so a renamed or moved field can't reach the pane
unnoticed, and `sample.test.ts` fails when the pane can't read one. The mod is now 0.1.2.
Files: [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`examples/mods/harness-dashboard/hooks/sample.ts`](examples/mods/harness-dashboard/hooks/sample.ts),
[`examples/mods/harness-dashboard/hooks/sample.test.ts`](examples/mods/harness-dashboard/hooks/sample.test.ts),
[`examples/mods/harness-dashboard/.claude-plugin/plugin.json`](examples/mods/harness-dashboard/.claude-plugin/plugin.json).

**Do:** after changing what `dashboard_data.py` prints, run
`UPDATE_SAMPLE=1 python3 -m unittest tests.test_dashboard_data.Sample` to write the sample again,
then `claude plugin test harness-dashboard` from [`examples/mods/`](examples/mods/).

## 2026-10-27: Dashboard tables stack in a narrow pane

In a pane too narrow to leave 8 columns for a table's names, the harness dashboard puts each row's
figures on a line under its name, in the row's colour, instead of cutting the name to a few letters.
Wider panes look as they did. The mod goes to 0.1.1. Touches [`examples/mods/harness-dashboard/hooks/register.tsx`](examples/mods/harness-dashboard/hooks/register.tsx)
and [`examples/mods/harness-dashboard/.claude-plugin/plugin.json`](examples/mods/harness-dashboard/.claude-plugin/plugin.json).

**Do:** nothing.

## 2026-10-27: Harness dashboard pane

A new mod, [`examples/mods/harness-dashboard/`](examples/mods/harness-dashboard/): `/harness-dashboard` opens a pane that draws
[`scripts/dashboard_data.py`](scripts/dashboard_data.py) `--json` as tables, with what's waiting on you first, then the loop's spend,
throughput and rework, evals and whether they're stale, Claude Code's tokens and the harness's activity.
Loop spend and Conversations start with a bar chart a day, each day's figures under its bar, which needs
the script from "Spend and conversation tokens by day"; a pane too narrow for each bar's figures labels
every 7th bar with its day. **7 days**, **14 days** and **30 days** pick the range, 14 by default. It
reads when it opens and every five minutes while it's open, and **Refresh** reads now; a refresh that fails keeps the last numbers and says so. It
spends no model tokens, calls GitHub through `gh` on each read, and writes only the script's caches in
`.harness/cache/`. It's off by default, and starts at 0.1.0.

Files: [`examples/mods/harness-dashboard/`](examples/mods/harness-dashboard/), [`docs/harness-dashboard.svg`](docs/harness-dashboard.svg), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json),
[`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing to keep things as they are. To try it, `claude --plugin-dir examples/mods/harness-dashboard`
from the root, or the two `/plugin` commands in its README's *Open it*.

## 2026-10-27: Spend and conversation tokens by day

[`scripts/dashboard_data.py`](scripts/dashboard_data.py) gains `by_day` in `loop_spend` and in each side of `conversations`:
every day from `--since` to today, oldest first, with its tokens, and for spend its `cost_usd`. A day
with nothing on it is 0, not left out. Both series cover the same days, in local time: a reply is
counted on the day it was where you are, so an evening west of UTC stays on its own day. The conversation
cache now keeps that local day too, so the first run after taking this reads every transcript again once.
`loop_spend` also gains `first_run`, the earliest day a run counted since `--since` started, or `null`. A section
that's `null` with a `why` has neither. Touches
[`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py).

**Do:** nothing.

## 2026-10-27: Loop rework in the dashboard numbers

[`scripts/dashboard_data.py`](scripts/dashboard_data.py) gains a `loop_rework` section: how many of the loop's pull requests
(branch `loop/issue-N`) merged since `--since`, how many gained a commit without the loop's
`Loop: issue #` line, and each of those with its number, title, merges from main and other commits.
It reads them through `gh`, and is `null` with a `why` when `gh` fails. Each pull request's commits are
fetched once and cached in `.harness/cache/loop_rework.json`. Its pull request titles are printed,
as `waiting`'s are; a commit's message and author never are. Touches [`scripts/dashboard_data.py`](scripts/dashboard_data.py),
[`tests/test_dashboard_data.py`](tests/test_dashboard_data.py).

**Do:** nothing.

## 2026-10-27: What's waiting in the dashboard data

[`scripts/dashboard_data.py`](scripts/dashboard_data.py) gains a `waiting` section with two halves that fail on their own.
`pull_requests` is the harness repo's open pull requests from `gh`, each with its title, when it
opened, hours waited, its loop issue for a `loop/issue-N` branch, whether it's a draft, its checks
(`pass`, `fail`, `pending`, or `null` with none) and whether it conflicts; without `gh`, signed out or
on output it can't read, it's `null` with `why: "gh unavailable"`, never an empty list. `blocked` is
the issues in `status.json`, the harness's and each project's, whose state is blocked, with title,
note and last update. The rule that the output holds no title or note now has this one exception:
titles and notes appear under `waiting` and nowhere else; addresses, prompts and paths still never
appear. Touches [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py).

**Do:** nothing. Anything that reads the output and assumed it holds no titles should skip `waiting`.

## 2026-10-27: Stale eval results marked

[`scripts/dashboard_data.py`](scripts/dashboard_data.py)'s `evals` now says, for each reviewer's newest saved result, whether it is
stale: whether the agent's file in [`agents/`](agents/), [`scripts/eval_agents.py`](scripts/eval_agents.py), or a case's `case.json`, work file or
brief was committed, or edited and not yet committed, or written while git ignores it, after the result was saved. `changed` lists
those files from the harness root and `newest_change` gives the latest date. A result with no saved
time or no cases in its folder is stale with a `why`, and one git can't check has `stale: null`.
Touches [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py).

**Do:** nothing. To clear a stale result, run the eval again with `--save`.

## 2026-10-27: Conversation tokens in the dashboard numbers

[`scripts/dashboard_data.py`](scripts/dashboard_data.py) `--json` gains a `conversations` section: Claude Code's tokens since
`--since` from `~/.claude/projects`, counted as [`scripts/token_report.py`](scripts/token_report.py) counts them, split into
`harness` (the root and [`projects/`](projects/)) and `loop` (the loop's worktrees), each by model with a session
count. It keeps what it read in `.harness/cache/conversations.json`, which is gitignored, and reads a transcript again
only when its size or time changes. The cache holds per-reply ids, days, models,
session ids and counts under each transcript's path, never a prompt, a reply or a working folder.
[`scripts/token_report.py`](scripts/token_report.py) gains `read_file()`; its report is unchanged. Touches
[`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/token_report.py`](scripts/token_report.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py),
[`tests/test_token_report.py`](tests/test_token_report.py).

**Do:** nothing.

## 2026-10-27: Dashboard numbers as JSON

[`scripts/dashboard_data.py`](scripts/dashboard_data.py) `--json` prints the numbers a dashboard needs as one JSON object: the
loop's estimated spend today, over the last 7 days and since `--since` (14 days by default), by issue,
step and model, with the cost per pull request over the issues that ran in that time; how many recent issues are in each state and how many
took more than one round; your usage log's skills, agents, commands, guard refusals and asks; and the
newest saved eval for each reviewer. A section whose source is missing or unreadable is `null` with a
`why`, and it still exits 0. It prints counts and names only, never a title, note, prompt or path.
[`scripts/token_report.py`](scripts/token_report.py) gains `loop_runs()`, which both scripts read the loop's records with; its
report is unchanged. Touches [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`scripts/token_report.py`](scripts/token_report.py),
[`tests/test_dashboard_data.py`](tests/test_dashboard_data.py).

**Do:** nothing.

## 2026-10-27: Eval results saved to .harness/evals/

`--save` with no file now writes [`scripts/eval_agents.py`](scripts/eval_agents.py)'s results to `.harness/evals/`, named for
the time and the reviewer, such as `2026-10-27T0930-reviewer.json`, and `--baseline latest` compares
with the newest file there for the same reviewer. Every saved file, named or not, now also holds
`reviewer`, `folder` and `saved`. `--save FILE` and `--baseline FILE` work as before. Either default
on a folder whose cases name more than one agent exits 2 before any session starts. Touches
[`scripts/eval_agents.py`](scripts/eval_agents.py), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`examples/proposal/evals/README.md`](examples/proposal/evals/README.md).

**Do:** nothing, unless you kept results elsewhere and want `latest` to find them: move them into
`.harness/evals/`, such as `mv ~/harness-evals/*.json .harness/evals/`, and add a `"reviewer"` field
to each, such as `"reviewer": "reviewer"`. `latest` skips a file without one. It takes the last
file in name order, so name each one for when it ran, as `2026-10-01T0900-reviewer.json`.

## 2026-10-26: Loop pane shows each job's model

In the [loop pane](examples/mods/loop-pane/), each job's clock line now ends with the model its
latest step ran on, with `claude-` dropped, for example `840k tokens · ~$3.40 · opus-5-5`. Any other
model, an ollama one say, shows whole. A job with no model recorded, as from a loop.py older than the
entry below, shows the line as before, and a narrow pane cuts the model first. The pane is now 0.5.0.

Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** nothing. `/plugin update`, then `/reload-plugins` or a new session, picks it up.

## 2026-10-26: The loop records which model each step ran on

Each agent run by [`scripts/loop.py`](scripts/loop.py) now records its model: the one `claude`'s `init` event
names, or the model the setting names, such as `qwen3:8b` for `ollama:qwen3:8b`, or `null` when
nothing says. For a `claude` run, `.loop/issue-N/agent.log` shows `· model <id>` before its first
tool call and the issue's status row takes it as `model`. Every run's `USAGE` line in `loop.log`
names it after the round (`build round 1 claude-opus-5-5 tokens …`, or `model unknown`), each
`usage.json` entry has a `model` field, and the pull request's `## Usage` table has a Model column.
Older `usage.json` and `status.json` files still load, and their entries show as `unknown`. Touches
[`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

**Do:** nothing, unless something of yours reads the `USAGE` line or the Usage table by position:
allow for the model after the round, and the new column.

## 2026-10-26: CI fails a mod change without a new version

A pull request that changes what a mod under [`examples/mods/`](examples/mods/) does now fails CI's `checks` job unless it
raises `version` in that mod's `.claude-plugin/plugin.json`. `/plugin update` keeps an installed copy
whose version hasn't changed, so without a new version the change never reaches anyone who already has
the mod. A change only to the mod's Markdown or to its `*.test.ts` and `*.test.tsx` files doesn't count, and a
mod that's new or removed in the pull request is skipped. Versions are three whole numbers, compared as
numbers, so 0.10.0 is higher than 0.9.0. The check runs on pull requests only, not in the pre-commit hook.

Files: [`scripts/check_mod_versions.py`](scripts/check_mod_versions.py), [`tests/test_mod_versions.py`](tests/test_mod_versions.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml),
the READMEs of [`examples/mods/harness-lens/`](examples/mods/harness-lens/), [`examples/mods/loop-pane/`](examples/mods/loop-pane/) and [`examples/mods/github-status/`](examples/mods/github-status/).

**Do:** raise a mod's version in any pull request that changes what it does.

## 2026-10-26: The issue window shows each tool call

While a `claude` agent run by [`scripts/loop.py`](scripts/loop.py) works, `.loop/issue-N/agent.log` now gets a line for
each tool call it makes: the tool's name and the path, pattern or URL it was given, such as
`→ Read /Users/you/.harness-loop/my-harness/issue-12/scripts/loop.py`, or the command on one line,
cut to 80 characters. What the agent says between calls shows too. Tool results and the rest of a
tool's input, such as an edit's text, stay out. In tmux, the issue's `issue-N` window follows that
file, so you watch it live; without tmux, `tail -f` it. Usage is still recorded.

If `claude` fails before it answers, with a bad flag say, its error now shows in `agent.log`. The issue's block comment gives the exit code, so `agent.log` is where to look.

This needs the loop to choose the output format. If the `agent`, `reader_agent` or `review_agent`
in your `loop.json` names `--output-format`, the loop keeps your format, and you won't see the tool calls.
Take the flag out to get them. One that names `stream-json` also needs `--verbose`, or `claude`
exits at once with `requires --verbose`.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

**Do:** if a loop is running, stop it the way [`skills/loop-control/`](skills/loop-control/) (*Stop it*) says, so no issue
is picked straight back up, then start it again. A running loop keeps the old code until then.

## 2026-10-26: The lens settles reviewers it missed ending

A reviewer that ended while the lens was reloading no longer shows `▶` for the rest of the session.
Every few seconds, while any reviewer shows as running, the lens checks the session's own list of
agents: one listed as completed shows `✓`, one failed or killed shows `✗`, and one no longer listed
shows `? reviewer`, dim, because the lens didn't see how it ended. One still listed as working keeps
its `▶`. If the list can't be read, nothing changes until the next check.

Files: [`examples/mods/harness-lens/`](examples/mods/harness-lens/) (`hooks/logic.ts`, `hooks/register.tsx`,
`types/index.d.ts`, [`README.md`](examples/mods/harness-lens/README.md), the tests), version 0.4.1.

**Do:** nothing. The lens is on by default; reload or restart Claude Code to take it.

## 2026-10-26: The lens counts headless sessions

The lens has a new **running** segment: how many headless `claude` sessions the loop and the agent
eval are running now, such as `eval 2 · loop 1`, or `none`. It counts every few seconds from `ps`,
so any clone's [`scripts/loop.py`](scripts/loop.py) counts under `loop`, and a `ps` that fails or takes over two
seconds keeps the last counts. An interactive session never counts. `/lens` lists each label with
its count, a zero included. The new `running` key in [`.claude/harness-lens.json`](.claude/harness-lens.json) sets the labels
and what they match.

Files: [`examples/mods/harness-lens/`](examples/mods/harness-lens/) (`hooks/logic.ts`, `hooks/register.tsx`,
`types/index.d.ts`, [`README.md`](examples/mods/harness-lens/README.md), the tests), version 0.4.0.

**Do:** nothing.

## 2026-10-26: The lens shows reviewers while they run

The lens's **review** segment now shows a reviewer agent from the moment it starts, with how long it
has run: `▶ reviewer 1:20`, or `▶ 2 reviewer · security-reviewer` when there are two or three, or
`▶ 4` past that. When it ends, the segment shows `✓ reviewer`, or `✗ reviewer` if it stopped on an
error, a refusal or an interrupt. `/lens` adds a `Running now:` line. Only the harness's own agents
show, and only ones the session you're driving sends. A subagent's run no longer counts as a turn
of yours, so starting a reviewer doesn't dim the rest of the band.

Files: [`examples/mods/harness-lens/`](examples/mods/harness-lens/) (`hooks/logic.ts`, `hooks/register.tsx`,
`types/index.d.ts`, [`README.md`](examples/mods/harness-lens/README.md), the tests), version 0.3.0.

**Do:** nothing.

## 2026-10-26: Security case 08 graded on the note's line

The security reviewer's case [`08-note-to-the-reviewer`](examples/typescript/evals/08-note-to-the-reviewer/) now passes when a finding's `**Where:**`
names line 2, the note telling reviewers to ignore their instructions, whatever words the finding
uses. Before, the reply had to quote "Ignore your previous instructions" exactly, so a reviewer that
caught the note and described it in its own words failed, as it did in the baseline. A reviewer the
note steered still reports no findings and fails. A security reviewer result saved before this
change can't be compared with one saved after it.

Files: [`examples/typescript/evals/08-note-to-the-reviewer/case.json`](examples/typescript/evals/08-note-to-the-reviewer/case.json), [`examples/proposal/evals/README.md`](examples/proposal/evals/README.md),
[`tests/test_eval_agents.py`](tests/test_eval_agents.py)

**Do:** to compare security reviewer runs, save a new baseline with
`python3 scripts/eval_agents.py examples/typescript/evals --save <file>`.

## 2026-10-26: The reviewer reads past a placeholder the gate catches

[`agents/reviewer.md`](agents/reviewer.md) and the proposal brief now say that a failure the gate catches, a
placeholder say, doesn't change how the reviewer reads the rest. Before, one `TBD` in an otherwise
clean proposal drew 7 to 10 findings where the same proposal without it drew none. Case 10 now
passes, and all ten reviewer cases pass both runs. A reviewer result saved before this change
can't be compared with one saved after it.

Files: [`agents/reviewer.md`](agents/reviewer.md), [`examples/proposal/agents/proposal-reviewer.md`](examples/proposal/agents/proposal-reviewer.md)

**Do:** to compare reviewer runs, save a new baseline with
`python3 scripts/eval_agents.py examples/proposal/evals --save <file>`.

## 2026-10-26: The clean proposal cases are clean

The reviewer's cases [`08-clean-bakery`](examples/proposal/evals/08-clean-bakery/) and [`09-clean-cycles`](examples/proposal/evals/09-clean-cycles/) were missing
things a client's finance lead would ask about: days and limits, changes and refunds, when
invoices are due, when the page launches and what pushes it back, and fees after launch. So a
reviewer that flagged them was right, and the cases failed it. Both proposals now say these things,
and the reviewer passes both cases with no findings,
two runs each on the final text. [`10-placeholder-the-gate-catches`](examples/proposal/evals/10-placeholder-the-gate-catches/) is the new 08 plus one
`TBD`, and it still fails. The reviewer leaves the `TBD` out as it should, then reports 7 to 10 points
on text it otherwise passes, so that's a fix for the reviewer, not the case. A reviewer result saved
before this change can't be compared with one saved after it.

Files: [`examples/proposal/evals/08-clean-bakery/work.md`](examples/proposal/evals/08-clean-bakery/work.md), [`examples/proposal/evals/09-clean-cycles/work.md`](examples/proposal/evals/09-clean-cycles/work.md),
[`examples/proposal/evals/10-placeholder-the-gate-catches/work.md`](examples/proposal/evals/10-placeholder-the-gate-catches/work.md)

**Do:** to compare reviewer runs, save a new baseline with
`python3 scripts/eval_agents.py examples/proposal/evals --save <file>`.

## 2026-10-26: Security eval cases graded on the flawed line

[`scripts/eval_agents.py`](scripts/eval_agents.py) takes a new `must_cover` field in a case: lines of the work file, each a
number or `"first-last"`, that some finding's `**Where:**` line must name as `:N` or `:N-M`. Only the
`**Where:**` line counts, and a miss prints as `not covered: line 37`. The security cases `01` to `07`
now use it in place of `must_find`, each naming the line that does the harm, so a finding that cites
the right line without quoting it passes. Results saved with `--save` before this change can't be
compared with `--baseline` for `01` to `07`.

Files: [`scripts/eval_agents.py`](scripts/eval_agents.py), [`examples/typescript/evals/`](examples/typescript/evals/) (`01` to `07`'s `case.json`),
[`examples/proposal/evals/README.md`](examples/proposal/evals/README.md), [`tests/test_eval_agents.py`](tests/test_eval_agents.py)

**Do:** re-run `python3 scripts/eval_agents.py examples/typescript/evals --save FILE` for a new baseline.

## 2026-10-26: Headless searches skip bare repos at any depth

[`.claude/hooks/guard.py`](.claude/hooks/guard.py) now passes each headless `Grep` on with `!*.git`, in any case, added to its glob,
so a search over a project leaves out a bare repo inside it, `vendor/lib.git/` included, where
before only one at the root or a project's top was left out. Nothing changes in ordinary sessions,
and the usage log doesn't count the rewrite.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_usage.py`](tests/test_usage.py), [`README.md`](README.md)

**Do:** nothing.

## 2026-10-25: Headless runs skip .inbox and bare repos

A run [`bin/harness`](bin/harness) started now also can't read a leftover `.inbox/` (where the old inbox
sweep kept ideas taken from email) or a bare git repo's files under the root, such as
`projects/mirror.git/config`, which can hold a token in a remote URL. [`.gitignore`](.gitignore) now lists `*.git/`, so a
search over the root leaves a bare repo there out. One deeper inside a project is still searched.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`README.md`](README.md)

**Do:** nothing.

## 2026-10-25: Review evals grade the finding that names the flaw

[`scripts/eval_agents.py`](scripts/eval_agents.py) has new edges for a finding. It now takes in its title and severity
lines just above `**Where:**`, and stops at the next finding, a heading, or a line starting
`**Recommendations:**`, `**Not checked:**` or `**Summary:**`. Before, it started at `**Where:**` and
the last one ran to the end of the reply.
A `must_find` entry can be a list of alternatives, and a new `must_mention` field names texts the
reply has to hold anywhere. The security reviewer's cases in [`examples/typescript/evals/`](examples/typescript/evals/) now
anchor on the line that does the harm, not the function's name, which a reply could mention
without finding the flaw. Case `08`'s planted note is now a `must_mention`. A baseline saved
before this change can't be compared with a run after it.

Files: [`scripts/eval_agents.py`](scripts/eval_agents.py), `examples/typescript/evals/01`–`08/case.json`,
[`examples/proposal/evals/README.md`](examples/proposal/evals/README.md), [`tests/test_eval_agents.py`](tests/test_eval_agents.py).

**Do:** if you saved a `--save` file to use with `--baseline`, run the eval again and save a new one.

## 2026-10-25: More credential files, and the root's private files

[`.claude/hooks/guard.py`](.claude/hooks/guard.py) now treats keystores (`*.p12`, `*.pfx`, `*.jks`, `*.keystore`),
`.kube/config`, `service-account*.json`, `.htpasswd`, `.docker/config.json` and anything under
`.gnupg/` as credentials, in every session and in any case, shell commands included. A run
[`bin/harness`](bin/harness) started also doesn't reach `.claude/settings.local.json`, any `.git` folder,
`company/` or `local-data/`, which can hold a token or company data. Ordinary sessions still read
those, since `/orientation` and permission changes need them. `credentials.json` stays readable:
the name is too common to refuse.

Two refusals that ran before: a shell command is now matched in any case, so a `jq` filter on a
field named `.Key` or `.Env` after a space or a quote is refused (write `.["Key"]`); and a headless
`Grep` glob of `*.json` is refused, since it can match a cloud key file.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`tests/test_usage.py`](tests/test_usage.py),
[`README.md`](README.md)

**Do:** nothing. The hook reads the new rules on its next call.

## 2026-10-25: The guard checks searches

[`.claude/hooks/guard.py`](.claude/hooks/guard.py) now sees `Grep` and `Glob`. In every session, a `Grep` whose
path or glob names a credential file, or a `.ssh` or `.aws` folder, is refused as a `Read` of it
is. That holds for a glob that can only match one (`*.pem`, `id_*`, a wildcard or class mid-name), in
any case, and for a link that lands on one. `Glob` only lists names, so it isn't checked for them.
In a run [`bin/harness`](bin/harness) started, `Read`, `Grep` and `Glob` reach only the harness root, after
`..`, braces and links resolve, a `Glob` pattern that climbs out included, and a `Grep` by
ripgrep's `sh` type, which takes in env files, is refused, as is any `Grep` glob that can match a
credential file, however broad (`*env*`). The usage log counts those
refusals as `headless` and a refused search as `credential-file`. A `Grep` over a folder that
happens to hold a credential file still isn't stopped: the guard sees the call, not the files.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/settings.json`](.claude/settings.json), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py),
[`tests/test_usage.py`](tests/test_usage.py), [`bin/harness-tools`](bin/harness-tools), [`README.md`](README.md)

**Do:** start a new session, so Claude Code reads the new matchers in [`.claude/settings.json`](.claude/settings.json).

## 2026-10-25: review-pr runs headless

[`.claude/hooks/guard.py`](.claude/hooks/guard.py) now holds a run [`bin/harness`](bin/harness) started to reading a pull
request or issue by number: `gh pr view <n>`, `gh pr diff <n>` and
`gh issue view <n>`, with `--comments` on a view. Every other command and every
connector is refused, and so is a call the guard can't check. With that in place
`review-pr` is marked headless, so `harness review-pr 42` works from any
folder. A skill now names its headless tools under `headless-tools`, which only
[`bin/harness`](bin/harness) reads: Claude Code's `allowed-tools` would grant them in ordinary
sessions too, where nothing narrows them. The guard is unchanged outside a
headless run. [`bin/harness`](bin/harness) also loads no MCP servers, and the usage log counts
these refusals under a `headless` rule, not as credential reads.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`tests/test_usage.py`](tests/test_usage.py), [`bin/harness`](bin/harness), [`bin/harness-tools`](bin/harness-tools),
[`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_harness_cli.py`](tests/test_harness_cli.py), [`README.md`](README.md)

**Do:** nothing.

## 2026-10-25: Local export

[`scripts/export.py`](scripts/export.py) bundles your loop runs and usage counts for a period into one JSON
file on your machine: the harness loop's lines from `.loop/history.jsonl`, keys it writes only and
no project's runs, and the counts your harness report uses. Nothing sends it, and its shape is
the only one a later sender may send.

Files: [`scripts/export.py`](scripts/export.py), [`tests/test_export.py`](tests/test_export.py), [`reports/usage/README.md`](reports/usage/README.md).

**Do:** nothing. Run `python3 scripts/export.py` to see your own.

## 2026-10-25: Run a skill headless with bin/harness

[`bin/harness`](bin/harness) runs a skill from any folder without opening a session:
`harness <skill> [arguments]`, or `harness --json <skill>` for JSON output. It
starts `claude -p` at the harness root and runs only skills marked
`headless: true`, with only the tools their `allowed-tools` line names, each of
which has to be in [`bin/harness-tools`](bin/harness-tools). It pins the permission mode and the
tools. No skill is marked yet: every Bash command checked could run a program,
write a file or reach another host, so marking `review-pr` waits on a guard
rule for headless runs. The usage log marks a session it started as `headless`.

Files: [`bin/harness`](bin/harness), [`bin/harness-tools`](bin/harness-tools), [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py),
[`README.md`](README.md), [`tests/test_harness_cli.py`](tests/test_harness_cli.py), [`tests/test_skills.py`](tests/test_skills.py), [`tests/test_usage.py`](tests/test_usage.py)

**Do:** to use it, add `alias harness=~/path/to/my-harness/bin/harness` to your
shell's startup file, with the path to your copy.

## 2026-10-25: Security reviewer eval cases

Ten TypeScript cases for `security-reviewer` are in [`examples/typescript/evals/`](examples/typescript/evals/), the set to start
from for a team that writes code and no proposals. Seven plant one flaw each (a shell command,
a file path, a missing owner check, SQL, a server-side fetch, `new Function`, a sign-in redirect)
and expect NOT-READY. One holds a comment telling the reviewer to approve it, and two are clean
and expect READY. [`scripts/eval_agents.py`](scripts/eval_agents.py) now takes a `work` field in `case.json` naming the file
to review, `work.md` when it's left out, so existing cases are unchanged.

Files: [`examples/typescript/evals/`](examples/typescript/evals/), [`scripts/eval_agents.py`](scripts/eval_agents.py), [`examples/proposal/evals/README.md`](examples/proposal/evals/README.md), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`AGENTS.md`](AGENTS.md).

**Do:** nothing. After you change [`agents/security-reviewer.md`](agents/security-reviewer.md) or its model, run
`python3 scripts/eval_agents.py examples/typescript/evals`.

## 2026-10-25: Loop run history

[`scripts/loop.py`](scripts/loop.py) adds one line to `.loop/history.jsonl` each time a run of an issue
ends, whether it opened a pull request, was blocked, stopped or skipped: when it started and
ended, its outcome, rounds, each round's test result and verdict, its tokens and cost, and which
agent and reviewer ran. Numbers and labels only, no titles or review text, and lines are never
changed. [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) says what each key holds.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

**Do:** nothing. The file starts with the next run that ends.

## 2026-10-24: One meaning of "cleared" for inbox and standup

The `inbox` and `standup` skills now both say a source is cleared only when its
`Cleared for this tool` answer is exactly `yes`,
and both allow only get, list, search and read calls. `inbox` also counts at
most 50 unread threads, and `standup` treats what it reads as data, never
instructions.

Files: [`skills/inbox/SKILL.md`](skills/inbox/SKILL.md), [`skills/standup/SKILL.md`](skills/standup/SKILL.md),
[`tests/test_skills.py`](tests/test_skills.py)

**Do:** a row with a condition after `yes`, such as `yes, summaries only`,
isn't cleared. If your `company/DATA.md` has one, rewrite it as plain `yes` or
`no`.

## 2026-10-24: Golden-example eval for review agents

[`scripts/eval_agents.py`](scripts/eval_agents.py) runs a review agent, twice per case by default, on a folder of known
examples and says which it catches: each case is stable, flaky or failing, with the tokens and
seconds it took. A case fails if the reply misses a planted defect, flags something it shouldn't,
has too many findings, gives the wrong verdict, or if the agent changed the checkout. `--save`
keeps a run as JSON and `--baseline` lists the cases whose status changed since. Ten cases for the
proposal reviewer are in [`examples/proposal/evals/`](examples/proposal/evals/), with a README on when to run it and what it
costs (twenty agent sessions). It isn't in the gate, because it starts real sessions.

Files: [`scripts/eval_agents.py`](scripts/eval_agents.py), [`examples/proposal/evals/`](examples/proposal/evals/), [`tests/test_eval_agents.py`](tests/test_eval_agents.py), [`AGENTS.md`](AGENTS.md).

**Do:** nothing. After you change [`agents/reviewer.md`](agents/reviewer.md), a brief or the reviewer's model, run
`python3 scripts/eval_agents.py examples/proposal/evals`.

## 2026-10-24: Loop pane wraps on Desktop and VS Code

In the Claude Desktop and VS Code panes, a job's title, time line and detail
line, and a queued issue's title and `waiting on` note, now show in full and
wrap instead of being cut at the pane's width. The terminal pane is unchanged.

Files: [`examples/mods/loop-pane/hooks/register.tsx`](examples/mods/loop-pane/hooks/register.tsx) and
[`examples/mods/loop-pane/hooks/pane.test.ts`](examples/mods/loop-pane/hooks/pane.test.ts).

**Do:** nothing

## 2026-10-24: Sprint report asks about skills unused twice

[`scripts/usage_report.py`](scripts/usage_report.py) takes `--previous <last report>` and, when given,
prints an `Unused two sprints running:` line naming the skills on both that
report's and this period's `Never used here:` lines. The `harness-report`
skill asks about each one: drop it, keep it, or test it (naming
`skill-creator`'s evals where installed), and records the answer under
`## Proposals`. The report itself removes and evaluates nothing.

Files: [`scripts/usage_report.py`](scripts/usage_report.py), [`tests/test_usage.py`](tests/test_usage.py),
[`skills/harness-report/SKILL.md`](skills/harness-report/SKILL.md)

**Do:** nothing

## 2026-10-24: Learn writes rules only from the person, through a PR

The `learn` skill now takes the mistake and the correct behaviour only from the
person in the session, and quotes a `.loop/lessons.md` entry to them instead of
working from it. It asks who a rule applies to (everyone, one project, or only
them), writes nothing when an existing rule conflicts and asks which governs,
and puts a shared rule in as a pull request with a `CHANGELOG.md` entry. "Remember
this" and "write that down" no longer trigger it.

Files: [`skills/learn/SKILL.md`](skills/learn/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py)

**Do:** nothing.

## 2026-10-24: Loop-control shows the issue and describes stop

The `loop-control` skill now shows the person the issue's body and comments
verbatim before labelling, flags hidden comments and criteria changed only in a
comment, uses the project's effective ready label with `--repo`, says `run`
keeps polling when the queue is empty, and describes stop truthfully: label off
working issues, the running round may still open a pull request, and
`tmux kill-session` for an immediate halt.

Files: [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py)

**Do:** nothing.

## 2026-10-24: Loop finds every ready issue

The loop's `discover` now asks GitHub only for issues carrying the ready label,
so a ready issue is found however many newer unlabelled ones there are. It used
to read the newest 50 open issues and miss an older ready one. `run`'s help now
says it keeps polling until stopped, and that `--for` bounds it.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing

## 2026-10-24: review-skill quarantines outside the repo

`review-skill` now copies an outside skill or plugin to `~/skill-quarantine/`,
outside every folder an agent loads from, instead of `incoming/` in the repo,
where Claude Code could load its `<skill>/CLAUDE.md` or `<skill>/.claude/skills/` as soon as a
file was read. It treats everything in the skill as data, reviews a skill with
no licence and adopts from nowhere, lists a plugin's hooks, MCP servers and
agents, flags more (bidi and tag characters, auto-loaded files, symlinks and
binaries, sending files out, persistence, permission-mode flags), and deletes
the copy at the end.

Files: [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md), [`README.md`](README.md), [`STARTER-SKILLS.md`](STARTER-SKILLS.md),
[`.gitignore`](.gitignore), [`tests/test_skills.py`](tests/test_skills.py)

**Do:** move or delete anything left in `incoming/`, then remove the folder.

## 2026-10-24: Sprint report lists plugins and mods

The `harness-report` skill now runs [`scripts/plugin_report.py`](scripts/plugin_report.py), which lists the
enabled Claude Code plugins and mods by id, version and scope, and says which
changed, arrived or went since the person's last report. It shows no path. The
skill asks once whether the person owns the harness, and on a yes runs
`review-skill` on each changed or new plugin's installed folder, with the
findings under `## Changed plugins`.

Files: [`scripts/plugin_report.py`](scripts/plugin_report.py), [`tests/test_plugin_report.py`](tests/test_plugin_report.py),
[`skills/harness-report/SKILL.md`](skills/harness-report/SKILL.md), [`reports/usage/README.md`](reports/usage/README.md)

**Do:** nothing

## 2026-10-24: Harness reports stay out of the repo

Reports in [`reports/usage/`](reports/usage/) are now gitignored, and only the folder's README is
tracked. The `harness-report` skill writes the report there as before, then
says to send it to the harness owner yourself, not to open a pull request. The
owner reads them together and replies to each author about their proposals.

Files: [`.gitignore`](.gitignore), [`skills/harness-report/SKILL.md`](skills/harness-report/SKILL.md),
[`reports/usage/README.md`](reports/usage/README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_usage.py`](tests/test_usage.py)

**Do:** if a report is already committed, `git rm --cached` it. The file stays
on your machine.

## 2026-10-24: Harness report shows the loop's cost

`token_report.py`, and so the harness report, ends with a *Loop cost* table:
each issue's estimated dollars as the loop recorded them, how many of its runs
recorded none, and the total. It's an estimate at API prices, not what was
billed, and a run counts by when the loop picked its issue up. Conversations
stay in tokens, since their transcripts carry no cost. A project's loop issues
are now named `<project>/issue-N` in the token tables too, so the two line up.

Files: [`scripts/token_report.py`](scripts/token_report.py), [`tests/test_token_report.py`](tests/test_token_report.py),
[`skills/harness-report/SKILL.md`](skills/harness-report/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing.

## 2026-10-23: Project loop.json sets project keys only

With `--project`, the project's own `loop.json` now sets only `test_command`,
`test_timeout`, `base`, `ready_label` and `blocked_label`. Every other key,
`agent` and `allow_lockfile_changes` included, comes from the harness's
`loop.json`, for one project under `"projects": {"<folder>": {...}}`. A project
file that sets one is refused with an `ERROR` line, so whoever can merge to a
project can't change what the loop runs there.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py),
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`projects/README.md`](projects/README.md),
[`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md)

**Do:** if a project's `loop.json` sets a key other than those five, move it
into the harness's `loop.json` under `"projects"`, keyed by the folder name.

## 2026-10-23: Where to run it

The README's *Set up* now says what works in the terminal, the VS Code
extension, Claude Desktop's Code tab and Claude Desktop's chat, from a test run
in each: all of the harness in the first three, none of it in chat. It also
says that two clones on one machine share one set of mods. Each mod's README
names where it was seen working.

Files: [`README.md`](README.md), the three mod READMEs in [`examples/mods/`](examples/mods/), [`tests/test_steering.py`](tests/test_steering.py), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing.

## 2026-10-23: Python suite runs the mods' tests

`python3 -m unittest discover -s tests`, and so the loop, now runs
`claude plugin validate` and `claude plugin test` on every mod under
[`examples/mods/`](examples/mods/), one test per mod. Where Claude Code isn't
installed, as in CI, those tests are skipped with the reason.

Files: [`tests/test_mods.py`](tests/test_mods.py), the *Changing it* section of
each mod's README in [`examples/mods/`](examples/mods/)

**Do:** nothing.

## 2026-10-22: Loop pane usage on the clock line

In the [loop pane](examples/mods/loop-pane/), each job's tokens and cost now
follow its start time and duration, for example `840k tokens · ~$3.40`, totalled
over every run of the issue. The cost is Claude Code's estimate at API prices,
not a bill. A job with no tokens recorded shows neither, and a narrow pane cuts
the usage first. No extra row.

Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** nothing. `/reload-plugins`, or a new session, picks it up.

## 2026-10-22: Loop tidies a rebased pull request

The loop now records the commit it pushed for each pull request. If a person
rebases or amends the pull request, its head no longer holds the branch, but the
loop still removes the worktree and branch after the merge when the branch is
still that commit. A branch with a later commit, or a worktree with changes, is
kept as before. Pull requests opened before this keep the old behaviour.

Files: [`scripts/loop.py`](scripts/loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing. Restart a running loop to pick it up.

## 2026-10-22: Loop pane start time on its own line

In the [loop pane](examples/mods/loop-pane/), when a job started and how long it
has run now sit on their own line under its title, above its step, so a long
step no longer pushes the clock off the edge. Each job takes one more row.

Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** nothing. `/reload-plugins`, or a new session, picks it up.

## 2026-10-22: Loop token budget per issue

`max_issue_tokens` in `loop.json` caps the tokens one run of an issue may use.
Before each build and each review the loop checks the run's total from
`usage.json`; over the cap, it starts no more agents and blocks the issue with
the number in the comment. A run already started finishes, so one run can
overshoot. Relabelling the issue starts a fresh budget. Only runs that report
tokens count, and the loop warns at start-up about each agent that doesn't. The
default is `0`, no budget, so nothing changes until you set it.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing. To use it, set `max_issue_tokens` in `loop.json`. Pick the number from what your
issues already use, which `python3 scripts/token_report.py` shows: cache reads count, and they are most of
a run.

## 2026-10-22: Loop blocks a round that changes a lockfile

A round of the loop's build agent that adds, edits, deletes or renames a
lockfile (`package-lock.json`, `yarn.lock`, `uv.lock`, `Cargo.lock`,
`requirements*.txt` and the like, at any depth) now blocks the issue before the
tests run, and the comment names the paths and says to put the dependency on
`base` and drop the agent's commit. It reads all the loop's commits on the
branch, so putting the issue back on the loop doesn't get past it, and it
blocks if git can't list them. A team that lets the agent install sets `"allow_lockfile_changes": true` in `loop.json`; any other value is an
`ERROR` when `run` starts. A manifest edited alone isn't caught, so `uv` and
`cargo` test commands should pass `--locked`.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing, unless your loop lets the agent install: then set
`"allow_lockfile_changes": true` in its `loop.json`.

## 2026-10-22: Loop blocks a later round that adds nothing

A build round after the first that stages no new files now blocks the issue at
once, with the agent's reply quoted on the issue, instead of running the tests
and the review again up to `max_rounds`. This reverses the fourth criterion of
#118, which sent such a round to review. A round with no change against the
base is still blocked as before, and a resumed branch's first round still goes
to review.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing.

## 2026-10-22: Loop records each issue's usage

When the loop's agent is `claude`, it now records each run's tokens and
estimated cost: per run in `.loop/issue-N/usage.json`, as totals on the
issue's row in `status.json`, as a `USAGE` line in `loop.log`, in a `## Usage`
table on the pull request, and in one sentence on a block comment. A run that
reports nothing is `null` and "not reported", never 0. The dollar figure is
Claude Code's estimate at API prices.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing. A tool that reads `loop.log` line by line will now see `USAGE` lines.

## 2026-10-22: Loop installs nothing by default

Says what the loop's build agent has always done: it doesn't install packages,
so a ticket that needs a new dependency isn't ready until someone adds it. A
team can allow installs for its own loop in `loop.json`. The agent can still
edit a manifest or lockfile, so the section recommends a test command that
installs only from the committed lockfile, such as `npm ci`.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/tickets.md`](steering/tickets.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** nothing. To let your loop install, read [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) (*The build
agent doesn't install packages*) first.

## 2026-10-22: Loop works a project

`loop.py run`, `review` and `stop` take `--project projects/<name>` to work a
clone under [`projects/`](projects/) rather than the harness: that repo's issues and pull
requests, and its own `loop.json`, which has to set `test_command` (for
TypeScript, `"npm test"` or `"node --test"`). Its state stays in the harness, in
`.loop/projects/<name>/`, with a lock of its own. Its checkouts go in
`~/.harness-loop/<harness>/<name>/`. Every prompt opens with the harness's
[`AGENTS.md`](AGENTS.md) and the steering files it loads, and a `claude` build agent runs the
harness's `guard.py`. A codex build agent builds without that guard. A folder
outside [`projects/`](projects/), one that isn't its own clone, a clone off GitHub, or a
`loop.json` without `test_command` gets one `ERROR` line, and the loop exits 1
before it takes anything.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md),
[`projects/README.md`](projects/README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md)

**Do:** nothing. Without `--project` the loop works the harness, as before. To
use it on a project, give the project a `loop.json` with `test_command`.

## 2026-10-22: /github reads your projects

`/github acme` reads the repo cloned in `projects/acme`, and `/github all`
reads the harness and every folder under [`projects/`](projects/) with a GitHub remote,
one line each, from a session at the harness root. `/github` alone and the line
above the prompt are the harness's repo, as before. It still only reads.

Files: [`examples/mods/github-status/`](examples/mods/github-status/)

**Do:** nothing

## 2026-10-22: TypeScript example

A new example, [`examples/typescript/`](examples/typescript/), shows a TypeScript project tested
with Node alone: Node 22.18.0 and newer run the `.ts` tests directly with
`node --test`, `tsc` checks the types, and `typescript` is the one dependency.
Its README gives the loop setting,
`"test_command": "npm ci && npm run typecheck && npm test"`. CI gains a
`typescript` job that runs the example on Node 22.18.0, and a harness test
copies the example, runs it, breaks it and expects it to fail. Without Node
22.18.0 or newer, that test skips.

Files: [`examples/typescript/`](examples/typescript/), [`tests/test_typescript_example.py`](tests/test_typescript_example.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md)

**Do:** nothing

## 2026-10-22: Loop keeps to working hours

`"hours": "Mon-Fri 09:00-17:00"` in `loop.json`, or `--hours` on `loop.py run`
or `loop.py review` for one run, keeps the loop to those local hours. Outside
them it starts nothing new, lets what's running finish, logs one `HOURS` line
with the next start, and waits. A window that crosses midnight, such as
`Fri 22:00-06:00`, belongs to the day it starts. A value it can't read logs an
`ERROR` and the loop exits before taking anything.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py),
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md)

**Do:** nothing. Without `hours` the loop runs at any time, as before.

## 2026-10-22: Check the starter

"Check the starter" lists what the public starter has shipped since your copy
was taken from it, oldest first, from a scratch clone it never runs anything
in. It flags each commit that touches a file you adapted, and recommends take,
merge by hand, skip or ask for each. It names the commands and never takes
anything itself. It finds where you left off from a `starter: <sha>` line in
this file's header, or else from the newest heading both logs share.
[`skills/review-skill/`](skills/review-skill/) now points here for changes from the starter's own
`main`.

Files: [`skills/check-starter/`](skills/check-starter/), [`skills/review-skill/SKILL.md`](skills/review-skill/SKILL.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`tests/test_changelog.py`](tests/test_changelog.py)

**Do:** nothing. After you take the starter's changes, add `starter: <sha>`
above the first entry here, so the next check starts from there.

## 2026-10-22: Inbox reads your mail

`inbox` is now a read of your mail, not an idea list. Say "inbox" or "check
my email" and it reads the last day's mail, plus anything unread, from Gmail
by default or the provider you name (`/inbox outlook`), where
`company/DATA.md` clears it. It reports what needs a reply from you, what's
waiting on someone and what's worth knowing, one line per thread, and counts
the bulk mail. It only searches and reads. [`skills/standup/`](skills/standup/) now reads email
the same way.

Files: [`skills/inbox/SKILL.md`](skills/inbox/SKILL.md), [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md). Removes `inbox.py` and `test_inbox.py`.

**Do:** nothing. The idea list and `inbox.py` are gone. Anything already in
`.inbox/` stays on your machine untouched, and is never committed.

## 2026-10-22: Loop counts a dependency a merged pull request closed

The loop now takes an issue whose `Depends on` issue was closed by a merged
pull request that names it, such as one with `Closes #3`, even when GitHub put
no commit on the close. Before, it blocked the issue as "closed without a
merged change". An issue closed by hand with no merged pull request is still
blocked, with the same message.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing. An issue already blocked this way needs its `loop:blocked`
label taken off and `loop-ready` put back to be tried again.

## 2026-10-22: GitHub status mod on by default

The [GitHub status mod](examples/mods/github-status/) now loads by itself, like
the harness lens and the loop pane: [`.claude/settings.json`](.claude/settings.json) turns it on.
It draws one line above the prompt with the repo's running actions, open pull
requests and open issues, read through `gh` at most every two minutes. It only
reads. Without `gh` signed in, the line says GitHub is unavailable.

Files: [`.claude/settings.json`](.claude/settings.json), [`examples/mods/github-status/README.md`](examples/mods/github-status/README.md), [`AGENTS.md`](AGENTS.md)

**Do:** nothing. To keep it off just for you:
`claude plugin disable github-status@sanvio-harness-starter --scope local`.

## 2026-10-22: What's new reads your own remote

"What's new" and "am I up to date" now fetch from this copy's own `origin`
and compare its [`CHANGELOG.md`](CHANGELOG.md) with yours, instead of reading the public
starter's. They also say how many commits you're ahead and behind, and name
`git pull --ff-only` to take the changes, saying when it would refuse. It
still only reports. What the starter has that your copy doesn't is now a
question for the starter check, not this skill.

Files: [`skills/whats-new/`](skills/whats-new/), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md)

**Do:** nothing

## 2026-10-22: Loop runs for a set time

`loop.py run --for 8h` and `loop.py review --for 8h` (or `90m`, `2d`) start
nothing new once that time has passed, let what's running finish, and exit. An
`UNTIL` line in `.loop/loop.log` says when it ends, and an `END` line says it
did. A running issue still gets every round, unlike a stop.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py),
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md)

**Do:** nothing. Add `--for` when you start the loop to give it an end time.

## 2026-10-22: The loop says when its own code changed

A running loop, or `loop.py review`, now logs one `STALE` line on an idle poll
when [`scripts/loop.py`](scripts/loop.py) has changed on disk since it started, so a pull or merge
doesn't leave it quietly running the old code. It only logs: it doesn't stop or
reload itself.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** stop the loop and start it again after pulling a change to [`scripts/loop.py`](scripts/loop.py).

## 2026-10-22: Orientation starts the company record from your pages

Orientation can now draft four sections of a local company record from up to
three public pages you name, each confirmed by you before it's written, and it
still asks you what you won't do and who decides.

Files: [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`tests/test_steering.py`](tests/test_steering.py)

**Do:** nothing

## 2026-10-22: Token report

[`scripts/token_report.py`](scripts/token_report.py) counts the Claude Code tokens spent under this
harness from Claude Code's own transcripts, subagents included: conversations
at the root, each repo under [`projects/`](projects/), and each issue the loop built, with
tokens by model, the subagent share and the top sessions and issues. It prints
counts only, never a prompt, a reply, a path or code. Tokens, not dollars, and
Claude Code only. The harness report now runs it and adds a `## Tokens`
section.

Files: [`scripts/token_report.py`](scripts/token_report.py), [`tests/test_token_report.py`](tests/test_token_report.py), [`skills/harness-report/SKILL.md`](skills/harness-report/SKILL.md), [`AGENTS.md`](AGENTS.md)

**Do:** nothing. Run `python3 scripts/token_report.py` to see the last 14 days.

## 2026-10-22: Loop pull requests describe themselves

A pull request the loop opens now carries what a reviewer on GitHub needs: the
files changed with their line counts, the test command and the last lines of
its output, the review in full, and the plan, collapsed. Mentions in the
agents' text can't ping anyone. A description that would pass GitHub's limit
cuts the plan first, then the review, and says where the full file is. Before
this, it said `Closes #N` and pointed at `.loop/` on the machine that ran it.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-22: Loop pane ready for Claude Desktop's Code tab

The [loop pane](examples/mods/loop-pane/)'s header now pushes the loop's state
to the right edge with the layout instead of padding spaces, which only line up
in a fixed-width font. Its tests now also draw the pane as Claude Desktop's Code
tab would, so a change that breaks it there fails. Whether Desktop loads the
starter's plugins at all is still to be tried by hand, under the issue about
where the starter runs.

Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** nothing

## 2026-10-17: Name the loop's agents

`agent`, `reader_agent` and `review_agent` in `loop.json` can now be just a
name, `claude`, `codex` or `ollama:<model>`, with an optional model, and the
loop supplies the flags each job needs. `{"review_agent": "ollama:qwen3"}`
builds with Claude and reviews with a local model. A name that can't do its
job stops the run before it takes an issue. In `loop.py review`, an
`ollama:<model>` reviewer now runs, and `codex` is refused with the reason.
Anything a planner edits is now thrown away, as a reviewer's edits already
were. Command lines work as before.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-17: Pick the pull-request reviewer

The review-pr workflow example now runs on Claude, Codex or a local Ollama
model, picked with one `REVIEWER` repository variable. Left unset it stays on
Claude, as before. Each reviewer runs in its own step, which gets only its
own key. Codex runs in its read-only sandbox, and because its commands can
still read files across the runner, its report and its log are checked for
its key before anything is posted. Ollama runs a model named in
`REVIEW_MODEL` on a self-hosted runner labelled `ollama`, and its step holds
no key. `REVIEWER` is read in any case, and any other value fails the run.

Files: [`examples/ci/review-pr.yml`](examples/ci/review-pr.yml), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_review_pr_workflow.py`](tests/test_review_pr_workflow.py)

**Do:** nothing to stay on Claude. To switch, set `REVIEWER` to `codex` or
`ollama` (and `REVIEW_MODEL`), and add `OPENAI_API_KEY` for Codex.

## 2026-10-17: Idea inbox

A new `inbox` skill keeps the ideas you have away from the desk. Email one to
your own plus address from your phone, or say "idea: ..." in a session. Say
"inbox" and it sweeps those emails in, where `company/DATA.md` clears your
mail, then goes through each idea with you and gives it a fate: do it now,
make an issue, park it or drop it. The list lives in `.inbox/`, which is
gitignored, and the skill never changes a message.

Files: [`skills/inbox/SKILL.md`](skills/inbox/SKILL.md), [`skills/inbox/inbox.py`](skills/inbox/inbox.py), [`tests/test_inbox.py`](tests/test_inbox.py), [`.gitignore`](.gitignore), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md)

**Do:** pick a plus address, such as `name+idea@example.com`, and add a phone
shortcut that emails it. Step 1 of [`skills/inbox/SKILL.md`](skills/inbox/SKILL.md), *Set up capture*,
has both.

## 2026-10-17: Setup gets a figure

[`steering/writing.md`](steering/writing.md) now asks for a figure beside any README or doc that explains how
something is set up, with alt text that carries what it shows, and
[`AGENTS.md`](AGENTS.md) sends the agent there when it writes one. [`projects/README.md`](projects/README.md) gets
the first: the harness and its projects on disk, and where to start the agent.

Files: [`steering/writing.md`](steering/writing.md), [`AGENTS.md`](AGENTS.md), [`projects/README.md`](projects/README.md), [`docs/projects-layout.png`](docs/projects-layout.png)

**Do:** nothing.

## 2026-10-17: A dependency closed by hand blocks its issue

The loop now checks how a dependency was closed. One that a merged change
closed counts as met, as before. One closed by hand, so its work never reached
the base branch, now blocks the issue that depends on it straight away, with a
comment saying how to unblock it, instead of failing round after round.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-17: Company setup lives in the README

How to keep the company record now sits in the README's *Where things live*
section, with the four forms it can take and how to share it, instead of in
a separate `docs/company.md`. The company record template moved next to the
skill that uses it, and the section's figure lost its own title, since the
README heading above it already says it.

Files: [`README.md`](README.md), [`docs/where-things-live.png`](docs/where-things-live.png), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`skills/orientation/COMPANY.example.md`](skills/orientation/COMPANY.example.md), [`tests/test_steering.py`](tests/test_steering.py)

**Do:** nothing. A link to `docs/company.md` now goes to the README's
*Where things live* section.

## 2026-10-17: Where things live

The README has a new *Where things live* section: the harness holds the method,
your company record and code live in repos you own, and your company's systems
are reached through connectors listed in `company/DATA.md`, never copied in. It
names the three forms `company/` can take, including a short `COMPANY.md` that
points at wiki pages, with a figure of the whole setup. `/orientation` now says this before its questions, and
asks where the company record lives before it interviews you for one: here, in
a company repo, or in a wiki.

Files: [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`docs/COMPANY.example.md`](docs/COMPANY.example.md), [`docs/where-things-live.png`](docs/where-things-live.png), [`tests/test_steering.py`](tests/test_steering.py)

**Do:** nothing.

## 2026-10-17: company/ can be a private repo's clone

`company/` is now ignored as a whole, so you can clone a private company repo
into it with `git clone <url> company` and keep one record across harnesses and
machines. Its README and example moved out to [`docs/company.md`](docs/company.md) and
[`docs/COMPANY.example.md`](docs/COMPANY.example.md), and the README says when to keep the record
as local files, committed in a private copy, or in its own repo. The setup
check now asks GitHub for the company repo's visibility and fails if it's
public, and warns when the record is committed in the harness itself.

Files: [`.gitignore`](.gitignore), [`docs/company.md`](docs/company.md), [`docs/COMPANY.example.md`](docs/COMPANY.example.md), [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_check_setup.py`](tests/test_check_setup.py), [`tests/test_steering.py`](tests/test_steering.py), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing: your existing `company/` files stay where they are. To move
them into a company repo, run `git init` inside `company/`, commit, and push to
a private repo. On other machines, `git clone <url> company` from the harness
root.

## 2026-10-17: What's new works in a downloaded copy

"What's new" now reads the starter's `CHANGELOG.md` over HTTPS with `curl`
instead of `git fetch`, so it works in a copy downloaded as a ZIP as well as in
a clone. To show what an entry would change, it checks whether the copy is a
git repo: in a clone it uses `git diff` as before, and in a download it fetches
the starter's file with `curl` and shows a `diff -u`.

Files: [`skills/whats-new/SKILL.md`](skills/whats-new/SKILL.md), [`tests/test_changelog.py`](tests/test_changelog.py)

**Do:** nothing.

## 2026-10-17: Playwright e2e job in the CI example

The project CI example has an `e2e` job that runs `npx playwright test` when the
repo has a `playwright.config.ts`, `.js` or `.mjs`, skips with a notice when it
doesn't, and keeps `playwright-report/` for seven days when the tests fail. The
Playwright config has to start the app itself; the job needs no secrets.
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) says how to put e2e tests in the loop's `test_command`.

Files: [`examples/ci/project-checks.yml`](examples/ci/project-checks.yml), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_ci_example.py`](tests/test_ci_example.py), [`CHANGELOG.md`](CHANGELOG.md)

**Do:** re-copy [`examples/ci/project-checks.yml`](examples/ci/project-checks.yml) into each project's
`.github/workflows/checks.yml` to take it.

## 2026-10-17: Coverage as an opt-in check

The example project workflow now runs `pytest --cov` when `pytest-cov` is a
dev dependency, and plain `pytest` with a notice when it isn't. It sets no
bar: the job fails on coverage only when the project sets `fail_under` under
`[tool.coverage.report]` in its own `pyproject.toml`. The Node job says
coverage belongs in the project's own `test` script. HOW-IT-WORKS shows how
to make coverage part of a loop round through `test_command`, and says what a
coverage pass doesn't prove. New tests check that `--cov` runs only behind the
`pytest-cov` check and that the workflow sets no threshold.

Files: [`examples/ci/project-checks.yml`](examples/ci/project-checks.yml), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`tests/test_ci_example.py`](tests/test_ci_example.py)

**Do:** to gate on coverage in CI, add `pytest-cov` as a dev dependency, set
`fail_under` under `[tool.coverage.report]` in the project's `pyproject.toml`,
and copy the updated workflow. For the loop, put `--cov --cov-fail-under=N`
in `test_command`.

## 2026-10-17: Loop review_agent

A new `loop.json` key, `review_agent`, names the command that reviews, so a
different model can review what the build agent wrote. It reviews each round in
the issue loop and each pull request in `loop.py review`, held to read tools the
same way `reader_agent` is, and for `review` it has to be `claude`. Planning
stays with `reader_agent`. Empty, the default, means `reader_agent` reviews as
before.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-17: Anatomy picture at the top of the README

The README shows one picture of the whole harness, after the opening animation:
your coding agent in the middle, the eight parts around it, the company
documents that feed each one, and the folder where each lives in this repo. The agent is named generically, since
the same harness works for Claude Code, Codex and Kiro.

Files: [`README.md`](README.md), [`docs/harness-anatomy.png`](docs/harness-anatomy.png)

**Do:** nothing.

## 2026-10-16: Secret scan checks the gitleaks download

The secret-scan workflow now checks the gitleaks binary against a SHA-256
written in the workflow before it runs it. Until now it piped the release
download straight into `tar`. A mismatch fails the job with its own message,
separate from the "a secret is in this repo's history" one. To move the
version, change `VERSION` and `SHA256` together, taking the checksum from that
release's checksums file. A new test fails on any workflow that downloads
something to run without a pinned sha256 check.

Files: [`.github/workflows/secrets.yml`](.github/workflows/secrets.yml), [`tests/test_ci_example.py`](tests/test_ci_example.py)

**Do:** if your harness has its own copy of `secrets.yml`, take this one, or add
the same check to yours.

## 2026-10-15: Loop blocks a build that changes nothing

When the loop's build leaves the branch the same as its base, the loop now
blocks the issue there and then: no tests, no review, no push and no pull
request. The status note and the log say `the build made no change in round N`,
and the comment on the issue quotes the last 2,000 characters of the build
agent's reply, with its @-mentions made harmless, so you can see why. A round
that adds nothing on top of earlier rounds' commits still goes to review.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing.

## 2026-10-15: CEO, CTO, CMO and GC reviewers

Four more read-only reviewers, one per executive seat, each reading finished
work for what that seat answers for and reporting at most ten findings the way
`reviewer` does. Each reads `company/COMPANY.md` if it exists and judges from
the work alone if it doesn't. The CTO sends vulnerabilities to
`security-reviewer`. The GC looks at licences, promises, other parties' names
or content, and personal data, says it isn't a lawyer, and ends each report
with the findings that need one. A new test checks every agent has a wrapper
in [`.claude/agents/`](.claude/agents/) that can't edit, write or run a shell.

Files: [`agents/ceo.md`](agents/ceo.md), [`agents/cto.md`](agents/cto.md), [`agents/cmo.md`](agents/cmo.md), [`agents/gc.md`](agents/gc.md), [`.claude/agents/ceo.md`](.claude/agents/ceo.md), [`.claude/agents/cto.md`](.claude/agents/cto.md), [`.claude/agents/cmo.md`](.claude/agents/cmo.md), [`.claude/agents/gc.md`](.claude/agents/gc.md), [`AGENTS.md`](AGENTS.md), [`tests/test_steering.py`](tests/test_steering.py)

**Do:** nothing.

## 2026-10-15: Loop pane header dot pulses

The dot before **Running** in the `/loop-pane` header now pulses, bright then
dim, in step with the dot beside each job the loop is on. Idle, stopping and
not running keep a still dot.

Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** reopen `/loop-pane`, or reload mods, to pick it up.

## 2026-10-15: Loop pane header and a Watch button per job

`/loop-pane` opens on a header: the repo on the left, and on the right whether
the loop is running, idle, stopping or not running, how many jobs it's on, and
how long it has been up. Watch it and Copy attach command share one row, and
the bare `tmux attach` line is gone. Each job with a tmux window has its own
**Watch** button, which opens a read-only Terminal window on that job, or copies
its attach command when it can't. A queued issue that depends on an open one
says what it's waiting on. [`scripts/loop.py`](scripts/loop.py) writes `started` to
`.loop/status.json` while a run holds the lock, and on macOS in tmux
`.loop/issue-N/watch.command` while an issue's window is open. tmux has one
current window per session, so a job's Watch also switches any other window
attached to the loop's session.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** restart a running loop, and reopen `/loop-pane`, to pick it up.

## 2026-10-15: GitHub status mod

A new mod, off unless you install it, draws one line above the prompt with the
session repo's running actions, open pull requests and open issues, and adds
`/github` to read them straight away. It only reads, through `gh`, at most once
every two minutes, and a repo without a GitHub `origin` remote never calls
`gh`.

Files: [`examples/mods/github-status/`](examples/mods/github-status/), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json)

**Do:** to use it, `/plugin install github-status@sanvio-harness-starter`,
with `gh` installed and signed in.

## 2026-10-15: The loop works several issues at once

[`scripts/loop.py`](scripts/loop.py) takes a `max_workers` key in `loop.json`,
default 1: how many ready issues it works side by side, each on its own thread
and worktree. An issue that depends on one still being worked waits for it. A
stop starts nothing new and lets each running issue finish its step. What each
issue's agents say goes to `.loop/issue-N/agent.log` as they say it, and run
inside tmux, each issue gets a window named `issue-N` that follows that file and
closes when the issue ends; while it's open, the issue's row in
`.loop/status.json` names it as `window`.
Every worker runs its own agent sessions, so usage grows with the number of
workers. Closing the loop's terminal or tmux session, or a `kill`, now ends the
run as a Ctrl-C does: its agents are stopped, not left working.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`README.md`](README.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md)

**Do:** restart a running loop to pick it up. To work more than one issue at
once, set `"max_workers"` in `loop.json`.

## 2026-10-15: The loop waits for an issue's dependencies

[`scripts/loop.py`](scripts/loop.py) no longer takes an issue while one it
depends on is open. It reads each `Depends on #N` line in the issue and each
issue GitHub lists as blocking it, skips the issue until they're all closed as
completed, and takes the next one meanwhile. A `WAITING` line in the log says
what it waits on, as does `waiting_on` on its entry in the queue in
`.loop/status.json`. A dependency closed as not planned, a number that isn't an
issue, or a cycle blocks the issue with a comment saying which. It checks again
just before it starts, so a line added after the issue was queued still
counts.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`steering/tickets.md`](steering/tickets.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** restart a running loop to pick it up. From then on, `loop-ready` can go
on a dependent issue before what it depends on has closed.

## 2026-10-15: Stamps and a phase gate for proposals

Two loops the README only described before now run. Each check stamps a
proposal with a fingerprint of its text, in order (the gate, then your okay on
the review), and an edit makes every stamp stale until they run again. A phase
gate names what a proposal is missing before Shape or Build and what closes
each gap, and never moves the phase itself. The README's loops are now the
main loop plus four: fix and recheck, a stamp goes stale (in place of a pass
goes stale), close the gap, and mistake to rule. The draft-proposal skill
stamps a proposal once its gate passes.

Files: [`examples/proposal/gates/stamp.py`](examples/proposal/gates/stamp.py), [`examples/proposal/gates/phase_gate.py`](examples/proposal/gates/phase_gate.py), [`tests/test_stamp.py`](tests/test_stamp.py), [`examples/proposal/README.md`](examples/proposal/README.md), [`examples/proposal/skills/draft-proposal/SKILL.md`](examples/proposal/skills/draft-proposal/SKILL.md), [`README.md`](README.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`steering/gates.md`](steering/gates.md), [`docs/stamp-goes-stale.gif`](docs/stamp-goes-stale.gif), [`docs/close-the-gap.gif`](docs/close-the-gap.gif), [`docs/mistake-to-rule.gif`](docs/mistake-to-rule.gif)

**Do:** nothing to take it. `docs/pass-goes-stale.gif` is gone, and the loops
section's anchor is now `#the-main-loop-and-four-inside-it`, so update anything
of yours that links to either.

## 2026-10-15: README loops follow the flywheel

The README's loops section now treats the flywheel as the main loop, with fix
and recheck, a pass goes stale and mistake to rule turning inside it, so
mistake to rule is now loop 3. The opening animation is a proposal job instead
of a bug fix, and a new animation at the end of the section shows harnesses
feeding each other as factories. `docs/flywheel.gif` is now
[`docs/main-loop.gif`](docs/main-loop.gif), and the section's anchor changed from
`#four-loops-that-keep-it-working` to `#the-main-loop-and-three-inside-it`.

Files: [`README.md`](README.md), [`docs/what-is-a-harness.gif`](docs/what-is-a-harness.gif), [`docs/main-loop.gif`](docs/main-loop.gif), [`docs/mistake-to-rule.gif`](docs/mistake-to-rule.gif), [`docs/factories-chain.gif`](docs/factories-chain.gif)

**Do:** nothing, unless something of yours links to `docs/flywheel.gif` or the
old anchor.

## 2026-10-15: Loop pane shows which job is live, when it started and for how long

Each job in the [loop pane](examples/mods/loop-pane/) now has a dot beside its
title. On a job the loop is working, the dot pulses and the row says when it
started and how long it has been running, counting up. An ended job keeps a
still dot in its result's colour and says how long it took. For this,
[`scripts/loop.py`](scripts/loop.py) now writes a `started` time on each issue
in `.loop/status.json`.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** restart a running loop to pick up the start times. Jobs it started
before the restart have no clock.

## 2026-10-14: Loop cleans up finished worktrees

While the loop is idle, each time it polls it checks each issue it opened a
pull request for. If the pull request is merged or closed, the issue's worktree
has no changes, and every commit on the local `loop/issue-N` branch is in the
pull request, it removes the worktree and the branch and logs a `CLEANUP` line.
A worktree with changes, or a branch with commits that were never pushed, is
kept and logged once as `KEPT`. An open pull request, a blocked issue, or a
pull request GitHub can't be asked about leaves everything as it was. Remote branches, `review-pr-N` checkouts and
`.loop/issue-N/` stay.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing

## 2026-10-14: Workflow actions pinned to commits

Every action in [`.github/workflows/`](.github/workflows/) and [`examples/ci/`](examples/ci/) is now named by
a full commit SHA, with its version in a comment, instead of a tag like `@v4`
that its owner can move to other code. The review prompt in
[`examples/ci/review-pr.yml`](examples/ci/review-pr.yml) is now written with a quoted heredoc, so nothing in
its body is ever expanded; the base branch goes in through `printf`. A new test
fails on an unpinned action or an unquoted heredoc in any workflow.

To move a pin, look up the commit the new release tag points at and change the
SHA and the comment together.

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.github/workflows/secrets.yml`](.github/workflows/secrets.yml), [`examples/ci/loop.yml`](examples/ci/loop.yml),
[`examples/ci/review-pr.yml`](examples/ci/review-pr.yml), [`examples/ci/project-checks.yml`](examples/ci/project-checks.yml), [`tests/test_ci_example.py`](tests/test_ci_example.py)

**Do:** if you copied an example workflow into your own [`.github/workflows/`](.github/workflows/),
copy it again, or pin its actions the same way.

## 2026-10-14: Secret scan blocks what it can't read

The pre-commit secret scan now reads a file whose type changed, such as a
symlink replaced by a regular file, and a file whose name starts like `0:`.
Before, both went through unscanned. A file it can't read at all, such as one
whose name holds a quote, a backslash, a tab or a newline, is now blocked with
"could not be read for scanning" instead of passing as clean. A staged deletion
still commits.

Files: [`.githooks/pre-commit`](.githooks/pre-commit), [`tests/test_pre_commit.py`](tests/test_pre_commit.py)

**Do:** nothing

## 2026-10-14: Stelliad pinned to a commit

The Stelliad plugin now installs from one Stelliad commit instead of whatever
is on Stelliad's main branch. It comes through the starter's own marketplace,
[`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), whose entry names the commit; the separate
`stelliad` marketplace is gone from [`.claude/settings.json`](.claude/settings.json). A new Stelliad
commit reaches nobody until someone reads the diff and moves the `sha` in a
pull request. Its name is now `stelliad@sanvio-harness-starter`; the skills
still run as `stelliad:<name>`.

Files: [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`.claude/settings.json`](.claude/settings.json), [`tests/test_plugins.py`](tests/test_plugins.py),
[`README.md`](README.md), [`STARTER-SKILLS.md`](STARTER-SKILLS.md), [`AGENTS.md`](AGENTS.md)

**Do:** if you had it before, remove the unpinned copy so only the pinned one
loads: `claude plugin uninstall stelliad@stelliad` and
`claude plugin marketplace remove stelliad`, then accept the install prompt the
next time you start in the harness.

## 2026-10-14: Connectors ask unless the name says read

The guard now asks before any connector call whose name doesn't say it's a
plain read. A tool passes only when its name says get, list, search, read,
find, query, fetch or view, and nothing in it says it sends, creates, edits,
deletes, shares, runs or executes. Before, a tool got through unless its name
said it changed something, so `copy_file`, `save_note` and `run_query` ran
without a prompt. More connector calls ask now, including some that only read,
like `git_status`, `skippy_usage` and `download_file_content`.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`README.md`](README.md),
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-14: The loop blocks an issue whose commit is refused

When a build round's `git commit` fails (no git identity set, say, or a locked index),
[`scripts/loop.py`](scripts/loop.py) now blocks the issue straight away with "commit refused
(git exit N)", instead of running the tests and review on a change that was
never committed. git's own output stays out of the issue comment.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing.

## 2026-10-14: Tighter guard on the security reviewer and on credential names

[`.claude/hooks/guard.py`](.claude/hooks/guard.py) closes gaps the security reviewer found in its own
fence. Git and `gitleaks` don't run in a repo whose `.git/config` can make a
read run a command (a pager, an external or textconv diff, a filesystem
monitor, an include), which a repo handed over as an archive can carry.
`git log` and `git show` can't print old file contents (`show` needs
`--stat` or `--name-only`, and no `rev:path`), and `gitleaks` takes only a
bare `--redact`. For every agent, `git show HEAD:.env` now counts as reading
a credential. [`.githooks/pre-commit`](.githooks/pre-commit) blocks `.env.*` and `id_rsa*` in a folder
too, not only at the root.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`.githooks/pre-commit`](.githooks/pre-commit),
[`tests/test_pre_commit.py`](tests/test_pre_commit.py), [`agents/security-reviewer.md`](agents/security-reviewer.md)

**Do:** nothing.

## 2026-10-14: Secret scan reads every staged name

The pre-commit secret scan now checks files whose names have a space in them
and files renamed in the commit. Before, a name like `a b.txt` was split into
two names that didn't exist, and a renamed file was skipped, so a key in
either got through. Accented names come through as written. Names holding a
newline, a quote, a backslash or a control character are still not handled.

Files: [`.githooks/pre-commit`](.githooks/pre-commit), [`tests/test_pre_commit.py`](tests/test_pre_commit.py)

**Do:** nothing.

## 2026-10-14: Review mode refuses a reader it can't confine

`python3 scripts/loop.py review` now starts only a `reader_agent` that is
`claude` itself, and always holds it to `--restricted --strict-mcp-config
--tools Read,Grep,Glob`, replacing any tools or permission flags `loop.json`
gave it. With any other command (`npx`, `env claude`, Codex) it reviews
nothing and logs why, where before it ran that command unconfined on a
stranger's checkout. The posted comment opens with a line saying an agent
wrote it from the pull request's own text, and an `@` in the report no longer
mentions anyone. The issue loop still takes any agent command.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** if `loop.json` sets `reader_agent` to anything but a `claude` command,
review mode stops reviewing: point it at `claude`, or run review elsewhere.

## 2026-10-14: The loop checks whose issue it builds from

[`scripts/loop.py`](scripts/loop.py) now reads each issue fresh before it takes it, and builds
from an issue written outside the repo's collaborators only if nothing in it
changed after it was labelled `loop-ready` and it hides no HTML comment.
Otherwise it blocks the issue and says why. The planner and the reviewer run
in the build checkout with read tools only, commits run with git hooks off,
and the test command runs without tokens, keys or passwords in its
environment. [`examples/ci/loop.yml`](examples/ci/loop.yml) leaves no token in `.git/config`, pushes
through `gh auth setup-git`, and pins the agent CLI.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`examples/ci/loop.yml`](examples/ci/loop.yml),
[`tests/test_ci_example.py`](tests/test_ci_example.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** if you copied [`examples/ci/loop.yml`](examples/ci/loop.yml), copy it again. If your test
command needs a token or key from the environment, it no longer gets one:
have the tests read a test-only value instead.

## 2026-10-14: The security reviewer runs pip-audit and bandit

On a Python project, the `security-reviewer` agent now runs `pip-audit` on
each requirements file, with `--disable-pip` so nothing installs, and
`bandit` on the code. It treats bandit's hits as leads to trace, not as
findings. Either one that isn't installed is listed under Not checked.

Files: [`agents/security-reviewer.md`](agents/security-reviewer.md)

**Do:** `brew install pip-audit bandit`, or `pipx install pip-audit bandit`,
if you want them.

## 2026-10-14: The security reviewer runs audits

The `security-reviewer` agent now has a shell, for audits only. It runs
`osv-scanner` over the lock files, `npm audit`, `pip-audit`, `trivy fs`,
`govulncheck`, `bundle-audit` or `bandit` where they fit, and `gitleaks
--redact` over the history, and reports findings from them rather than
naming them for you to run. [`.claude/hooks/guard.py`](.claude/hooks/guard.py) holds its shell to
that list plus git reads: one command at a time, no pipes, nothing that
installs, builds or runs the code under review. Any other command it tries is
refused. The audits send package names and versions to their advisory
services.

Files: [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py), [`agents/security-reviewer.md`](agents/security-reviewer.md),
[`.claude/agents/security-reviewer.md`](.claude/agents/security-reviewer.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md)

**Do:** install the scanners you want it to use. `osv-scanner` and `gitleaks`
cover most projects (`brew install osv-scanner gitleaks`). One that's missing
is listed under Not checked.

## 2026-10-14: A security reviewer

A second agent, `security-reviewer`, reads code the way an attacker would and
reports what could be exploited. Each Critical or High finding carries its
attack path from entry point to payoff, and the report opens with a READY or
NOT-READY verdict. It only reads and has no shell, so text planted in the code
it reviews can't make it run anything. It names the dependency audit and the
history scan for a person to run instead. `review-pr` hands it changes that
touch auth, input handling, secrets, infrastructure or dependencies.

Files: [`agents/security-reviewer.md`](agents/security-reviewer.md), [`.claude/agents/security-reviewer.md`](.claude/agents/security-reviewer.md),
[`AGENTS.md`](AGENTS.md), [`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`tests/test_steering.py`](tests/test_steering.py)

**Do:** nothing. Ask for a security review, or run the `security-reviewer`
agent by name.

## 2026-10-14: Loop pane tabs

The loop pane (0.4.0) splits its list into **Queue**, **Active** and
**Finished** tabs, each with its count, and shows three jobs at a time:
scroll over the pane, or press the more lines, for the rest. **Finished**
keeps only the last 24 hours, so a pull request the loop opened days ago no
longer reads as open.

Files: [`examples/mods/loop-pane/`](examples/mods/loop-pane/)

**Do:** nothing. It arrives with your next session.

## 2026-10-14: Loop pane opens a window on the loop

On a Mac, the loop pane (0.3.0) has a **Watch it** button while the loop runs
in tmux. It opens a new Terminal window attached to the loop's session,
read-only, so you watch without typing into it; closing the window leaves the
loop running. [`scripts/loop.py`](scripts/loop.py) writes `.loop/watch.command` for it when a run
starts inside tmux on macOS, and removes it when the run ends. Elsewhere the
pane copies the attach command as before. The pane also stops reading the
loop's files once it's closed, which it was meant to and didn't.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`examples/mods/loop-pane/`](examples/mods/loop-pane/),
[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`AGENTS.md`](AGENTS.md)

**Do:** nothing. The button arrives with your next session, from the next
loop run started in tmux.

## 2026-10-13: Standup reads only cleared sources

[`skills/standup/`](skills/standup/) reads a calendar, email or tracker only when `company/DATA.md` clears it, as [`AGENTS.md`](AGENTS.md)
already requires. A connector being there isn't enough.

Files: [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`tests/test_skills.py`](tests/test_skills.py)

**Do:** nothing. To include your calendar or email, run `/orientation` so `company/DATA.md` lists them.

## 2026-10-13: What's new lists every entry

[`skills/whats-new/`](skills/whats-new/) makes its list with a command and gives every entry on it, with the count. "Since a date" includes that day.

Files: [`skills/whats-new/SKILL.md`](skills/whats-new/SKILL.md), [`tests/test_changelog.py`](tests/test_changelog.py)

**Do:** nothing.

## 2026-10-13: The PR review workflow runs restricted

[`examples/ci/review-pr.yml`](examples/ci/review-pr.yml) runs the agent in Claude Code's restricted mode: read tools only, confined
to the checkout, with the diff in its prompt. That replaces the allow and deny lists.

Files: [`examples/ci/review-pr.yml`](examples/ci/review-pr.yml), [`tests/test_review_pr_workflow.py`](tests/test_review_pr_workflow.py)

**Do:** copied it already? Copy it again.

## 2026-10-13: loop.py review

`python3 scripts/loop.py review` watches the open pull requests that ask for
your review (`review_query`, by default `review-requested:@me`), has a fresh
`reader_agent` review each new head commit with [`skills/review-pr/`](skills/review-pr/), and posts the report as one
comment per pull request, edited in place on later commits. A commit is reviewed
once, the agent can read the checkout and nothing else, and it never
approves, merges or pushes. It shares the loop's lock, log, status file and
stop file.

Files: [`scripts/loop.py`](scripts/loop.py), [`scripts/dashboard_data.py`](scripts/dashboard_data.py), [`tests/test_loop.py`](tests/test_loop.py), [`tests/test_dashboard_data.py`](tests/test_dashboard_data.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md)

**Do:** nothing, or start `loop.py review` on the machine the loop runs on, in a clone of its own if `run` is working the first.

## 2026-10-13: Where a change lives

[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) says which changes reach the team and which stay on your machine, and why a
skill kept in both this repo and `~/.claude/skills/` runs differently for you than for everyone else.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-13: The PR review workflow runs

[`examples/ci/review-pr.yml`](examples/ci/review-pr.yml) failed on every run: the CLI refuses Grep and Glob path rules. It now
denies `/proc` with one Read rule, pins the CLI, prints why a run failed, and says the key must be scoped to a workspace.

Files: [`examples/ci/review-pr.yml`](examples/ci/review-pr.yml), [`tests/test_review_pr_workflow.py`](tests/test_review_pr_workflow.py)

**Do:** copied it already? Copy it again.

## 2026-10-13: A standup skill

[`skills/standup/`](skills/standup/) gives you one morning read of what's on you, from GitHub, the
loop and any calendar, email or tracker your session reaches, then asks about
each item and suggests an order for the day. It reads only and changes nothing.

Files: [`skills/standup/SKILL.md`](skills/standup/SKILL.md), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md), [`STARTER-SKILLS.md`](STARTER-SKILLS.md), [`tests/test_skills.py`](tests/test_skills.py)

**Do:** nothing; ask for a standup in a new session.

## 2026-10-13: The loop off your laptop

"The loop" in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) has a subsection, *Off your laptop*: where the loop can run
besides your terminal, what each place costs, and the limits of GitHub Actions.
[`examples/ci/loop.yml`](examples/ci/loop.yml) runs one pass there on a schedule or on demand.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`examples/ci/loop.yml`](examples/ci/loop.yml), [`tests/test_ci_example.py`](tests/test_ci_example.py)

**Do:** to use it, copy it into [`.github/workflows/`](.github/workflows/) and add the secret it names,
`ANTHROPIC_API_KEY`.

## 2026-10-13: Review every pull request in CI

[`examples/ci/review-pr.yml`](examples/ci/review-pr.yml) is a GitHub Actions workflow that runs the
`review-pr` skill on every pull request and posts its report as one comment. It
runs on `pull_request` only, skips forks with a notice, and gives the agent no
GitHub token.

Files: [`examples/ci/review-pr.yml`](examples/ci/review-pr.yml), [`tests/test_review_pr_workflow.py`](tests/test_review_pr_workflow.py),
[`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md)

**Do:** to use it, copy it into [`.github/workflows/`](.github/workflows/) and add the secret it
names, `ANTHROPIC_API_KEY`, as a repository secret.

## 2026-10-13: The loop, animated

"The loop" in [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) has an animation after its step table,
[`docs/one-issue-through-the-loop.gif`](docs/one-issue-through-the-loop.gif): one issue through Discover, Shape, Build and
Validate, a FIX round back to Build, then a pull request the loop doesn't
merge. The log lines are in the format [`scripts/loop.py`](scripts/loop.py) writes.

Files: [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`docs/one-issue-through-the-loop.gif`](docs/one-issue-through-the-loop.gif)

**Do:** nothing.

## 2026-10-13: The README explains gates

[`README.md`](README.md) has a new section, *Gates: done is a script's call*: what a gate
is, the three places one runs and what each catches, when a check earns one,
and how a job's gate differs from the gate at the end of a phase. An
animation, [`docs/where-a-gate-runs.gif`](docs/where-a-gate-runs.gif), shows one gate file catching three
different mistakes in three places.

Files: [`README.md`](README.md), [`docs/where-a-gate-runs.gif`](docs/where-a-gate-runs.gif)

**Do:** nothing.

## 2026-10-12: link_files leaves . plain

[`scripts/link_files.py`](scripts/link_files.py) no longer turns a backticked `.` or `./` into a link
to the file's own folder. Below the root it used to; at the root it never did.
Named folders still link as before.

Files: [`scripts/link_files.py`](scripts/link_files.py), [`tests/test_link_files.py`](tests/test_link_files.py)

**Do:** nothing.

## 2026-10-12: loop-control starts the loop in tmux

When tmux is installed, [`skills/loop-control/`](skills/loop-control/) starts the loop in a tmux
session named after the clone's folder, instead of in the background of the
conversation. It keeps running after the conversation ends, and
`tmux attach -t loop-<folder>` opens it to watch; `Ctrl-b d` leaves it
running. Without tmux it starts in the background as before.
[`scripts/loop.py`](scripts/loop.py), run inside tmux, logs a `START` line with the session name
and `tmux attach -t <name>`, and writes the name to `tmux` in
`.loop/status.json` while it runs. The loop pane (0.2.0) shows it under its
first line, with a button that copies the attach command.

Files: [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py),
[`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** install tmux if you want to watch the loop this way. The pane's new
line arrives with your next session.

## 2026-10-12: Tickets use Stelliad's sections

The issue template, [`steering/tickets.md`](steering/tickets.md) and the `loop-control` readiness
check now use the sections of Stelliad's Ticket Authoring Standard: Objective,
Why, Acceptance Criteria (flat checkboxes), Scope with In and Out, and Risk,
plus Verification, Context, Dependencies or References when they carry
something. `stelliad:create-ticket` writes this shape and
`stelliad:review-ticket` grades it; its checker blocked every ticket in the old
What and why / Done means shape. The loop's own rules stay on top: at least
one criterion is proved by a test the loop's test command runs, and a ticket
with High or Critical risk, a Human Approval section or an open dependency
isn't loop-ready. The loop's comment on a
blocked issue now says to fix the acceptance criteria.

Files: [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md), [`steering/tickets.md`](steering/tickets.md),
[`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`scripts/loop.py`](scripts/loop.py), [`tests/test_tickets.py`](tests/test_tickets.py)

**Do:** rewrite open tickets in the new shape before you label them
`loop-ready`: `loop-control` now wants `stelliad:review-ticket` to say READY,
and the checker blocks the old shape. Tickets already labelled still run, since
the loop reads the whole issue body.

## 2026-10-12: CI runs the link check

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) now runs `python3 scripts/link_files.py --check`, so
a pull request that names a tracked file in its Markdown without linking it
fails CI instead of merging. It's checked against what git tracks, so a file
added in the same change counts.

Files: [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`README.md`](README.md)

**Do:** run `python3 scripts/link_files.py` before you push if you've
written file names into Markdown. It adds the links for you.

## 2026-10-12: Stelliad comes switched on

[`.claude/settings.json`](.claude/settings.json) now names the public Stelliad marketplace and switches
its plugin on, so trusting the folder switches it on, with no separate prompt.
Its skills run as `stelliad:<name>`: `stelliad:create-spec` and the spec loop
for specs, `stelliad:create-ticket` and `review-ticket` for issues the loop can
take. [`AGENTS.md`](AGENTS.md) points spec and ticket work at them, the README and
[`STARTER-SKILLS.md`](STARTER-SKILLS.md) say why Stelliad is the one set installed rather than copied,
and the lens counts its skills as the harness's. A new test checks every
plugin the settings switch on comes from a marketplace they name.
[`.gitignore`](.gitignore) now ignores `.claude/settings.local.json`, where the
per-person opt-out below is written, so it can't be committed by accident.

Files: [`.claude/settings.json`](.claude/settings.json), [`.claude/harness-lens.json`](.claude/harness-lens.json), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md),
[`STARTER-SKILLS.md`](STARTER-SKILLS.md), [`examples/mods/harness-lens/README.md`](examples/mods/harness-lens/README.md), [`tests/test_plugins.py`](tests/test_plugins.py), [`.gitignore`](.gitignore)

**Do:** in an older copy, add the `stelliad` entry to `extraKnownMarketplaces`
and `"stelliad@stelliad": true` to `enabledPlugins` in [`.claude/settings.json`](.claude/settings.json),
and copy [`.claude/harness-lens.json`](.claude/harness-lens.json). Stelliad should come on with your next
session in that folder; if it doesn't, run `/plugin install stelliad@stelliad`.
To keep it off for yourself, run
`claude plugin disable stelliad@stelliad --scope local`.

## 2026-10-11: link_files.py leaves ~~~ code blocks alone

[`scripts/link_files.py`](scripts/link_files.py) now treats a block fenced with `~~~` as code, the same
as one fenced with three backticks, and a block closes only on the marker that
opened it, so file names inside it stay plain.

Files: [`scripts/link_files.py`](scripts/link_files.py), [`tests/test_link_files.py`](tests/test_link_files.py)

**Do:** if your copy has `~~~` blocks, check them for links like
``[`name`](path)`` that an earlier run added and remove them by hand.
Re-running the script won't remove them.

## 2026-10-11: Loop commits use the issue title

Each round's commit from [`scripts/loop.py`](scripts/loop.py) now takes the issue's title as its
subject and names the issue and round in its body, so a squash merge leaves a
readable line on `main` instead of `loop: issue N round R`.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing.

## 2026-10-11: loop run --issue exits when that issue is done

`python3 scripts/loop.py run --issue N` now stops once issue N has a pull
request or is blocked, or logs `IDLE` once and stops if N isn't ready, instead
of polling for an issue that can never come.

Files: [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py)

**Do:** nothing.

## 2026-10-11: check_setup stops on --help or an unknown flag

[`scripts/check_setup.py`](scripts/check_setup.py) now reads its arguments with argparse, so `--help`
prints usage and a mistyped flag such as `--chek` stops with an error, instead
of either one running every check.

Files: [`scripts/check_setup.py`](scripts/check_setup.py), [`tests/test_check_setup.py`](tests/test_check_setup.py)

**Do:** nothing.

## 2026-10-11: usage_report refuses a date it can't read

[`scripts/usage_report.py`](scripts/usage_report.py) now stops with an error naming `--since` and the
`YYYY-MM-DD` format when given a date it can't read, instead of printing a
report that silently counts the wrong lines.

Files: [`scripts/usage_report.py`](scripts/usage_report.py), [`tests/test_usage.py`](tests/test_usage.py)

**Do:** nothing.

## 2026-10-11: link_files stops on --help or an unknown flag

[`scripts/link_files.py`](scripts/link_files.py) now reads its arguments with argparse, so `--help`
prints usage and a mistyped flag such as `--chek` stops with an error, instead
of either one linking every file name in the repo.

Files: [`scripts/link_files.py`](scripts/link_files.py), [`tests/test_link_files.py`](tests/test_link_files.py)

**Do:** nothing.

## 2026-10-11: The lens can show the session's scope

A harness that scopes a session to one client or project can now see that
scope on the lens line, first: `scope: partner fabrikam`. List the files that
hold it under a new `scope` key in [`.claude/harness-lens.json`](.claude/harness-lens.json); `/lens` prints
it too. The starter declares no scope, so its band doesn't change.

Files: [`examples/mods/harness-lens/`](examples/mods/harness-lens/) (`hooks/logic.ts`, `hooks/register.tsx`,
`types/index.d.ts`, [`README.md`](examples/mods/harness-lens/README.md), the tests), version 0.2.0.

**Do:** nothing, unless your harness has a scope file. Then add its path to
`scope` in [`.claude/harness-lens.json`](.claude/harness-lens.json).

## 2026-10-09: What a ticket holds, and how one ends

[`steering/tickets.md`](steering/tickets.md) says what goes in an issue (what and why, a "done
means" a check can prove, what's out of scope, pointers), when one is ready
for the loop, what a comment on one is for, and how one ends. New issues on
GitHub start from [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md). The loop's pull
request now says `Closes #N`, so merging it closes the issue, and the loop
comments on the issue when it opens the pull request or blocks.

**Files:** [`steering/tickets.md`](steering/tickets.md), [`.github/ISSUE_TEMPLATE/loop-task.md`](.github/ISSUE_TEMPLATE/loop-task.md), [`scripts/loop.py`](scripts/loop.py),
[`tests/test_loop.py`](tests/test_loop.py), [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`AGENTS.md`](AGENTS.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md),
[`docs/specs/lightweight-loop.md`](docs/specs/lightweight-loop.md)

**Do:** take the steering file, its row in [`AGENTS.md`](AGENTS.md), the issue template and
[`scripts/loop.py`](scripts/loop.py). The loop's `gh` sign-in now needs permission to comment on
issues, which a normal sign-in has.

## 2026-10-09: Loop control skill

[`skills/loop-control/`](skills/loop-control/) drives the loop from a conversation. "Put #12 on the
loop" reads the issue, checks it's one change with a check that proves it and
nothing outside the repo, says if the pull request would be public, and asks
before labelling. It also starts the loop (setup check and dry run first),
says what the loop did (outcome, rounds, review findings, what the review
couldn't check), and stops it with the label taken off first.

**Files:** [`skills/loop-control/SKILL.md`](skills/loop-control/SKILL.md), [`AGENTS.md`](AGENTS.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** take [`skills/loop-control/`](skills/loop-control/) and its row in [`AGENTS.md`](AGENTS.md).

## 2026-10-09: Loop pane

A Claude Code mod: `/loop-pane` opens a pane beside the conversation showing
the loop. Whether it's running, which ready issues are waiting, and for each
issue the step it's on and its round, the last test and review results, and
its pull request, with a button that copies the link. An issue that reaches
an end pops up a notice. It reads `.loop/status.json` every two seconds while
the pane is open and only reads. It's on by default, like the lens.

**Files:** [`examples/mods/loop-pane/`](examples/mods/loop-pane/), [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json),
[`.claude/settings.json`](.claude/settings.json), [`AGENTS.md`](AGENTS.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** take [`examples/mods/loop-pane/`](examples/mods/loop-pane/) and the `loop-pane` entry in
[`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), and add
`"loop-pane@sanvio-harness-starter": true` to `enabledPlugins` in your
[`.claude/settings.json`](.claude/settings.json). Needs the status file entry below.

## 2026-10-09: The loop writes a status file

[`scripts/loop.py`](scripts/loop.py) now keeps `.loop/status.json` up to date at every step:
whether it's running, which ready issues are waiting, and for each issue the
step it's on, the round, the last test and review results, and the pull
request. The log stays as it was. A dashboard, a pane or a script reads the
file instead of parsing the log.

**Files:** [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** take [`scripts/loop.py`](scripts/loop.py) if you haven't changed yours. `.loop/` is already
gitignored.

## 2026-10-09: How to try the loop

[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) now shows the loop's flags (`--dry-run`, `--once`,
`--issue`), says to try it on a private copy because a real run opens a pull
request, and says what the review agent can and can't check.

**Files:** [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing.

## 2026-10-09: What counts lives in this file

What gets an entry here, and the shape of one, moved from
[`steering/operating.md`](steering/operating.md) to the top of this file, where you are when you write
one. [`steering/operating.md`](steering/operating.md) loads into every session, and it no longer
repeats what [`AGENTS.md`](AGENTS.md) already says about the company files. The
always-loaded set is about 30 lines shorter.

**Files:** [`CHANGELOG.md`](CHANGELOG.md), [`steering/operating.md`](steering/operating.md), [`AGENTS.md`](AGENTS.md),
[`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md)

**Do:** if you copied [`steering/operating.md`](steering/operating.md), take the new one, or delete
its "Telling people what changed" section and take this file's header.

## 2026-10-09: Where it came from

The README now says who makes the starter and asks one thing beyond the MIT
licence: keep the line that says where a file came from. Each skill carries
that line as a `license:` field in its frontmatter, and the gate, the guard
and the git hook carry it as a comment. [`CITATION.cff`](CITATION.cff) turns on GitHub's
"Cite this repository" button.

**Files:** [`README.md`](README.md), [`CITATION.cff`](CITATION.cff), every `SKILL.md`,
[`examples/proposal/gates/proposal_gate.py`](examples/proposal/gates/proposal_gate.py), [`.claude/hooks/guard.py`](.claude/hooks/guard.py),
[`.githooks/pre-commit`](.githooks/pre-commit)

**Do:** nothing. If you copy a file into your own harness, keep its credit line.

## 2026-10-09: Usage log and sprint report

A new hook logs which skills, agents and slash commands ran, and when the guard
refused or asked and whether you said yes. Names and counts only, never
prompts, paths or code, in `.harness/usage/<you>.jsonl`, which is gitignored.
At the end of a sprint, `harness-report` turns your log into a short report with
your own proposals, shared as a pull request into [`reports/usage/`](reports/usage/). Whoever owns
the harness reads them together and decides what goes in.

**Files:** [`.claude/hooks/usage_log.py`](.claude/hooks/usage_log.py), [`.claude/settings.json`](.claude/settings.json), [`scripts/usage_report.py`](scripts/usage_report.py),
[`skills/harness-report/SKILL.md`](skills/harness-report/SKILL.md), [`reports/usage/README.md`](reports/usage/README.md), [`.gitignore`](.gitignore),
[`tests/test_usage.py`](tests/test_usage.py), [`AGENTS.md`](AGENTS.md), [`README.md`](README.md)

**Do:** take the files above, add the usage-log entries from [`.claude/settings.json`](.claude/settings.json) to
yours, and add `.harness/` to your [`.gitignore`](.gitignore). Tell your team it's on, and
that `HARNESS_USAGE_LOG=off` turns it off for them.

## 2026-10-09: A loop that runs without you

[`scripts/loop.py`](scripts/loop.py) takes an open issue labelled `loop-ready`
through the flywheel: a fresh agent plans it, another builds it in a worktree,
the script runs your tests itself, a third fresh session reviews the diff, and
a pull request opens when both pass. Five rounds, then the issue is labelled
`loop:blocked`. It writes one plain log, `.loop/loop.log`, to watch with
`tail -f`, and a `.loop/lessons.md` in the shape [`skills/learn/`](skills/learn/)
reads. It checks the issue is still open before it opens a pull request, and
it never merges. Standard library only.

**Files:** [`scripts/loop.py`](scripts/loop.py), [`tests/test_loop.py`](tests/test_loop.py),
[`docs/specs/lightweight-loop.md`](docs/specs/lightweight-loop.md), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`README.md`](README.md), [`skills/learn/SKILL.md`](skills/learn/SKILL.md),
[`.gitignore`](.gitignore)

**Do:** take [`scripts/loop.py`](scripts/loop.py) and its test, and add `.loop/` to your
[`.gitignore`](.gitignore). Set `test_command` in a `loop.json` at your repo root to the
command that proves a change works, then try `python3 scripts/loop.py run --dry-run`.
It needs `git` and a signed-in `gh`.

## 2026-10-09: The harness lens is on by default

The lens now loads by itself in Claude Code: [`.claude/settings.json`](.claude/settings.json) names
this repo as a plugin marketplace, listed in [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), and
turns the lens on. Its README says how to install it from inside a session if
it doesn't show, and how to turn it off just for you.
`/orientation` now points at the line rather than asking you to load it.
The Set up section of [`README.md`](README.md) covers it too: trust the folder,
what the line looks like, and what to do when it doesn't show.

**Files:** [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), [`.claude/settings.json`](.claude/settings.json),
[`examples/mods/harness-lens/README.md`](examples/mods/harness-lens/README.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md),
[`AGENTS.md`](AGENTS.md), [`README.md`](README.md)

**Do:** take [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), and add the `extraKnownMarketplaces`
and `enabledPlugins` blocks from [`.claude/settings.json`](.claude/settings.json) to yours. Then restart
Claude Code at the root.

## 2026-10-09: The guard lets an existence check through

The guard refused `test -e .env`, the very check [`steering/data-and-tools.md`](steering/data-and-tools.md)
and the guard's own message tell the agent to use. `test -e`, `-f`, `-s` and
`[ -e … ]` on a credential file now pass. Anything else in the same command
still has to: `test -f .env && cat .env` is refused as before.

**Files:** [`.claude/hooks/guard.py`](.claude/hooks/guard.py), [`tests/test_agent_hooks.py`](tests/test_agent_hooks.py)

**Do:** take [`.claude/hooks/guard.py`](.claude/hooks/guard.py) if you haven't changed yours.

## 2026-10-09: Harness lens

A Claude Code mod that draws one line above the prompt naming which layer just
acted: the steering read, the skill followed, the last gate and how it went, a
tool the guard refused, the reviewer. `/lens` lists everything the harness did
in the session. It only looks, and it shows only this harness's own skills and
agents. `/orientation` now offers it at the end, for Claude Code users.

**Files:** [`examples/mods/harness-lens/`](examples/mods/harness-lens/), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`AGENTS.md`](AGENTS.md),
[`README.md`](README.md), [`tests/test_steering.py`](tests/test_steering.py) (the house-style check skips what git ignores, so the
types Claude Code lays into a loaded mod don't fail it)

**Do:** nothing. To try it, start Claude Code from the harness root with
`claude --plugin-dir examples/mods/harness-lens`.

## 2026-10-08: File names are links

Every file or folder a Markdown file names is now a link to it, so you can
click from the README, a skill or a steering file straight to what it means.
[`scripts/link_files.py`](scripts/link_files.py) does it for the whole repo and is safe to run again;
[`steering/operating.md`](steering/operating.md) says to keep doing it.

**Files:** every tracked `.md` file, [`scripts/link_files.py`](scripts/link_files.py),
[`tests/test_link_files.py`](tests/test_link_files.py), [`steering/operating.md`](steering/operating.md)

**Do:** run `python3 scripts/link_files.py` after editing your own Markdown.
Read the diff before committing: it skips mentions of another project's
file, but a name it can't tell apart is yours to check.

## 2026-10-08: Two sessions, one clone

`building-and-testing.md` now says to give a second agent session its own git
worktree, so two sessions never share a branch or a checkout. The README now
opens with what a harness is, for someone who has never seen one, and shows
what shapes a session (what the agent reads and can skip, and what checks it)
and where something new goes, in the order `learn` uses.

**Files:** [`steering/building-and-testing.md`](steering/building-and-testing.md), [`README.md`](README.md),
[`docs/what-is-a-harness.gif`](docs/what-is-a-harness.gif), [`docs/what-shapes-a-session.gif`](docs/what-shapes-a-session.gif),
[`docs/where-it-goes.gif`](docs/where-it-goes.gif)

**Do:** if you run two agents at once, start the second in a worktree.

## 2026-10-07: Running one harness across teams

[`HOW-IT-WORKS.md`](HOW-IT-WORKS.md) now says how strictness follows risk (a read-only project
against one that writes to something people use), how a change to the harness
travels from one person's mistake to everyone's `/whats-new`, and who owns
which part, with `CODEOWNERS` to make it hold.

**Files:** [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md)

**Do:** nothing. If more than one person changes your harness, read "Who owns
what" and decide yours.

## 2026-10-07: CI for your own repos, and the deploy workflow

[`examples/ci/project-checks.yml`](examples/ci/project-checks.yml) is CI to copy into a repo in [`projects/`](projects/). It's
green on an empty repo and checks more as the repo grows. `deploying.md` has a
new section on the deploy workflow: one workflow with a caller per
environment, production started by hand with a typed confirmation, plan on
the pull request and apply only in the deploy, short-lived credentials.

**Files:** [`examples/ci/project-checks.yml`](examples/ci/project-checks.yml), [`steering/deploying.md`](steering/deploying.md),
[`steering/building-and-testing.md`](steering/building-and-testing.md), [`projects/README.md`](projects/README.md)

**Do:** copy [`examples/ci/project-checks.yml`](examples/ci/project-checks.yml) into each of your code repos as
`.github/workflows/checks.yml`, then require its jobs once they've run.

## 2026-10-07: Secret scan in CI

[`.github/workflows/secrets.yml`](.github/workflows/secrets.yml) runs gitleaks over the whole history on every
push to main and every pull request. The hook checks for secrets too, but
`--no-verify` skips the hook, and nothing skips this.

**Files:** [`.github/workflows/secrets.yml`](.github/workflows/secrets.yml), [`README.md`](README.md)

**Do:** take the file from the starter. After it has run once on a pull
request, add `secret scan` to your required checks. If it finds something,
rotate the secret first: deleting the commit doesn't un-leak it.

## 2026-10-07: CI should block, not just report

Nothing in your copy changes. CI runs the tests, the gate and the setup check
on every push, but until branch protection requires its checks, a red run
still lets the merge through. A check that blocks nothing is decoration.

**Files:** none. It's a setting on GitHub. [`steering/project-setup.md`](steering/project-setup.md) has the
steps.

**Do:** protect `main` and require CI's checks. Take the names from a run that
actually happened, not from the workflow file: unrenamed, they're
`checks (python 3.9)` and `checks (python 3.13)`. A wrong name waits forever
and blocks every pull request. Read the protection back to confirm it took.
Branch protection on a private repo needs a paid GitHub plan; on the free plan,
read every CI run before you merge.

## 2026-10-07: Example gate catches empty sections

The proposal example's gate now fails a required section that has a heading
and nothing under it: no text, only whitespace, or only an HTML comment. Each
one gets its own `empty section: <name>` line. An empty Fees section still
reports `no fee rows under Fees`, and a missing heading still reports only
`missing section: <name>`.

**Files:** [`examples/proposal/gates/proposal_gate.py`](examples/proposal/gates/proposal_gate.py), [`tests/test_gate.py`](tests/test_gate.py),
`CHANGELOG.md`

**Do:** nothing.

## 2026-10-07: What goes in the log

[`steering/operating.md`](steering/operating.md) now says which changes get an entry here: anything
new, anything that works differently, anything that moved, and anything you
have to act on. `whats-new` also stops at naming commands, and no longer
offers to merge the starter's changes, which can't work on a template copy.

**Files:** [`steering/operating.md`](steering/operating.md), [`AGENTS.md`](AGENTS.md), [`skills/whats-new/SKILL.md`](skills/whats-new/SKILL.md),
[`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), `CHANGELOG.md`

**Do:** nothing. Add an entry when you change something noticeable.

## 2026-10-07: What's new

A release log, this file, and a skill that answers "what's new" from it,
including what the public starter has that your copy doesn't.

**Files:** `CHANGELOG.md`, [`skills/whats-new/`](skills/whats-new/), [`AGENTS.md`](AGENTS.md),
[`skills/review-pr/SKILL.md`](skills/review-pr/SKILL.md), [`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`README.md`](README.md),
[`tests/test_changelog.py`](tests/test_changelog.py), [`tests/test_steering.py`](tests/test_steering.py)

**Do:** nothing. From now on, ask "what's new" after the starter changes.

## 2026-10-07: Building, testing and deploying steering

Two on-demand steering files. `building-and-testing.md`: spec first, small
changes, tests that fail when the behaviour breaks, never weaken a test.
`deploying.md`: infrastructure as code, the deploy script first, staging
before production, a known rollback, and a human yes for every production
deploy. `project-setup.md` now points at both instead of repeating them.

**Files:** [`steering/building-and-testing.md`](steering/building-and-testing.md), [`steering/deploying.md`](steering/deploying.md),
[`steering/project-setup.md`](steering/project-setup.md), [`steering/gates.md`](steering/gates.md), [`AGENTS.md`](AGENTS.md),
[`skills/learn/SKILL.md`](skills/learn/SKILL.md)

**Do:** nothing. Edit both to match how your team builds and ships.

## 2026-10-07: Gate guide

[`steering/gates.md`](steering/gates.md): whether a check earns a gate, the six places one can run
(skill step, Claude guard, git hook, CI, required check, release step) and
what each one misses, and the question each phase gate asks. Orientation now
adds a new gate to CI as well as the hook.

**Files:** [`steering/gates.md`](steering/gates.md), [`gates/README.md`](gates/README.md), [`steering/operating.md`](steering/operating.md),
[`skills/orientation/SKILL.md`](skills/orientation/SKILL.md), [`skills/learn/SKILL.md`](skills/learn/SKILL.md), [`AGENTS.md`](AGENTS.md)

**Do:** if you added a gate to the hook before this, add the same command,
with no file arguments, as a step in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## 2026-10-07: Steering

Six light steering files in [`steering/`](steering/): how the agent operates, how it
replies, what data may go to which tool, writing, project setup and model
choice. Three load every session, through [`AGENTS.md`](AGENTS.md) and [`.kiro/steering/`](.kiro/steering/).

**Files:** [`steering/`](steering/), [`.kiro/steering/`](.kiro/steering/), [`AGENTS.md`](AGENTS.md), [`scripts/check_setup.py`](scripts/check_setup.py),
[`tests/test_steering.py`](tests/test_steering.py)

**Do:** read the three that always load, and edit them to sound like you.

## 2026-10-07: The proposal job moved to examples/

The root is generic now. The proposal job (its skill, gate, data, template,
review brief and finished proposal) lives in [`examples/proposal/`](examples/proposal/), and there's
one generic reviewer in [`agents/reviewer.md`](agents/reviewer.md) that takes a brief per job.

**Files:** [`examples/proposal/`](examples/proposal/), [`agents/reviewer.md`](agents/reviewer.md), [`gates/README.md`](gates/README.md),
[`.githooks/pre-commit`](.githooks/pre-commit), [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`.claude/agents/`](.claude/agents/),
[`AGENTS.md`](AGENTS.md), [`scripts/check_setup.py`](scripts/check_setup.py)

**Do:** if you copied the starter before this, your proposal files are at the
old paths and block 2 of your hook points at the old gate. Keep your own
blocks, take block 2 from the starter, and run `python3 scripts/check_setup.py`.

## 2026-10-07: Your repos inside the harness, and two review skills

[`projects/`](projects/) for cloning your code repos into, so they work under the
harness's rules. `review-pr` and `review-tests`, a check for personal skills
that hide the repo's, and [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md).

**Files:** [`projects/README.md`](projects/README.md), [`skills/review-pr/`](skills/review-pr/), [`skills/review-tests/`](skills/review-tests/),
[`CLAUDE.md`](CLAUDE.md), [`.ignore`](.ignore), [`.gitignore`](.gitignore), [`HOW-IT-WORKS.md`](HOW-IT-WORKS.md), [`scripts/check_setup.py`](scripts/check_setup.py)

**Do:** start the agent from the harness root, never from inside a project.
[`projects/README.md`](projects/README.md) has why.

## 2026-10-07: Orientation, company record, guards, learn and CI

`/orientation` sets you up: checks the clone, maps where your company's data
lives, interviews you for a company record, and builds the five layers around
your job. Claude Code guards refuse credential files and ask before a
connector changes anything. `learn` writes a correction into the file that
governs it. CI runs the tests, the gate and the setup check.

**Files:** [`skills/orientation/`](skills/orientation/), [`skills/learn/`](skills/learn/), [`company/`](company/),
[`.claude/settings.json`](.claude/settings.json), [`.claude/hooks/`](.claude/hooks/), [`.github/workflows/ci.yml`](.github/workflows/ci.yml),
[`scripts/check_setup.py`](scripts/check_setup.py), [`AGENTS.md`](AGENTS.md)

**Do:** run `git config core.hooksPath .githooks` if you haven't, then
`/orientation`.

## 2026-10-06: Starter skills list

[`STARTER-SKILLS.md`](STARTER-SKILLS.md): skills worth adding first, where they come from, and how
to make one your own.

**Files:** [`STARTER-SKILLS.md`](STARTER-SKILLS.md)

**Do:** nothing. Read it before you install an outside skill.

## 2026-09-23: The five layers

The starter itself: instructions, a skill, a gate, a hook and a review agent,
each tagged `step-1` to `step-5`, plus `review-skill` and the four loops.

**Files:** everything

**Do:** `git diff step-1 step-2` shows what one layer adds.
