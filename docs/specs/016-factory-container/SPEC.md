---
id: SPEC-016
status: ready
created: 2026-12-19
updated: 2026-12-20
owner: Pat
---

# SPEC-016: The factory in a container

The `status` field in the frontmatter above is the only copy of this spec's
state. Its values, in order: `draft`, `ready`, `in-progress`, `complete`.

A spec enters `plan-spec` only once it is `ready`, and `ready` means every Open
Question below is resolved. A person sets it. No skill in this set promotes a
spec to `ready` or to `complete`.

## Summary

A container image that starts, runs the loop, then shuts down: it watches for
ready issues, makes one pass, or works one named issue. It runs with Docker
alone, Docker Desktop on Windows included, and doesn't care which coding agent
a team uses or whether its code is on GitHub or Azure Repos. Customers want to
run the factory this way, and today the only container is a development
environment that needs VS Code or Node to start.

## Problem

The loop already has the modes a container needs: `loop.py run` watches for
issues carrying the ready label, `--once` and `--for` give it an end, and
`run-one --issue N` works one issue and exits with a code that says how it
ended. What's missing is the container around them.

The one container the factory ships, [`.devcontainer/`](../../../.devcontainer/), is a place for a person
to work, not a factory that runs by itself:

- Node, `gh` and Claude Code come from dev container features, so the image is
  only complete when VS Code or the `devcontainer` CLI builds it. `docker
  build` alone gives Python, git and tmux.
- Its sign-ins are interactive: a person runs `claude` and `gh auth login`
  inside it.
