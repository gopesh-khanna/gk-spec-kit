---
name: data-handling
applies_to: ["src/**", "migrations/**", "tests/**"]
---

# Data-handling rules

The reviewer applies this file as its checklist for every T2 change that touches data.

- **R-DATA-001** Code MUST NOT log, print, return in errors or write to evidence any customer data values. Logs carry record identifiers, counts and outcomes only. _(owner: maintainers; source: harness/README.md, Data handling defaults)_
- **R-DATA-002** Customer data, masked or not, MUST NOT be committed to the repository, including as test fixtures or samples. _(owner: maintainers; source: harness/README.md, Data handling defaults)_
- **R-DATA-003** Connections to masked datasets MUST use credentials supplied by the environment and scoped to read the masked data only. _(owner: maintainers; source: harness/README.md, Data boundary)_
- **R-DATA-004** Secrets MUST NOT appear in code, configuration files, commit messages or evidence. _(owner: maintainers; source: harness/README.md, Secure coding defaults)_
- **R-DATA-005** Transformations of customer data MUST be covered by tests that assert row counts and totals are preserved or changed as the spec states. _(owner: maintainers; source: harness/README.md, Risk tiers)_
