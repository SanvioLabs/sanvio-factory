---
spec: SPEC-017
status: complete
created: 2026-12-19
updated: 2026-12-20
---

# Tasks: SPEC-017

Execution state for this spec. A fresh session resumes work by reading this
file's checkbox state and the Requirement Traceability table below, nothing
else. Task IDs are sequential across the whole spec.

Every task carries the same three lines: the spec IDs it serves, the task IDs
it depends on, and the command that proves it. Test first in every task.

## Phase 1: Facets

Issues: phase 1 #1092, phase 2 #1088, phase 3 #1089, phase 4 #1090, phase 5 #1091, each depending on the one before.

- [x] T001 [`workflows/facets.json`](../../../workflows/facets.json) with `function` (required, six values) and `process` (optional, five), and `read_facets()` in `workflows.py` that refuses a file without names, descriptions or values
  - Requirements: REQ-001, REQ-002
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_workflows_script -k facets`
  - Evidence: merged in #1095 on 2026-12-19/20, CI green on every check.
- [x] T002 `check_workflow` checks `facets`: a missing required facet, an undeclared facet, or a value not on the list fails naming the allowed values; the facets file is the parent folder's, else the factory's
  - Requirements: REQ-003, REQ-004
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_check_workflow -k facet`
  - Evidence: merged in #1095 on 2026-12-19/20, CI green on every check.
- [x] T003 Facets on both examples and the check-workflow fixture, so everything that passed still passes
  - Requirements: REQ-003, AC-001
  - Depends on: T002
  - Verification: `python3 -m unittest tests.test_example_workflows tests.test_check_workflow`
  - Evidence: merged in #1095 on 2026-12-19/20, CI green on every check.
- [x] T004 `workflows.py list` shows each workflow's facets, and `--facet name=value` (repeatable) filters, refusing a facet or value the file doesn't declare
  - Requirements: REQ-005, AC-001
  - Depends on: T001
  - Verification: `python3 -m unittest tests.test_workflows_script -k facet`
  - Evidence: merged in #1095 on 2026-12-19/20, CI green on every check.

## Phase 2: Chains, checked

- [x] T005 `next` (a list of names) and `on_handoff` (`ask` or `start`) type checks in `check_manifest`
  - Requirements: REQ-006, REQ-014
  - Depends on: None
  - Verification: `python3 -m unittest tests.test_check_workflow -k next`
  - Evidence: merged in #1096 on 2026-12-19/20, CI green on every check.
