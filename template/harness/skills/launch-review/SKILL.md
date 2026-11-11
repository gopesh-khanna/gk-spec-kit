---
name: launch-review
description: Sends a completed feature branch to the reviewer agent, records the review as evidence, loops fixes for up to two rounds, and prepares the pull request. Use once every task in the plan has passed verify.
---

# Request review

## Preconditions

Every task in the plan is committed and the latest `verify` run passed.

## Steps

1. **Assemble the review package:** the feature ID and tier, the diff against `main`, the approved spec and plan, and the accepted ADRs the plan references.
2. **Send it to the `reviewer` agent.** At T2, when the change touches data, tell the reviewer to apply `harness/rules/data-handling.md` as a checklist.
3. **Save the record** the reviewer returns, unchanged, as `specs/<id>/evidence/review-<round>.md`.
4. **Result pass:** go to step 6.
5. **Result fail:**
   - Round 1: fix each blocker and major finding, run `verify`, commit, and start round 2.
   - Round 2: stop. Escalate to the human with the open findings and what you changed in round 1 (R-CORE-010).

   A finding you believe is wrong is escalated to the human, never silently ignored.
6. **Prepare the pull request.** Its description contains:
   - the feature ID, title and tier
   - a link to the spec and plan
   - the AC IDs delivered
   - links to the latest gate evidence and the review records
   - any minor findings left open, for the human to accept or reject

The human merges the pull request at gate G3. Where the team has a second member, T2 changes also need their approval.
