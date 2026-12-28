# Keeping the AWS review agents on the factory's rules

Read this if your team runs the AWS Security Agent or the AWS DevOps agent on
pull requests beside this factory's own reviewers. Neither AWS agent reads
[`AGENTS.md`](../AGENTS.md), [`CLAUDE.md`](../CLAUDE.md) or anything in [`steering/`](../steering/), so without this they review
by rules of their own: they raise findings the factory already ruled on, and
miss what it looks for. [`scripts/review_rules.py`](../scripts/review_rules.py) writes the files each
agent does read, from one set of rules, and a check in CI fails when a copy
drifts from them. [SPEC-012](specs/012-aws-review-agents/SPEC.md) has the design.

The factory never calls AWS and holds no AWS credentials. It writes files.
Your own pipeline applies the ones that live in AWS, with your credentials.

## The three kinds of rule

The rules live in [`review-rules.json`](../review-rules.json), each copied from the prose it
comes from and held to it by the tests.

| Kind | Means | Goes to |
|---|---|---|
| `look-for` | Something a reviewer must check | The Security Agent's requirement pack, one requirement per rule (`aws-pack`) |
| `ignore` | A finding the team accepts, or a path to skip, with a dated reason | The project's `.awssecurityagent/filtering.md`: each rule a ContextHint, and its `skip` globs as IgnorePatterns (`aws-security`) |
| `boundary` | What an agent may and may not do | The DevOps agent's instructions, with the definition of done from [`AGENTS.md`](../AGENTS.md) (`aws-devops --out`) |

A ContextHint only drops findings: the Security Agent applies hints after its
first analysis to remove findings that don't fit. It never adds a check, so a
`look-for` rule is never written as a hint. An `ignore` rule can carry a
`projects` list of project folder names, and then goes only into those
projects' `filtering.md`. A pack is shared across every Agent Space, so a
`look-for` rule goes to all of them.

## The commands

Run them from the factory's root, with the project cloned into [`projects/`](../projects/).

```bash
python3 scripts/review_rules.py aws-security --project projects/<name>
python3 scripts/review_rules.py aws-devops --project projects/<name> --out <folder>
python3 scripts/review_rules.py aws-pack --out <folder>
```

| Command | Writes | Where the agent reads it |
|---|---|---|
| `aws-security` | `<project>/.awssecurityagent/filtering.md` | The project's main branch only |
| `aws-devops` | `<project>/.aws-code-review.yaml`: verification testing on pull requests into the project's `base`, static analysis on the rest | The pull request's target branch, so each branch pull requests go into needs its own copy |
| `aws-devops --out` | `<folder>/instructions.md` | An Agent Space setting, which your pipeline or a person sets |
| `aws-pack` | `<folder>/<rule id>.json`, one per `look-for` rule | A requirement pack, which your pipeline fills one requirement at a time |

Commit the two project files through a reviewed pull request, like any code.
Because the Security Agent reads `filtering.md` from the main branch only, a
pull request can't loosen its own review. Add each pack requirement one at a
time: uploading documents to a pack replaces every requirement in it. AWS's API
also asks each requirement for a domain and its evaluation criteria, which the
pipeline that applies it fills in.

`aws-security --check` and `aws-devops --check` write nothing, and exit 1 with
the difference where a copy isn't what the rules would write.

A rule's `projects` list, and the factory's `loop.json` entry that sets a
project's `base`, are matched by the name of the folder the project is in. In
CI that's the folder the runner checked the repo out into, the repo's own name,
so keep each project's folder under [`projects/`](../projects/) named as its repo is, or the
check in CI and a run on your machine give different answers.

## The limits

AWS sets these. A command that would go over one writes nothing and names the
rule.

| Output | Limit |
|---|---|
| `filtering.md` | A `Code Review` heading, then `IgnorePatterns`, `ContextHints` or both; at most 20 hints, each one line of at most 500 characters; at most 1,000 patterns |
| A pack requirement | A name of at most 80 characters, a description of at most 500 |
| The DevOps agent's instructions | At most 25 KB |

## Filing an exception

When a review finding is real and the team still won't fix it, record it with
`python3 scripts/review_rules.py except`. It opens a tracking issue and adds an
`ignore` rule with the reason, the date and a `review_by` date 90 days on. On a
public repo it refuses unless you pass `--public-ok`, since the issue would
publish the finding. [`docs/review-rubric.md`](review-rubric.md) (*Filing an exception instead
of a fix*) says when to file one.

An exception never expires. Past its `review_by` date, `review_rules.py due`
lists it and it stays in effect, in every file these commands write, until a
pull request changes or removes it. Run `aws-security` again after filing one,
and merge the new `filtering.md` to the project's main branch.

## When their findings come back

The [`respond-to-review`](../skills/respond-to-review/SKILL.md) skill judges each finding on your pull request
before anything changes, so not every correct finding becomes a fix. The
triage below covers an outside review agent's findings; a person's comment
is judged as before, with its verdict and no severity. It works in this
order:

1. **The verdict.** `Valid`, `Partly valid`, `Not valid` or `Question`, with
   its evidence. Only a `Valid` finding goes on to the rest. The others keep
   their actions whatever the severity.
