# merge-prs

Merges a batch of open GitHub pull requests as a train: one at a time, in a
set order, stopping at the first that cannot merge.

## How a run goes

1. **Plan.** The agent lists the candidates, reads each one, and runs a
   read-only check that says which are ready and why the others are not.
2. **Approval.** You see the order, the risk of each, and the merge method.
   Nothing merges before you agree to that list.
3. **Run.** For each pull request the script updates the branch when GitHub
   calls it behind, waits for the checks, merges, and confirms.
4. **Report.** What merged, what stopped and why, what is left, and the state
   of the base branch's own CI.

## What keeps it safe

- **Pinned commits:** every pull request is named with the head commit that was
  reviewed. When somebody pushes to one, it is not merged.
- **All checked first:** one moved head, draft, conflict, or different base
  branch in the list, and none is merged.
- **Any failed check stops the train,** including one that is not required.
- **Reviews only when asked:** it submits an approval in your name only when
  you said so.

## Requirements

`python3` and an authenticated `gh`. It works on GitHub only and leaves the
local checkout alone.

```sh
skills/merge-prs/scripts/merge-prs plan 12 14 15
skills/merge-prs/scripts/merge-prs run --method squash 12:<head-sha> 14:<head-sha>
```

## Limits

GitHub calls a branch behind only where a rule requires up-to-date branches.
Elsewhere each pull request merges on the checks it already has, so the base
branch's CI is the first to test them together.
