---
id: ADR-0001
title: Govern AI-assisted delivery with a spec-driven harness
status: Proposed
date: __date__
deciders: maintainers
supersedes:
related_specs: []
---

# ADR-0001: Govern AI-assisted delivery with a spec-driven harness

## Context

This repository is built with AI coding agents. Without a governance layer, agents can write code outside the team's rules and leave no evidence of oversight. The controls must add little overhead to low-risk work.

## Options considered

| Option | Benefits | Costs and risks |
| --- | --- | --- |
| Prompt agents directly | No set-up | No traceability, inconsistent output, no evidence |
| A workflow-only spec framework | Structured specs and plans | No deterministic gates, permissions or risk tiers |
| This harness | Spec-driven lifecycle, risk tiers, deterministic gates, hooks, isolated review, evidence | Harness must be maintained and recalibrated when models or agent tools change |

## Decision

Govern delivery with the harness in `harness/`, with `__rules_file__` as the single source of agent rules.

## Rationale

It combines spec-driven delivery with controls that map to maker-checker, least privilege and process adherence, and it scales process to the risk of each change.

## Consequences

Every T1 and T2 change needs an approved spec. Harness files change only through a human-approved pull request. Rules, gates and scenarios need checking after model or agent-tool upgrades.

## Revisit when

A control adds time without catching defects, or the organisation's delivery process requires a different evidence format.
