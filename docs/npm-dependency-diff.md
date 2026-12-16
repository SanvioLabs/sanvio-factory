# What a pull request changes in its npm dependencies

A pull request that touches `package-lock.json` can bring in hundreds of
packages nobody reads. This check lists what that one pull request changed:
each package added, removed or moved to another version, with the direct
dependency that brought in each indirect one. It also lists the advisories the
pull request introduced, the packages that now come from somewhere else, and
any registry setting it changed. It posts that list as one comment on the pull
request, writes it to the job summary, and keeps the full report as a JSON
artifact. It never fails the build: a person reads it and decides.

Two files make it up. [`scripts/npm_dep_diff.py`](../scripts/npm_dep_diff.py) compares the two trees.
[`examples/ci/npm-dep-diff.yml`](../examples/ci/npm-dep-diff.yml) runs it on each pull request.

```mermaid
flowchart LR
  B["base/: the base branch"] --> S["osv-scanner on a copy of each lockfile, with the base's config"]
  H["head/: the pull request merged into the base"] --> S
  S --> D["base/.github/scripts/npm_dep_diff.py"]
  B --> D
  H --> D
  D --> J["npm-dep-diff.json, kept as an artifact"]
  D --> M["summary: job summary and one pull request comment"]
```

*The workflow checks out the base branch into `base/` and the pull request,
merged into the base, into `head/`. It copies each tree's `package-lock.json`
alone into an empty folder and runs osv-scanner there, with the base's
`osv-scanner.toml` beside it if the base has one. The script, run from
`base/`, reads both trees and both scans and writes a JSON report, kept as an
artifact, and a markdown summary, which goes to the job summary and to one
comment on the pull request.*

## The contract

- On a pull request that changes `package.json` or `package-lock.json`, the
  check compares the base and head lockfiles and lists each package added,
  removed or changed in version, with the direct dependency that brought in
  each indirect one.
- It reports an OSV advisory, including a malicious-package (`MAL-`)
  advisory, only where the pull request introduced it. The workflow runs
  osv-scanner with JSON output on the base and head lockfiles, installed the
  way [`.github/workflows/deps.yml`](../.github/workflows/deps.yml) installs it (pinned version, checksum
  checked before it runs). The script reads that output and makes no advisory
  lookup of its own.
- It reports a package whose resolved URL or registry changed, a dependency
  taken from git or a tarball URL, and an integrity hash that changed on a
  version that didn't.
- It reports a changed `.npmrc` or other registry setting.
- It reports a `package.json` dependency change with no matching lockfile
  change, and the reverse.
- URLs are canonicalised before comparison, and an approved registry mirror
  set in the project's config isn't reported as a change.
- Output is JSON with a version and a fixed rule ID per finding, plus a short
  summary on the pull request. The check never fails the build.
- Nothing in the check installs, builds or runs the pull request's code, and
  it fetches nothing the pull request names. osv-scanner's query to the OSV
  database is allowed. It sends package names and versions, and downloads no
  package, tarball or git URL.

Out of scope: other ecosystems (Yarn, pnpm and the rest), what install scripts
do, package age, maintainer changes, lookalike names, and any blocking.

## The rules

Each finding has a `rule`, a `package` and a `detail`, plus `via` for an
indirect package: the direct dependencies whose tree reaches it.

| Rule | Means |
|---|---|
| `NPM-OSV-NEW` | osv-scanner reports an advisory on the head lockfile that it doesn't report on the base, matched by package and by advisory ID or any alias. A `MAL-` advisory says "malicious-package advisory" |
| `NPM-GIT-OR-URL` | A package the pull request takes from git or from a tarball URL outside a registry, in the lockfile or in `package.json`, that the base didn't already take from the same place |
| `NPM-SOURCE-CHANGED` | A package on the same version whose resolved URL changed, or one moved to another version and to another registry |
| `NPM-INTEGRITY-CHANGED` | A package whose version didn't change and whose integrity hash did |
| `NPM-REGISTRY-CONFIG` | A setting added, removed or changed in `.npmrc` (only its key is shown, never its value, since a value can be a token), `publishConfig.registry` changed in `package.json`, or the mirror list in `.npm-dep-diff.json` changed |
| `NPM-MANIFEST-WITHOUT-LOCK` | A dependency's spec changed in `package.json` and not in the lockfile's root entry |
| `NPM-LOCK-WITHOUT-MANIFEST` | A dependency's spec changed in the lockfile's root entry (`packages[""]`) and not in `package.json`. A bump inside the range `package.json` allows is `NPM-VERSION`, not this |
| `NPM-INPUT-ERROR` | A file that couldn't be read: invalid JSON, a symlink (never followed), or a missing osv-scanner output because the scan failed. The rules that needed it are skipped, and the finding says which file it was |
| `NPM-LOCK-UNSUPPORTED` | A lockfile that isn't `lockfileVersion` 2 or 3. Its packages aren't compared rather than guessed at. `npm install --lockfile-version 3` rewrites one |
| `NPM-ADDED` | A package name the head lockfile has and the base doesn't, with its versions, and its registry when that isn't the public one |
| `NPM-REMOVED` | A package name the base lockfile has and the head doesn't |
| `NPM-VERSION` | A package whose set of installed versions changed |

