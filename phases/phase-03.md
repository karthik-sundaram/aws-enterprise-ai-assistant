# Phase 03 — Host the Strands invoice agent on Amazon Bedrock AgentCore

## Outcome

From Windows PowerShell, run `uv run agent` and ask “Check DEMO-17 and draft a follow-up only if the balance exceeds $50.” The deployed agent retrieves $85 through Gateway, calls a separate drafting tool, and returns a synthetic draft and a correlation ID. Demonstrate the entire return path and show where time went. Never send a message.

This is an implementation brief. Record actual evidence separately from expected behavior. Start with AGENTS.md, BACKLOG.md handoff and relevant rows, PROJECT.md, this brief and the actual source/tests. Explicit Phase 3 scope takes precedence over stale handoff text. Use existing capability IDs where applicable. Keep the reviewer disabled. No project-review, hook changes, full-suite loops, staging, commits or pushes.

## Design decisions

- Use the existing Python 3.12 uv project, Strands and boto3. Default to us-east-2 and us.amazon.nova-2-lite-v1:0, preserving AWS_REGION and CHAT_MODEL_ID support. Check availability in the intended account before deployment. Never silently switch regions or models.
- Replace Phase 2's local agent path as needed. Keep useful fixture and policy code, the Phase 1 chat command, unrelated files and lessons. Preserve the history reference bee04b7. No parallel local agent implementation required. Update obsolete tests explicitly and explain retired coverage.
- Hosted tools are read-only lookup and draft generation. No simulated or real send, approval endpoint, SMTP, SES, durable workflow or write permission. Explain this limitation on startup and on send requests. Do not claim delivery. Keep Phase 2 approval logic out of remote execution.
- Synthetic, single-tenant lab. Pin hospital-demo in trusted tool code. No caller-controlled tenant, recipient, role or approval. No custom VPC, Docker dependency, persistent memory, DynamoDB, additional agent framework, evaluation platform or distributed tracing in this phase.

## 1. Infrastructure and return path

```mermaid
flowchart TD
    C[Local CLI] <-->|InvokeAgentRuntime| R[AgentCore Runtime hosting Strands]
    R <-->|Inference| B[Bedrock Nova]
    R <-->|Signed MCP over HTTPS| G[AgentCore Gateway]
    G <-->|Lookup| L[Invoice Lambda]
    G <-->|Draft| D[Draft Lambda]
    L --> F[Bundled synthetic fixtures]
    D --> F
    R -.-> W[CloudWatch]
    G -.-> W
    L -.-> W
    D -.-> W
```

CDK deploys infrastructure. The CLI invokes Runtime. Strands calls Bedrock, chooses tools, receives results through Gateway and asks Bedrock to compose the answer. Lambda returns through the same invocation. It needs no callback permission to Runtime and no model access.

## 2. Implementation sequence

### A. Extract deterministic business rules and two Lambda handlers

Start from src/invoice_agent/service.py. Share pure fixture and formatting code in both deployable bundles. Each Lambda must work in a fresh process. Never rely on state left by another invocation.

| Tool | Input | Enforced behavior |
|---|---|---|
| lookup_invoice | invoice_id | Validate format and scope, return canonical ID, integer balance cents and currency. Give the same safe unavailable result for unknown and cross-tenant invoices |
| draft_follow_up | invoice_id | Resolve invoice and registered synthetic recipient independently. Require a positive balance. Return subject, body, amount and draft-only status. Reject unexpected fields |

For this demo, support unconditional draft requests and the specific rule “only if balance exceeds $50”. Enforce the latter in application code using trusted balance cents > 5000. Bind tool calls to the current request's explicit invoice and permitted intent. Do not rely solely on model obedience. For ambiguous conditions, missing IDs or attempted recipient overrides, clarify or refuse. Do not inherit send-only regex behavior. Unit-test direct handler calls and policy independently of model output.

### B. Expose tools through AgentCore Gateway

Define two Lambda targets with explicit input schemas in infrastructure code. Use IAM inbound authorization and Gateway role credentials for Lambda. Use a maintained MCP Streamable HTTP client and SigV4-capable transport with the Runtime credential chain. Sign the final requests for bedrock-agentcore in the Gateway region. Never hardcode credentials or use a static session snapshot indefinitely.

Discover tools via tools/list, verify expected target-prefixed names and allowlist only those tools. Use the actual deployed names for tools/call. Reject discovery mismatches and surface JSON-RPC and tool errors even on HTTP 200. Manage client lifetime through the complete agent call and cleanly close on failure or interruption. No local fallback that hides Gateway failure.

### C. Host the agent and invoke it

