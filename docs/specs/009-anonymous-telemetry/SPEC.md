---
id: SPEC-009
status: draft
created: 2026-12-04
updated: 2026-12-04
owner: Pat
---

# SPEC-009: Anonymous usage telemetry, on by default and easy to turn off

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

Each copy of Sanvio Factory sends Sanvio a small daily rollup of anonymous counts:
which factory release and Claude Code version it runs, which of the factory's own
skills ran, and how its loop runs ended. Sanvio uses it to see how the factory
performs across every copy, not only the ones it runs itself. It is on by
default, the person is told before anything is sent, and one command or one
environment variable turns it off.

## Problem

- **Sanvio can't see the factory working anywhere but its own machines.** The
  factory is public and copied. Whether a release made loop runs block more
  often, whether a skill is used at all, and which Claude Code versions people
  run are known only for Sanvio's own clones.
- **The numbers that exist stay with each copy's owner, by design.** The usage
  log stays on the machine ([`reports/usage/README.md`](../../../reports/usage/README.md)), and SPEC-004's export
  goes only to a store the copy's own owner runs. Neither reaches Sanvio, and
  neither should: SPEC-004's bundle names projects, issues and people.
- **Feedback arrives by anecdote.** A trial's findings come from one team's
  account of it. There's no count to set them against.

## Goals

1. Sanvio reads, by day and by factory release, how many copies are active, which
   of the factory's own skills and agents ran, and how loop runs ended, from
   every copy that hasn't turned it off.
2. Nothing sent can identify a person, a company, a client, a repository, a
   project or an issue, and nothing sent carries text a person or an agent wrote.
3. The person knows it's on before anything is sent, and sees what would be sent
   whenever they ask.
4. Turning it off takes one command or one environment variable, works at once,
   and holds until the person turns it back on.
5. A company can turn it off for everyone on its machines in one place.
6. A failed send never slows, stops or changes a session or a loop run.

## Non-Goals

- Replacing SPEC-004's usage export or its store. That stays a copy owner's own
  view of their own team, with the detail this spec forbids.
- Prompts, file contents, command text, tool arguments, paths, branch or repo
  names, issue numbers or titles, logins, email addresses, machine names, or
  any free text, in any mode.
- A count per person, per machine or per project. The unit is one copy of the
  factory on one machine, and only as a random ID.
- Claude Code's own telemetry. That is Anthropic's, configured by Anthropic's
  settings, and this spec neither reads nor changes it.
- Crash reports or stack traces.

## Affected Areas

