---
spec: SPEC-016
status: draft
created: 2026-12-20
updated: 2026-12-20
---

# Tasks: SPEC-016

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs (`T001`, `T002`, ...) are sequential across the whole spec, not
reset per phase, so a task is never ambiguous when cited elsewhere.

Every task carries the same three lines: the spec IDs it serves (any prefix),
the task IDs it depends on, and the command that proves it.

## Phase 1: The start script

- [x] T001 [`container/start.py`](../../../container/start.py) refuses bad input before cloning: a missing or unknown `FACTORY_MODE`, `issue` mode without `FACTORY_ISSUE`, no `FACTORY_REPO`, no `/config/loop.json`, or no sign-in for the agent that `loop.json` names. Each one prints one line naming what's missing and exits 1, and the stand-in `git` records no call
  - Requirements: REQ-007, AC-002, SEC-007
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_container.TheInputs`

- [x] T002 It clones the factory into `/factory` and each project into `/factory/projects/<name>`, giving git its credential helper as `GIT_CONFIG_COUNT` pairs (`gh auth git-credential` for github.com). With a token set, `git config --list` in each clone shows no token, no helper line and no credential URL, and neither does the script's output
  - Requirements: REQ-005, REQ-004, AC-003, SEC-005, FS-003
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_container.TheClone`

- [x] T003 It copies `/config/loop.json` into the clone, and `/config/company/` where it exists, and points the clone's `.loop/` at `/state`, where a volume mounts, so a clone into an empty folder keeps the loop's records across containers
  - Requirements: REQ-009
  - Depends on: T002
  - Verification: `python3 -m unittest tests.test_container.TheConfig`

- [x] T004 Each mode runs the loop as the spec says: `watch` runs `scripts/loop.py run`, with `--for` from `FACTORY_FOR` when set; `once` runs `run --once`; `issue` runs `run-one --issue N`, with `--project projects/<name>` when `FACTORY_ISSUE_PROJECT` is set. In `issue` mode the container exits with `run-one`'s code: 0 and 2 from a stand-in loop, and 1 and 3 too
  - Requirements: REQ-001, REQ-002, REQ-003, REQ-011, AC-001
  - Depends on: T003
  - Verification: `python3 -m unittest tests.test_container.TheModes`

- [x] T005 With several projects in `watch` or `once` mode, it starts one loop process per project, and the factory's own only with `FACTORY_OWN_LOOP=on`. Each loop's lines reach stdout prefixed with its project. When one exits in `watch` mode, it writes each other loop's `STOP`, waits for them, and exits non-zero naming the one that exited first. A stand-in agent started by a stand-in loop sees no `GH_TOKEN` and no `AZURE_CLIENT_SECRET`
  - Requirements: REQ-004, REQ-010, REQ-012, OBS-001, SEC-002, US-005
  - Depends on: T004
  - Verification: `python3 -m unittest tests.test_container.SeveralLoops`

- [x] T006 On SIGTERM it runs `scripts/loop.py stop`, with `--project` for each project's loop, waits for every loop to exit, and exits. Skips on Windows, which has no SIGTERM to send
  - Requirements: REQ-008
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_container.TheStop`

- [x] T007 Its last line names the mode, the issue where there is one, each loop's exit code and its own
  - Requirements: OBS-002
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_container.TheLastLine`

## Phase 2: The image

- [x] T008 [`container/Dockerfile`](../../../container/Dockerfile): base image pinned by tag and digest; `gh` and Node from release archives checked with `sha256sum -c`; `az` from Microsoft's package source with its key checked against a pinned fingerprint and a pinned version; Claude Code and Codex with `npm install -g` at pinned versions; a non-root `factory` user; [`container/start.py`](../../../container/start.py) as the entry point. Static checks fail on an unpinned base, an unchecked download, a missing tool, root, or an `ARG` or `ENV` whose name is a sign-in variable
  - Requirements: REQ-006, SEC-001, SEC-003, AC-005
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_container.TheImage`

- [x] T009 [`container/git-credential-azure`](../../../container/git-credential-azure) answers git's `get` for `dev.azure.com` and `*.visualstudio.com` alone, with a token from `az`, and prints nothing for any other host. It writes no token to a file or to stderr, and fails quietly when `az` fails
  - Requirements: SEC-006, Goal 4
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_container.TheAzureHelper`

