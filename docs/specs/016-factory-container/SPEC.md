---
id: SPEC-016
status: draft
created: 2026-12-19
updated: 2026-12-19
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
  change to `.devcontainer/`, not this spec.

It installs Claude Code only. Teams that use Codex, or keep their code on Azure
Repos, have no way in.

## Goals

1. A container that starts with one command and Docker alone, on Linux, macOS
   and Windows, runs the loop in the mode it's given, and exits when that
   mode's work is done.
2. Three modes: watch (`run`, until stopped or for a set time), one pass
   (`run --once`), and one issue (`run-one --issue N`), the last exiting with
   `run-one`'s own code.
3. Agent-agnostic: whichever agent the factory's `loop.json` names, Claude Code
   or Codex, is installed and signs in from an environment variable.
4. Host-agnostic: the factory, and any project it works under `projects/`, are
   cloned from any HTTPS git URL, on GitHub or Azure Repos, and the loop reaches
   their issues or work items through the host's own command line.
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
- a new folder for the image, its start script and a compose file (where is Q6)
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

## Requirements

| ID | Pattern | Requirement |
|---|---|---|
| REQ-001 | Event-Driven | When the container starts in watch mode, the system shall clone the factory and run `python3 scripts/loop.py run`, with `--for` when a duration is given, and exit when the loop exits. |
| REQ-002 | Event-Driven | When the container starts in one-pass mode, the system shall run `python3 scripts/loop.py run --once` and exit with its code. |
| REQ-003 | Event-Driven | When the container starts in one-issue mode with an issue number, the system shall run `python3 scripts/loop.py run-one --issue N` and exit with `run-one`'s code (0, 1, 2 or 3). |
| REQ-004 | Optional | Where a project under `projects/` is named, the system shall clone it there from its URL and pass `--project projects/<name>` to the loop. |
| REQ-005 | Ubiquitous | The system shall clone the factory and each project over HTTPS from the URL it is given, on GitHub or Azure Repos, with the credential given at start, and shall write no credential into `.git/config` or a remote URL. |
| REQ-006 | Ubiquitous | The image shall carry Python 3.9 or newer, git, `gh`, `az` with the Azure DevOps extension, Claude Code and Codex, each at a pinned version and, where downloaded directly, checked against a SHA-256. |
| REQ-007 | Unwanted Behavior | If a mode is missing or unknown, one-issue mode has no issue number, the factory's URL is missing, or no sign-in is given for the agent `loop.json` names, then the system shall print one line naming what's missing and exit with code 1 before cloning anything. |
| REQ-008 | Event-Driven | When the container is stopped (`docker stop`), the system shall pass the stop to the loop so it ends at its next step as `loop.py stop` does. |
| REQ-009 | Optional | Where a volume is mounted for the loop's records, the system shall keep `.loop/` there, so `status.json`, `loop.log` and each issue's plan, test output and review outlive the container. |

## Acceptance Criteria

| ID | Requirement | Criteria | Verification |
|---|---|---|---|
| AC-001 | REQ-003 | In one-issue mode, with stand-ins for git hosting and the agent, the container's exit code is `run-one`'s for an issue that opens a pull request (0) and one that blocks (2) | a test in the new test file, run against the start script with stand-ins |
| AC-002 | REQ-007 | Each missing input in REQ-007 exits 1 with one line naming it, and no clone is attempted | a test in the new test file |
| AC-003 | REQ-005 | After a clone with a token, `git config --list` in the clone shows no token, and neither does the container's output | a test in the new test file |
| AC-004 | REQ-001, Goal 1 | The image builds and a one-pass run against a test repository ends with exit 0 on Docker Desktop for Windows, with nothing mounted from the Windows file system | a run on a Windows machine with Docker Desktop, its output in the pull request (Q5) |
| AC-005 | REQ-006 | Every downloaded tool in the image is pinned to a version, and each direct download is checked against a SHA-256 | a check in the new test file reading the Dockerfile, in the spirit of `tests/test_ci_example.py` |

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
| SEC-002 | The loop's agents get only the agent sign-in variables the loop already passes them (`AGENT_SIGN_IN` in `scripts/loop.py`). The git host's token and the Azure sign-in reach `gh`, `az` and git, never an agent. |
| SEC-003 | The container runs as a non-root user. |
| SEC-004 | The documentation says what the container doesn't stop, as `.devcontainer/README.md` does: anything inside can read the sign-ins it was given and reach any address. |

## Privacy and Compliance Requirements

| ID | Requirement |
|---|---|
| PRIV-001 | The documentation says the agent's account must be on a plan whose terms bar training on the customer's material (an API key, or a business or enterprise plan), as [`steering/data-and-tools.md`](../../../steering/data-and-tools.md) asks, and that the team records it there. |
| PRIV-002 | Nothing the container writes leaves it except through the git host (branches, pull requests, comments) and the mounted volume for `.loop/` where one is given. |

Compliance families this touches, per [`steering/compliance.md`](../../../steering/compliance.md): deployment and
infrastructure (CM), access and credentials (AC, IA), and widening what an
agent does unattended. Which controls exactly is Q7.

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
| NFR-001 | |

Open: an image size or start-time target, if any (Q8).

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

- `scripts/loop.py`'s `run`, `run --once`, `run --for` and `run-one`, as they
  are.
- SPEC-013 (loop adapters), for Azure Repos and Azure Boards.
- The `.devcontainer/` fixes for the Yarn source and git's ownership check,
  only if this image reuses that Dockerfile (Q6).

## Out of Scope

- `loop.py review` in the container: same shape, a later spec.
- A Jira tracker (SPEC-014).
- Publishing the image to a registry.

## Open Questions

- [ ] Q1. Which agents does the first version install: Claude Code and Codex in one image, or one image per agent, chosen when it's built? (ask: Pat)
- [ ] Q2. How does Codex sign in headless in the container (`OPENAI_API_KEY` or `CODEX_API_KEY` with `codex exec`), and does the loop's Codex agent run unchanged on Linux? Not yet run. (ask: Pat, after a test run)
- [ ] Q3. How does the container sign in to Azure DevOps without a person: a service principal with `az login --service-principal`, a federated identity, or a PAT? The loop uses `az` today, and only an interactive `az login` has been tried. (ask: Pat, with a customer on Azure DevOps)
- [ ] Q4. Should `docker stop` end the loop at its next step (`loop.py stop`), or end the running round at once? A stopped round can leave a half-done branch. (ask: Pat)
- [ ] Q5. Which Windows machine proves AC-004, and on which customer-like test repository? (ask: Pat)
- [ ] Q6. Where does the image live: a new folder such as `examples/container/`, or beside `.devcontainer/` with a shared Dockerfile? The loop can't edit `.devcontainer/`. (ask: Pat)
- [ ] Q7. Which control families and ids go on the change's `**Controls:**` line? (ask: Pat)
- [ ] Q8. Any target for image size or start time? (ask: Pat)
- [ ] Q9. Do customers need GitHub Enterprise Server or Azure DevOps Server (on-premises) in the first version, or github.com and dev.azure.com only? (ask: Pat)
