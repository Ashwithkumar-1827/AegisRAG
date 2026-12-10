# Enterprise Billing, Invoicing & Overdue Escalation Policy

**Document ID:** POL-FIN-2026-04  
**Effective Date:** January 15, 2026  
**Owner:** Revenue Operations & Accounts Receivable  
**Category:** billing_policy

---

## 1. Standard Payment Terms

* **Enterprise Segment:** Net 30 calendar days from invoice `created_at` date, payable via ACH, Fedwire, or corporate invoice portal.
* **Growth Segment:** Net 15 calendar days via ACH or credit card on file.
* **Starter Segment:** Prepaid monthly billing via credit card.

---

## 2. Overdue Invoice Thresholds & Escalation Workflow

Invoices remaining unpaid past their `due_date` transition automatically to status `overdue`:

1. **Tier A Alert ($1,000 – $10,000 Overdue):** Automated reminder sent to the customer `billing_email` at +3, +7, and +14 days past due.
2. **Tier B Executive Escalation (> $10,000 Overdue):**
   * Any Enterprise or Growth account carrying an overdue invoice exceeding **$10,000 USD** is flagged for mandatory **Account Manager intervention** within 48 hours.
   * All **SLA credit payouts, contract expansions, and promotional discounts are frozen** until the overdue balance is cleared.
3. **Suspension Threshold (> 45 Days Past Due):** Subscriptions marked `past_due` for more than 45 days are subject to API rate throttling and eventual `suspended` status.

---

## 3. Disputed Invoices

If a customer formally opens a billing dispute before the `due_date`, the invoice status is updated to `disputed`. Disputed amounts are excluded from automated suspension workflows during the 15-day finance audit window, though undisputed overdue balances remain due on schedule.