Packages are compared by name, so hoisting a package to another folder isn't a
change. Before two URLs are compared, the scheme and host are lowercased, the
default port and any trailing `/` are dropped, and so are any user name and
password in them. An approved mirror's prefix becomes
`https://registry.npmjs.org`.

The summary puts every value from the pull request in a code span with
backticks, angle brackets, newlines and other control characters removed, cut
to 200 characters. A package name can't add markup, a hidden comment or an
`@mention` to it. It lists at most 50 findings, the most serious rules first,
and says how many more the JSON holds.

## Set it up in a project

From the project's root, with this factory checked out at `<factory>`:

```bash
mkdir -p .github/scripts
cp <factory>/scripts/npm_dep_diff.py .github/scripts/npm_dep_diff.py
cp <factory>/examples/ci/npm-dep-diff.yml .github/workflows/npm-dep-diff.yml
```

Commit both in one pull request. The workflow runs the script from the base
branch, so a pull request can't change the code that judges it. That also
means the pull request adding the script isn't compared: the job ends with a
notice saying so, and every pull request after it merges is compared.

The copy doesn't follow the factory. When the factory's script or workflow
changes, copy them again. The osv-scanner version and checksum are written in
the workflow and in [`.github/workflows/deps.yml`](../.github/workflows/deps.yml), and nothing keeps the
two in step: move them together.

It needs Python 3.9 or later on the runner, which `ubuntu-latest` has, and
nothing else. It asks for `contents: read` and `pull-requests: write`, the
second only to post and edit its own comment. On a fork's pull request the
token can't comment, and the step fails without failing the job. The job
summary and the artifact still hold the report.

## Approved registry mirrors

If the project installs through a mirror (Artifactory, Verdaccio, a company
proxy), list it in `.npm-dep-diff.json` at the project's root:

```json
{"registry_mirrors": ["https://npm.example.com/api/npm/npm-remote/"]}
```

A resolved URL under a listed prefix counts as the public registry, so moving
a package from `registry.npmjs.org` to the mirror isn't reported. The list is
read from the base branch only: a pull request that adds a mirror gets its
packages reported as `NPM-SOURCE-CHANGED`, and the list change as
`NPM-REGISTRY-CONFIG`, until it merges.

## What it reads

The root `package.json`, `package-lock.json`, `.npmrc` and
`.npm-dep-diff.json` of each tree. Workspaces count, since npm writes their
packages into the root lockfile. A nested project with a lockfile of its own
isn't read, and a pull request that changes only one doesn't start the
workflow.

## The JSON report

```json
{
  "version": 1,
  "findings": [
    {"rule": "NPM-ADDED", "package": "negotiator", "detail": "added at 0.6.3", "via": ["express"]}
  ]
}
```

`version` changes only when a field changes meaning or goes away.

## Replay against recent pull requests

Before anyone acts on these findings, run the check against the project's
recent pull requests that changed `package-lock.json`. For each, check out the
base and the merge into `base/` and `head/`, run osv-scanner and the script
as the workflow does, and read each finding. Record what you found here,
with the date and the pull requests you used. A false positive is a finding
that, on reading, wasn't a change anyone needed to look at.

| Rule | Pull requests | Findings | False positives |
|---|---|---|---|
| `NPM-OSV-NEW` | | | |
| `NPM-GIT-OR-URL` | | | |
| `NPM-SOURCE-CHANGED` | | | |
| `NPM-INTEGRITY-CHANGED` | | | |
| `NPM-REGISTRY-CONFIG` | | | |
| `NPM-MANIFEST-WITHOUT-LOCK` | | | |
| `NPM-LOCK-WITHOUT-MANIFEST` | | | |
| `NPM-INPUT-ERROR` | | | |
| `NPM-LOCK-UNSUPPORTED` | | | |
| `NPM-ADDED` | | | |
| `NPM-REMOVED` | | | |
| `NPM-VERSION` | | | |
