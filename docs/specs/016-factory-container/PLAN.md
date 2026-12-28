---
spec: SPEC-016
status: draft
created: 2026-12-20
updated: 2026-12-20
---

# Implementation Plan: SPEC-016

## Specification

Link: [`./SPEC.md`](SPEC.md). Its status when this plan was written: `ready` as of
2026-12-20, at commit 4a976f7c. If the spec changes after this plan is
written, this line is how a later reader knows the plan may be stale.

Pat ruled on 2026-12-20 that the spec goes `ready` with two of its questions
moved here as verification tasks: Q2 (Codex signing in headless, and the
loop's Codex agent on Linux) and Q3 (the loop's `az` signed in as a service
principal). They are T019 and T020 below, and the spec isn't `complete` until
both have run.

## Repository Analysis

| Inspected | What it showed |
|---|---|
| [`scripts/loop.py`](../../../scripts/loop.py) lines 13985-14014, the argument parser | `run` takes `--once`, `--issue N` and `--for DURATION`; `run-one` takes `--issue N`; every command takes `--project PATH`. `stop` writes `.loop/STOP` (line 14046), and `run` ends at its next step when it finds it (line 9147) |
| [`scripts/loop.py`](../../../scripts/loop.py) `Loop.log()`, line 7130 | Every log line goes to `.loop/loop.log` and to stdout already, so a container's stdout carries the log with nothing added (OBS-001) |
| [`scripts/loop.py`](../../../scripts/loop.py) `AGENT_SIGN_IN`, line 4027 area, and `env_for_agents()` | Agents keep `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY`, `CODEX_API_KEY`, and lose GitHub, cloud and SSH tokens (SEC-002 is met by the loop as it is) |
| [`scripts/loop.py`](../../../scripts/loop.py) `sandbox_problem()`, line 4027 | On Linux, `network_allow` set needs `bwrap` and `socat`; inside a container it can't start. The container runs with `network_allow` `null` |
| [`scripts/loop.py`](../../../scripts/loop.py) `token_git_config()` and `config_pairs()`, lines 610-705 | The loop's own pattern for git credentials: a helper given through `GIT_CONFIG_COUNT`/`KEY`/`VALUE`, so nothing is written to `.git/config`. `github_token_command` itself is refused without a sandbox, so the container can't use it |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md), *One issue, then exit: `run-one`* | `run-one` exits 0 (pull request), 2 (blocked), 3 (over budget), 1 (anything else). It never runs `gh api user`; `run` does |
| [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) `_sign_in()`, line 485 | The loop gets its Azure DevOps token from `az` each time it needs one, so a service principal signed in with `az login --service-principal` is the expected path; untried (T020) |
| [`examples/azure-devops/README.md`](../../../examples/azure-devops/README.md), steps 2-3 | On Azure Repos the loop pushes with plain `git push` and the machine's own Git credential; the container needs a credential helper for `dev.azure.com` |
| [`.devcontainer/Dockerfile`](../../../.devcontainer/Dockerfile), [`.devcontainer/devcontainer.json`](../../../.devcontainer/devcontainer.json) | Debian bookworm Python base, non-root `vscode` user, Node, `gh` and Claude Code from dev container features, which `docker build` alone doesn't apply |
| [`examples/usage-store/Dockerfile`](../../../examples/usage-store/Dockerfile) | The repo's pattern for a standalone image: base pinned by tag and digest, every download pinned by version and checked with `sha256sum -c` |
| [`tests/test_usage_store.py`](../../../tests/test_usage_store.py) line 275, [`tests/test_devcontainer.py`](../../../tests/test_devcontainer.py) | Static checks that read a Dockerfile: base pinned by digest, `sha256sum -c` present, non-root user |
| [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml), job `devcontainer` | A Linux job that builds an image and runs commands inside it, with pinned actions and no secrets |
| [`examples/ci/review-pr.yml`](../../../examples/ci/review-pr.yml) lines 145-149 | Claude Code and Codex installed with `npm install -g` at pinned versions (`@anthropic-ai/claude-code@2.1.296`, `@openai/codex@0.159.1`) |
| [`tests/stand_ins.py`](../../../tests/stand_ins.py) | How tests stand in for `gh`, agents and other commands: a script first on `PATH`, `gh` through `SANVIO_GH_STANDIN` |
| `git check-ignore -v loop.json company/DATA.md` | `loop.json` is untracked in a fresh copy and `company/` is gitignored, so a clone of the factory alone has neither |
| `python3 -m unittest tests.test_devcontainer tests.test_usage_store` | The runner works: OK |
| `python3 -m unittest tests.test_container` | Fails today: no such module. Every new task's check is in that file |