- [x] T010 When `AZURE_CLIENT_ID` is set, `start.py` runs `az login --service-principal` from the `AZURE_*` variables, with `AZURE_CONFIG_DIR` inside the container, before any clone, and gives git the Azure helper for Azure Repos URLs. A failed sign-in exits 1 with one line that carries no output from `az`
  - Requirements: SEC-006, REQ-005, US-006
  - Depends on: T002, T009
  - Verification: `python3 -m unittest tests.test_container.TheAzureSignIn`

- [x] T011 The image builds, and run with no environment it exits 1 with T001's line
  - Requirements: REQ-006, Goal 1
  - Depends on: T008, T010
  - Verification: `docker build -t sanvio-factory container && docker run --rm sanvio-factory; test $? -eq 1`

## Phase 3: Compose, docs and CI

- [x] T012 [`container/compose.yaml`](../../../container/compose.yaml): a `factory` service in watch mode, a named volume at `/state`, `/config` mounted read-only, `stop_grace_period` long enough for a step, every sign-in named and none given a value. Static checks fail on a value, a missing volume or the default grace period
  - Requirements: REQ-008, REQ-009, SEC-001
  - Depends on: T011
  - Verification: `python3 -m unittest tests.test_container.TheCompose`

- [x] T013 [`container/README.md`](../../../container/README.md): how to build, start each mode and stop; each sign-in and how SSO teams create it (a fine-grained, SSO-authorized GitHub token; an Entra service principal added to the Azure DevOps organisation; an API key or an SSO-issued agent token); that `network_allow` is `null` and the container is the boundary, and *What the container doesn't stop*; the account tier and recording it in *Approved tools*; what leaves the container; Codex and Azure DevOps marked untested until T019 and T020 pass. A static check names each section
  - Requirements: SEC-004, SEC-005, SEC-006, SEC-007, PRIV-001, PRIV-002, US-001, US-002
  - Depends on: T012
  - Verification: `python3 -m unittest tests.test_container.TheReadme`

- [x] T014 A `container on linux` job in [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml): actions pinned to commits, a timeout, no secrets; builds the image, checks it exits 1 with no environment, and runs `tests.test_container` inside it
  - Requirements: REQ-006, AC-005, Goal 1
  - Depends on: T011, T013
  - Verification: `python3 -m unittest tests.test_ci_example`, then the job green on the pull request

- [x] T015 [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md): a container row in *Off your laptop*, and a line in *In the dev container* saying which container is for what. A [`CHANGELOG.md`](../../../CHANGELOG.md) entry with a `**Controls:**` line from `python3 scripts/controls.py touched origin/main`
  - Requirements: US-001, US-002
  - Depends on: T014
  - Verification: `python3 -m unittest tests.test_changelog tests.test_link_files`

## Phase 4: Proof on real systems

- [x] T016 One issue end to end on macOS with Docker: Claude Code, a GitHub test repository, a fine-grained token. `issue` mode opens a pull request and the container exits 0; an issue made to block exits 2
  - Requirements: US-002, REQ-003, AC-001, FS-002
  - Depends on: T015
  - Verification: the run's output and exit codes under Verification Evidence

- [x] T017 Watch mode on macOS with two projects: both loops take issues, `docker stop` ends both at their next step, and a new container picks up from the `/state` volume
  - Requirements: US-005, REQ-004, REQ-008, REQ-009, REQ-010
  - Depends on: T016
  - Verification: the run's output under Verification Evidence

- [x] T018 On Windows 10 with Docker Desktop, with nothing mounted from the Windows file system but `/config`, `once` mode against a test repository ends with exit 0
  - Requirements: AC-004, US-001, FS-001
  - Depends on: T016
  - Verification: the run's output under Verification Evidence

