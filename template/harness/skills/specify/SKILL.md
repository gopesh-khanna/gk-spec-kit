---
name: specify
description: Drafts a feature spec with testable acceptance criteria from the governing documents, asking mandatory questions first. Use when starting any T1 or T2 change, or when an approved spec needs amending.
---

# Write a spec

The spec is the contract the build is judged against. The human approves it at gate G1; you never do (R-CORE-003).

## Steps

1. **Read the sources.** Identify the L0 documents (PRD, architecture, standards, ADRs) that govern this change and read the relevant sections. Record which ones in `l0_sources` and the date in `l0_read_on`.
2. **Ask before drafting (R-CORE-002).** List what is unclear and ask the human. Cover at least:
   - who or what triggers the behaviour, and who sees the result
   - the data touched and its classification
   - expected behaviour on success, on failure and at the edges
   - what is explicitly out of scope
   - volumes, performance or timing expectations
   - dependencies on other systems or teams

   Put each question as multiple choice: two to four options, your recommended option marked, and one line on why the choice matters. Always allow an "other" answer. Wait for answers. Do not fill gaps with assumptions.

   At T2, record every question and answer in the spec's Clarifications table, with who answered. At T1 the table is optional; delete it if unused.
3. **Set the tier** using the triggers in `__rules_file__`. When unsure, take the higher tier and say why.
4. **Scaffold:** `uv run python harness/scripts/new.py spec "<title>"`. This creates `specs/<id>/spec.md` with the next feature ID.
5. **Draft the spec.** Write each acceptance criterion as Given, when, then, with an observable result and its ID (`<id>-AC01`). One behaviour per criterion. T1 specs fit on one page; T2 specs fit on three.
6. **Check your draft** before presenting it:
   - every criterion can be proved by a test
   - no criterion contradicts another or the L0 sources
   - In scope and Out of scope leave no gap a builder could argue about
   - Data and security names the R-DATA rules that apply
   - Open questions is empty, or each remaining question is put to the human
7. **Present the spec** to the human with its tier and any open questions. Leave `status: Draft`.

## Amending an approved spec

When the build or the test author shows the spec is wrong, stop work, draft the change, and present it. The human re-approves before work resumes (R-CORE-004).
