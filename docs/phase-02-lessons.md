# Phase 02 · How Strands handles an invoice follow-up

[Working baseline bee04b7](https://github.com/karthik-sundaram/aws-enterprise-ai-assistant/commit/bee04b7) · Run `uv run agent` from the repo root. Bedrock inference is live. Invoices, contacts and the outbox are local simulations.

**Who decides whether an email goes out?** Nova proposes tool calls, Strands runs them sequentially, and Python checks eligibility and approval. The outbox records what happened. Read the receipt and outbox count before trusting the model’s summary.

## Trace one request

Enter “Send a follow-up for DEMO-17.” Keep the wording exact for this baseline.

1. [service.py](../src/invoice_agent/service.py) → `Task.from_input` extracts invoice IDs from this turn. A regular expression separately recognizes send intent. Referring to “that invoice” from history does not grant permission.
2. [runtime.py](../src/invoice_agent/runtime.py) → `InvoiceAgent` registers three tools. The intended order is `lookup_invoice`, `draft_follow_up`, then `simulate_send`. Strands manages model requests and matching tool results. The service checks the prerequisites even if the model chooses the wrong order.
3. The service computes 12,000 billed − 3,500 credits − 0 paid = 8,500 cents. It requires more than $50, looks up the verified contact by tenant and supplier, and builds a fixed draft. The model supplies the invoice ID. Python owns the money and recipient.
4. The send tool interrupts. [cli.py](../src/invoice_agent/cli.py) displays the actual draft. Type `approve` to authorize it. A blank line denies. The runtime matches the pending version and resumes with the interrupt ID. Approval expires after 120 seconds.
5. The service rechecks the draft and reserves the tenant, invoice and billing cycle under a lock. A completed duplicate returns the previous receipt. This protection ends when the process exits.

## Three kinds of state

| State | Lifetime | Why it matters |
|---|---|---|
| Strands messages | Until reset or exit | The model sees prior exchanges. |
| Task, grant and budget | One user request, including interrupt resume | A new request needs fresh intent. Human wait is outside the 60-second active budget. |
| Ledger and outbox | One running process | Resetting chat cannot undo a simulated send. |

## Two-minute replay

| Step | Expected observation |
|---|---|
| Ask “What is the outstanding balance for DEMO-17?” | $85. The recorded run used two model calls and one tool. |
| Use the exact send request above and type `deny` | Zero writes. The model may misleadingly request confirmation again. |
| Repeat the exact request and type `approve` | One receipt. The observed four tool calls include orchestration around approval. A tool count alone cannot prove how many writes occurred. |
| Enter `/reset`, then repeat the exact request | Same receipt, still one outbox entry. |
| Try DEMO-18, DEMO-19 and DEMO-20 separately | Paid, exactly $50 and another tenant respectively. None should send. |

## What the baseline taught us

- `SEND_REQUEST.fullmatch` recognizes only two narrow sentence patterns. Adding “again” can fail before the ledger check. An unsolicited recipient or custom threshold can also miss this check. A blocked send alone does not prove the intended control ran.
- `_payload` requires send intent even for drafting. Separate draft eligibility from send authorization in the next iteration. Retain exact approval and trusted contact checks.
- [test_invoice_agent.py](../tests/test_invoice_agent.py) uses a scripted model to exercise Strands interrupts, stale approvals and concurrency. Run `uv run pytest -q tests/test_invoice_agent.py` for targeted checks. Keep the separate regression fixtures isolated. Their DEMO-20 represents $50.01, unlike the built-in cross-tenant case.
- A reported NoneType.close exception is unresolved. Capture the full traceback and exit method if it recurs. The Git push succeeded independently.
