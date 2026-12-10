# Enterprise Service Level Agreement (SLA) & Refund Credit Policy

**Document ID:** POL-SLA-2026-01  
**Effective Date:** January 1, 2026  
**Owner:** Enterprise Reliability & Finance Operations  
**Category:** sla_policy

---

## 1. Monthly Uptime Guarantees by Subscription Tier

| Subscription Tier | Plan Name | Monthly Uptime SLA | Support Response Target |
| :--- | :--- | :--- | :--- |
| **Tier-1** | Enterprise Platinum / Enterprise Core | **99.99%** (max 4.32 min downtime/month) | 15 minutes (24/7 Pager) |
| **Tier-2** | Enterprise Core / Growth Pro | **99.90%** (max 43.2 min downtime/month) | 1 hour (Business & On-Call) |
| **Tier-3** | Starter Standard | **99.00%** (max 7.2 hours downtime/month) | 24 hours (Email Queue) |

---

## 2. SLA Refund Credit Schedule for Tier-1 Service Outages

When a verified **Severity-1 (`sev-1`)** service outage causes monthly uptime to fall below the contractual SLA guarantee, eligible Tier-1 customers receive service credits applied to their next monthly invoice:

* **Outage duration > 15 minutes and <= 45 minutes:** **5%** credit of monthly subscription fee.
* **Outage duration > 45 minutes and <= 90 minutes:** **10%** credit of monthly subscription fee.
* **Outage duration > 90 minutes:** **25%** credit of monthly subscription fee (maximum single-incident cap).

For **Tier-2** subscriptions, `sev-1` or `sev-2` outages exceeding 45 minutes qualify for a **10%** monthly fee credit, provided uptime falls below `99.90%`. Tier-3 subscriptions do not include monetary SLA credits.

---

## 3. Mandatory Billing Standing & Overdue Balance Eligibility Rule

To prevent abuse and enforce standard accounts-receivable governance, **SLA refund credits are strictly gated on account billing standing**:

1. **Good-Standing Requirement:** A customer is **NOT eligible** to receive or apply an SLA refund credit if the customer currently has an **overdue invoice balance exceeding $10,000 USD** or any invoice more than **30 days past due**.
2. **Credit Hold Procedure:** If a customer with a qualifying `sev-1` outage has an overdue balance greater than `$10,000 USD`, their SLA credit request is placed on **Credit Hold (`INELIGIBLE_PENDING_SETTLEMENT`)**.
3. **Cure & Release:** Once the overdue balance is paid in full, the account manager may release the held SLA credit within 5 business days of payment verification, provided the claim was submitted within 30 days of the incident.

---

## 4. Claim Submission Window

Customers must open a formal SLA credit request via their assigned Account Manager or `billing-sla@enterprise.example.com` within **30 calendar days** of the incident resolution timestamp.
