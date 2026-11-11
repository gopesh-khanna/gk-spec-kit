---
name: testing
applies_to: ["tests/**", "harness/tests/**"]
---

# Testing rules

Stack profiles add the test conventions for their language.

- **R-TEST-001** A test that proves an acceptance criterion MUST carry its ID, either as a test marker the profile defines or as a comment line in the test file: `# ac: FEAT-012-AC03`, `// ac: FEAT-012-AC03` or `-- ac: FEAT-012-AC03`. _(owner: maintainers; source: harness/README.md, Traceability)_
- **R-TEST-002** Tests MUST be deterministic: no network calls, fixed random seeds, and no dependence on the current date or time unless it is injected. _(owner: maintainers; source: harness/README.md, Deterministic gates)_
- **R-TEST-003** Test data MUST be synthetic and generated in the test or its fixtures (see R-DATA-002). _(owner: maintainers; source: harness/README.md, Data boundary)_
- **R-TEST-004** The agent MUST NOT delete, skip or weaken a test to make the gates pass. Changing a test that proves an approved acceptance criterion needs the human's approval. _(owner: maintainers; source: harness/README.md, Deterministic gates)_
- **R-TEST-005** Tests that need an external service such as a database MUST be marked as integration tests and run against a disposable local instance. _(owner: maintainers; source: harness/README.md, Data boundary)_
- **R-TEST-006** In a brownfield area, behaviour MUST be pinned by characterisation tests before it is changed. _(owner: maintainers; source: harness/README.md, Brownfield adoption)_