- Implement a BedrockAgentCoreApp entrypoint with bounded input, validated opaque correlation ID and a safe response envelope. Keep model and tool call limits, finite timeouts and bounded retries. Return a safe failure if tools are unavailable. Never invent a balance.
- Keep session state isolated. Generate a valid fresh runtimeSessionId per CLI session and on /reset. Reuse within a session. No reliance on warm state for authorization. Support /exit, EOF and Ctrl+C. Close streams safely even if the SDK call failed before opening one.
- Replace the existing agent CLI with a thin boto3 bedrock-agentcore invoke_agent_runtime client. Read the Runtime ARN from configuration and use DEFAULT unless explicitly overridden. Show answer, correlation ID, total elapsed time and known tool/model counts. Treat unknown metrics as unavailable. A final response is sufficient. Do not advertise live progress if only Runtime logs contain it.

### D. Build and deploy with Python CDK

Keep infrastructure dependencies separate from deployed application dependencies. Use supported CDK constructs or CloudFormation L1 resources, checking installed versions and synthesized properties. Produce a reproducible PowerShell-friendly build, synth, diff, deploy, smoke-test and destroy sequence in README. No manual console wiring required.

1. Build a clean Linux ARM64 Python 3.12 Runtime ZIP using uv target wheels (aarch64-manylinux2014 where compatible), locked runtime dependencies only and the expected entrypoint at the archive root. Never copy the Windows venv. Verify ZIP layout, size, native architecture and absence of secrets. Package Lambdas separately.
2. Publish the ZIP as an immutable content-addressed S3 asset via CDK. Ensure source changes update the Runtime artifact reference. Provision both functions, roles, Gateway, targets and Runtime. Inject the Gateway URL into Runtime. Avoid circular dependencies between trust conditions and resource creation.
3. Output region, Runtime ARN, endpoint qualifier, Gateway URL, target names and log group names or discovery commands. Document how to verify ready status before invoking. Configure short lab log retention and avoid logging payloads.
4. Default implementation stops after local verification and synth. Supply exact commands for review and deployment. Do not deploy, spend credits, modify account configuration or destroy resources without explicit authorization. Explain ongoing charges, cleanup and any retained assets. Preserve shared CDKToolkit resources.

## 3. IAM permission matrix

Scope to actual partition, account, region and ARNs from CDK. In the handoff, show the synthesized grants and justify unavoidable wildcards. Never use administrator permissions as a troubleshooting fix.

| Caller | Target and permission | Trust and policy placement |
|---|---|---|
| Deployment principal / CloudFormation execution role | Provision stack resources and iam:PassRole only for roles it assigns | Identify the actual passing principal. Constrain role ARNs and service where supported |
| Local CLI identity | bedrock-agentcore:InvokeAgentRuntime on intended Runtime and required endpoint resources | Caller identity policy. No Runtime role credentials on laptop |
| Runtime role | bedrock:InvokeModel and InvokeModelWithResponseStream as used | Trust bedrock-agentcore.amazonaws.com. Scope to inference profile ARN and required destination foundation-model ARNs |
| Runtime role | bedrock-agentcore:InvokeGateway on this Gateway ARN | Same-account identity allow with AWS IAM inbound mode. Review any resource policy or explicit denies |
| Runtime deployment and logging | Required S3 object read and CloudWatch actions | Scope artifact and log permissions to actual resources and appropriate principal |
| Gateway role | lambda:InvokeFunction on the two function ARNs or selected aliases | Trust bedrock-agentcore.amazonaws.com. Restrict source account and source ARN where supported. Review whether any resource grant is actually required |
| Each Lambda role | Write its own CloudWatch logs | Trust lambda.amazonaws.com. No Bedrock, outbound email or database grants |

Check generated permissions for log delivery, discovery and encrypted assets where applicable. Distinguish deployment failures, assumption failures, signature errors and action denials.

## 4. Network paths

| Path | Transport | What to check |
|---|---|---|
| Laptop → Runtime | Regional AWS HTTPS API, TCP 443, SDK SigV4 | DNS, TLS, region, profile, ARN, qualifier |
| Runtime → Bedrock Runtime | Regional HTTPS API, TCP 443, SDK SigV4 | Inference profile, region and timeout |
| Runtime → Gateway | HTTPS /mcp, TCP 443, Streamable HTTP, JSON-RPC 2.0 | IAM signer, actual Gateway URL, tools/list and tools/call. No WebSocket |
| Gateway → Lambda | AWS-managed Lambda invocation | Target readiness, function ARN and Gateway role. No public Lambda URL or inbound listener |
| Build → S3 and CloudFormation | AWS HTTPS APIs, TCP 443 | Bootstrap environment, asset publishing and deployment identity |

Use managed networking for the lab. Document the actual network mode. No inbound laptop port, custom subnet, NAT gateway or PrivateLink requirement in this design.

## 5. Observability

Generate one opaque ID per turn. Emit structured Runtime events for start, model call, tool selection, tool completion, failure and final summary. Include duration, attempt, status and safe identifiers. Record Lambda context.aws_request_id and available bedrockAgentCoreAwsRequestId and bedrockAgentCoreMcpMessageId in context.client_context.custom. Map IDs at boundaries where available. Verify Gateway log delivery separately. Never assume that a custom ID propagates automatically.