- [ ] T019 Codex (Pat's Q2): with `agent` set to Codex in `loop.json` and `OPENAI_API_KEY` or `CODEX_API_KEY` set, one issue runs end to end in the container. Blocked until an OpenAI key is available
  - Requirements: US-003, SEC-007, FS-002, Goal 3
  - Depends on: T016
  - Verification: the run's output under Verification Evidence

- [ ] T020 Azure DevOps (Pat's Q3): signed in as a service principal added to a test organisation, the container clones an Azure Repos project, reads its work items, and `issue` mode opens a pull request. Settles whether git takes the `az` token as a password. Blocked until a test organisation and principal are available
  - Requirements: US-004, US-006, SEC-006, FS-002, Goal 4
  - Depends on: T016
  - Verification: the run's output under Verification Evidence

## Final Verification

Run each applicable check fresh, read the exit code and the full output, and
record passing-with-evidence or failing-with-evidence under Verification
Evidence, never "probably passes". The `verify-done` skill does exactly this.

- [ ] Acceptance criteria pass
- [ ] Unit tests pass
- [ ] Integration tests pass
- [ ] End-to-end tests pass
- [ ] Security requirements verified
- [ ] Build passes
- [ ] Documentation updated
- [ ] Independent review completed (`review-spec`)

## Verification Evidence

Never fabricate a result. A check with no fresh output behind it is not
checked.

### T001

Command:

```
python3 -m unittest tests.test_container.TheInputs
```

Result:

```
Ran 12 tests in 1.696s
OK
(Before container/start.py existed: FAILED (failures=10).)
```

### T002

Command:

```
python3 -m unittest tests.test_container.TheClone
```

Result:

```
Ran 5 tests
OK
(Before the clone step: FAILED (failures=3, errors=1).)
```

### T003

Command:

```
python3 -m unittest tests.test_container.TheConfig
```

Result:

```
Ran 4 tests
OK
(Before the config step: FAILED (failures=2, errors=2).)
```

### T004

Command:

```
python3 -m unittest tests.test_container.TheModes
```

Result:

```
Ran 7 tests
OK
(Before the modes: FAILED (failures=10), counting subtests.)
```

### T005

Command:

```
python3 -m unittest tests.test_container.SeveralLoops
```

Result:

```
Ran 7 tests
OK
(Before the multi-loop rules: FAILED (failures=2, errors=1).)
The SEC-002 test covers the loop's own part, env_for_agents() dropping GH_TOKEN and AZURE_CLIENT_SECRET. It doesn't
cover what an agent's shell can read inside the container: see Review Findings.
```

### T006

Command:

```
python3 -m unittest tests.test_container.TheStop
```

Result:

```
Ran 1 test
OK
(Before SIGTERM was handled: FAILED (failures=1).)
```

### T007

Command:

```
python3 -m unittest tests.test_container.TheLastLine
```

Result:

```
Ran 2 tests
OK
(Before the summary line: FAILED (failures=2).)
```

### T008

Command:

```
python3 -m unittest tests.test_container.TheImage
```

Result:

```
9 tests OK; each bad-input test (unpinned base, unchecked download or key, missing tool, unpinned version, root, sign-in ARG/ENV, other entry point) names its problem
```

### T009

Command:

```
python3 -m unittest tests.test_container.TheAzureHelper
```

Result:

```
7 tests OK: a token for dev.azure.com and <org>.visualstudio.com; nothing, and no az call, for other hosts, http, store and erase; a failed az prints nothing; no file holds the token
```

### T010

Command:

```
python3 -m unittest tests.test_container.TheAzureSignIn
```

Result:

```
8 tests OK: az login --service-principal with the secret or the certificate, --allow-no-subscriptions, AZURE_CONFIG_DIR in the container's home; a failed sign-in is one line with nothing from az and no clone; a missing tenant or secret is refused before az; git gets the helper for dev.azure.com and *.visualstudio.com alone; the secret doesn't reach the loops; whole file 63 OK
```

### T011

Command:

```
docker build -t sanvio-factory container && docker run --rm sanvio-factory; test $? -eq 1
```

Result:

```
builds on the Mac (arm64, 2.65 GB); exits 1 with 'factory: FACTORY_MODE must be watch, once or issue'; inside it git 2.39.5, Python 3.12.16, Node 24.24.0, gh 2.108.0, az 2.94.1, Claude Code 2.1.353, codex 0.179.0, uid 1000 factory; its git asks the Azure helper for dev.azure.com and acme.visualstudio.com and nothing for example.com
```

### T012

Command:

```
python3 -m unittest tests.test_container.TheCompose
```

Result:

```
8 tests OK: watch by default, a named volume at /state, /config read-only, stop_grace_period 35m against the 30-minute agent step, every sign-in by name alone; each bad input named; container/config/ ignored by the tracked .gitignore (the check fails without the line); docker compose config -q parses it
```

### T013

Command:

```
python3 -m unittest tests.test_container.TheReadme
```

Result:

```
4 tests OK: each section says what it must; every setting and sign-in named; a figure with alt text; no em dash. Writing it found that a container stopped and started again refuses (its /factory holds the last clones), so the docs stop with docker compose down and the refusal says to start a new container (TheClone checks it); whole file 75 OK
```

### T015

Command:

```
python3 -m unittest tests.test_changelog tests.test_link_files
```

Result:

```
OK. A container row in Off your laptop (now four places), a paragraph in In the dev container saying which container is for what, and a CHANGELOG entry; python3 scripts/controls.py touched origin/main printed none, so the entry has no Controls line
```

### T014

Command:

```
python3 -m unittest tests.test_ci_example tests.test_container.TheCIJob, then the job on PR #1098
```

Result:

```
Local: OK (TheCIJob 5 tests, test_ci_example). On PR #1098 at d541dc95: container on linux pass (1m6s): the image builds on ubuntu, an empty start exits 1, tests.test_container passes inside it. Every other check passed too, the secret scan included after MICROSOFT_KEY became MICROSOFT_FINGERPRINT
```

### T016, first half: an issue that opens a pull request

Command (Pat ran it on macOS, Docker Desktop, 2026-12-21; the two sign-ins read from his Keychain by the script,
never shown in the session):

```
docker run --rm -e FACTORY_MODE=issue -e FACTORY_ISSUE=1 -e FACTORY_ISSUE_PROJECT=test \
  -e FACTORY_REPO=https://github.com/SanvioLabs/sanvio-factory.git \
  -e FACTORY_PROJECTS="test=https://github.com/SanvioLabs/factory-container-test.git" \
  -e GH_TOKEN -e CLAUDE_CODE_OAUTH_TOKEN -v factory-t016-state:/state -v "$PWD/config:/config:ro" sanvio-factory
```

Result:

```
#1 DISCOVER, TICKETCHECK CONSISTENT, SHAPE, PLANCHECK CONSISTENT, BUILD round 1 done 2 files,
REVIEW reviewer edited files; discarded, VALIDATE round 1 tests passed review PASS,
SCALE PR opened https://github.com/SanvioLabs/factory-container-test/pull/2
factory: issue mode, issue #1: projects/test exited 0; exit 0
container exit=0
```

PR #2 changes `calc.py` and `tests/test_calc.py` alone; its commit's author is `Sanvio Factory`, the default
identity. `/state/projects/test/` kept `status.json`, `loop.log`, `history.jsonl` and `issue-1/` (plan, review,
test output, usage), and no `lock` file after the exit. A fine-grained token has no Checks permission, so the docs
that listed one were corrected. The second half, an issue made to block (exit 2), is still to run.

### T016

Command:

```
bash run-t016.sh 1, then bash run-t016.sh 3 (docker run in issue mode on macOS, Docker Desktop, sign-ins from Pat's Keychain, never shown)
```

Result:

```
Issue #1: TICKETCHECK CONSISTENT, BUILD, tests passed, review PASS, PR #2 opened; 'factory: issue mode, issue #1: projects/test exited 0; exit 0'. Issue #3 (contradictory criteria): TICKETCHECK CONFLICT, BLOCKED ticket-conflict, #3 labelled loop:blocked with a comment, no pull request; 'factory: issue mode, issue #3: projects/test exited 2; exit 2'. The second container used the first one's /state volume and started clean
```

### T017

Command:

```
bash run-t017.sh (macOS, Docker Desktop, sign-ins from Pat's Keychain, never shown)
```

Result:

```
Watch mode with projects a and b: both loops took their issue at once and opened factory-container-test PR #5 and factory-container-test-2 PR #2, then went IDLE. docker stop: both 'STOPPED stop file found', the container exited 0 in 56s ('watch mode: projects/a exited 0, projects/b exited 0; exit 0'). A second container on the same volume with FACTORY_FOR=2m: both loops UNTIL, IDLE, END --for 2m reached, exit 0. Each project's loop.log on the volume runs across both containers, and no lock file was left. The stop came while the loops were idle; stopping mid-round is covered by TheStop with a stand-in, not by this run. Found: the second container printed 'projects/a's loop exited 0, so the others stop' when both ended at FACTORY_FOR; now quiet in that case (two SeveralLoops tests)
```

### T018

Command:

```
powershell -ExecutionPolicy Bypass -File run-t018.ps1 (Pat at the PC: Windows 10 Pro, Docker Desktop; sign-ins kept DPAPI-encrypted for his user, never shown)
```

Result:

```
The branch cloned with core.symlinks=true, the image built from the Windows checkout, and once mode against factory-container-test: #6 TICKETCHECK CONSISTENT, BUILD, tests passed, review PASS, PR #7 opened (calc.py and tests/test_calc.py alone); 'factory: once mode: projects/test exited 0; exit 0'. Mounted from Windows: /config alone; /state a named volume. The first attempt had a bad Claude token: every agent 401, #6 blocked, and the container still exited 0, both now Review Findings
```

## Requirement Traceability

One row per ID in the spec, every prefix. An ID with no row is a requirement
the plan has silently dropped. Cite an ID from another spec as
`SPEC-{NNN}/{ID}`.

| Requirement | Task | Implementation | Verification | Status |
|---|---|---|---|---|
| US-001 | T013, T015, T018 | [`container/README.md`](../../../container/README.md), [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) | T018's Windows run | PASS |
| US-002 | T013, T015, T016 | [`container/start.py`](../../../container/start.py) | T016's run | IN PROGRESS |
| US-003 | T019 | [`container/Dockerfile`](../../../container/Dockerfile) (Codex) | T019's run | NOT STARTED |
| US-004 | T020 | [`container/git-credential-azure`](../../../container/git-credential-azure), [`container/start.py`](../../../container/start.py) | T020's run | NOT STARTED |
| US-005 | T005, T017 | [`container/start.py`](../../../container/start.py) | `tests.test_container.SeveralLoops`, T017's run | PASS |
| US-006 | T010, T020 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheAzureSignIn`, T020's run | IN PROGRESS |
| REQ-001 | T004 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheModes` | PASS |
| REQ-002 | T004 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheModes` | PASS |
| REQ-003 | T004, T016 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheModes`, T016's run | PASS |
| REQ-004 | T002, T005, T017 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheClone`, `tests.test_container.SeveralLoops` | PASS |
| REQ-005 | T002, T010 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheClone` | IN PROGRESS |
| REQ-006 | T008, T011, T014 | [`container/Dockerfile`](../../../container/Dockerfile) | `tests.test_container.TheImage`, the CI job | IN PROGRESS |
| REQ-007 | T001 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheInputs` | PASS |
| REQ-008 | T006, T012, T017 | [`container/start.py`](../../../container/start.py), [`container/compose.yaml`](../../../container/compose.yaml) | `tests.test_container.TheStop`, T017's run | PASS |
| REQ-009 | T003, T012, T017 | [`container/start.py`](../../../container/start.py), [`container/compose.yaml`](../../../container/compose.yaml) | `tests.test_container.TheConfig` | PASS |
| REQ-010 | T005, T017 | [`container/start.py`](../../../container/start.py) | `tests.test_container.SeveralLoops` | PASS |
| REQ-011 | T004 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheModes` | PASS |
| REQ-012 | T005 | [`container/start.py`](../../../container/start.py) | `tests.test_container.SeveralLoops` | PASS |
| AC-001 | T004, T016 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheModes`, T016's run | PASS |
| AC-002 | T001 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheInputs` | PASS |
| AC-003 | T002 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheClone` | PASS |
| AC-004 | T018 | the whole container | T018's Windows run | PASS |
| AC-005 | T008, T014 | [`container/Dockerfile`](../../../container/Dockerfile) | `tests.test_container.TheImage` | PASS |
| FS-001 | T018 | [`container/start.py`](../../../container/start.py) (clones, copies `/config`) | T018's run with only `/config` mounted | PASS |
| FS-002 | T016, T019, T020 | the whole container | runs with Claude Code and GitHub, Codex, Azure DevOps | NOT STARTED |
| FS-003 | T002 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheClone` | PASS |
| SEC-001 | T008, T012 | [`container/Dockerfile`](../../../container/Dockerfile), [`container/compose.yaml`](../../../container/compose.yaml) | `tests.test_container.TheImage`, `tests.test_container.TheCompose` | PASS |
| SEC-002 | T005 | [`scripts/loop.py`](../../../scripts/loop.py) `env_for_agents()` (unchanged) | `tests.test_container.SeveralLoops` | PASS |
| SEC-003 | T008 | [`container/Dockerfile`](../../../container/Dockerfile) | `tests.test_container.TheImage` | PASS |
| SEC-004 | T013 | [`container/README.md`](../../../container/README.md) | `tests.test_container.TheReadme` | PASS |
| SEC-005 | T002, T013 | [`container/start.py`](../../../container/start.py), [`container/README.md`](../../../container/README.md) | `tests.test_container.TheClone` | IN PROGRESS |
| SEC-006 | T009, T010, T013, T020 | [`container/git-credential-azure`](../../../container/git-credential-azure), [`container/start.py`](../../../container/start.py) | `tests.test_container.TheAzureHelper`, `tests.test_container.TheAzureSignIn`, T020's run | IN PROGRESS |
| SEC-007 | T001, T013, T019 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheInputs` | IN PROGRESS |
| PRIV-001 | T013 | [`container/README.md`](../../../container/README.md) | `tests.test_container.TheReadme` | PASS |
| PRIV-002 | T013 | [`container/README.md`](../../../container/README.md) | `tests.test_container.TheReadme` | IN PROGRESS |
| OBS-001 | T005 | [`scripts/loop.py`](../../../scripts/loop.py) `Loop.log()` (unchanged), [`container/start.py`](../../../container/start.py) | `tests.test_container.SeveralLoops` | PASS |
| OBS-002 | T007 | [`container/start.py`](../../../container/start.py) | `tests.test_container.TheLastLine` | PASS |

Status values, and only these: `NOT STARTED`, `IN PROGRESS`, `PASS`, `FAIL`,
`BLOCKED`, `N/A`. A row reads `PASS` only when a matching entry exists under
Verification Evidence above; a status changed without evidence is a claim, not
a result.

## Review Findings

Where a conflict with the spec is recorded during implementation, and where
`review-spec` writes its findings, most severe first. Severity: `CRITICAL`,
`HIGH`, `MEDIUM`, `LOW`, `INFO`.

| Severity | Finding | File | Source | Status |
|---|---|---|---|---|
| HIGH | SEC-002 can't hold inside one container as planned, and contradicts SEC-004. The loop's `env_for_agents()` drops `GH_TOKEN` and `AZURE_CLIENT_SECRET`, but an agent's shell runs as the same Linux user as the loop with no sandbox (`network_allow` is `null`), so it can read `/proc/<pid>/environ` of the loop and the start script, where `GH_TOKEN` is set, and the files `az` keeps its signed-in tokens in under `AZURE_CONFIG_DIR`, which `env_for_agents()` also passes on, as it does `AZURE_CLIENT_CERTIFICATE_PATH`. SEC-004 says anything inside can read the sign-ins it was given. Needs Pat's ruling: accept SEC-004's reading and narrow SEC-002 to what the loop passes, or keep SEC-002 and plan a separation (agents as a second Linux user, or a sandbox the container allows). | [`container/start.py`](../../../container/start.py), [`scripts/loop.py`](../../../scripts/loop.py) `env_for_agents()` | implement-spec, T005, 2026-12-20 | RESOLVED: Pat, 2026-12-20, accepted SEC-004's reading and narrowed SEC-002 to what the loop passes agents; tokens scoped tight (SEC-005, SEC-006), and the README says it |
| HIGH | A killed container blocks every later one on the same `/state`. `loop.py` keeps its lock as a pid in `.loop/lock`, and `take_lock()` refuses while that pid is alive; pids start again in each container and repeat, so the next container's loop can find its own pid, or a sibling's, in a stale lock and refuse to start, every time. | [`container/start.py`](../../../container/start.py), [`scripts/loop.py`](../../../scripts/loop.py) `take_lock()` | implement-spec, before T016, 2026-12-20 | RESOLVED: `hold_state()` takes a file lock on `/state` for the container's life, refusing a second container on the same volume, and with it held removes the loops' `lock` files (`TheStateLock`) |
| HIGH | A new container has no git identity, and the loop and its agents commit, so the first real issue would fail at its first commit. The CI example sets one; the plan didn't. | [`container/start.py`](../../../container/start.py) | implement-spec, before T016, 2026-12-20 | RESOLVED: `FACTORY_GIT_NAME` and `FACTORY_GIT_EMAIL`, defaulting to `Sanvio Factory` and `factory@sanvio-factory.invalid`, written to the container's own global git config before any clone (`TheIdentity`) |
| MEDIUM | `stop_grace_period` 35m assumed a stop takes effect at the next agent step. The loop checks for a stop before each round, and a round can hold a step-back, the build, the tests and the review, each up to 30 minutes by default. | [`container/compose.yaml`](../../../container/compose.yaml), [`container/README.md`](../../../container/README.md) | implement-spec, before T016, 2026-12-20 | RESOLVED: 2h, with the README saying a stop waits for the round and most take minutes (`TheCompose`, `TheReadme`) |
| MEDIUM | An agent sign-in that is set but invalid isn't caught at start. On the PC a bad Claude token passed the start check (the variable was set), then every agent step failed with 401 and the loop blocked the issue, so the team learns from a blocked issue rather than a one-line refusal. Checking it at start needs a small model call per container start. | [`container/start.py`](../../../container/start.py) | T018, 2026-12-21 | OPEN: a follow-up, not in this spec |
| LOW | Once mode exits 0 when its pass blocked an issue, since that is `loop.py run --once`'s code. The README said "0, or the first loop's non-zero code", which reads as 0 meaning success. | [`container/README.md`](../../../container/README.md) | T018, 2026-12-21 | RESOLVED: the README says 0 means the pass finished, and to use issue mode for a code per issue |
| INFO | Every real run logs "REVIEW reviewer edited files; discarded": the reviewer leaves a change in the checkout, which the loop throws away, so nothing reaches the pull request. Most likely the `__pycache__` the reviewer's test run writes; not confirmed. | [`scripts/loop.py`](../../../scripts/loop.py) | T016 to T018, 2026-12-21 | OPEN |
| LOW | The README's *Not yet tried* named only Codex and Azure DevOps, implying GitHub with Claude Code had run. None has worked a real issue yet (T016 to T020 open). | [`container/README.md`](../../../container/README.md), [`CHANGELOG.md`](../../../CHANGELOG.md) | implement-spec, 2026-12-20 | RESOLVED: both say nothing has run end to end yet; T016 updates them when it has |
