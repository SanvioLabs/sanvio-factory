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

It proves that someone who can write to the repo recorded a finished review of
exactly that commit. GitHub keeps their login with it.

It doesn't prove:

- **That the findings were fixed.** A review whose verdict is `changes needed`
  finished, so it gets a receipt too. The check names the verdict: read it.
- **That the review was good.** It says every changed file was read because the
  report says so. Nothing can check that from outside.
- **That nobody faked it.** Editing the pull request's description or a comment
  can't make one. But anyone who can write to the repo can post a commit status
  by hand, and so can a workflow with `statuses: write`. The login says who
  did, which is what you'd ask about.
- **Anything about a later commit.** A new push has no receipt until it's
  reviewed again.

A pull request the loop opened has no receipt, since the loop reviews its own
work and says so on the pull request.

## When a review gets no receipt

`issue` refuses, and says why, when:

- `start` didn't run before the review
- the checkout has moved to another commit, or has uncommitted changes
- the repo isn't the one the review started in
- the report names another commit, or doesn't end in a verdict, as when the
  review was interrupted
- the report says it read fewer files than the commit changes
- the commit isn't pushed yet

A review of uncommitted changes gets none, because there's no commit to put it
on.

## Set it up in a project

1. Copy [`skills/review-pr/review_receipt.py`](../skills/review-pr/review_receipt.py) to `.github/scripts/review_receipt.py`
   in the project, and [`examples/ci/review-receipt.yml`](../examples/ci/review-receipt.yml) to [`.github/workflows/`](../.github/workflows/).
2. Merge that. The workflow runs the script from the base branch, so the pull
   request that adds it isn't checked.
3. Put [`.github/`](../.github/) under `CODEOWNERS` with a required review. GitHub runs the
   pull request's own copy of the workflow, so without that, a pull request can
   change what the check says about it.
4. To make a missing receipt fail the check, set the repository variable
   `REVIEW_RECEIPT_REQUIRED` to `true`. To block the merge too, make
   `review receipt` a required check.

It needs no secret. Whoever posts a receipt needs `gh` signed in and write
access to the repo.

## Good to know

- **Order doesn't matter.** A receipt posted after the pull request opened runs
  the check again. One posted by a workflow with its own `GITHUB_TOKEN` doesn't,
  because GitHub starts no workflow for those: run the check again by hand.
- **Forks.** GitHub gives a pull request from a fork a read-only token, so the
  check can't be posted on it. The answer is in the run's summary instead. If
  `review receipt` is a required check, a fork's pull request can't pass it.
- **GitHub only.** Azure Repos has no version of this yet.
