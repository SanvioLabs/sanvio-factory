---
spec: SPEC-008
status: complete
created: 2026-12-04
updated: 2026-12-05
---

# Implementation Plan: SPEC-008

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-04 (Pat: "go"), at commit a5ee736.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) `DEFAULTS`, `PROJECT_KEYS`, `MACHINE_KEYS` (l. 1160-1210) | Any key in `DEFAULTS` that isn't a `PROJECT_KEYS` entry is a machine key: a project's own `loop.json` can't set it, and `load_project_config()` takes it from the factory's top level or the project's entry. REQ-002 needs only new `DEFAULTS` entries |
| `app_problem()` (l. 1971) and its call in `run()` (l. 8897) | The pattern for a start check: `(key, why)` or None, one ERROR line "`key` in loop.json: why, so no issue is taken", exit 1, no agent started. Caller refusal and the claude-only reader check live here too |
| `evaluator_mcp()`, `evaluate()` (l. 5120-5170) | The evaluator's confinement (#757): `--mcp-config` as JSON text, `confined(..., tools="")`, `--allowedTools` for the named tools, `--permission-mode default`, the server started through `/usr/bin/env -u` for every sign-in and secret-like name, and its shell moved out of the worktree first |
| `plan()`, `step_back()` (l. 7427-7480) and the issue flow (l. 7575-7680) | A step between Shape's setup and the plan: `self.agent(..., confine=True, step=...)`, `discard_edits()`, the answer written with `write_unfollowed()`, a failure logged and never blocking, the entry kept in `self.rounds[number]` for the pull request |
| `shape_prompt()`, `build_prompt()`, `step_back_note()` (l. 3050-3260) | How another agent's text reaches a prompt: a heading saying whose it is, `~~~~` fences, a cap. The build gets only the plan, so the planner is told to copy what the build needs |
| `pr_body()`, `step_back_section()` (l. 3924-4040) | Sections are built from the run's entries, every agent's text through `safe_to_post()` |
| `progress_line()` (l. 3711) | Every tool call a claude step makes is written to `agent.log` as `→ <tool name>`, which is how the step's called tools can be read back |
| [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) `READ_VERBS`, `WRITE_VERBS` (l. 206-212) | A loop agent's MCP call runs only when its name reads as a plain read. [`scripts/usage_scrub.py`](../../../scripts/usage_scrub.py) imports `guard` for its patterns, so there is one copy |
| [`tests/test_loop.py`](../../../tests/test_loop.py) `AGENT`, `TestAPass`, `TestEvaluator` | The stand-in agent routes on the prompt's first words and records each step's argv and prompt; the evaluator's tests are the model for the context step's |
| `python3 -m unittest tests.test_loop -k Evaluator` | The runner works and narrows by name |

## Existing Patterns

The context step is the evaluator's confinement applied to a different server,
and the step-back's shape applied before the plan instead of after it. No new
pattern and no dependency. The server's environment handling is lifted out of
`evaluator_mcp()` into one helper both use, so there is one copy.

## Architecture Impact

One optional step at the start of Shape, before `plan()`. With
`context_connector` unset nothing changes (NFR-002).

## Files Expected to Change

| File | Change |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) | `DEFAULTS` keys, `context_problem()`, `context_prompt()`, `context_terms()`, the `Loop.look_up()` step, the quoted reference in `shape_prompt()` and `build_prompt()`, `pr_body()`'s section, the server-environment helper |
| [`tests/test_loop.py`](../../../tests/test_loop.py) | The stand-in's `context` step and `TestContextConnector` |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) | The two new keys |
| [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) | What a context connector may return, and that it needs a row in Approved tools |
| [`examples/context-connector/README.md`](../../../examples/context-connector/README.md), [`CHANGELOG.md`](../../../CHANGELOG.md) | The loop now uses it |

## New Files Expected

None.

## Data Model Changes

None identified.

## API and Interface Changes

`loop.json` gains `context_connector` (`{"command": "...", "tools": [...]}`, off
when empty) and `context_refuse` (extra refused words), both machine keys.

## Infrastructure Changes

None identified.

## Security Considerations

- SEC-001: the report is quoted under a fixed heading and capped
  (`CONTEXT_REPORT_CAP`) in the plan and build prompts; only the confined
  reader calls the server.
- SEC-002: `context_problem()` checks each tool at start; the session allows
  only `mcp__context__<name>` for those names, in the default permission mode.
- SEC-003: the server starts through `/usr/bin/env -u` for every sign-in and
  secret-like name, from its own temp folder.
- SEC-004: `context.md` lives in the issue's folder and goes with it; a caller
  project is refused at start.
- PRIV-001: the refused words and the allow list. PRIV-002: the steering row.
  PRIV-003: no tracked file names a server; the key lives in `loop.json`.

## Observability

- OBS-001: `CONTEXT` log lines for the step's start, its end with tools and
  terms, and a skip with its reason.
- OBS-002: usage recorded under step `context`, which the dashboard groups by.

## Open Implementation Questions

None.
