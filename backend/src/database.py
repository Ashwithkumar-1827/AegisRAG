"""Async PostgreSQL connection pool (via PgBouncer) and sqlglot AST guardrails."""

from __future__ import annotations

import asyncio
import datetime
import decimal
import re
import uuid
from typing import Any

import asyncpg
import sqlglot
from sqlglot import exp

from config.settings import get_settings


class SQLSecurityError(ValueError):
    """Raised when generated SQL violates Zero-Trust AST security rules."""


FORBIDDEN_SCHEMAS: frozenset[str] = frozenset(
    {
        "pg_catalog",
        "information_schema",
        "pg_toast",
        "pg_temp",
    }
)

FORBIDDEN_FUNCTIONS: frozenset[str] = frozenset(
    {
        "pg_sleep",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "lo_import",
        "lo_export",
        "dblink",
        "dblink_exec",
        "dblink_connect",
        "query_to_xml",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "set_config",
    }
)

# Build forbidden AST node types safely across sqlglot minor versions.
_FORBIDDEN_EXPR_NAMES = (
    "Insert",
    "Update",
    "Delete",
    "Drop",
    "Create",
    "Alter",
    "Command",
    "Into",
    "TruncateTable",
    "Copy",
    "Merge",
    "Grant",
    "Revoke",
)
FORBIDDEN_EXPRESSIONS: tuple[type[exp.Expression], ...] = tuple(
    cls for name in _FORBIDDEN_EXPR_NAMES if (cls := getattr(exp, name, None)) is not None
)

