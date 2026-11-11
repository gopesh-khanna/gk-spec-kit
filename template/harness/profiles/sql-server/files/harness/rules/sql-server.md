---
name: sql-server
applies_to: ["**/*.sql", "migrations/**"]
---

# SQL Server rules

Style is enforced by sqlfluff with the T-SQL dialect and is not repeated here.

- **R-SQL-001** Every object reference MUST be schema-qualified (`dbo.Account`, not `Account`). _(owner: maintainers; source: harness/README.md, Database defaults)_
- **R-SQL-002** Production code MUST NOT use `SELECT *`. INSERT statements MUST list their target columns. _(owner: maintainers; source: harness/README.md, Database defaults)_
- **R-SQL-003** Schema changes MUST be made only through versioned scripts in `migrations/`, named `NNNN_description.up.sql`, each with a matching `NNNN_description.down.sql` rollback script. Any schema change is T2 and a hard stop (R-CORE-007). _(owner: maintainers; source: harness/README.md, Risk tiers)_
- **R-SQL-004** Migration scripts SHOULD be idempotent, guarding with `IF NOT EXISTS` or equivalent checks. _(owner: maintainers; source: harness/README.md, Database defaults)_
- **R-SQL-005** Multi-statement data changes MUST run in an explicit transaction with `SET XACT_ABORT ON`. _(owner: maintainers; source: harness/README.md, Database defaults)_
- **R-SQL-006** Dynamic SQL MUST run through `sp_executesql` with parameters, never by concatenating values into the statement. _(owner: maintainers; source: harness/README.md, Secure coding defaults)_
- **R-SQL-007** Set-based operations SHOULD be used in place of cursors and row-by-row loops. _(owner: maintainers; source: harness/README.md, Database defaults)_
