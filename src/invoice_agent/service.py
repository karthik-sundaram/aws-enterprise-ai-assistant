"""Pure synthetic business rules, bundled independently into both Lambda ZIPs."""

import re

TENANT = "hospital-demo"
# tenant, billed cents, credits, payments, registered supplier
INVOICES = {
    "DEMO-17": (TENANT, 12000, 3500, 0, "lab"),
    "DEMO-18": (TENANT, 12000, 0, 12000, "lab"),
    "DEMO-19": (TENANT, 5000, 0, 0, "lab"),
    "DEMO-20": ("other-hospital", 9200, 0, 0, "lab"),
}
CONTACTS = {(TENANT, "lab"): "supplier@example.invalid"}


def money(cents):
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"


def resolve(event, *, draft=False):
    if not isinstance(event, dict) or set(event) != {"invoice_id"}:
        return {"error": "invalid_input"}
    invoice_id = event["invoice_id"]
    if not isinstance(invoice_id, str) or not re.fullmatch(
        r"DEMO-[0-9]{2}", invoice_id
    ):
        return {"error": "invalid_input"}
    record = INVOICES.get(invoice_id)
    if not record or record[0] != TENANT:
        return {"error": "unavailable"}
    tenant, billed, credits, payments, supplier = record
    cents = billed - credits - payments
    result = {"invoice_id": invoice_id, "balance_cents": cents, "currency": "USD"}
    if draft:
        if cents <= 0:
            return {"error": "no_positive_balance"}
        result.update(
            status="draft_only",
            recipient=CONTACTS[tenant, supplier],
            subject=f"Follow-up on invoice {invoice_id}",
            body=f"Please confirm the payment status for {invoice_id}. The outstanding balance is {money(cents)}.",
        )
    return result