_CODE_FENCE_RE = re.compile(r"^```(?:sql)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def _strip_markdown_fences(raw_sql: str) -> str:
    """Remove optional ```sql ... ``` wrappers returned by LLMs."""
    return _CODE_FENCE_RE.sub("", raw_sql).strip()


def validate_and_sanitize_sql(raw_sql: str, max_rows: int = 100) -> str:
    """Parse SQL with sqlglot, enforce SELECT-only AST rules, and cap row limit.

    Security invariants enforced:
      1. Single statement only (blocks stacked queries like `SELECT 1; DROP TABLE ...`).
      2. Root AST node must be `exp.Select` (blocks DDL/DML).
      3. No nested DML/DDL/Command/Into nodes anywhere in AST (blocks writable CTEs).
      4. No references to `pg_catalog`, `information_schema`, or `pg_*` tables.
      5. No dangerous server-side functions (`pg_sleep`, `pg_read_file`, `dblink`, etc.).
      6. Injects or caps `LIMIT <= max_rows`.
    """
    cleaned = _strip_markdown_fences(raw_sql)
    if not cleaned:
        raise SQLSecurityError("Empty SQL query rejected.")

    try:
        parsed = sqlglot.parse(cleaned, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SQLSecurityError(f"SQL syntax failed AST parsing: {exc}") from exc

    statements = [stmt for stmt in parsed if stmt is not None]
    if len(statements) != 1:
        raise SQLSecurityError(
            f"Expected exactly 1 SQL statement, got {len(statements)} (stacked queries blocked)."
        )

    stmt = statements[0]
    if not isinstance(stmt, exp.Select):
        raise SQLSecurityError(
            f"Only SELECT statements are permitted; blocked root node '{type(stmt).__name__}'."
        )

    for node in stmt.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise SQLSecurityError(
                f"Forbidden SQL operation detected in AST: '{type(node).__name__}'."
            )

        if isinstance(node, exp.Table):
            schema = (node.db or "").lower()
            catalog = (node.catalog or "").lower()
            table_name = (node.name or "").lower()
            if schema in FORBIDDEN_SCHEMAS or catalog in FORBIDDEN_SCHEMAS:
                raise SQLSecurityError(
                    f"Access to system schema '{schema or catalog}' is blocked."
                )
            if table_name.startswith("pg_"):
                raise SQLSecurityError(
                    f"Access to PostgreSQL internal table '{table_name}' is blocked."
                )

        if isinstance(node, exp.Anonymous):
            func_name = (node.name or "").lower()
            if func_name in FORBIDDEN_FUNCTIONS:
                raise SQLSecurityError(f"Forbidden SQL function '{func_name}' is blocked.")
        elif isinstance(node, exp.Func):
            func_name = node.sql_name().lower()
            if func_name in FORBIDDEN_FUNCTIONS:
                raise SQLSecurityError(f"Forbidden SQL function '{func_name}' is blocked.")

    # Enforce row cap via AST manipulation on the outer SELECT.
    limit_node = stmt.args.get("limit")
    if limit_node is None:
        stmt = stmt.limit(max_rows)
    else:
        limit_expr = limit_node.expression
        if isinstance(limit_expr, exp.Literal) and limit_expr.is_int:
            limit_val = int(limit_expr.this)
            if limit_val <= 0 or limit_val > max_rows:
                stmt = stmt.limit(max_rows)
        else:
            stmt = stmt.limit(max_rows)

    return stmt.sql(dialect="postgres")


def _to_json_safe(value: Any) -> Any:
    """Convert asyncpg column values (Decimal, datetime, UUID) to JSON-safe primitives."""
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


class DatabaseManager:
    """Manages an asyncpg pool routed through PgBouncer in transaction mode."""

    def __init__(self) -> None:
        self._pool: asyncpg.Pool | None = None
        self._pool_loop: asyncio.AbstractEventLoop | None = None

    async def init_pool(self) -> None:
        """Initialize asyncpg pool with statement_cache_size=0 for PgBouncer compatibility."""
        loop = asyncio.get_running_loop()
        if self._pool is not None and self._pool_loop is loop:
            return
        if self._pool is not None and self._pool_loop is not loop:
            self._pool = None
        settings = get_settings()
        self._pool = await asyncpg.create_pool(
            dsn=settings.readonly_dsn,
            min_size=5,
            max_size=20,
            statement_cache_size=0,  # Required when PgBouncer runs in transaction pooling mode
            command_timeout=max(5.0, settings.sql_statement_timeout_ms / 1000.0 + 1.0),
        )
        self._pool_loop = loop

    async def close_pool(self) -> None:
        """Gracefully drain and close the asyncpg pool."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            self._pool_loop = None

    async def health_check(self) -> bool:
        """Verify PgBouncer + PostgreSQL connectivity with a lightweight SELECT 1."""
        try:
            await self.init_pool()
            assert self._pool is not None
            async with self._pool.acquire() as conn:
                result = await conn.fetchval("SELECT 1")
                return result == 1
        except Exception:
            return False

    async def execute_readonly_query(self, raw_sql: str) -> dict[str, Any]:
        """Validate SQL via AST, enforce statement_timeout, and execute read-only query."""
        settings = get_settings()
        validated_sql = validate_and_sanitize_sql(raw_sql, max_rows=settings.sql_max_rows)

        await self.init_pool()
        assert self._pool is not None

        async with self._pool.acquire() as conn:
            async with conn.transaction(readonly=True):
                await conn.execute(
                    f"SET LOCAL statement_timeout = '{settings.sql_statement_timeout_ms}ms'"
                )
                records = await conn.fetch(validated_sql)

        if not records:
            return {
                "validated_sql": validated_sql,
                "columns": [],
                "rows": [],
                "row_count": 0,
            }

        columns = list(records[0].keys())
        rows = [{col: _to_json_safe(rec[col]) for col in columns} for rec in records]
        return {
            "validated_sql": validated_sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
        }


db_manager = DatabaseManager()

DATABASE_SCHEMA_PROMPT = """PostgreSQL Schema (Read-Only):
1. customers(id, name, segment ['enterprise'|'growth'|'starter'], industry, account_manager, billing_email, created_at)
2. subscriptions(id, customer_id -> customers.id, plan_name, tier ['tier-1'|'tier-2'|'tier-3'], monthly_fee_usd, sla_uptime_pct, status ['active'|'past_due'|'suspended'|'cancelled'], started_at, renews_at)
3. invoices(id, customer_id -> customers.id, invoice_number, amount_usd, status ['paid'|'overdue'|'pending'|'disputed'], due_date, paid_at, created_at)
4. sla_incidents(id, customer_id -> customers.id, severity ['sev-1'|'sev-2'|'sev-3'], service_name, downtime_minutes, occurred_at, resolved_at, root_cause)
"""