- It shares the host's folder. On Windows that brought, on 2026-12-19, CRLF
  line endings (fixed by #1075), a workspace git refuses as owned by someone
  else, and symlinks that only work when the clone turned them on.
- It doesn't build at all as of 2026-12-19: the base image's Yarn package
  source fails `apt-get update`. That and the ownership fix are a separate
  change to [`.devcontainer/`](../../../.devcontainer/), not this spec.

It installs Claude Code only. Teams that use Codex, or keep their code on Azure
Repos, have no way in.

## Goals

1. A container that starts with one command and Docker alone, on Linux, macOS
   and Windows, runs the loop in the mode it's given, and exits when that
   mode's work is done.
2. Three modes: watch (`run`, indefinitely until stopped, or for a set time),
   one pass (`run --once`), and one issue (`run-one --issue N`), the last
   exiting with `run-one`'s own code.
3. Agent-agnostic: whichever agent the factory's `loop.json` names, Claude Code
   or Codex, is installed and signs in from an environment variable.
4. Host-agnostic: the factory, and every project it works under [`projects/`](../../../projects/),
   one or several, are cloned from any HTTPS git URL, on GitHub or Azure Repos,
   and the loop reaches their issues or work items through the host's own
   command line.
6. Works where the company signs in through single sign-on with Microsoft
   Entra ID (Azure AD): every sign-in the container uses is one a person can
   create once, through SSO, and hand it, since nobody is there to sign in.
5. No secret is written into the image, a layer, a log line or a file the
   loop's agents can read.

## Non-Goals

- Replacing [`.devcontainer/`](../../../.devcontainer/). It stays the place a person develops the
  factory.
- Running as a caller factory (`caller: true`). Caller mode needs macOS's
  `sandbox-exec` and refuses to start elsewhere.
- Claude Code's own sandbox (`network_allow`) inside the container. It can't
  start there, so `network_allow` is `null` and the container is the boundary.
- An orchestrator: Kubernetes manifests, a cloud scheduler, autoscaling.
- A prebuilt image in a public registry.

## Affected Areas

```
Affected:
- container/ (new): the Dockerfile, the start script, compose.yaml and a README
- HOW-IT-WORKS.md (Off your laptop, and the dev container's boundary section)
- tests/ (a new test file for the start script)
- CHANGELOG.md
```

## User Stories

| ID | Story |
|---|---|
| US-001 | As a team lead on Windows with Docker Desktop, I want to start the factory with one command, so that the loop works our issues without anyone installing Python, Node or git on the machine. |
| US-002 | As a team lead, I want to start a container that works one issue and stops, so that I can run the factory from a scheduler or a pipeline and pay only while it works. |
| US-003 | As a team that uses Codex, I want the container to run the agent our `loop.json` names, so that we don't need a Claude account. |
| US-004 | As a team whose code is on Azure Repos, I want the container to clone our repos and read our work items, so that the factory works where our code already is. |
| US-005 | As a team with several product repos, I want one factory container to work issues across all of them, so that I don't run and watch a container per repo. |
| US-006 | As a company that signs in through Entra ID SSO, I want the container to use sign-ins our identity team can issue and revoke, so that it fits the access rules we already have. |

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When the container starts in watch mode, the system shall clone the factory and run `python3 scripts/loop.py run`, which polls indefinitely until it is stopped, or with `--for` when a duration is given, and exit when the loop exits. |
| REQ-002 | Event-Driven | When the container starts in one-pass mode, the system shall run `python3 scripts/loop.py run --once` and exit with its code. |
| REQ-003 | Event-Driven | When the container starts in one-issue mode with an issue number, the system shall run `python3 scripts/loop.py run-one --issue N` and exit with `run-one`'s code (0, 1, 2 or 3). |
| REQ-004 | Optional | Where projects are named, one or several, each with a name and a URL, the system shall clone each one into `projects/<name>` and, in watch and one-pass modes, start one loop process for each with `--project projects/<name>`, all in the one container. |
| REQ-010 | Event-Driven | When any one project's loop exits in watch mode, the system shall stop the others as `loop.py stop` does, wait for them, and exit with a non-zero code naming the project whose loop exited first. |
| REQ-012 | Optional | Where the factory's own loop is turned on, the system shall run it beside the projects' loops, for issues on the factory's repo. Off by default. |
| REQ-011 | Event-Driven | When the container starts in one-issue mode, the system shall take the issue's project, where there is one, and run `run-one --issue N --project projects/<name>`. |
| REQ-005 | Ubiquitous | The system shall clone the factory and each project over HTTPS from the URL it is given, on GitHub or Azure Repos, with the credential given at start, and shall write no credential into `.git/config` or a remote URL. |
| REQ-006 | Ubiquitous | The image shall carry Python 3.9 or newer, git, `gh`, `az` with the Azure DevOps extension, Claude Code and Codex, each at a pinned version and, where downloaded directly, checked against a SHA-256. |
| REQ-007 | Unwanted Behavior | If a mode is missing or unknown, one-issue mode has no issue number, the factory's URL is missing, or no sign-in is given for the agent `loop.json` names, then the system shall print one line naming what's missing and exit with code 1 before cloning anything. |
| REQ-008 | Event-Driven | When the container is stopped (`docker stop`), the system shall run `loop.py stop` for each running loop, so each ends at its next step, and exit once they have. The compose file and the README set a stop timeout long enough for a step, since Docker's default 10 seconds isn't. |
| REQ-009 | Optional | Where a volume is mounted for the loop's records, the system shall keep `.loop/` there, so `status.json`, `loop.log` and each issue's plan, test output and review outlive the container. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-003 | In one-issue mode, with stand-ins for git hosting and the agent, the container's exit code is `run-one`'s for an issue that opens a pull request (0) and one that blocks (2) | a test in the new test file, run against the start script with stand-ins |
| AC-002 | REQ-007 | Each missing input in REQ-007 exits 1 with one line naming it, and no clone is attempted | a test in the new test file |
| AC-003 | REQ-005 | After a clone with a token, `git config --list` in the clone shows no token, and neither does the container's output | a test in the new test file |
| AC-004 | REQ-001, Goal 1 | The image builds and a one-pass run against a test repository ends with exit 0 on Docker Desktop for Windows, with nothing mounted from the Windows file system | a run on a Windows machine with Docker Desktop, its output in the pull request (Q5) |
| AC-005 | REQ-006 | Every downloaded tool in the image is pinned to a version, and each direct download is checked against a SHA-256 | a check in the new test file reading the Dockerfile, in the spirit of [`tests/test_ci_example.py`](../../../tests/test_ci_example.py) |

Further rows wait on the open questions: Codex's sign-in (Q2), Azure's (Q3),
and the stop signal (Q4).

## Forbidden Shortcuts

| ID | Shortcut | Fakes |
|---|---|---|
| FS-001 | Mounting the factory's folder from the host instead of cloning it in the container, so a Windows test passes on the host's checkout | Goal 1, REQ-005: on Windows that brings back the ownership and symlink problems found on 2026-12-19 |
| FS-002 | Testing only with Claude Code and GitHub and naming Codex and Azure Repos as supported | Goals 3 and 4 |
| FS-003 | Passing a token in the clone URL, so it lands in `.git/config` | Goal 5, REQ-005 |

## Security Requirements

| ID | Requirement |
|---|---|
| SEC-001 | Sign-ins arrive only as environment variables or Docker secrets at start. None is written into the image, a build argument or a layer. |
| SEC-002 | The loop's agents get only the agent sign-in variables the loop already passes them (`AGENT_SIGN_IN` in [`scripts/loop.py`](../../../scripts/loop.py)): the git host's token and the Azure sign-in are never put in an agent's environment. Inside the container an agent's shell can still read them, since it runs as the same user with no sandbox (SEC-004); the protection is their scope, SEC-005 and SEC-006. Narrowed by Pat, 2026-12-20, after implementation found the first wording couldn't hold in one container. |
| SEC-003 | The container runs as a non-root user. |
| SEC-005 | GitHub is reached with a fine-grained personal access token scoped to the repos the factory works, authorized for the organisation's SAML SSO where it has one. A GitHub App is a later step: `run` asks GitHub who it is, which an App's token can't answer. |
| SEC-006 | Azure DevOps is reached as a service principal in Entra ID, added to the organisation with access to only the projects the factory works, signed in with `az login --service-principal` from a secret or certificate given at start. |
| SEC-007 | The agent signs in with whichever of the loop's agent variables is set: an API key, or a long-lived token a person created once after signing in through SSO, such as `claude setup-token` on a Team or Enterprise plan. |
| SEC-004 | The documentation says what the container doesn't stop, as [`.devcontainer/README.md`](../../../.devcontainer/README.md) does: anything inside can read the sign-ins it was given and reach any address. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | The documentation says the agent's account must be on a plan whose terms bar training on the customer's material (an API key, or a business or enterprise plan), as [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) asks, and that the team records it there. |
| PRIV-002 | Nothing the container writes leaves it except through the git host (branches, pull requests, comments) and the mounted volume for `.loop/` where one is given. |

Compliance families this touches, per [`steering/compliance.md`](../../../steering/compliance.md):

- Adds or changes access: AC, IA (the three sign-ins).
- Adds a dependency: SA-9, SR, CM (Claude Code, Codex, `gh` and `az` in the image).
- Changes deployment: CM, SC, AC (a new way to run the factory).
- Widens what an agent does unattended: AC-6, CM-7; OWASP excessive agency and
  unbounded consumption; AI RMF MANAGE 2.4; ISO 42001 A.6. The container runs
  the loop with nobody watching and no sandbox inside it, so it says what
  switches it off (`docker stop`) and what caps it (`max_issue_cost_usd`).

The exact ids for the change's `**Controls:**` line come from
`python3 scripts/controls.py touched` on the pull request.

## Infrastructure Requirements

None identified for this spec. It ships an image definition and a start
script; where a team runs the container is theirs.

## Observability Requirements

| ID | Requirement |
|---|---|
| OBS-001 | The container writes the loop's log to its standard output as well as `.loop/loop.log`, so `docker logs` shows what it did. |
| OBS-002 | Its last line before exit names the mode, the issue where there is one, and the exit code. |

## Database Requirements

None identified for this spec.

## Evaluation Requirements

None identified for this spec. The agents it runs are the loop's, held to the
loop's existing reviews.

## Non-Functional Requirements

| ID | Requirement |
|---|---|
None identified for this spec. No size or start-time target (Pat, 2026-12-19);
the image carries two agents and two host command lines, and is as large as
they make it.

## Constraints

- The loop reads `loop.json` only when it starts. A container per run fits
  that.
- On Linux the loop's `sandbox_commands` don't run (`sandbox-exec` is macOS's),
  so test commands run unsandboxed inside the container.
- Azure Repos projects work through `--project` only. `review` and `grade`
  don't take Azure Repos yet.
- `run-one` never runs `gh api user`, so it works on a GitHub App's token.
  `run` needs a token that can say who it is.

## Dependencies

- [`scripts/loop.py`](../../../scripts/loop.py)'s `run`, `run --once`, `run --for` and `run-one`, as they
  are.
- SPEC-013 (loop adapters), for Azure Repos and Azure Boards.

## Out of Scope

- `loop.py review` in the container: same shape, a later spec.
- A Jira tracker (SPEC-014).
- Publishing the image to a registry.
- A GitHub App sign-in (SEC-005).
- GitHub Enterprise Server and Azure DevOps Server (on-premises): github.com
  and dev.azure.com only.

## Open Questions

Answered by Pat, 2026-12-19:

- [x] Q1. Agents: Claude Code and Codex both in one image, `loop.json` picking which runs.
- [x] Q4. `docker stop`: each loop finishes its step and exits, with a longer stop timeout set.
- [x] Q5. Windows proof: the Windows 10 machine with Docker Desktop used on 2026-12-19, against a test repository Pat names when AC-004 runs.
- [x] Q6. Location: a new top-level [`container/`](../../../container/), apart from [`.devcontainer/`](../../../.devcontainer/).
- [x] Q7. Compliance: the families above, the ids from `controls.py touched`.
- [x] Q8. Size or start time: no target.
- [x] Q9. Hosts: github.com and dev.azure.com only.
- [x] Q10. Several projects: one container, one loop process per project.
- [x] Q11. Sign-ins with Entra ID SSO: GitHub by a fine-grained, SSO-authorized token (an App later); Azure DevOps by a service principal; the agent by an API key or an SSO-issued token, whichever is set.
- [x] Q12. The factory's own loop: off by default; a setting turns it on beside the projects' loops.

Moved into the plan by Pat, 2026-12-20, so the build can start on Claude Code and GitHub:

- [x] Q2. Codex signing in headless, and the loop's Codex agent on Linux: moved into the plan as a verification task, run once an OpenAI key is available, before the spec is `complete` (Pat, 2026-12-20).
- [x] Q3. The loop's `az` signed in as a service principal: moved into the plan as a verification task, run once a test organisation and principal are available, before the spec is `complete` (Pat, 2026-12-20).