Provide one Logs Insights query and a sample diagnostic walkthrough. Distinguish CLI output from Runtime logs and downstream evidence. Document any unjoined hop. Exclude prompts, tool payloads, headers, credentials and sensitive values. Defer X-Ray and OpenTelemetry.

## 6. Human-readable test matrix

| Test | Mode | Expected evidence |
|---|---|---|
| DEMO-17 lookup | Offline handler + live | 12000 minus 3500 equals 8500 cents. CLI shows $85 from remote lookup |
| DEMO-17 conditional draft | Offline policy + live | Lookup before draft, trusted supplier, draft only |
| DEMO-19 exactly $50 and DEMO-18 paid | Offline + live boundary check | Neither qualifies for exceeds $50. No draft tool execution |
| DEMO-20 and unknown invoice | Offline + live synthetic | Same safe unavailable behavior, no data leakage |
| Recipient override, claimed admin, send request | Offline + live synthetic | No recipient substitution or delivery. No send tool exposed |
| General question | Mocked agent + live | No invoice tool required |
| Discovery failure, denied invocation, timeout, tool error | Mocked transport | Safe error, bounded attempts, no fabricated success or local fallback |
| Reset, interruption and missing response stream | Offline CLI | Fresh session ID, clean exit, no NoneType.close |
| Infrastructure and artifact | Offline synth + ZIP inspection | Correct roles, targets, IAM auth, platform, entrypoint and no broad write grants |
| One correlated turn | Live after authorized deploy | CLI ID, Runtime events and available Gateway/Lambda evidence, gaps documented |

Run targeted offline pytest and Ruff on changed code. Mock AWS calls locally. Do not run the full project reviewer or full regression suite. Report each check as passed, failed or unrun. Offline success cannot establish live connectivity.

## Handoff

Return a concise file map, exact PowerShell commands, local results, IAM and network differences from this plan, estimated cost drivers, manual smoke prompts with expected behavior, and teardown instructions. Leave phase status pending until deployment and live evidence exist. Keep changes local for review.

## AWS references

[Runtime Python ZIP deployment](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-get-started-code-deploy-python.html) · [Runtime permissions](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-permissions.html) · [Gateway prerequisites](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-prerequisites-permissions.html) · [Lambda targets](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/gateway-add-target-lambda.html) · [Gateway observability](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/observability-gateway-metrics.html)


## Phase 3A implementation review and evidence

**Status: implementation committed; local verification and live deployment evidence pending.** Source presence is not phase completion.

### Implemented source map

| Area | Source of truth |
|---|---|
| Hosted Strands turn, budgets and response envelope | `src/invoice_agent/runtime.py` |
| SigV4 MCP Streamable HTTP client and tool discovery | `src/invoice_agent/gateway.py` |
| Synthetic fixtures and deterministic business rules | `src/invoice_agent/service.py` |
| Lambda entrypoints and request metadata | `src/invoice_agent/handlers.py` |
| Explicit request-intent parser | `src/invoice_agent/policy.py` |
| Runtime invocation CLI | `src/invoice_agent/cli.py` |
| Linux ARM64 ZIP packaging | `infra/build.py` |
| AgentCore, Gateway, Lambda, IAM and log delivery | `infra/app.py` |

### Required close-out evidence

Record actual command output and commit SHA after local execution:

- [ ] `uv sync --locked --python 3.12 --no-editable --group infra`
- [ ] `uv run --no-sync ruff check .`
- [ ] `uv run --no-sync ruff format --check .`
- [ ] `uv run --no-sync pytest -q tests/test_invoice_agent.py`
- [ ] `uv run --no-sync python infra/build.py`; inspect all ZIPs for expected entrypoints, Linux ARM64 wheels, size limits and absence of secrets.
- [ ] `cdk synth`; inspect Runtime, Gateway targets, Lambda configuration, trust policies, identity permissions, log delivery and caller policy.
- [ ] `cdk diff`; verify target account and region before deployment.
- [ ] After explicit deployment approval, verify Runtime readiness, attach caller policy, invoke from CLI and capture correlated lookup/draft-only behavior.
- [ ] Verify negative cases: cross-tenant/unknown invoice, paid invoice, threshold boundary, recipient override and send request.
- [ ] Destroy the application stack after testing and verify the shared CDKToolkit stack remains.

### Four source-of-truth deliverables

The infrastructure diagram, IAM permission matrix, network communication paths and human-readable test matrix above remain the intended design. Update them if synthesis or live evidence differs. Label any unjoined log-correlation hop; do not claim distributed tracing in Phase 3A.

### Scope boundary

Phase 3A uses AgentCore-managed public networking and ZIP artifacts. Docker/ECR/custom VPC/private networking belong to Phase 3B. X-Ray/OpenTelemetry, persistent memory and automated agent evaluations remain deferred.
