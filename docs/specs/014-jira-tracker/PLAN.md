---
spec: SPEC-014
status: draft
created: 2026-12-29
updated: 2026-12-29
---

# Plan: SPEC-014

## What the repository has

- SPEC-013 left the seam: `Loop.tracker` and `Loop.code_host`, made by `Loop.pick_hosts()` in
  [`scripts/loop.py`](../../../scripts/loop.py). `GitHubTracker` names the 13 operations a tracker answers, each as
  `(exit code, output)` in the shape gh gives.
- `AzureTracker` over [`scripts/azure_devops.py`](../../../scripts/azure_devops.py) is the pattern to copy: a client
  with a fixed list of calls, imported only where a project needs it, and a fake in
  [`tests/fake_azure_devops.py`](../../../tests/fake_azure_devops.py) that refuses any other call.
- `azure_problems()` refuses a project before a `Loop` is built. The guard's `ado_cleared()` reads
  `company/DATA.md`.
- The `jira` extension of `sanvio-factory-extensions` (MIT, Sanvio Labs) has a client, a document reader and a fake
  for the skeleton's interface. Its client and reader are copied here. Its tracker isn't: the interface differs.

## Design

| Part | Where | What |
|---|---|---|
| Client and documents | [`scripts/jira.py`](../../../scripts/jira.py) (new) | `Client` with `CALLS`, `credentials()`, `Reader` (document to Markdown), `document()` (comment to document), `settings_problem()` |
| Tracker | [`scripts/loop.py`](../../../scripts/loop.py), `JiraTracker` | The 13 operations and `can_take()` |
| Settings | `tracker` and `jira` in `DEFAULTS`, both in `ENTRY_ONLY_KEYS` | `{"tracker": "jira", "jira": {"cloud_id": "...", "project": "SHOP"}}` in a project's entry |
| Start checks | `jira_problems()`, called by `main()` | Settings, sign-in variables, the `company/DATA.md` row, caller mode, a shared label |
| Naming | `issue_ref(cfg, number)` and `Loop.ref()` | `#12` on GitHub and Azure Boards, `SHOP-12` on Jira |
| Merged work | `merged_naming(base, key)` on both code hosts (new operation) | Pull requests merged into `base` whose title carries the key |
| Clearance | `jira_cleared()` in [`.claude/hooks/guard.py`](../../../.claude/hooks/guard.py) | A row whose Source is `Jira: <cloud_id>/<PROJECT>`, Cleared `yes` |
| Setup | `check_jira_loop()` in [`scripts/check_setup.py`](../../../scripts/check_setup.py) | What `run` would refuse, then the sign-in and its permissions |

A tracker and code host from different vendors is new here in two places. `create_pr()` on Azure Repos links a work
item, so for a Jira issue it opens without one. `whoami()` already asks each side for its own login.

## Risks

- **Written from Atlassian's documentation.** Nothing here has met a live site until AC-012 is done.
- **The search index lags.** A label just removed can still be found, so the tracker names what it changed in
  `reconcileIssues` and reads each issue again before it answers.
- **A blocker in another repo.** Its pull request merges there, so REQ-010 blocks the issue here. The block says to
  take the link off once the work is in.