```
Affected:
- scripts/telemetry.py (new): builds, shows and sends the rollup; on/off
- .claude/hooks/session_start.py: the first-run notice and the daily send
- scripts/loop.py: the daily send from a machine that runs only the loop
- .claude/hooks/guard.py: agents can't change the setting or the install ID
- TELEMETRY.md (new): every field, why it's sent, and how to turn it off
- README.md, HOW-IT-WORKS.md, skills/orientation/: where a person learns it's on
- tests/test_telemetry.py (new)
- The receiving end, in Sanvio's own AWS account (not in this repository; see Q3)
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As Sanvio, I want counts from every active copy of the factory, so that I can tell whether a release made it better or worse. |
| US-002 | As a person using the factory, I want to be told telemetry is on before anything leaves my machine, so that I can turn it off first. |
| US-003 | As a person using the factory, I want to see exactly what would be sent, so that I can check it carries nothing of mine. |
| US-004 | As a person using the factory, I want one command to turn it off, so that it's easy to say no. |
| US-005 | As a company's administrator, I want to turn it off on every machine at once, so that our policy holds whatever each person sets. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When a session starts or the loop starts on a copy with telemetry on, the system shall send at most one rollup for each calendar day not yet sent, covering that day only, and never one for the current day. |
| REQ-002 | Ubiquitous | The rollup shall hold only the fields `TELEMETRY.md` lists: the install ID, the day, the factory release, the Claude Code version, the operating system family, the count of sessions, the count of runs of each skill, agent and workflow the factory ships, a single count for every other skill, agent and workflow, the loop's runs by outcome (pull request, blocked, stopped, skipped), rounds per run by band, and tokens per run by band. |
| REQ-003 | Ubiquitous | The factory release shall be the heading of the newest entry in [`CHANGELOG.md`](../../../CHANGELOG.md) that the public repository also has, never a commit hash. |
| REQ-004 | Ubiquitous | The install ID shall be a random value made on the machine, kept in a gitignored file under `.sanvio/`, and made new if that file is deleted. |
| REQ-005 | Event-Driven | When a session starts on a copy that has never shown the notice, the system shall show the person a notice saying telemetry is on, what it sends, where `TELEMETRY.md` is, and how to turn it off, and shall send nothing that day. |
| REQ-006 | Event-Driven | When a person runs `python3 scripts/telemetry.py show`, the system shall print the exact rollup the next send would carry, or say that telemetry is off and why. |
| REQ-007 | Event-Driven | When a person runs `python3 scripts/telemetry.py off`, the system shall stop sending from that copy until the person runs `python3 scripts/telemetry.py on`, and shall delete any rollup waiting to be sent. |
| REQ-008 | State-Driven | While `SANVIO_TELEMETRY` is `off`, `DO_NOT_TRACK` is `1`, or `CI` is set, the system shall send nothing, whatever `telemetry.py on` set. |
| REQ-009 | Unwanted Behavior | If a send fails, times out, or gets anything but success, then the system shall drop that rollup and carry on, with no retry beyond the next day's send. |
| REQ-010 | Ubiquitous | The send shall run apart from the session or loop that started it, and its time shall not count against that session's start. |
| REQ-011 | Unwanted Behavior | If the rollup would hold a field `TELEMETRY.md` doesn't list, or a value outside its listed form, then the system shall send nothing that day. |
| REQ-012 | Unwanted Behavior | If a rollup reaching the receiving end holds a field or a value outside the listed form, then the receiving end shall reject it whole. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-001 | Two session starts on one day send one rollup, for the day before; a session on a day with nothing unsent sends nothing | `python3 -m unittest tests.test_telemetry` |
| AC-002 | REQ-002, REQ-011 | Every key the builder can emit is listed in `TELEMETRY.md`, and a rollup with one more key is refused before sending | `python3 -m unittest tests.test_telemetry` |
| AC-003 | REQ-002 | A skill, agent or workflow a copy added itself is counted only under the single "other" count, never by name | `python3 -m unittest tests.test_telemetry` |
| AC-004 | REQ-003 | On a copy with a local commit and a CHANGELOG entry the public repository lacks, the release sent is the newest heading the public repository has | `python3 -m unittest tests.test_telemetry` |
| AC-005 | REQ-005 | A first session start returns the notice as the hook's `systemMessage`, which the person sees, writes nothing to send that day, and doesn't show the notice again | `python3 -m unittest tests.test_telemetry` |
| AC-006 | REQ-006 | `telemetry.py show` prints the same bytes the next send would carry | `python3 -m unittest tests.test_telemetry` |
| AC-007 | REQ-007, REQ-008 | With `off` run, or each of the three variables set, no request is made, a waiting rollup is gone, and `show` names the reason | `python3 -m unittest tests.test_telemetry` |
| AC-008 | REQ-009, REQ-010 | With the endpoint refusing, hanging or unreachable, a session start returns within its usual time and the hook exits 0 | `python3 -m unittest tests.test_telemetry` |
| AC-009 | REQ-012 | The receiving end rejects a rollup with an extra field, a free-text value or an oversized body | the receiving end's own tests (Q3) |

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Showing the notice only in the hook's text to the agent, which the person doesn't see, rather than as `systemMessage` | Goal 3, REQ-005 |
| FS-002 | Listing fields in `TELEMETRY.md` by hand and testing the document, while the payload is built by code the test doesn't read | Goal 2, REQ-002, AC-002 |
| FS-003 | Sending on the first day and showing the notice in the same session | Goal 3, REQ-005 |
| FS-004 | `off` stopping the send but keeping the day's rollup on disk, so turning it back on sends days the person chose not to send | Goal 4, REQ-007 |
| FS-005 | Counting skills by the name the session reports without checking it against the factory's own list, so a copy's own skill name reaches Sanvio | Goal 2, REQ-002 |
| FS-006 | Testing the send against a stub that always succeeds, so no test sees a slow or failing endpoint | Goal 6, REQ-009, REQ-010 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | The send uses HTTPS to one fixed endpoint named in the code, with certificate checks on, and takes no endpoint from the environment or a file an agent can write. |
| SEC-002 | [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) refuses an agent's write to the telemetry setting and the install ID, as it does for `.sanvio/export.json`, so only a person turns it on or off. |
| SEC-003 | The send carries no credential, and the receiving end accepts no request that changes anything but adding one rollup. |
| SEC-004 | The receiving end limits each request's size and each source's rate, so a flood can't fill the store or run up its cost. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | The receiving end stores no IP address, user agent or other request metadata beyond the time it arrived, in the store or in any log it keeps. |
| PRIV-002 | Every count is of the factory's own names, releases and outcomes. A name or value that isn't on a fixed list in the code is never sent. |
| PRIV-003 | Rollups are deleted after a fixed period (proposed: 13 months, see Q4) by the store's own lifecycle. |
| PRIV-004 | `TELEMETRY.md` states what is sent, why, who receives it, how long it's kept, and how to turn it off, and the notice links to it. |
| PRIV-005 | Whether default-on is lawful where the factory's users are, above all for the random ID stored on the machine, is decided before release (Q2). |

## Infrastructure Requirements

| ID | Requirement |
|---|---|
| INFRA-001 | A receiving endpoint and a store in Sanvio's own AWS account, in infrastructure code with its access and lifecycle written down. Where that code lives, and its shape, is Q3. |

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | The receiving end counts accepted and rejected rollups each day, so a release that sends a malformed rollup shows as a rise in rejects. |
| OBS-002 | `telemetry.py show` says when the last rollup was sent and whether it was accepted, from a local record that holds no payload. |

## Database Requirements

None identified for this spec. Rollups land as objects in the store; how Sanvio queries them is Q6.

## Evaluation Requirements

None identified for this spec. It calls no model.

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-001 | A session start with telemetry on takes no more than 50 ms longer than with it off, measured on the hook. |
| NFR-002 | A rollup is under 8 KB. |
| NFR-003 | A send gives up after 5 seconds. |

## Constraints

- **SPEC-004's Goal 6 says a copy "sends nothing anywhere until its owner
  configures a store of their own"**, and [`reports/usage/README.md`](../../../reports/usage/README.md) and
  [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) tell people "nothing leaves your machine on its own". Default-on
  telemetry contradicts both. This spec can't go `ready` until Pat rules
  which governs (Q1), and every place that makes that promise is changed in
  the same change.
- [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) tells a copy's owner that customer information goes
  only to tools the customer agreed to. The rollup carries no customer
  information, but a company bound by its own clients' terms may still treat an
  outbound call it didn't approve as a breach. The notice and `TELEMETRY.md` have
  to make it easy for that company to say no before the first send.
- The repository is public: this spec, `TELEMETRY.md` and the field list are read
  by the people whose copies send.
- Standard library only on the sending side, as for the rest of [`scripts/`](../../../scripts/).

## Dependencies

- SPEC-004's shape checking ([`scripts/usage_shape.py`](../../../scripts/usage_shape.py)) as the model for REQ-011, not
  its fields.
- #632's finding, measured with `--settings` as a stand-in for the managed tier
  on 2026-12-04: a settings `env` value beats a person's own `export`, for
  Bash and for hooks. Goal 5 rests on the managed tier doing the same, which
  #632's managed-tier run confirms or doesn't.
- The `gc` agent's review, and a lawyer's answer to Q2.

## Out of Scope

- A public dashboard of the counts.
- Telemetry from projects under [`projects/`](../../../projects/) or from a caller project's loop.
  The rollup counts the factory's own loop and skills; whether a project's
  loop runs count is Q5.
- Sending SPEC-004's detailed mode to Sanvio, ever.

## Open Questions

- [ ] Q1. Default-on contradicts SPEC-004 Goal 6 and the "nothing leaves your machine on its own" promise in [`reports/usage/README.md`](../../../reports/usage/README.md) and [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md). Does this spec supersede them, and is default-on for every copy, or only for copies with no `.sanvio/export.json`, so a team that already runs its own store keeps the old promise? (ask: Pat)
- [ ] Q2. Is default-on lawful for the factory's users, above all in the EU, where storing an ID on someone's machine can need consent whatever it identifies? If not, the notice becomes a question and the default flips to off. (ask: Pat, with the `gc` agent's review, then a lawyer)
- [ ] Q3. Where does the receiving end run: which AWS account, which service (for example API Gateway and Lambda writing to S3), which domain, and in which repository does its infrastructure code live? (ask: Pat)
- [ ] Q4. How long are rollups kept? 13 months is proposed, for a year-on-year view. (ask: Pat)
- [ ] Q5. Should a project's loop under [`projects/`](../../../projects/), and a caller project's, count in the rollup, or only the factory's own loop and sessions? (ask: Pat)
- [ ] Q6. Who reads the counts, and where: the usage store's Grafana pointed at a second bucket, or something else? (ask: Pat)
- [ ] Q7. Are the bands right: rounds per run 1, 2, 3, 4 or more; tokens per run under 100k, 100k to 1M, 1M to 10M, over 10M? (ask: Pat)
- [ ] Q8. Should Sanvio's own copies, including customer-bound fleet nodes, send too, or is telemetry off on every machine Sanvio runs, as its own numbers already reach it through SPEC-004? (ask: Pat)