2. **`Ask`.** A finding the skill can't place with confidence is left for
   you, with the question it needs answered. This comes before every other
   rule.
3. **`Valid, not worth it`.** A medium or low finding that is correct but
   whose fix costs more than the risk it removes gets a reply with the
   reason, never a code change. A critical or high finding is never this:
   the skill marks it `Ask` instead.
4. **The threshold.** A `Valid` finding at or above it is proposed as a fix.
   One below it gets a reply naming its severity and saying it's accepted as
   is.

Set the threshold per project as `review_severity_threshold` under
`workspace:` in the project's `.studio-project.yaml`, to `critical`, `high`,
`medium` or `low`. With no file or no key it's `medium`: critical, high and
medium findings get fixed, low ones pass. Any other value counts as `medium`,
and the skill says so under its table.

The DevOps agent gives no severity you can use, so the skill assigns one to
each of its findings and puts the reason in the Evidence column. It does the
same for any finding that states no severity, or one outside those four. A
finding you defer is filed as an exception, as above. That quiets the
Security Agent once the new `filtering.md` is on the main branch. When the
finding belongs to a single project, the rule gets a `projects` list naming
it, so the other projects' clones don't ignore it too. The DevOps agent
doesn't read `ignore` rules, so it may raise the finding again.

On the loop's own pull requests, the loop applies the same rules itself once
the factory's `loop.json` lists the agents' logins in `outside_review_logins`,
each with `[bot]` on the end as the API gives it.
When no round is working, it triages each new line comment from those logins,
using the threshold on the base branch. A finding to fix goes to the next
round's plan once you put the issue back on the loop. A finding it accepts as
it is gets one reply in its thread, naming the severity and the reason.
Everything else is listed on the pull request for you, and auto-merge waits
while any thread those agents started is unresolved, unless the loop accepted
it. The loop never resolves a thread. If the
repository requires conversation resolution before merging, you resolve the
threads the loop replied to as well, or the merge stays blocked.
[`HOW-IT-WORKS.md`](../HOW-IT-WORKS.md) (*Answering a review yourself*) has the
detail.

## The triggers we recommend

You set these on the Security Agent's side, per repository. They're yours to
set; the factory can't. What AWS's guide says:

- **Ready for review only.** By default the agent reviews a pull request when
  it's marked ready for review, and skips drafts. A trigger group with no
  events reviews on open, on update and on ready, drafts included, which uses
  more of your quota. The guide doesn't say whether a pull request already
  ready is reviewed again on a later push.
- **A `skip-review` exclude label.** A Labels condition set to exclude matches
  stops reviews while that label is on the pull request. The loop puts
  `skip-review` on a pull request while it's still working on it and takes it
  off before its last push (`review_hold_label` in `loop.json`), so the agent
  reviews the finished change. Labels conditions work on GitHub and GitLab, not
  on Bitbucket Cloud or Azure DevOps.
- **A review started by a comment ignores the filters.** A review you start by
  commenting on the pull request skips the trigger filters and reviews every
  change in it, so the exclude label doesn't stop it.

## Review the branch before the pull request opens

The AWS agents review a pull request once it's open. Run the
[`review-pr`](../skills/review-pr/SKILL.md) skill on the branch before that: ask the agent to review
the branch, and it reads `git diff <base>...<branch>` against the branch it
merges into. Where the factory it runs from has a
[`review-rules.json`](../review-rules.json), the skill checks the diff against every `look-for` rule in it, the same rules `aws-pack` sends to the Security Agent
(the `api-*` ones at the project's `security_level`, as
[`steering/api-security.md`](../steering/api-security.md) sets them: removing a feature's routes above `off`,
the rest at `enforced` or `hardened`), and against three kinds of operations change: a migration with no way back, a
deploy or config change that can't be rolled back, and an alarm or health
check removed. Problems get fixed while the code is being written, so by the
time the pull request opens the AWS agents should rarely have anything to add.

[`examples/ci/evals-planted/`](../examples/ci/evals-planted/) is how you check that the skill catches
them. It holds a made-up branch for each `look-for` rule and each of those
three kinds, each with one problem planted, and a clean branch. Run it after
changing the skill or the rules:

```bash
python3 scripts/eval_agents.py examples/ci/evals-planted
```

Each case is named for its rule or kind, so a failing case says which one the
skill missed. Each run starts real sessions and spends model tokens, so a
person runs it. [`examples/ci/README.md`](../examples/ci/README.md) has the rest.

## What stays with Claude

These have no AWS equivalent, and the AWS agents run without them:

- [`.claude/hooks/guard.py`](../.claude/hooks/guard.py), which refuses credential files and asks before a
  connector changes anything
- the deny list in [`.claude/settings.json`](../.claude/settings.json)
- the gates, in [`gates/`](../gates/), the pre-commit hook and CI
- the review-pr skill's steps that draft a change and ask before making it

## Keeping them in step in CI

[`examples/ci/aws-review-drift.yml`](../examples/ci/aws-review-drift.yml) runs both `--check` commands on each pull
request in a product repo, and skips with a notice where the repo has no
`.awssecurityagent/` folder. Its second job applies the pack with your own AWS
credentials. It's switched off until you configure it, and it never runs from
this repo.
