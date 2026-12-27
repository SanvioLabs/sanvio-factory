# What a pull request changes in its npm dependencies

A pull request that touches `package-lock.json` can bring in hundreds of
packages nobody reads. This check lists what that one pull request changed:
each package added, removed or moved to another version, with the direct
dependency that brought in each indirect one. It also lists the advisories the
pull request introduced, the packages that don't come from where their name
says, the install scripts a package gained or changed, and any registry setting
it changed. When the pull request changes a GitHub Actions workflow, the check
lists the actions it added, removed or moved and the permissions it widened. When
it changes a local action, a file named `action.yml` or `action.yaml` in any
folder, the check lists the outside actions its steps added, removed or moved. It
posts that list as one comment on the pull request, writes it to the job summary,
and keeps the full report as a JSON artifact. No finding fails the build: a
person reads them and decides.

Two files make it up. [`scripts/npm_dep_diff.py`](../scripts/npm_dep_diff.py) compares the two trees.
[`examples/ci/npm-dep-diff.yml`](../examples/ci/npm-dep-diff.yml) runs it on each pull request.

```mermaid
flowchart LR
  B["base/: the commit the pull request merges into"] --> S["osv-scanner on a copy of each lockfile, with the base's config"]
  H["head/: the pull request merged into the base"] --> S
  S --> D["base/.github/scripts/npm_dep_diff.py"]
  B --> D
  H --> D
  R["registries the base's .npm-dep-diff.json lists"] -->|"each added or bumped package, and the version it replaces"| D
  D --> J["npm-dep-diff.json, kept as an artifact"]
  D --> M["summary: job summary and one pull request comment"]
```

*The workflow checks out the pull request, merged into the base, into `head/`,
and the commit it was merged into, into `base/`. It copies each tree's lockfile
alone into an empty folder and runs osv-scanner there, with the base's
`osv-scanner.toml` beside it if the base has one. The script, run from
`base/`, reads both trees and both scans. It also downloads each package the
pull request adds or bumps, and the version it replaces, from the registries
the base's `.npm-dep-diff.json` lists, and reads their install scripts in
memory. It writes a JSON report, kept as an artifact, and a markdown summary,
which goes to the job summary and to one comment on the pull request.*

## The contract

- On a pull request that changes `package.json` or the lockfile, the check
  compares the base and head lockfiles and lists each package added, removed
  or changed in version, with the direct dependency that brought in each
  indirect one.
- It reports an OSV advisory, including a malicious-package (`MAL-`)
  advisory, only where the pull request introduced it. The workflow runs
  osv-scanner with JSON output on the base and head lockfiles, installed the
  way [`.github/workflows/deps.yml`](../.github/workflows/deps.yml) installs it (pinned version, checksum
  checked before it runs). The script reads that output and makes no advisory
  lookup of its own.
- It reports a package whose resolved URL or registry changed, one whose
  tarball isn't the package and version it's listed as, a dependency taken
  from git or a tarball URL, and an integrity hash that changed on a version
  that didn't.
- It reports a `preinstall`, `install` or `postinstall` script that's new on a
  package the pull request adds or bumps, and one whose text differs from the
  version it replaces. The scripts come from the published packages, and the
  JSON has both texts. A script that's the same in both isn't reported. A
  package that can't be read is reported as `unknown`, never as clean.
- It reports a changed `.npmrc` or other registry setting.
- It reports a `package.json` dependency change with no matching lockfile
  change, and the reverse, and a dependency the lockfile lists no copy of.
- On a pull request that changes a file under [`.github/workflows/`](../.github/workflows/), or an
  `action.yml` or `action.yaml` in any folder, it lists each action that file
  added, removed or moved to a different reference. It reports an external action
  referenced by anything other than a full 40-character commit SHA, and an action
  from an owner no workflow or local action on the base already used. On a
  workflow, it also reports a `permissions:` block that grants more than the
  base's did, on the workflow or on a job, a removed block included. A step's
  own reference to a local action (`./...`) and an unchanged reference aren't
  reported. A changed file it can't read is reported as one it couldn't read. An
  action with no steps, such as a JavaScript or Docker one, has nothing to list.
