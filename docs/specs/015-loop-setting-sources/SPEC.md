---
id: SPEC-015
status: draft
created: 2026-12-13
updated: 2026-12-13
owner: Pat
---

# SPEC-015: The loop's sessions load no settings their worktree can change

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

Every Claude Code session [`scripts/loop.py`](../../../scripts/loop.py) starts outside caller mode loads the
worktree's own project settings, so what a build writes there runs in the next
session, outside the sandbox. This spec closes that route, the first of the two
#995 names, by giving every loop session only the settings the loop passes it.
The second route, writes outside the worktree, is #1009.

**Parked 2026-12-13 (Pat).** #1009 holds test commands from writing the worktree's [`.claude/`](../../../.claude/) and `.mcp.json`, and Claude Code 2.1.346 refuses its own sessions those writes (Q4), so the route is closed today and #995 is closed. Build this if a Claude Code upgrade lets a headless session write either again: re-measure as Q4 describes after each upgrade.

## Problem

A caller project's build and tester sessions run with
`--setting-sources user --strict-mcp-config` (#597), so nothing in their
checkout's [`.claude/`](../../../.claude/) loads. Every other session the loop starts reads the
worktree's [`.claude/settings.json`](../../../.claude/settings.json) and `.mcp.json`. A hook or an allow rule
written there by one session runs in the next session in that worktree, before
any guard and outside Claude Code's sandbox, with the person's own `gh` login
and whatever else the machine holds.

The obstacle to applying #597 everywhere: in the factory's own loop, the
worktree's project settings are where the guard hook and the factory's plugins
come from. `guard_settings()` passes the guard by `--settings` only for a
project (`self.project`), and `plugin_settings()` reads the factory's own
[`.claude/settings.json`](../../../.claude/settings.json) to decide which plugins stay on. Turning project sources
off without replacing them would start the factory's own build with no guard.

## Goals

1. No session the loop starts loads hooks, permissions, plugins or MCP servers
   from a file in its worktree.
2. Every session the loop starts still runs the guard hook and the plugins it
   runs today, taken from the factory's root, not from the worktree.
3. A project that needs its own checkout's settings can say so, and the log
   says that it did.

## Non-Goals

- Changing what a caller project's sessions load (#597 already holds them).
- Changing the agents' own tool permissions or the sandbox (SPEC-003, #806).
- Holding non-Claude agents (Kiro, Goose, Codex, OpenCode, Copilot), which have
  their own guards and loaders.

## Affected Areas

```
Affected:
- scripts/loop.py (agent command building: guard_settings, plugin_settings, the sources list)
- tests/test_loop.py
- HOW-IT-WORKS.md (the loop's agents, the project keys table)
- loop.json schema: one new machine key, if Q2 is answered yes
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As the person running the loop, I want a build's edit to its worktree's [`.claude/`](../../../.claude/) to have no effect on the next session, so that model-written hooks never run outside the sandbox. |
| US-002 | As the owner of a project whose build needs its own Claude Code settings, I want to opt that project back in, knowingly, so that its builds keep working. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Ubiquitous | Every `claude` session the loop starts shall run with `--setting-sources user --strict-mcp-config`. |
| REQ-002 | Ubiquitous | Every `claude` session the loop starts shall receive the guard hook by `--settings`, built from the factory's root, whether or not a project is set. |
| REQ-003 | Ubiquitous | The plugins a session keeps on shall be decided from the factory root's [`.claude/settings.json`](../../../.claude/settings.json), never the worktree's. |
| REQ-004 | Optional | Where a project's entry in the factory's `loop.json` sets the opt-out Q2 names, the system shall leave project sources on for that project's sessions and log one `WARN` at start naming the project. |
| REQ-005 | Unwanted Behavior | If the guard settings can't be built from the factory's root, then the system shall start no session and log one `ERROR`. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | Every build, tester, plan and review command the loop builds, for the factory and for a project, carries both flags | a test over `Loop.argv()` for each role and mode |
| AC-002 | REQ-002 | The factory's own build command carries the guard hook in `--settings` | a test that fails when `guard_settings()` is skipped for a factory run |
| AC-003 | REQ-001 | A hook written to a worktree's [`.claude/settings.json`](../../../.claude/settings.json) doesn't run in the next session there | a live test with a real `claude`, skipped without one |
| AC-004 | REQ-004 | The opt-out leaves the flags off for that project alone and logs the `WARN` | a test |
| AC-005 | REQ-005 | A missing guard stops the run before any issue | a test |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Adding the flags while leaving the factory's own build to find its guard in the worktree | Goal 2 |
| FS-002 | Testing only the command line, not that a worktree hook stays unloaded | Goal 1 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | Nothing a session can write decides which hooks, permissions, plugins or MCP servers the next session loads, unless the project opted out under REQ-004. |

## Privacy and Compliance Requirements

None identified for this spec.

## Infrastructure Requirements

None identified for this spec.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | The start-up `WARN` of REQ-004 names each opted-out project. |

## Database Requirements

None identified for this spec.

## Evaluation Requirements

None identified for this spec.

## Non-Functional Requirements

None identified for this spec.

## Constraints

- The factory's own [`.claude/settings.json`](../../../.claude/settings.json) stays the source of its guard and
  plugins for a person's interactive session; only the loop's sessions change.

## Dependencies

- #995 (the parent issue), #1009 (its second route), #597 (caller mode's flags).

## Out of Scope

- `sandbox_strict` as a default, which #995 also lists. Recommended to stay
  opt-in; not decided here.

## Open Questions

- [ ] Q1. Does anything the factory's own build relies on come only from project settings, beyond the guard hook and the plugins: permissions, an `env` block, a status line? Measure before planning. (ask: Pat, or a read of [`.claude/settings.json`](../../../.claude/settings.json))
- [ ] Q2. Should a project be able to opt out, and under what key in the factory's `loop.json`? Proposed: `project_settings: true` in its `projects` entry. (ask: Pat)
- [ ] Q3. Plan and review sessions read rather than build. Should they get the flags too? Proposed yes: they run in the same worktree after a build. (ask: Pat)
- [x] Q4. Measured 2026-12-13 on Claude Code 2.1.346, in a scratch folder under the loop's build sandbox settings with `-p`: a shell write to [`.claude/settings.json`](../../../.claude/settings.json), to any other file under [`.claude/`](../../../.claude/) and to `.mcp.json` was refused before anything reached the disk. Claude Code treats them as sensitive files that need an approval `-p` can't give, and its sandbox lists [`.claude/settings.json`](../../../.claude/settings.json) as write-denied too. The path left was a test command under `sandbox-exec`, which #1009 now holds. With both, this spec is defence in depth rather than the only fix: whether it's worth building is a question for Pat. Re-measure after a Claude Code upgrade.
