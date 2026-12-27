# AWS enterprise AI assistant · engineering foundation

Start with [engineering conventions](AGENTS.md) and the [three-line handoff](BACKLOG.md).

## Run the conversation CLI

```powershell
uv sync --locked --python 3.12 --no-editable
uv run chat
uv run chat --no-stream
uv run chat --smoke
```

Use synthetic data only. The CLI streams by default; `--no-stream` uses buffered Converse. The opt-in live smoke sends two synthetic invoice turns (buffered, then streaming) and checks for the $85 balance and response metrics. It is not part of pytest or the hook's application tests. Live calls use the AWS credential chain; select a profile with `AWS_PROFILE`. Grant `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` as needed for the target.

Defaults: Ohio (`us-east-2`), `us.amazon.nova-2-lite-v1:0`, 5-second connect and 45-second read timeouts, at most two SDK attempts, and 512 output tokens. Set `AWS_REGION` or `CHAT_MODEL_ID` to override the chat target; the chat model is independent of the reviewer model.

History lives only in the current process. Each request includes all completed turns, so input tokens can grow. Use `/reset` to clear history and `/exit` to quit. Incomplete, blocked, and truncated turns are not saved.

## Set up a clone

For the separate Strands invoice demo, see the [Phase 02 demo commands](phases/phase-02.md#opt-in-live-demo).

Use Git, Python 3.12 and uv. From the repository root (PowerShell or Linux):

```sh
uv sync --locked --python 3.12 --no-editable
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q
uv run --no-sync project-review --smoke
```

Use the normal AWS credential chain, e.g. an authenticated AWS profile with Bedrock InvokeModel access to the selected model/profile and any required destination regions. Do not store credentials in this repository. The defaults are Ohio and the US Amazon Nova 2 Lite inference profile. In PowerShell:

```powershell
$env:AWS_PROFILE = "your-profile"
$env:AWS_REGION = "us-east-2"
$env:PROJECT_REVIEW_MODEL = "us.amazon.nova-2-lite-v1:0"
```

On Linux use `export NAME=value`. JSON mode `auto` prompts Nova 2 Lite for raw JSON and uses native structured output for other models. Set `PROJECT_REVIEW_JSON_MODE` to `prompt` or `native` to override. Both modes enforce the same local schema. Prompt mode accepts a single JSON object, optionally in an enclosing code fence, retries invalid responses at most twice, and never feeds rejected output back into the prompt. The smoke test sends synthetic input only and checks all three response schemas, not repository correctness. Model calls incur AWS charges.

Review and stage the intended source and records yourself, including the lockfile. From Windows use `git add --chmod=+x .githooks/pre-commit` when first staging the hook to preserve executable mode for Linux clones. Then:

```sh
uv run --no-sync project-review --check
uv run --no-sync project-review --install
uv run --no-sync project-review --status
git config --show-origin --get core.hooksPath
```

Installation repeats smoke and staged preview before setting the clone-local hook path. It refuses conflicting hooks. Do not change an existing hook manager blindly. No credential is needed for unit tests. Refresh the **non-editable** installation deliberately after accepting reviewer code updates: `uv sync --locked --no-editable --reinstall-package aws-enterprise-ai-assistant`. Keep uv on PATH for IDE Git operations.

## Daily use and recovery

Use `git commit` normally. Local checks run on an export of the actual Git index, not your working files. Commit scope permits partial progress. Review sends allowlisted staged text, policy, impact context and pass/fail evidence, not test logs. Only use trusted repositories, test commands and synthetic or approved text; pattern scanning is not a customer-data classifier. Renames are reviewed as removal plus addition. Unsupported/binary paths are omitted, oversized context stops the review. Staged code runs locally: the test subprocess has no inherited AWS configuration; this is not an OS security sandbox.

Two Bedrock calls find impact and reconcile evidence. Cross-phase, disputed, global and closure changes require an independent evidence check. Verified is stronger than implemented: link decisive local evidence for the capability. For project-wide changes record `A01 | Approved global change | …` in the owning phase, and cite the exact amendment (for example, phases/phase-00.md#A01). The installed reviewer enforces write constraints; it uses the committed policy/configuration or installed bootstrap defaults on first use.

When the hook proposes documentation edits it writes only eligible clean targets, leaves the index alone and stops. Inspect `git diff`, stage only accepted paths, inspect `git diff --cached`, then retry. For dirty targets inspect the printed suggestion and reconcile manually. Resolve conflicting intent in the owning phase; never amend acceptance merely to make review pass. For invalid output, throttling, missing credentials or denied access, fix the reported cause and rerun the preview. Local timeouts and bounded SDK retries fail closed. Split oversized commits or deliberately change committed review limits.

For a read-only full review run `uv run --no-sync project-review --close phases/phase-00.md`. A standalone “Request phase close” line in the staged conclusion requests the same scope at commit. Inspect missing/failed/unverified criteria; withdraw the close request for an accurate partial commit. After divergent branch merges, recheck the combined state.

Remove this installation with `git config --local --unset core.hooksPath` **only if** the current value is `.githooks`; verify status is inactive. This restores Git's default or inherited path without deleting hooks. Each clone needs its own installation.


## Phase 3A — hosted AgentCore invoice demo

Phase 3A is a hosted Strands application using synthetic fixtures only. It supports invoice lookup and draft generation; it cannot send email. Python CDK is defined under `infra/app.py`. Docker, ECR and custom VPC networking are deferred to Phase 3B.

From PowerShell at the repository root:

```powershell
uv sync --locked --python 3.12 --no-editable --group infra
uv run --no-sync python infra/build.py
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q tests/test_invoice_agent.py
cdk synth
cdk diff
```

These commands build artifacts and synthesize infrastructure; they do not deploy. Inspect the synthesized template, account, region, model access, IAM grants, Gateway targets and log delivery before deployment.

Only after explicit deployment approval:

```powershell
cdk deploy
```

Use the stack outputs to configure the local caller:

```powershell
$env:AWS_REGION = "us-east-2"
$env:AGENT_RUNTIME_ARN = "<RuntimeArn stack output>"
$env:AGENT_QUALIFIER = "DEFAULT"
uv run agent
```

Attach the generated `CallerPolicyArn` managed policy to the IAM role used by the local CLI, or grant the equivalent narrowly scoped `bedrock-agentcore:InvokeAgentRuntime` permission. Expected synthetic checks: `Check DEMO-17` returns $85.00; a conditional draft request returns a draft only and never sends it. Cross-tenant/unknown invoices, paid invoices, recipient overrides and send requests must fail safely.

After testing, review and run `cdk destroy` to remove the application stack. Preserve the shared `CDKToolkit` bootstrap stack; review retained CDK asset-bucket objects separately. AWS usage can incur charges between deploy and destroy.