- [x] T006 The chain walk: a `next` name that isn't a sibling workflow, is retired, or closes a cycle anywhere downstream fails naming the chain
  - Requirements: REQ-007, AC-002
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_check_workflow -k chain`
  - Evidence: merged in #1096 on 2026-12-19/20, CI green on every check.
- [x] T007 Restricted categories as sets: a step whose sender's categories aren't all in the receiver's fails naming both
  - Requirements: REQ-008, SEC-002, AC-002, AC-006
  - Depends on: T006
  - Verification: `python3 -m unittest tests.test_check_workflow -k restricted`
  - Evidence: merged in #1096 on 2026-12-19/20, CI green on every check.
- [x] T008 `workflows.py chain <name>`: the chain through the workflow, upstream and downstream, each step with owner, approver and `runs`
  - Requirements: REQ-012, AC-004
  - Depends on: T006
  - Verification: `python3 -m unittest tests.test_workflows_script -k chain`
  - Evidence: merged in #1096 on 2026-12-19/20, CI green on every check.

## Phase 3: The hand-off

- [x] T009 `--output <file>` on `record` and `approve`: required for an approved run of a workflow with `next`, refused without `next`, resolved inside the workflow's `output` folder
  - Requirements: REQ-009, SEC-001
  - Depends on: T005
  - Verification: `python3 -m unittest tests.test_workflow_runs -k output`
  - Evidence: merged in #1097 on 2026-12-19/20, CI green on every check.
- [x] T010 `handoff()`: copies the approved file into each receiver's `inputs` as `from-<workflow>-<run>-<file>`, checks restricted categories again, refuses any path leaving either folder and copies nothing then, and writes one `handoff` line in each workflow's records with names, paths and SHA-256 only
  - Requirements: REQ-009, SEC-001, SEC-002, PRIV-001, AC-003, AC-006
  - Depends on: T007, T009
  - Verification: `python3 -m unittest tests.test_workflow_runs -k handoff`
  - Evidence: merged in #1097 on 2026-12-19/20, CI green on every check.
- [x] T011 Nothing handed off for `--approved no` or `waiting`
  - Requirements: REQ-011, AC-003
  - Depends on: T010
  - Verification: `python3 -m unittest tests.test_workflow_runs -k declined`
  - Evidence: merged in #1097 on 2026-12-19/20, CI green on every check.
- [x] T012 What starts next, one line per receiver: chat `ask` or `start` per `on_handoff`; loop-only opens an issue with `gh issue create` and the ready label, refusing with one line when `gh` fails and keeping the copy; schedule waits
  - Requirements: REQ-010, REQ-014, AC-003
  - Depends on: T010
  - Verification: `python3 -m unittest tests.test_workflow_runs -k starts`
  - Evidence: merged in #1097 on 2026-12-19/20, CI green on every check.
- [x] T013 `run-workflow` passes `--output`, then asks or starts the next run in chat as the hand-off line says
  - Requirements: REQ-010, REQ-014
  - Depends on: T012
  - Verification: `python3 -m unittest tests.test_skills tests.test_link_files`
  - Evidence: merged in #1097 on 2026-12-19/20, CI green on every check.

## Phase 4: The third example

- [x] T014 [`examples/workflows/supplier-setup/`](../../../examples/workflows/supplier-setup/): a supplier set-up checklist drafted from an approved terms review, `function: finance`, `process: drafting`, with its skill, gate, 6 gate cases, 2 review cases, sample, standard, template, tests, reviewer, and [`examples/blueprints/supplier-setup.md`](../../../examples/blueprints/supplier-setup.md)
  - Requirements: REQ-015, AC-004
  - Depends on: T003
  - Verification: `python3 scripts/check_workflow.py examples/workflows/supplier-setup` and `python3 -m unittest tests.test_example_workflows`
  - Evidence: merged in #1099 on 2026-12-19/20, CI green on every check.
- [x] T015 `supplier-terms` names `next: ["supplier-setup"]`; `chain supplier-terms` prints both in order
  - Requirements: REQ-015, AC-004
  - Depends on: T008, T014
  - Verification: `python3 -m unittest tests.test_workflows_script -k chain`
  - Evidence: merged in #1099 on 2026-12-19/20, CI green on every check.

## Phase 5: Updates, the extension and the docs

- [x] T016 `workflow_updates` keeps this factory's facet values where the source's aren't on its list, naming each
  - Requirements: REQ-013, AC-005
  - Depends on: T002
  - Verification: `python3 -m unittest tests.test_workflow_updates -k facet`
  - Evidence: merged in #1100 on 2026-12-19/20, CI green on every check. `workflow_updates.py` never writes a source's `workflow.json` (it always goes to `merge`), so the factory's facet values already survive an update; `plan` now names each source value not on the list, to keep this factory's when merging by hand (ticket check on #1091, 2026-12-20).
- [x] T017 The pack carries `supplier-setup` and its blueprint. ([`extensions/workflows/extension.json`](../../../extensions/workflows/extension.json) placing [`workflows/facets.json`](../../../workflows/facets.json) moved to phase 1's issue, #1092: the extension's copied tests need it as soon as facets are checked)
  - Requirements: REQ-013, REQ-015
  - Depends on: T014
  - Verification: `python3 -m unittest tests.test_extensions_manifest`
  - Evidence: merged in #1095 and #1100 on 2026-12-19/20, CI green on every check. `extension.json` places [`workflows/facets.json`](../../../workflows/facets.json) since #1095; #1100's manifest test checks the pack places `supplier-setup`.
- [x] T018 Docs: [`docs/building-workflows.md`](../../building-workflows.md) (the three keys, the facets file, chains), [`workflows/README.md`](../../../workflows/README.md), `build-workflow` and `blueprint-workflow` ask for facets and `next`; CHANGELOG entry with its **Do:**
  - Requirements: Goals 1 to 4
  - Depends on: T013, T015, T017
  - Verification: `python3 -m unittest tests.test_changelog tests.test_link_files tests.test_skills` and `python3 -m unittest -k docs tests.test_workflow_runs`
  - Evidence: merged in #1095, #1096, #1097 and #1100 on 2026-12-19/20, CI green on every check. The docs and [`workflows/README.md`](../../../workflows/README.md) came with each phase; #1100 added the two build skills' facet and `next` questions.

## Final Verification

- [x] Acceptance criteria pass: AC-001 to AC-006 each have the tests named in SPEC.md's table, all merged
- [x] Unit tests pass: `python3 -m unittest discover -s tests`, in CI on each of #1095, #1096, #1097, #1099 and #1100, Linux 3.9 and 3.13 and Windows
- [x] Security requirements verified (AC-006): the chain's restricted-data check (#1096) and the hand-off's path, symlink and restricted-data refusals, which copy nothing (#1097), each with tests; the hand-off code was read line by line before merging
- [x] Documentation updated: [`docs/building-workflows.md`](../../building-workflows.md), [`workflows/README.md`](../../../workflows/README.md), [`skills/run-workflow`](../../../skills/run-workflow), [`skills/build-workflow`](../../../skills/build-workflow), [`skills/blueprint-workflow`](../../../skills/blueprint-workflow), a CHANGELOG entry per phase
- [ ] Independent review completed (`review-spec`): not run. Each phase had the loop's own review rounds and a read before merging

## Verification Evidence

The five pull requests above, each green on every CI check before it merged. Phase 4 (#1090) was blocked by the loop on a misread review (it took a list of fixed findings for reversals) and finished by hand in #1099, after its one real finding (a test reading outside the workflow folder) was fixed.

## Requirement Traceability

| Requirement | Tasks | Check |
|---|---|---|
| REQ-001 | T001 | `test_workflows_script` |
| REQ-002 | T001 | `test_workflows_script` |
| REQ-003 | T002, T003 | `test_check_workflow`, `test_example_workflows` |
| REQ-004 | T002 | `test_check_workflow` |
| REQ-005 | T004 | `test_workflows_script` |
| REQ-006 | T005 | `test_check_workflow` |
| REQ-007 | T006 | `test_check_workflow` |
| REQ-008 | T007 | `test_check_workflow` |
| REQ-009 | T009, T010 | `test_workflow_runs` |
| REQ-010 | T012, T013 | `test_workflow_runs`, `test_skills` |
| REQ-011 | T011 | `test_workflow_runs` |
| REQ-012 | T008 | `test_workflows_script` |
| REQ-013 | T016, T017 | `test_workflow_updates`, `test_extensions_manifest` |
| REQ-014 | T005, T012, T013 | `test_check_workflow`, `test_workflow_runs` |
| REQ-015 | T014, T015, T017 | `test_example_workflows`, `test_workflows_script` |
| SEC-001 | T009, T010 | `test_workflow_runs` |
| SEC-002 | T007, T010 | `test_check_workflow`, `test_workflow_runs` |
| PRIV-001 | T010 | `test_workflow_runs` |
| AC-001 | T003, T004 | as above |
| AC-002 | T006, T007 | as above |
| AC-003 | T010, T011, T012 | as above |
| AC-004 | T008, T014, T015 | as above |
| AC-005 | T016 | as above |
| AC-006 | T007, T010 | as above |