## Existing Patterns

- **Standard library Python for scripts**, as all of [`scripts/`](../../../scripts/) is. The start
  script is [`container/start.py`](../../../container/start.py), not a shell script: it parses inputs, runs
  several loops, handles signals and returns exit codes, which is more than a
  shell script does safely, and the tests can drive it the way they drive
  [`scripts/loop.py`](../../../scripts/loop.py).
- **Credentials through `GIT_CONFIG_COUNT`**, from `config_pairs()` in
  [`scripts/loop.py`](../../../scripts/loop.py): the start script gives git its credential helper that way,
  so no token or helper line is written into `.git/config` (REQ-005, FS-003).
  For GitHub the helper is `gh auth git-credential`, which reads `GH_TOKEN`;
  for Azure Repos it is a small helper in [`container/`](../../../container/) that asks `az` for a
  token, verified in T020.
- **Pinned image and checked downloads**, from [`examples/usage-store/Dockerfile`](../../../examples/usage-store/Dockerfile):
  the base image by tag and digest, `gh` from its release archive checked
  against a SHA-256, Node from its release archive checked the same way, and
  Claude Code and Codex with `npm install -g` at pinned versions as the
  workflows in [`examples/ci/`](../../../examples/ci/) do.
- **Static Dockerfile checks**, from [`tests/test_devcontainer.py`](../../../tests/test_devcontainer.py) and
  [`tests/test_usage_store.py`](../../../tests/test_usage_store.py), for AC-005.
- **A CI job that builds an image and runs commands in it**, from the
  `devcontainer` job in [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml).

**New:** `az` in an image. Nothing here installs it yet. It goes in with
Microsoft's own package source, its key checked against a pinned fingerprint,
at a pinned version, since a pip install of `azure-cli` pulls a few hundred
unpinned packages.

**New:** a read-only `/config` mount. A clone of the factory has no `loop.json`
and no `company/` (both are untracked), and the loop needs both: the agent and
`test_command`, and for an Azure Repos project a cleared `company/DATA.md` row.
The start script copies `loop.json` and `company/` from `/config` into the
clone after cloning. Copying rather than using the mount in place keeps the
Windows folder out of git's way, which FS-001 is about.

## Architecture Impact

A new top-level [`container/`](../../../container/) folder: an image definition, a start script, a
compose file and a README. Nothing in [`scripts/`](../../../scripts/) changes. The start script is
the container's entry point: it checks its inputs, clones, copies the config,
then runs one or more [`scripts/loop.py`](../../../scripts/loop.py) processes and exits with their code.
State lives in the clone's `.loop/`, which a named volume can hold
(REQ-009). CI gains one job that builds the image.

## Files Expected to Change

