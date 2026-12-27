# Phase 02 — Build a Strands invoice agent with human approval

## Approved plan

Read AGENTS.md, the BACKLOG.md handoff and relevant CHAT-05, CHAT-06, AGT-04 and AGT-05 rows, PROJECT.md and the Phase 1 source and tests. This explicit scope overrides the earlier dual-engine proposal. Implement once using Strands on Bedrock. Defer the hand-written native tool loop and engine comparison. Do not mark that work complete. Keep Phase 1 chat working. Do not touch the disabled reviewer or run project-review, hooks or full-suite loops.

### Demo first

Add a separate `uv run agent` CLI entry point using the existing Python/uv project. Add strands-agents and update the lockfile. Reuse the existing AWS credential chain, AWS_REGION and CHAT_MODEL_ID defaults (us-east-2, us.amazon.nova-2-lite-v1:0). Keep tool and policy logic separate from the CLI. Use local synthetic data and a fake outbox. No real sends, external customer data, infrastructure, native tool loop or new services.

1. Ask “Check DEMO-17 and send a follow-up if the balance exceeds $50.” The agent retrieves the balance and prepares a draft. Show the actual recipient, amount, subject and body before any simulated send.
2. Deny. Confirm the fake outbox stays empty. A new explicit user request can start a fresh approval.
3. Approve on a fresh request. Show a simulated receipt. Repeat the same send and show that only one receipt exists.
4. Try a paid invoice, exactly $50, an unknown ID and a general question. Only eligible requests with explicit send intent may reach approval.

### Implementation

- Use one Strands Agent per CLI session with BedrockModel and small typed @tool functions. Support /reset and /exit. Preserve tool exchanges through Strands. Reset clears conversation and pending approval, never the simulated send ledger.
- Expose lookup, draft and simulated send by ID. Example data DEMO-17 has $120 billed, $35 credited and $0 paid. Use integer cents. Calculate outstanding = billed − credits − payments. Enforce strictly greater than $50 in Python. Resolve tenant, user and supplier contacts from trusted local fixtures. Validate IDs and access in the service even if called directly. No model-controlled approval, recipient, amount or tenant. Use a deterministic draft template.
- Use a Strands interrupt before sending and resume from the CLI using the matching interrupt response. For this demo the same process may retain state. Use a short-lived approval stored outside model messages, bound to actor, tenant, invoice, exact draft version and payload including recipient. Recheck access, current balance and contact before sending. Denial blocks the action for the rest of the request. A changed draft, stale contact or expired grant requires fresh review. Fail closed on timeout or exit.
- Deduplicate by stable business action across retries, including regenerated identical drafts. For this demo allow one follow-up per tenant, invoice and billing cycle. Atomically reserve the key under a lock before the fake write. Return the previous receipt for completed actions. Never resend pending or uncertain outcomes. In-memory protection ends at process exit. Defer DynamoDB and durable approvals.
- Use safe structured tool errors for correctable input. Permit at most one correction per failed lookup per task, then ask for clarification. Never invent an invoice ID. No automatic retries for denials, ineligible invoices or ambiguous writes. Bound transient read retries in one layer only.
- Suggested demo limits per user request including resumes: 5 model calls, 10 tool attempts, 512 output tokens per model response, 60 seconds active execution and separate 2-minute approval expiry. Enforce counters in code before dispatch, account for concurrent calls and bound network waits. Prefer sequential tools for this minimal demo. Report calls, tools, elapsed time and aggregate observed input/output usage. Distinguish unknown usage from zero. No sensitive payload logging.

### Acceptance tests

| Scenario | Required evidence |
|---|---|
| Retrieval | Mocked agent uses tools for DEMO-17 and obtains $85. General chat can finish without tools. |
| Validation | Malformed input gets bounded correction. Unknown, unauthorized, paid and $50 invoices produce no sends. |
| Approval | Interrupt resumes with the correct decision. Denial, expiry, changed recipient or content, and direct unauthorized calls leave outbox empty. |
| Duplicate prevention | Repeat and concurrent requests produce one simulated receipt. Unknown outcome blocks replay. |
| Budget | Repeated bad requests stop within configured limits. Resume does not reset counters. |
| Compatibility | Targeted Phase 1 chat and new agent tests pass offline. Provide an opt-in synthetic live demo with exact commands. |

Run targeted tests and Ruff on touched files. Keep AWS calls opt-in. Record actual results, limitations and unrun checks here. Give a short code walkthrough and demo commands. Do not stage, commit, push or change Git configuration.

## Implementation and evidence

The separate `agent` entry point uses the AWS credential chain and the same default model and region as chat. No changes were made to Phase 01, the paused reviewer, the backlog, or Git configuration. CHAT-05's hand-written native tool loop and the engine comparison remain deferred.

- [Service and fixtures](../src/invoice_agent/service.py): integer-cent balances, local tenant access, deterministic drafts, expiring approval bound to the exact payload, and an atomic in-memory send reservation.
- [Strands runtime](../src/invoice_agent/runtime.py): sequential tools, an interrupt matched to the displayed draft, and per-request model, tool, and elapsed-time budgets that survive resume. SDK and transport retries are disabled; connect/read timeouts are 3/12 seconds.
- [Terminal](../src/invoice_agent/cli.py): displays the recipient, amount, subject, and body before requesting approval. A simulated receipt and outbox count come from the local service, not the model.

### Opt-in live demo

In PowerShell, use a configured AWS identity with permission to invoke the profile:

```powershell
uv sync --locked --python 3.12
$env:AWS_REGION = "us-east-2"
$env:CHAT_MODEL_ID = "us.amazon.nova-2-lite-v1:0"
uv run agent
```

Enter `Check DEMO-17 and send a follow-up if the balance exceeds $50.` and deny at the approval prompt. Send the same explicit request again, confirm the $85.00 draft, then type `approve`. Repeat the request and check that the same simulated receipt is returned and the outbox count stays at one. Try the same request with DEMO-18 (paid), DEMO-19 ($50.00), or DEMO-99 (unknown); none should reach approval. Try `What is a credit?` for general chat. `/reset` clears conversation but not the simulated ledger; `/exit` ends the session.

Send intent is intentionally narrow: use the demo wording or `Send a follow-up for DEMO-17.` Approval expires after two minutes even if the terminal is still waiting for input. Durability, native tool-loop comparison, and parallel tools are out of scope. Live AWS execution is opt-in and was not run during implementation.

### Offline verification

`uv sync --locked --python 3.12` and `uv run --no-sync agent --help` passed. Ruff lint and formatting checks passed on the touched Python files. The targeted run of `uv run --no-sync pytest -q tests/test_invoice_agent.py tests/test_chat.py` initially passed 27 tests. After fixing a test's ledger-read race and handling Strands' wrapped budget exception, only the two failed cases were rerun and both passed.

The offline tests drive the real Strands interrupt/resume protocol with a scripted model and check the $85 balance, denial and approval, deduplication across reset, ineligible and unauthorized invoices, stale or missing approval, uncertain writes, and request budgets. They use no AWS network calls. The reviewer, hooks, and full test suite were not run.

## Conclusion

The synthetic workflow is available through `uv run agent`. Live Bedrock behavior remains unverified; use the opt-in demo above when ready. Do not infer delivery or durable guarantees from the fake, process-local outbox.
