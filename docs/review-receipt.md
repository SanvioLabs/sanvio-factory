# Did this commit go through the factory's review?

Finding problems before a pull request opens only works when the review ran.
This shows it to whoever merges. When someone runs the review-pr skill on a
branch and it finishes, they can leave a receipt on the commit it read. A check
on the pull request then says whether the head commit has one.

Two files make it up. [`skills/review-pr/review_receipt.py`](../skills/review-pr/review_receipt.py) posts a receipt and looks for one.
[`examples/ci/review-receipt.yml`](../examples/ci/review-receipt.yml) runs the look on each pull request.

```mermaid
flowchart LR
  R["review-pr reads the branch"] --> F{"Finished, and read every changed file?"}
  F -- yes --> P["A person says yes to posting it"]
  P --> S["Receipt: a commit status on that commit"]
  F -- no --> N["No receipt"]
  S --> C["CI looks at the pull request's head commit"]
  N --> C
  C --> K["review receipt: passed, or neutral"]
```

*The review reads the branch. If it finished and read every changed file, and a
person says yes, a receipt goes on that commit. CI looks at the pull request's
head commit and posts a check that passes with a receipt and is neutral without
one.*

## What the check says

| The head commit has | Check | What it says |
|---|---|---|
| A receipt | Passed | `review-pr finished on this commit`, the verdict, and the login that posted it |
| No receipt, or only one on an earlier commit | Neutral | `No review-pr receipt for this commit` |
| An answer GitHub didn't give | Neutral | `Couldn't check for a review receipt` |

A neutral check doesn't block a merge. With `REVIEW_RECEIPT_REQUIRED` on, the
last two fail instead.

## What a receipt proves, and what it doesn't

A receipt proves that someone who can write to the repo recorded a finished
review of exactly that commit. GitHub keeps their login with it.

It doesn't prove:

- **That the findings were fixed.** A review whose verdict is `changes needed`
  finished, so it gets a receipt too. The check names the verdict: read it.
- **That the review was good.** It says every changed file was read because the
  report says so. Nothing can check that from outside.
- **That the review covered this pull request.** It covered the files changed
  since the commit the check names. The same commit can be in another pull
  request, or be reviewed against the wrong branch, and change far more there.
  Compare the number of files.
- **That nobody faked it.** Editing the pull request's description or a comment
  can't make one. But anyone who can write to the repo can post a commit status
  by hand, and so can a workflow with `statuses: write`. The login says who
  did, which is what you'd ask about. The check is easier to imitate than the
  receipt: a pull request that adds a workflow, a fork's included, can show a
  check of the same name. Step 3 below is what holds that.
- **Anything about a later commit.** A new push has no receipt until it's
  reviewed again.

A pull request the loop opened has no receipt: the loop reviews its own work and
says so on the pull request. Nor does one that only the CI review read, since
[`examples/ci/review-pr.yml`](../examples/ci/review-pr.yml) posts its report as a comment and leaves no receipt.
Both show `No review-pr receipt for this commit`.

## When a review gets no receipt

`issue` refuses, and says why, when:

- `start` didn't run before the review
- the checkout has moved to another commit, or has uncommitted changes
- the repo isn't the one the review started in
- the report names another commit, or doesn't end in a verdict, as when the
  review was interrupted
- the report says it read fewer files than the commit changes
- the commit isn't pushed yet

The skill also leaves no receipt when the repo under review holds this skill and
the change touches it, because that change's own script would be the one posting.

A review of uncommitted changes gets none, because there's no commit to put it
on.

## Set it up in a project

1. Copy [`skills/review-pr/review_receipt.py`](../skills/review-pr/review_receipt.py) to `.github/scripts/review_receipt.py`
   in the project, and [`examples/ci/review-receipt.yml`](../examples/ci/review-receipt.yml) to [`.github/workflows/`](../.github/workflows/).
2. Merge that into the default branch. The workflow runs the script from the base branch, so the pull
   request that adds it isn't checked.
3. Put [`.github/`](../.github/) under `CODEOWNERS` with a required review. GitHub runs the
   pull request's own copy of the workflow, so without that, a pull request can
   change what the check says about it.
4. To make a missing receipt fail the check, set the repository variable
   `REVIEW_RECEIPT_REQUIRED` to `true`. To block the merge too, make
   `review receipt` a required check. Not `look for a review receipt`, the job
   that posts it, which passes whatever it finds.

It needs no secret. Whoever posts a receipt needs `gh` signed in and write
access to the repo.

## Good to know

- **Order doesn't matter.** A receipt posted after the pull request opened runs
  the check again, once the workflow is on the repo's default branch. GitHub
  reads it from there for a receipt, even when your pull requests merge into
  another branch.
- **Receipts from a workflow.** One posted with a workflow's own `GITHUB_TOKEN`
  doesn't run the check again, because GitHub starts no workflow for those. Run
  the check again by hand.
- **Pull requests from forks.** GitHub gives them a read-only token, so the
  check can't be posted from there. The answer is in the run's summary instead.
  When someone who can write to your repo reviews that commit and posts a
  receipt, the check runs again from your default branch.
- **Working in a clone of your own fork.** `start` prints the repo it will post
  to. If that's your fork, first run `gh repo set-default <owner>/<name>` with
  the repo the pull request goes to.
- **Before you turn on `REVIEW_RECEIPT_REQUIRED`.** Every pull request without a
  receipt then has a failing check, the loop's own included. A failing check
  lowers the grade in [`docs/review-rubric.md`](review-rubric.md), and `auto_merge` won't merge past it.
- **Merge queues.** The check doesn't run for one, so don't make it required
  where you use a merge queue.
- **A renamed repo.** Receipts posted under the old name stop counting. Review
  those commits again.
- **Receipts expire.** GitHub deletes commit statuses and checks once they're older
  than the repo's Actions retention setting, 90 days at most on a public repo.
  An old pull request can lose its receipt: review that commit again.
- **github.com only.** Not GitHub Enterprise Server or Azure Repos yet.
- **It hasn't run on GitHub yet.** The tests use a stand-in for GitHub. Try it on
  one pull request before you make it required: open it, see the neutral check,
  post a receipt, and see that one check turn to passed. If a second check
  appears beside the first, GitHub didn't let the workflow change its own check.
  Don't make it required then, because the older answer can keep blocking.
