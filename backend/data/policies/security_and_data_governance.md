# Zero-Trust Data Governance & Analytical AI Security Policy

**Document ID:** POL-SEC-2026-02  
**Effective Date:** February 1, 2026  
**Owner:** Information Security & Platform Engineering  
**Category:** security_policy

---

## 1. Read-Only Analytical Isolation (CQRS)

All AI-assisted analytical agents querying relational customer and invoice data must adhere to strict Command Query Responsibility Segregation (CQRS):

* Agent database connections authenticate exclusively via the **`readonly_agent`** PostgreSQL role routed through **PgBouncer** in `transaction` pooling mode.
* Write operations (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `COPY`) are prohibited both at the **AST validation layer (`sqlglot`)** and at the **PostgreSQL RBAC layer**.

---

## 2. Query Resource Governance & Injection Defense

1. **Single-Statement AST Enforcement:** Stacked queries and writable Common Table Expressions (CTEs) are rejected before database execution.
2. **System Catalog Protection:** Queries referencing `pg_catalog`, `information_schema`, or `pg_*` internal tables are blocked to prevent schema reconnaissance.
3. **Execution Caps:** Every analytical query runs inside a read-only transaction with a **5,000ms `statement_timeout`** and a hard **`LIMIT 100`** row cap.

---

## 3. Caching & Data Retention

* **Exact & Semantic Query Cache:** Cached responses expire after **1 hour (3,600 seconds)** to ensure financial balances and invoice statuses remain fresh.
* **Audit Observability:** Every AI query emits full execution telemetry (route confidence, validated SQL AST, retrieved policy chunks, and stage latencies) for compliance auditing.
