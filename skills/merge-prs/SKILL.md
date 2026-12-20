---
name: merge-prs
description: Merge several open GitHub pull requests one after another, keeping each branch up to date and waiting for its checks. Use when the user asks to merge a batch of PRs, clear a backlog of bot or dependency bumps, or merge PRs "one by one".
---

# Merge PRs

Merge a batch of pull requests as a **train**: one at a time, in a set order, stopping at the first that cannot merge. [`scripts/merge-prs`](scripts/merge-prs) does the mechanics through `gh`; you choose what goes in and report what came out. It works on GitHub only and leaves the local checkout alone.

A project can have its own skill for this, with its own risk rules or deploy steps. Follow that one, and use this script for its merges where it fits.

## Steps

1. **List the candidates.** Take the numbers the user gave, or find them: `gh pr list --state open --json number,title,author,headRefName` with the filter the request names.
   Done when every number is one the request covers.

2. **Plan.** Run `scripts/merge-prs plan <number>...`. It changes nothing, and prints `READY` or `CANNOT` with the reason per pull request, then a `RUN` line that pins each head commit.
   Read the body and the changed files of each one: a bump's release notes, a migration, a breaking change. Put a pull request that another depends on first.
   Done when each has a verdict and the order has a reason, or is the number order because nothing depends on anything.

3. **Get the approval.** A merge is the user's to approve, for a list they can see. Show the order, one line of risk for each, the `CANNOT` ones with their reasons, and the method. Ask, unless the request already named these pull requests for merging and the plan turned up nothing they would want to know first.
   - **Method:** the one the project's instructions name, else the only one the repository allows (`gh repo view --json squashMergeAllowed,rebaseMergeAllowed,mergeCommitAllowed`), else ask.
   - **`--approve`** submits a review in the user's name. Pass it only when they said so. GitHub refuses it on their own pull requests.

4. **Run the train.** `scripts/merge-prs run --method <method> <the pins of the RUN line, in order>`.
   Each pull request can wait for a full CI run, so start it in the background or in a pane, and read its output until the last line is `ALL MERGED <n>` or `MERGED <n> OF <m> LEFT …`.

5. **On `STOP`, look before anything else.** The line gives the reason, and the ones merged before it stay merged.
   - *Failed check:* read its log. A failure that appears only after the update comes from what merged before it. Report it; a fix is a new commit, which the user reviews.
   - *Head is not the reviewed one:* somebody pushed. Plan again and show what changed.
   - *Conflict, draft, requested changes, branch rule:* the user's, or the author's.

   To go on without it, plan the rest again: their heads and checks may have moved. Skipping one is the user's decision.

6. **Report** what merged, what stopped and why, what is left. Check the base branch's own CI after the last merge (`gh run list --branch <base>`): each pull request was green, and their sum still has to be.

## Limits

- The script updates a branch when GitHub calls it behind, which it does only where a branch rule requires up-to-date branches. Elsewhere each pull request merges on the checks it already has, and the CI of the base branch is the first to test them together.
- All pull requests of one run share a base branch. For stacked ones, run the lowest, then retarget the next.
- It waits 45 minutes per pull request; `--timeout <minutes>` changes that.

## With foreman-workers

The run goes to a worker as a literal brief with one command, after the operator has approved the exact list of pins: that list is the confirmation of each merge. The plan, the reading and the report stay with the foreman.