- URLs are canonicalised before comparison, and an approved registry mirror
  set in the project's config isn't reported as a change.
- Output is JSON with a version and a fixed rule ID per finding, plus a short
  summary on the pull request. No finding fails the build, and neither does a
  scanner that won't download or a comment that won't post.
- Nothing in the check installs, builds or runs the pull request's code. It
  downloads published packages only from a registry the base branch lists in
  `registry_mirrors`, sends no login and follows no redirect. It reads each one
  in memory and never unpacks it to disk. It fetches no git URL, and no tarball
  from anywhere else. osv-scanner's query to the OSV database sends package
  names and versions, and downloads no package.

Out of scope: other ecosystems (Yarn, pnpm and the rest), judging whether an
install script is malicious, package age, maintainer changes, lookalike names,
and any blocking.

## The rules

Each finding has a `rule`, a `package` and a `detail`, plus `via` for an
indirect package: the direct dependencies whose tree reaches the copies the
finding is about.

| Rule | Means |
|---|---|
| `NPM-OSV-NEW` | osv-scanner reports an advisory on the head lockfile that it doesn't report on the base, matched by package and by advisory ID or any alias. A `MAL-` advisory says "malicious-package advisory" |
| `NPM-INPUT-ERROR` | Something that couldn't be read as npm would read it: invalid JSON, a symlink (never followed), a missing osv-scanner output because the scan failed, a key written twice, or a lockfile too large to check in full. What needed it is skipped or can't be trusted, and the finding says which file it was |
| `NPM-LOCK-UNSUPPORTED` | A lockfile that isn't `lockfileVersion` 2 or 3. Its packages aren't compared rather than guessed at. `npm install --lockfile-version 3` rewrites one, unless it's version 4, which npm 12 needs for a project with patches or package extensions |
| `NPM-SOURCE-UNEXPECTED` | A new or changed lockfile entry whose URL isn't the tarball of the package and version it's listed as, is on a registry nobody approved, or is spelled so that tools can read it differently (a backslash, a `..`, a character that isn't ASCII). Also an entry npm wouldn't have written: a key it doesn't use (`_resolved`, `Version`), a version that isn't one, a path or a name that isn't a package's, or an entry where npm wouldn't put it: in a folder the lockfile doesn't list or link to, or out of npm's order, since both change where npm looks for a copy. Also a package still on the same version whose list of what it needs changed: a published version's never does, so check why |
| `ACTIONS-UNREADABLE` | A changed workflow file or local action the check couldn't read, on the side the finding names, and why. Nothing in that file was compared, so read its diff. [What it reads](#what-it-reads) has the forms it refuses. One on [`.github/workflows`](../.github/workflows) or `**/action.yml` means no workflow, or no local action, was compared at all |
| `ACTIONS-PERMISSIONS` | A workflow or a job whose `permissions:` grant more than on the base, scope by scope: `write` is more than `read`, `read` is more than `none`, and a scope the block doesn't name is `none`. A job without a block is held to the workflow's. A block removed with nothing in its place is one too, since the repository's default then applies. Where the base had no block, only a `write` is reported |
| `ACTIONS-UNPINNED` | An external action at a reference this pull request brings to the file, which isn't a full 40-character commit SHA: a tag, a branch, a short SHA or nothing. Every `docker://` image is one, a digest included |
| `ACTIONS-NEW-OWNER` | An action from an owner that no workflow or local action the check could read on the base uses, that file or any other. An image's owner is its registry and namespace |
| `NPM-GIT-OR-URL` | A package the pull request takes from git, a tarball URL or a local file, in the lockfile or in `package.json`, that the base didn't. It usually gets two lines: what `package.json` asks for, and where the lockfile says the copy came from. Check they're the same place, since this check never decides that for you. Also a workspace or an installed package that now asks for a dependency from one of these |
| `NPM-SOURCE-CHANGED` | A package on the same version whose resolved URL changed or went away, or one moved to another version and to another registry. A copy that never said where it came from, and now names the public registry or an approved mirror, isn't one |
| `NPM-INTEGRITY-CHANGED` | A package whose version didn't change and whose integrity hash did, or went away. An old lockfile's SHA-1 hashes becoming SHA-512 is one too |
| `NPM-INSTALL-SCRIPT` | A package the pull request adds or bumps has a `preinstall`, `install` or `postinstall` script that the version it replaces didn't have (`new`) or had with another text (`changed`). npm can run these on install, so read what it does. `unknown` means the new version or one it replaces couldn't be read, that it carries packages this check doesn't read, or that a script was left out for size. The finding says which and why: check that package by hand |
| `NPM-ALIAS` | A package now installed under another package's name, with the real one's name (`"lodash": "npm:other@1"`) |
| `NPM-LINK` | A name that now links to a local folder, or to another one than before. A new workspace is one too. So is a local folder the lockfile lists at a new version, since npm goes by the folder's own `package.json`: check the two match. So is a removed workspace whose entry npm before version 12 left behind. So is a new entry for a folder outside the project (`../`), which can replace one inside it |
| `NPM-REGISTRY-CONFIG` | A setting added, removed, changed or reordered in `.npmrc`, a registry changed in `publishConfig` in `package.json`, or the mirror list in `.npm-dep-diff.json` changed. An `.npmrc` value is never shown, since it can be a token, and a setting this check doesn't know is named by its line number |
| `NPM-LOCKFILE-CHANGED` | npm now reads another lockfile, because `npm-shrinkwrap.json` came or went, or the lockfile was removed |
| `NPM-LOCK-INCOMPLETE` | Something the project or a package needs that the lockfile now has no copy of, or only a copy that doesn't fit. A range that isn't well formed fits nothing here, since npm reads some of those in ways of its own. `npm ci` stops on some of these, and `npm install` fetches a package the lockfile never listed. A project that installs with `legacy-peer-deps` or `overrides` gets some that are expected |
| `NPM-MANIFEST-WITHOUT-LOCK` | A dependency's spec changed in `package.json`, and the lockfile's root entry doesn't match it or there's no lockfile to read. Also `overrides` or `allowScripts` changed there: the lockfile doesn't record either, and npm acts on both, `npm ci` included |
| `NPM-LOCK-WITHOUT-MANIFEST` | A dependency's spec changed in the lockfile's root entry (`packages[""]`) and not in `package.json`. A bump inside the range `package.json` allows is `NPM-VERSION`, not this |
| `ACTIONS-ADDED` | An action a workflow file or a local action now uses and didn't before, or now uses in more places |
| `ACTIONS-REMOVED` | An action a workflow file or a local action no longer uses, or uses in fewer places. A deleted file lists each of its actions |
| `ACTIONS-MOVED` | An action a workflow file or a local action now uses at a different reference |
| `NPM-ADDED` | A package name the head lockfile has and the base doesn't, with its versions |
| `NPM-REMOVED` | A package name the base lockfile has and the head doesn't |
| `NPM-VERSION` | A package whose set of installed versions changed |

For an install script, the version a package replaces is the one the base had at
the same path in the lockfile. If there's none, it's each version of that
package that the head lockfile no longer has. If there are none of those either,
every install script the package has is new.

Packages are compared by name, so hoisting a package to another folder isn't a
change. Before two URLs are compared, the scheme and host are lowercased, the
default port and any trailing `/` are dropped, and so are any user name and
password in them. An approved mirror's prefix becomes
`https://registry.npmjs.org`. A URL that tools can read differently is left as
it is and reported.

For the `ACTIONS-` rules, `package` is the action, or the file for
`ACTIONS-PERMISSIONS` and `ACTIONS-UNREADABLE`. Actions are compared one
workflow file or local action at a time, and an owner's or a repository's upper
and lower case don't count.

**A pinned SHA is not a statement that the action is safe.** It makes a build
repeatable: the same commit runs until someone changes the reference. This check
never reads what that commit does, or whether it's a release, a fork's commit
or one with a known problem. The comment beside it (`# v4.4.0`) is only text
someone wrote, and the check doesn't compare the two.

The summary puts every value from the pull request in a code span with
backticks, angle brackets, newlines and other control characters removed, cut
to 200 characters. A package name can't add markup, a hidden comment or an
`@mention` to it. A user name, a password or a query value in a URL is left out
of the summary and the JSON. In an install script's text, `[login hidden]` or
`[value hidden]` shows where, and the JSON has the rest of it whole. Only the
first value in a query is hidden there, since an unquoted `&` ends a shell
command and what follows it can run.

The summary has at most 50 lines, the most serious rules first. Packages that
are `unknown` for the same reasons share a line. The ones from somewhere this
check doesn't ask, such as a registry you haven't listed, come after every rule
but the plain lists of what was added, removed or moved, for actions and
packages. It stays short enough for GitHub to accept as a comment, and says how
many more findings the JSON holds.

## Set it up in a project

From the project's root, with this factory checked out at `<factory>`:

```bash
mkdir -p .github/scripts .github/workflows
cp <factory>/scripts/npm_dep_diff.py .github/scripts/npm_dep_diff.py
cp <factory>/examples/ci/npm-dep-diff.yml .github/workflows/npm-dep-diff.yml
```

Commit both in one pull request. The workflow runs the script from the base
branch, so a pull request can't change the script that judges it. That also
means the pull request adding the script isn't compared: the job ends with a
notice saying so, and every pull request after it merges is compared.

**Protect the workflow too.** GitHub runs the workflow file from the pull request
itself, so someone who can push a branch can edit or delete it there. Put the
project's workflow and script folders in `CODEOWNERS` and require a code
owner's review, and that edit needs a person's yes.

The copy doesn't follow the factory. When the factory's script or workflow
changes, copy them again. The osv-scanner version and checksum are written in
the workflow and in [`.github/workflows/deps.yml`](../.github/workflows/deps.yml), and nothing keeps the
two in step: move them together.

**List the registries it reads install scripts from**, the public one included,
in `.npm-dep-diff.json` at the project's root:

```json
{"registry_mirrors": ["https://registry.npmjs.org"]}
```

Without it, the check downloads no package, and each one a pull request adds or
bumps gets an `unknown` `NPM-INSTALL-SCRIPT`. The list is read from the base
branch, so it counts once the pull request that adds it has merged.

It needs Python 3.9 or later on the runner, which `ubuntu-latest` has, and a
runner that can reach the registries you list. It runs on every pull request,
since GitHub can miss files when a large one is matched against a `paths`
filter. One that leaves the npm files, the workflows and every `action.yml` and
`action.yaml` alone isn't scanned and gets no comment. It asks for `contents: read` and `pull-requests: write`, the
second only to post and edit its own comment. On a fork's pull request the token
can't comment, and the step fails without failing the job. The job summary and
the artifact still hold the report.

The comment names the commit it's about. If that isn't the pull request's
newest commit, the newest run hasn't finished, was skipped or couldn't post:
open the run.

## Approved registry mirrors

If the project installs through a mirror (Artifactory, Verdaccio, a company
proxy), list it in `.npm-dep-diff.json` at the project's root, beside the public
registry if some packages still come from there:

```json
{"registry_mirrors": ["https://registry.npmjs.org", "https://npm.example.com/api/npm/npm-remote/"]}
```

The list does two jobs. It says which mirrors count as the public registry, and
it's the only place install scripts are read from. The public registry never
needs listing for the first, and always does for the second. Each package is
read from the registry its lockfile URL names, so a mirror's package comes from
the mirror.

A tarball URL under a listed prefix counts as the public registry's, so moving
a package from `registry.npmjs.org` to the mirror isn't reported. That covers
the public registry's layout (`<name>/-/<name>-<version>.tgz`), Artifactory's,
which repeats the scope in the file name, and GitHub Packages'. A mirror with
another layout gets `NPM-SOURCE-UNEXPECTED` on each package that changes. The
list is read from the base branch only: a pull request that adds a mirror gets
its packages reported, and the list change as `NPM-REGISTRY-CONFIG`, until it
merges.

## What it reads

The root `package.json`, `.npmrc`, `.npm-dep-diff.json` and lockfile of each
tree. The lockfile is `npm-shrinkwrap.json` when there is one that isn't empty,
as it is for npm, and `package-lock.json` otherwise.

For install scripts, it also reads the `package.json` inside the published
archive of each package added or bumped, and of each version replaced. The
lockfile's `hasInstallScript` isn't used: it has no text, and the pull request
can edit it.

Each download is checked against the lockfile's `integrity` hash, the strongest
one listed, as npm does. One that doesn't match is `unknown`, and so is one with
two different hashes of that kind, since npm takes either. Where the lockfile
lists no hash, npm takes what the registry sends, and so does this check.

A package is `unknown` when its download is over 50 MB, it unpacks to over
300 MB, its `package.json` is over 1 MB, one of its scripts is over 64 KB, or its
archive doesn't have exactly one `package.json` of its own. The report holds at
most 8 MB of script text, and a finding says when a script was left out for that.

All the packages in a pull request share 120 seconds. At that point the check
stops waiting, and any not read are `unknown` too. The workflow stops the script
at 300 seconds, and the whole report would go with it.

A package can carry others inside its own archive (`bundleDependencies`), and
npm installs those from there, whatever URL the lockfile gives them. The check
doesn't read them. A package the lockfile puts beneath one that bundles any is
`unknown`, and so is what's inside an archive that holds a `node_modules/`
folder, an `npm-shrinkwrap.json` or a `package-lock.json`. That archive's own
scripts are still compared.

An archive that isn't in the form the check reads is `unknown` as well. A tool
that skips a header another tool accepts can find a second `package.json` that
the other never sees, so the check reads the archive's headers itself and
accepts only this:

- **Headers:** ustar, GNU or the older kind with no magic value, with plain octal
  numbers and a correct checksum. Only a ustar header's prefix is part of the name.
- **Members:** files, folders, symlinks and hard links. Only a file has a body,
  and only a link has a target.
- **Names:** UTF-8, with no control character, backslash, drive letter (`C:`),
  leading `/` or `///`. A longer name in an extra header is fine, unless only one of the file's
  two names is the package's own `package.json`.
- **Extra headers:** up to 64 KB each, for a long name or for pax records. A pax
  record is one line, and sets a name, a link target, a comment, a time, an
  owner, an inode detail or an extended attribute. One about the whole archive
  can only be a comment, as `git archive` writes.
- **The end:** nothing but zero bytes after the first empty block.

Also every `.yml` and `.yaml` file in each tree's workflows folder: the
workflow's and each job's `permissions:`, each job's `uses:` and each step's.

And every file named `action.yml` or `action.yaml` in any folder of each tree,
except inside a folder named `.git` or `node_modules`: the `uses:` of each step
under its `runs:`. In the workflows folder, a file with one of those names can be
a workflow or an action, so the check goes by its keys: `jobs` or `runs`. A
pull request that changes only a workflow or a local action gets the npm
comparison and the lockfile scan too.

The script is one file with no YAML library, so it reads the part of YAML that
workflows are usually written in and refuses the rest rather than guess. Some
workflows and actions that GitHub runs are refused, and come out as
`ACTIONS-UNREADABLE` when a pull request changes them. A JavaScript or Docker
action written in one of these forms is refused too, since the check can't tell
it has no steps. What it refuses:

- anchors, aliases, tags, `<<`, `? ` keys, a second document, and a tab in the
  indentation
- a `[list]`, a `{mapping}` or a quoted value that goes on past its line, and
  `jobs`, `steps` or a step written in brackets
- an action's `runs: {...}` on one line, if it has the word `steps`, a `\` or a
  `*` in it
- a file in the workflows folder with both `runs` and `jobs`
- a `uses:` whose value isn't on the same line, and an escape (`"\u0061"`) in a
  key or in a value it needs
- the same key twice, a permission level other than `read`, `write` or `none`,
  text that isn't UTF-8, a file over 1 MB, and a symlink, which is never followed

## What it can't tell you

**A quiet report isn't proof that a pull request is safe.** The check reads a
lockfile the way npm does as closely as it can, and someone who builds one to
deceive it may still find a difference. Read it beside the diff, and don't
block or approve on it alone.

- **A project inside the repo with a lockfile of its own** isn't read, and nor
  is a `.npmrc` anywhere but the root.
- **A workspace's own `package.json`** isn't compared with the lockfile. What
  the lockfile says the workspace installs is, so a workspace change nobody
  ran `npm install` for isn't reported. npm still acts on it, `npm ci`
  included, so read any workspace `package.json` in the diff.
- **`workspaces` in `package.json`** isn't reported, though a new workspace in
  the lockfile is. When it's all that changed, the summary says the files
  changed and to read the diff.
- **npm 6 reads another part of the lockfile** (`dependencies`, not `packages`),
  which isn't compared.
- **What's inside a local folder, a git repository or a tarball from a plain
  URL** isn't read, so a git or tarball package's install scripts are `unknown`.
  The finding says a package comes from one, and a local folder's files show in
  the pull request's own diff.
- **What an install script does** isn't judged, and the files it runs aren't
  read. A script that still says `node install.js` isn't reported when
  `install.js` changed.
- **npm's own `node-gyp rebuild`** isn't reported. npm runs it for a package that
  has a `binding.gyp` and no `install` or `preinstall` script.
- **What a bundled package runs** isn't read, so it's `unknown`. Most packages
  bundle nothing: of 5,219 published ones we read, 21 held a `node_modules/`
  folder and 4 a `package-lock.json`.
- **An unusual but honest archive** can be `unknown`, because the check refuses
  any form it doesn't recognise (*What it reads* has the form). Its reader also
  isn't npm's own, so a difference between the two that we don't know of could
  still show it another `package.json` than the one npm unpacks. We compared the
  two on 5,227 published packages and 120,000 deliberately malformed archives
  with npm 11.19.0's own reader. The check never gave an answer where npm
  unpacked a `package.json` with other scripts. It gave `unknown` for 8 of the
  packages: 4 over 50 MB, and 4 packed by a very old npm.
- **A registry that needs a login, or that redirects its downloads**, gives
  `unknown`, since the check sends no login and follows no redirect. GitHub
  Packages can be one.
- **A package whose source changed and whose version didn't** doesn't get its
  install scripts compared. `NPM-SOURCE-CHANGED` or `NPM-INTEGRITY-CHANGED`
  reports it, except a move between two registries you list with the same hash,
  which is the same package.
- **A second version with an advisory the base already had** isn't new.
  Advisories are matched by package and ID, not by version.
- **A run that didn't happen looks like nothing to report.** A commit message
  with `[skip ci]` skips the workflow, and so does a merge conflict. On a
  fork's pull request the report is only in the job summary and the artifact.
- **A lockfile built to be slow** can lose its `via` names, or its whole
  report. Both say so.
- **A token in a URL's path or after its `#`** can't be told from the rest of
  the URL, so it's shown.
- **What an outside action uses itself** isn't read, and nor is the image a
  Docker action builds or names, or the images in a job's `container:` and
  `services:`. What a local action's steps use is read, but not when the action
  is behind a symlink to its folder or inside a `node_modules` folder. Nothing
  says one was passed over there.
- **What the repository's default permissions are** isn't something either tree
  says. A new workflow with no `permissions:` block isn't reported, and nor is
  a new or renamed job without one in a workflow that has none, or a new block
  that asks for `read-all`, even where the default grants less.
- **A renamed workflow file, or a local action whose folder was renamed,** is a
  removed one and a new one, so its actions are listed twice and its unpinned
  references are reported again.
- **An owner used only in a workflow or a local action the check can't read** on
  the base counts as a new one.
- **An old problem in the lockfile** comes back on a pull request that changes
  only a workflow or a local action: `NPM-LOCK-UNSUPPORTED` for a version 1
  lockfile, and `NPM-INPUT-ERROR` when the scan failed.
- **A file named `action.yml` that isn't a GitHub action**, such as a template,
  is read as one, and is `ACTIONS-UNREADABLE` when the check can't follow it.

## In the review

The factory's review ([`skills/review-pr/SKILL.md`](../skills/review-pr/SKILL.md)) has a supply-chain section.
It says one of three things:

- **The report was read.** Each finding with its rule ID, what it means for
  this change, what to verify, and which are probably benign.
- **None of the check's files changed.** They're `package.json`,
  `npm-shrinkwrap.json`, `package-lock.json`, `.npmrc` and
  `.npm-dep-diff.json` at the root, the workflows, and every `action.yml` and
  `action.yaml`. There was nothing to compare.
- **One of them changed, and there's no report the review can read.** The
  change wasn't checked, and the section says why.

The check is report-only there too. Neither a finding nor a missing report
changes the review's verdict, and the section never says the dependencies are
clean. A problem the reviewer finds in the diff itself still counts.

The CI review can't download the report, so when one of those files changed it
says the change wasn't checked: read the check's own comment. A CI review that
reports in JSON ([`.github/workflows/review-pr.yml`](../.github/workflows/review-pr.yml) and
[`.github/workflows/review-pr-bedrock.yml`](../.github/workflows/review-pr-bedrock.yml)) shows the section as
one `nit` line on a pull request that changes one of those files, and leaves it
out on any other. That line doesn't count toward its verdict.

## The JSON report

```json
{
  "version": 1,
  "findings": [
    {"rule": "NPM-ADDED", "package": "negotiator", "detail": "added at 0.6.3", "via": ["express"]}
  ]
}
```

An `NPM-INSTALL-SCRIPT` finding has four more fields:

```json
{
  "rule": "NPM-INSTALL-SCRIPT",
  "package": "thing",
  "detail": "the postinstall script changed from 1.0.0 to 1.1.0. It was node a.js and is now node b.js",
  "status": "changed",
  "script": "postinstall",
  "before": "node a.js",
  "after": "node b.js"
}
```

`status` is `new`, `changed` or `unknown`. `before` is `null` for a `new` script,
and `script`, `before` and `after` are all `null` for an `unknown` one. When the
new version was read and the one it replaces wasn't, each script the new one has
gets an `unknown` finding of its own, with the text in `detail`. The texts
aren't cut, but a login in a URL shows as `[login hidden]` and the first value in
its query as `[value hidden]`. The scripts are compared before that's done, so
two texts that look the same can still be a change, and the finding says when
that's all that differs.

`version` changes only when a field changes meaning or goes away.

## Replay against recent pull requests

Before anyone acts on these findings, run the check against the project's
recent pull requests that changed the lockfile, a workflow or a local action. For
each, check out the base and the merge into `base/` and `head/`, run osv-scanner and the
script as the workflow does, and read each finding. Record what you found here,
with the date and the pull requests you used. A false positive is a finding
that, on reading, wasn't a change anyone needed to look at.

| Rule | Pull requests | Findings | False positives |
|---|---|---|---|
| `NPM-OSV-NEW` | | | |
| `NPM-INPUT-ERROR` | | | |
| `NPM-LOCK-UNSUPPORTED` | | | |
| `NPM-SOURCE-UNEXPECTED` | | | |
| `ACTIONS-UNREADABLE` | | | |
| `ACTIONS-PERMISSIONS` | | | |
| `ACTIONS-UNPINNED` | | | |
| `ACTIONS-NEW-OWNER` | | | |
| `NPM-GIT-OR-URL` | | | |
| `NPM-SOURCE-CHANGED` | | | |
| `NPM-INTEGRITY-CHANGED` | | | |
| `NPM-INSTALL-SCRIPT` | | | |
| `NPM-ALIAS` | | | |
| `NPM-LINK` | | | |
| `NPM-REGISTRY-CONFIG` | | | |
| `NPM-LOCKFILE-CHANGED` | | | |
| `NPM-LOCK-INCOMPLETE` | | | |
| `NPM-MANIFEST-WITHOUT-LOCK` | | | |
| `NPM-LOCK-WITHOUT-MANIFEST` | | | |
| `ACTIONS-ADDED` | | | |
| `ACTIONS-REMOVED` | | | |
| `ACTIONS-MOVED` | | | |
| `NPM-ADDED` | | | |
| `NPM-REMOVED` | | | |
| `NPM-VERSION` | | | |
