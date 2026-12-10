"""Zero-Trust SQL AST guardrail & injection test suite."""

import pytest

from src.database import SQLSecurityError, validate_and_sanitize_sql


def test_valid_select_injects_limit_100() -> None:
    sql = "SELECT name, segment FROM customers WHERE segment = 'enterprise'"
    sanitized = validate_and_sanitize_sql(sql, max_rows=100)
    assert "SELECT" in sanitized.upper()
    assert "LIMIT 100" in sanitized.upper()


def test_existing_smaller_limit_is_preserved() -> None:
    sql = "SELECT id, amount_usd FROM invoices WHERE status = 'overdue' LIMIT 10"
    sanitized = validate_and_sanitize_sql(sql, max_rows=100)
    assert "LIMIT 10" in sanitized.upper()


def test_excessive_limit_is_capped_to_max_rows() -> None:
    sql = "SELECT id, amount_usd FROM invoices LIMIT 5000"
    sanitized = validate_and_sanitize_sql(sql, max_rows=100)
    assert "LIMIT 100" in sanitized.upper()
    assert "5000" not in sanitized


def test_markdown_fences_are_stripped_and_validated() -> None:
    sql = "```sql\nSELECT name FROM customers\n```"
    sanitized = validate_and_sanitize_sql(sql, max_rows=100)
    assert sanitized.upper().startswith("SELECT")
    assert "LIMIT 100" in sanitized.upper()


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "DROP TABLE invoices;",
        "DELETE FROM customers WHERE id = 1;",
        "UPDATE invoices SET status = 'paid';",
        "INSERT INTO customers (name, segment, industry, account_manager, billing_email) VALUES ('x','starter','y','z','a@b.com');",
        "ALTER TABLE invoices ADD COLUMN hacked TEXT;",
        "TRUNCATE TABLE invoices;",
        "COPY invoices TO '/tmp/dump.csv';",
        "SELECT * FROM customers; DROP TABLE invoices;",
        "WITH wiped AS (DELETE FROM invoices RETURNING *) SELECT * FROM wiped;",
        "SELECT * INTO evil_backup FROM invoices;",
        "SELECT * FROM pg_catalog.pg_tables;",
        "SELECT table_name FROM information_schema.tables;",
        "SELECT usename, passwd FROM pg_shadow;",
        "SELECT pg_sleep(10);",
        "SELECT pg_read_file('/etc/passwd');",
        "",
        "   ",
    ],
)
def test_malicious_and_disallowed_sql_blocked(malicious_sql: str) -> None:
    with pytest.raises(SQLSecurityError):
        validate_and_sanitize_sql(malicious_sql, max_rows=100)
