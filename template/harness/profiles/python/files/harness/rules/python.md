---
name: python
applies_to: ["**/*.py", "pyproject.toml"]
---

# Python rules

Formatting and lint style are enforced by ruff and are not repeated here.

- **R-PY-001** Public functions and methods MUST have complete type annotations; code MUST pass mypy in strict mode. _(owner: maintainers; source: harness/README.md, Deterministic gates)_
- **R-PY-002** Code MUST NOT hard-code connection strings, hostnames, credentials or tokens. Configuration comes from environment variables read in one settings module. _(owner: maintainers; source: harness/README.md, Secure coding defaults)_
- **R-PY-003** Application code MUST log through the `logging` module and MUST NOT use `print` (enforced by ruff rule T201). _(owner: maintainers; source: harness/README.md, Secure coding defaults)_
- **R-PY-004** Code MUST NOT use a bare `except` or catch an exception without re-raising, logging or handling it explicitly. _(owner: maintainers; source: harness/README.md, Rule-writing conventions)_
- **R-PY-005** Database access MUST use parameterised queries. SQL MUST NOT be built from f-strings, `%` formatting or concatenation of input values. _(owner: maintainers; source: harness/README.md, Secure coding defaults)_
- **R-PY-006** Dependencies are managed with uv. The agent MUST NOT run `uv add` or edit dependency lists without the human's approval (R-CORE-007). _(owner: maintainers; source: harness/README.md, Hard stops)_
- **R-PY-007** A test that proves an acceptance criterion MUST use `@pytest.mark.ac("FEAT-012-AC03")`; integration tests MUST use `@pytest.mark.integration` (R-TEST-001, R-TEST-005). _(owner: maintainers; source: harness/README.md, Traceability)_