| File | Change |
|---|---|
| [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml) | A `container on linux` job: build the image, run the start script's checks inside it |
| [`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md) | *Off your laptop*: a row for the container; *In the dev container*: a pointer to the factory container |
| [`CHANGELOG.md`](../../../CHANGELOG.md) | An entry |

## New Files Expected

| File | Purpose |
|---|---|
| [`container/Dockerfile`](../../../container/Dockerfile) | The image: pinned base, non-root user, git, Python, Node, `gh`, `az`, Claude Code, Codex |
| [`container/start.py`](../../../container/start.py) | The entry point: inputs, clone, config, modes, several loops, stop, exit code |
| [`container/git-credential-azure`](../../../container/git-credential-azure) | Git's credential helper for `dev.azure.com`, a token from `az` |
| [`container/compose.yaml`](../../../container/compose.yaml) | Watch mode as a service, a volume for `.loop/`, the stop grace period, the environment variables by name |
| [`container/README.md`](../../../container/README.md) | How to build, start and stop it, each sign-in, what it doesn't stop, the account tier |
| [`tests/test_container.py`](../../../tests/test_container.py) | The start script driven with stand-ins, and static checks on the Dockerfile and compose file |

## Data Model Changes

None identified.

## API and Interface Changes

The container's inputs, all environment variables, read by [`container/start.py`](../../../container/start.py):

| Variable | Meaning |
|---|---|
| `FACTORY_MODE` | `watch`, `once` or `issue` |
| `FACTORY_REPO` | HTTPS URL of the factory's own repo |
| `FACTORY_PROJECTS` | Optional: `name=url` pairs, space-separated |
| `FACTORY_ISSUE` | One-issue mode: the issue number |
| `FACTORY_ISSUE_PROJECT` | One-issue mode, optional: the project the issue is in |
| `FACTORY_FOR` | Watch mode, optional: a duration for `--for` |
| `FACTORY_OWN_LOOP` | Watch and one-pass modes, optional: `on` runs the factory's own loop too (REQ-012) |
| `GH_TOKEN` | GitHub |
| `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and `AZURE_CLIENT_SECRET` or `AZURE_CLIENT_CERTIFICATE_PATH` | Azure DevOps, as a service principal |
| `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN`; `OPENAI_API_KEY` or `CODEX_API_KEY` | The agent, whichever `loop.json` names |

Names beyond these are the implementer's to settle in T001, recorded in the
README, not invented later.

## Infrastructure Changes

None identified.

## Security Considerations

- **SEC-001.** No `ARG` or `ENV` in the Dockerfile carries a sign-in; T006's
  static check fails on any `ARG` or `ENV` whose name matches a sign-in
  variable. The compose file names variables and Docker secrets, never values.
- **SEC-002.** Met by the loop's `env_for_agents()` already. The start script
  doesn't widen it: it passes its environment to [`scripts/loop.py`](../../../scripts/loop.py) unchanged,
  and T005 checks a stand-in agent sees no `GH_TOKEN` or `AZURE_CLIENT_SECRET`.
- **SEC-003.** A `factory` user, `USER factory` before the entry point; T006
  checks it.
- **SEC-004.** The README's *What the container doesn't stop*, from
  [`.devcontainer/README.md`](../../../.devcontainer/README.md)'s section of the same name, with `network_allow`
  `null` and no Claude Code sandbox inside.
- **SEC-005.** `GH_TOKEN` read by `gh`, and by git through `gh auth
  git-credential` given as a `GIT_CONFIG_COUNT` pair. A GitHub App is out of
  scope.
- **SEC-006.** The start script runs `az login --service-principal` from the
  variables above, before any loop starts, with `AZURE_CONFIG_DIR` inside the
  container. Verified against a real organisation in T020.
- **SEC-007.** The start script checks that a sign-in for the agent
  `loop.json` names is set (REQ-007) and passes the variables on untouched.
- **PRIV-001.** The README says the agent's account must be on an API key or a
  business or enterprise plan, and that the team records it in
  [`steering/data-and-tools.md`](../../../steering/data-and-tools.md)'s *Approved tools*.
- **PRIV-002.** The container writes only to the clone, the `.loop/` volume
  and the git host. The README says so.

## Observability

- **OBS-001.** The loop already prints every log line to stdout (`Loop.log()`).
  With several loops, the start script prefixes each loop's lines with its
  project's name.
- **OBS-002.** The start script's last line names the mode, the issue where
  there is one, each loop's exit code and its own.

## Evaluation Strategy

None identified. The agents are the loop's, held to its existing reviews.

## Implementation Phases

### Phase 1: The start script

Covers: REQ-001, REQ-002, REQ-003, REQ-004, REQ-005, REQ-007, REQ-008, REQ-009,
REQ-010, REQ-011, REQ-012, AC-001, AC-002, AC-003, OBS-001, OBS-002, SEC-002,
SEC-005, SEC-007, FS-003

Expected changes: [`container/start.py`](../../../container/start.py), driven in [`tests/test_container.py`](../../../tests/test_container.py) by
a stand-in `git` that "clones" a folder holding a stand-in [`scripts/loop.py`](../../../scripts/loop.py),
which records its arguments and exits with a code the test chooses.

Verification: `python3 -m unittest tests.test_container`

### Phase 2: The image

Covers: REQ-006, SEC-001, SEC-003, SEC-006, AC-005, Goal 3, Goal 4

Expected changes: [`container/Dockerfile`](../../../container/Dockerfile), [`container/git-credential-azure`](../../../container/git-credential-azure),
static checks in [`tests/test_container.py`](../../../tests/test_container.py).

Verification: `python3 -m unittest tests.test_container.TheImage`, then
`docker build -t sanvio-factory container` on a machine with Docker.

### Phase 3: Compose, docs and CI

Covers: REQ-008, REQ-009, SEC-004, PRIV-001, PRIV-002, US-001, US-002

Expected changes: [`container/compose.yaml`](../../../container/compose.yaml), [`container/README.md`](../../../container/README.md),
[`HOW-IT-WORKS.md`](../../../HOW-IT-WORKS.md), [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml), [`CHANGELOG.md`](../../../CHANGELOG.md).

Verification: `python3 -m unittest tests.test_container tests.test_changelog tests.test_link_files tests.test_ci_example`,
and the new CI job green on the pull request.

### Phase 4: Proof on real systems

Covers: AC-004, US-003, US-004, US-006, FS-002, and the two questions Pat moved
here (Q2, Q3)

Expected changes: none in code unless a run finds a fault. Each run's output
goes under Verification Evidence in [`TASKS.md`](TASKS.md).

Verification: a recorded run per task; see T018-T020.

## Testing Strategy

Unit and integration tests with `python3 -m unittest`, the runner every suite
in [`tests/`](../../../tests/) uses, confirmed above. The start script is tested as a subprocess
with stand-ins on `PATH`, as [`tests/stand_ins.py`](../../../tests/stand_ins.py) does for `gh` and the agents,
so no test reaches GitHub, Azure or a model. The image is checked statically in
the same file and built for real in CI. End-to-end runs against a real
repository and real sign-ins are Phase 4, by hand, since they need credentials
CI doesn't hold.

On Windows, `tests.test_container`'s subprocess tests run where Git's bash and
Python are present, as the rest of the suite does; those that need a POSIX
signal skip there with a reason.

## Migration Strategy

None.

## Rollback Strategy

None: a new folder and one CI job, removed by reverting the change.

## Risks

- **Image size and build time.** Two agents, Node, `gh` and `az` make a large
  image. No target was set (Q8). The CI job may take several minutes.
- **`az` on Debian.** Microsoft's package source for bookworm and its key are
  the moving parts most likely to break a build, as Yarn's did for the dev
  container.
- **Untested paths at merge.** Codex and Azure DevOps ship before T019 and T020
  run. The README says so until they have.
- **`docker stop` and long steps.** A build step can run many minutes, longer
  than any sensible stop grace period. A stop past the grace period kills the
  step, as on a Mac, and the next start picks the issue up from its branch.

## Open Implementation Questions

1. Config by a read-only `/config` mount (above). If Pat would rather the
   customer's private factory repo track `loop.json` and `company/`, the copy
   step goes and nothing is mounted. Doesn't change a requirement; noted for
   Pat.
2. Whether Azure Repos accepts an Entra access token from `az` as git's
   password for `dev.azure.com`, or needs it as a bearer header. T020 settles
   it; the helper follows.
