---
name: record-decision
description: Drafts an architecture decision record when planning or building reaches an architecturally significant decision, then stops for the human's approval. Use when a decision meets any ADR trigger, at any tier.
---

# Record a decision

ADRs keep the reasoning behind the design after the session that made it has gone. Draft one only when a trigger applies, so the log holds real decisions.

## Triggers

A decision needs an ADR when it:

- adds a dependency, service or data store
- introduces a new pattern, layer or integration approach
- departs from the L0 architecture
- sets a security or data-handling approach
- would be costly to reverse

First check `docs/adr/` for an accepted ADR that already covers the decision. If one does, follow it and cite it in the plan.

## Steps

1. Scaffold: `uv run python harness/scripts/new.py adr "<decision title>"`.
2. Fill every section. Options considered lists at least two real options, including the one rejected.
3. Write the Decision as one sentence and keep the record to one page.
4. Link the ADR from the plan's Decisions table and add the feature ID to `related_specs`.
5. Leave `status: Proposed`, present the ADR to the human and stop work that depends on it (R-CORE-007).

## Superseding

To change an accepted decision, draft a new ADR with `supersedes` set. The human marks the old one `Superseded` when approving the new one.
