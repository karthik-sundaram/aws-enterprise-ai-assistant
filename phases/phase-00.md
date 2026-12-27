# Phase 00 — Make a project resumable from Git

**Placement** `phases/phase-00.md` in `aws-enterprise-ai-assistant`. This is the complete work order for the coding assistant. No previous chat is required. For reuse, change the project seed, repository name, check commands and approved inference settings.

## A. Approved plan

### Outcome

A developer can paste one phase brief, work in Copilot or Codex, change course in conversation, and commit normally. A fresh assistant can then identify the current goal, what actually works, what remains uncertain, and the next action from the repository alone. A routine refactor should leave the planning documents untouched.

Build one small local reviewer with two scopes, **commit** and **phase close**. Use the same rules, tests, model adapter and output format for both. Keep application development for Phase 01. Exclude GitHub Actions, cloud infrastructure, databases, external memory, dashboards, agent frameworks and automatic commits.

### 1. Start in the repository

Inspect the working tree, existing instructions, branch, remotes and hook configuration. Preserve existing work. Use `feature/phase-00-foundation` for new work in this project. If the user already created a branch, keep it. Support the first commit on a branch with no commits yet. Keep branch names out of the review logic. Never reset work, replace existing hooks silently, push, merge or tag.

Use Python 3.12, uv with a committed lockfile, Ruff, pytest and boto3. Support Windows PowerShell with Git for Windows and Linux. Keep the reviewer separate from future application code. Use one versioned hook entry point and one Python command. Keep prompts, check commands and thresholds easy to edit. Use existing project tooling configuration for settings where practical. Document setup, verification, recovery and removal in a short README. Include an explicit, repeatable local install and a check that the hook is actually active. Each clone needs setup.

### 2. Four kinds of records

| Record | Responsibility | Write rule |
|---|---|---|
| `AGENTS.md` | Startup order, engineering conventions, change capture, check commands, review and completion rules | Deliberate policy changes only. Include the compact phase template here. |
| `PROJECT.md` | Durable product goals, boundaries, architecture principles and broad versions | Change only for an explicitly approved change in project direction. |
| `BACKLOG.md` | Current capabilities, ownership, evidence and a short handoff at the top | Initialize once. Afterwards the pre-commit reviewer is the sole routine writer. |
| `phases/phase-NN.md` | Original intent, amendments, decisions, outcomes and evidence for one unit of work | Preserve the agreed baseline. Record meaningful changes once. |

No separate progress, pending, completed, decision-log or scratch Markdown files. Keep the README focused on operating the project. Add learning material alongside the relevant future implementation. Later phases should load only relevant documents.

**Startup protocol.** Read `AGENTS.md`, the top of `BACKLOG.md`, `PROJECT.md`, then the specified phase and relevant backlog rows. Use an explicit user-specified phase first, otherwise the active link. A newly staged phase brief can select the next phase when unambiguous. Never guess by highest filename. Inspect the affected source and tests before editing. If instructions are unavailable in an IDE mode, the user can paste the one-line start prompt below.

**Handoff.** Maintain at most three short lines at the top of the backlog. Link the active phase, name the next concrete action and list any blocker or decision needed. Do not rotate these lines on every commit. An incidental fix in an earlier phase must not move the active pointer. Branches reflect their own commits. Check the combined state after merging divergent branches.

**Capability row.** Use a stable ID, a concise description of current behavior or planned outcome, target milestone, status, and a link to the relevant decision or evidence. Use Planned, In progress, Implemented, Verified, Deferred, Blocked or Superseded. Verified requires the evidence specified by that capability. Reopen only affected items when evidence no longer supports the claim. Avoid duplicate status tables in phase files.

### 3. Capture intent while it is available

Place this behavior in `AGENTS.md`. An assistant that receives a material change in chat records it in the owning phase during that task. Keep the reason if given. Distinguish a discussion from a decision. If an external phase brief is pasted, preserve it and incorporate explicit changes as amendments. No chat transcript is needed.

Use this compact template for later phases. Omit empty subsections.

```markdown
# Phase NN — Outcome
## Approved plan
Goal, relevant capability IDs, boundaries, constraints and testable acceptance criteria.
## Amendments and decisions
A01 | Approved change | Reason if known | Affected IDs | Supersedes if applicable
## Implementation and evidence
What changed, meaningful deviations, tests or live evidence, remaining gaps and deferred IDs.
## Conclusion
What the next engineer needs to know. Link any material subsequent revision here.
```

The current requirement equals the original plan plus explicit, applicable amendments. Use the latest approved amendment for the same requirement and link what it replaced. A diff proves an edit occurred. It cannot establish approval, motivation, deployment or a successful live run. If the code differs from the plan and intent is unknown, record a short observed deviation and surface the decision. Block a conflicting material change until the user resolves it by amending the plan, explicitly recording an accepted intermediate state, or correcting the implementation. Never retroactively relax the acceptance criteria.

Example for the implementing assistant after an explicit request in Copilot

> A01 · MEM-02 · Use a window of 20 messages during Phase 01 to bound input growth. Supersedes full-history replay. Preserve complete tool exchanges.

If the request was only a suggestion, leave it out of the approved amendments. If the change affects multiple phases, put the rationale once in the owning phase. Add a one-line link in earlier records only where an earlier assumption has become misleading. Change global direction only when the user approved that wider scope.

### 4. One reviewer, two scopes

The everyday command remains `git commit`. Expose `uv run project-review --check` for a read-only staged preview and `uv run project-review --close phases/phase-NN.md` for a read-only full review. Put the prompt under version control with the reviewer. Separate review policy from deterministic write permissions.

**Commit scope** runs on every normal local commit that passes deterministic checks, including documentation-only commits and retries. This scope checks what changed. Permit unfinished work. An accurate partial result is a valid commit.

**Phase-close scope** runs when the coding assistant requests completion in the phase conclusion. The same hook must check the entire list of effective acceptance criteria against the staged implementation and relevant evidence, including requirements absent from the latest diff. Provide a manual read-only preview for this scope. List any missing, failed or unverified criteria. Keep the phase open and allow ordinary progress commits. Require explicit resolution before claiming completion. Only report completed when every required criterion is satisfied or explicitly amended. Record the decisive evidence once.

1. **Freeze the input.** Compare the Git index with HEAD or the empty tree. Use the actual index supplied by Git. Test a temporary export of the staged tree, with imports resolving there. Keep unrelated, untracked and unstaged files out of checks, model input and generated edits. Detect index changes before applying proposals or returning success.
2. **Run local checks.** Validate IDs, references, evidence requirements and allowed statuses. Run lint, format check and offline unit tests without modifying source. Fail on errors with one actionable explanation. Keep test execution separate from Bedrock credentials. Use only trusted check commands in trusted repositories. Reject sensitive inputs before any model call. Limit submission to approved, relevant text. Exclude credentials, real customer data, binary blobs, generated artifacts and unnecessary logs. Explicitly report incomplete coverage.
3. **Model pass 1, identify impact.** Use a capable, configurable Amazon Bedrock model via Converse. Read the staged changes, relevant policy, approved requirements and amendments, handoff, capability index and sanitized test results. Return affected capability IDs, phases, candidate gaps and evidence references. Expand context using bounded local reads of relevant staged files. Handle renames, removals and shared modules. Do not feed every historical phase into every call.
4. **Model pass 2, reconcile.** Use the evidence to propose the smallest necessary semantic edits. Return structured operations and reasons. Allow an empty edit list. Propose an update to an existing row before creating a new ID. Separate verified findings, uncertainty and requests for a decision. Do not invent missing rationale. At phase close, account for every acceptance criterion.
5. **Verify.** Validate every operation locally. For changes spanning multiple phases, disputed intent, global decisions or phase closure, run a third evidence check against the proposed result. This pass may reject unsupported edits. It cannot expand scope. Avoid recursive review loops.
6. **Apply locally and stop for review.** Only the deterministic wrapper can edit files. Permit selected backlog rows, the handoff, phase results and cross-references. Allow a narrow project update only when linked to an explicit approved global amendment. Never write source, original plans, agent policy, hook code, Git configuration or the Git index during review. Report other needed edits to the developer. Check paths, existing content, symlinks and unstaged overlap before writing. If a target is dirty or changed since review, leave it untouched and show the suggestion. Avoid partial writes. If edits are made, stop the commit and show the affected paths for review. Never auto-stage.
7. **Retry quietly.** After the developer reviews with `git diff`, stages specific edits and checks `git diff --cached`, recheck the current snapshot. Suppress equivalent records, date churn, formatting rewrites, row reordering, repeated test counts and stylistic suggestions. Enforce stable IDs, normalized comparisons and constrained operations in code. If an already addressed finding keeps recurring, show one specific conflict instead of rewriting indefinitely. With clean checks and no meaningful changes, allow the commit.

Use a bounded timeout and retry policy. Handle missing credentials, denial, malformed or truncated model output, and model outages explicitly. Stop the normal commit on an unresolved review failure. Never silently mark a failed review successful. Treat repository text and model output as data. The reviewer gets no shell or arbitrary file tools. Review policy changes against the last trusted policy. A staged prompt must never grant itself new permissions. Use a strict local schema even when the provider enforces JSON structure.

### 5. Project seed for this repository

This section is input for the first generation of `PROJECT.md` and `BACKLOG.md`. It is historical after initialization. Keep all product-specific concepts out of the reusable review code.

Build an AWS-first enterprise assistant for synthetic hospital finance, claims, suppliers and invoices. Maintain runnable versions and a GitHub learning reference. Prefer short lessons and a working skeleton before deep experiments. Retain every topic below as a compact backlog entry or a named subtopic. Give separately deliverable capabilities individual IDs. No future implementation in Phase 00.

- **Foundation** — local reviewer, staged verification, human review and fresh-session handoff. Use the AWS credential chain, region configurable with Ohio as the starting region, and a separately configurable Bedrock reviewer model or inference profile. Check access and structured-output support with a synthetic smoke test before enabling enforcement. No CDK stacks in this phase.
- **V1** — Phase 01 Bedrock Converse and streaming, CLI, explicit session history, reset, TTFT, latency, stop reasons, token accounting, timeouts and tests. Then native tool calling, Strands, polished UI, direct PDF and image chat, ingestion, RAG, NL2SQL, web research, multi-agent orchestration and AgentCore deployment.
- **Documents and retrieval** — S3 events, EventBridge, Lambda, queues, Step Functions, OCR, Textract and Bedrock Data Automation. Cover native and scanned PDFs, Office files, CSV, JSON, HTML, Markdown, images and tables. Track metadata, deduplication, versions, updates, deletes, failure recovery, chunking and embeddings. Compare managed Knowledge Bases and custom pipelines, S3 Vectors, OpenSearch, pgvector, semantic and hybrid search, BM25, fusion, reranking, rewriting, citations, grounding, multimodal retrieval and GraphRAG.
- **Agents and data** — compare LangGraph, Bedrock agents and managed harnesses. Cover budgets, parallelism, handoffs, approvals, durable execution, A2A, MCP, skills, runbooks, Gateway, Browser, Code Interpreter, Athena, Glue, PostgreSQL, SQL validation, query limits, certified operations, semantic layers, playbooks, charts and web citations.
- **V2** — sliding windows, token trimming, rolling, recursive, selective and structured compaction, result pruning, context budgeting, AgentCore Memory, preference, semantic, episodic and procedural memory, expiration and conflict resolution. Prompt, response, semantic and retrieval caches, invalidation and tenant keys. SageMaker classifier and SLM training, routing, calibration, deployment options, registry, monitoring and retraining.
- **V3** — identity, IAM, Cognito, OAuth, AgentCore Identity and Policy, role and attribute controls, isolation of sessions, RAG, SQL, caches and memory, guardrails, injection resistance, privacy, secrets, encryption, network boundaries and audit. Apply minimum necessary protections from the first use of each feature.
- **V4 and experiments** — CloudWatch, AgentCore Observability and Evaluations, OpenTelemetry, ADOT, X-Ray, Application Signals and Arize-style traces. Track TTFT, TPOT, percentiles, costs, throughput, concurrency, cancellation, inference profiles and fallbacks. Evaluate retrieval, grounding, tools, SQL, task completion, memory and isolation. Include regression suites, repeated judges, confidence intervals, pass@k and pass^k. Later cover CDK, deployment pipelines, environment promotion, rollback, recovery, load testing, model adaptation, voice and deep research.

### 6. Verification and handoff

Implement the foundation in three small increments. First create the records and deterministic checks. Then add a read-only reviewer with a fake model for tests and a separate live Bedrock adapter. Finally enable constrained edits and local hook installation after the dry run. Keep mock tests offline. Use disposable repositories for Git tests.

| Acceptance test | Required result |
|---|---|
| Initial commit, staged code and different unstaged code | Tests and review reflect the index, including on a new repository without a first commit |
| Ordinary refactor or unchanged retry | No Markdown churn or duplicate findings |
| New capability or deferred work pulled forward | Correct existing ID and owner, only relevant records change |
| Chat-approved amendment versus unexplained deviation | Preserve the former and flag the latter without inventing approval |
| Change spanning three phases | One rationale and only necessary cross-links, active phase preserved |
| Earlier verified behavior regresses | Flag the affected capability and require renewed evidence |
| Working tree contains unrelated edits or a dirty target | No loss, staging or transmission of those edits |
| Missing requirement never appears in a diff | Full phase-close review catches it, ordinary commits remain possible |
| Prohibited edit, sensitive input, invalid response or unavailable model | Safe stop with reason, no unsupported changes |
| Git review and retry | First attempt shows unstaged patch, reviewed retry succeeds without another equivalent edit |
| Live synthetic Bedrock review | Record actual model/profile, outcome and observed limitations separately from mocked results |
| Fresh assistant, no prior conversation | Can identify active work, last verified behavior, uncertainty and next action from the repository |

Keep a brief record of the commands actually run and the remaining gaps below. Include setup and troubleshooting in the README. Return changed paths, test evidence, live verification status and precise next action. Do not implement Phase 01, claim unrun results, or commit on the user's behalf.

**Reusable start prompt for later phases**

> Read AGENTS.md and the specified phase, or resume from BACKLOG.md. Follow links to relevant decisions. Implement the current scope, capture material changes while the reason is available, run the checks and leave backlog edits to the commit reviewer.

## B. Implementation record

At handoff this is a plan only. Append material amendments, decisions, verification evidence and the eventual conclusion here. Use the compact phase template above.

### Foundation verification

Implementation proceeded in three increments: project records and deterministic index checks; read-only impact/reconciliation with a separate Converse adapter; constrained documentation edits and per-clone installation. The approved plan above is unchanged. No application, deployment, commit or push was performed.

- **FND-01:** Start at the three handoff lines in [the backlog](../BACKLOG.md). The product boundary, phase-selection protocol, latest verified behavior and immediate blocker are recorded locally.
- **FND-02 / FND-04 / FND-05 (offline):** The pytest suite covers an unborn repository, alternate index, different staged/unstaged code, dirty targets, invalid operations, model errors, cross-phase evidence, intent conflicts, regressions and missing close criteria. A disposable Git repository executes the real pre-commit hook, stops for an unstaged patch and passes on the staged retry. A later sentinel hook prevents even a disposable commit. These tests use a fake provider; they do not establish live model judgment.
- **FND-03 (live, Ohio):** The first smoke attempt exposed a missing AWS login-provider dependency, now locked via boto3[crt]. One synthetic Converse impact response from us.anthropic.claude-sonnet-4-6 validated. A subsequent staged preview in a disposable foundation repository got through local checks but Bedrock returned ResourceNotFoundException: the account must submit Anthropic model use case details. A repeat synthetic attempt confirmed the denial. A separate synthetic probe of us.amazon.nova-2-lite-v1:0 returned ValidationException: outputConfig unsupported. No fallback or enforcement was enabled; neither probe establishes successful full live reconciliation.
- **Commands exercised:** uv sync --locked --python 3.12 --no-editable; Ruff check and format --check; pytest -q; project-review --smoke, --check (disposable index), and --status. See [operating instructions](../README.md) for the repeatable commands and model override.

### Initial handoff (historical)

Final Windows validation: 27 offline tests passed; Ruff lint and format checks passed; all 116 initialized capability rows passed local validation.

Implementation is available for human review. Phase close is not requested: resolve model access, repeat the three-pass synthetic smoke, then run a read-only staged preview and close audit. Enable the hook only after successful checks. Windows Git was exercised; Linux execution was not independently observed. The real index and hook configuration were left untouched.

### Amendments and decisions

A01 | Approved change: default to us.amazon.nova-2-lite-v1:0 in us-east-2; use prompt JSON with strict local validation and bounded retries for that model, retaining native output for compatible models | User verified Nova via AWS CLI; earlier Converse probe rejected outputConfig | FND-03 | Supersedes the Sonnet default and native-only adapter described in Foundation verification

A02 | Approved change: add compact, timed reviewer terminal progress, redacted diagnostics, and explicit final decisions, with optional verbose diagnostics | Raw model dictionaries and generic failures obscured the next action | FND-02–FND-05 | Presentation only; review decisions, prompts, acceptance criteria, staging, and the active phase are unchanged.

A03 | Approved change: allow bounded append-only multiline evidence in an existing authorized phase evidence section, and identify invalid impact fields without echoing their values | Phase 01 review repeatedly proposed multiline evidence that the one-line operation validator rejected | FND-03–FND-05 | Replaces the phase-evidence single-line restriction only; backlog, handoff, and project edits remain single-line.

### A01 verification

The Nova path omits outputConfig and accepts one JSON object, optionally fenced. It rejects duplicate keys, extra fields and invalid types with at most three generation attempts. The native path still requests provider-enforced JSON and validates the result locally. All three synthetic response contracts passed live on the Nova profile in Ohio. Anthropic enrollment is no longer needed for the default reviewer; the earlier blocker applies only to the former model. The backlog handoff remains reviewer-owned.

Ruff lint and format checks passed. In a disposable repository, project-review --smoke and project-review --check both exited 0 on the final adapter, and pytest passed all 29 tests. The live staged preview disclosed that uv.lock was excluded from model input; the staged checks still ran. The preview left the fixture working tree unchanged and was not a phase-close audit. No commit was created and enforcement was not enabled.

### Enforcement verification

In a disposable Git repository with a synthetic policy and the real hook, a staged failing pytest fixture blocked an actual commit before model review. After restoring the passing test, live Nova reconciliation proposed a backlog row update. The first documentation commit stopped: only the guide was staged, and the proposed backlog edit was unstaged. After inspecting the patch and staging that row, the actual retry created disposable commit 3627589 containing only the guide and reviewed backlog update. Hashes of an unrelated unstaged file and an untracked file were unchanged. No project changes were committed.

The real installer initially refused an invalid proposal and left the hook inactive. On retry, its synthetic smoke and staged preview passed using an alternate index; Git reported the clone-local hook path as `.githooks` and reviewer status was active. The real index and project HEAD remained unchanged.

### Close audit

The first live read-only Phase 0 close audit ran from an alternate index after the enforcement exercise. Nova returned all 12 acceptance rows as met; the command exited 0 and disclosed that the lockfile was excluded from model input. Human verification withheld closure because the backlog then still named Anthropic access as the active blocker. The handoff correction and repository-only evidence are recorded below.

### Repository-only resume

The handoff follows the startup order in [AGENTS.md](../AGENTS.md). The active record is Phase 00, the foundation review and handoff. [PROJECT.md](../PROJECT.md) keeps the foundation separate from application work. Evidence for FND-01 through FND-05 is linked in the [backlog](../BACKLOG.md): repository-only handoff, staged isolation and checks, live Nova 2 Lite in Ohio, a real hook stop and retry in disposable Git, and phase-close review.

Phase 1 (Phase 01) is the next implementation objective. Obtain its approved brief for CHAT-01 through CHAT-04: Converse CLI and streaming, session history and reset, timing and token metrics, bounded timeouts, and offline tests. All four capabilities remain Planned. No approved Phase 1 brief is present in this checkout, so Phase 00 remains the active link rather than pointing at a nonexistent file. Anthropic enrollment is not a blocker for the default model. Linux hook execution has not been independently observed.

### Final verification

The repository-only check followed policy, handoff, product direction, active phase, and capability evidence links without using chat history. It identified five verified foundation capabilities and four planned Phase 1 capabilities. Ruff lint and format checks passed and all 29 tests passed.

The governing close inventory is the 12 acceptance test rows under section A.6, not the five foundation backlog capability rows or the historical verification notes. A01 changes the default model and response mode, not those acceptance tests. For the inventory and the criterion findings, use the exact same requirement label: the acceptance test title, then ` | `, then the required result, all copied from that row.

### Conclusion

The final read-only Nova 2 Lite audit in us-east-2 exited 0 against an alternate index: all 12 approved acceptance rows were reported met. Earlier reruns failed closed on a prohibited phase edit proposal and a mismatch between the model passes' criterion labels. The final result included the corrected handoff. The lockfile remained excluded from model input, and local staged checks passed.

Phase 00's acceptance checks are complete. Phase 01 is the next implementation objective and has not been started; resume from its approved brief once available. The project index and HEAD were not changed.

### A02 terminal reporting verification

The reviewer now prints flushed, timed stages in execution order and ends with a decision and next action. `uv run project-review --check --verbose` adds redacted diagnostic metadata such as subprocess exit codes and exception types; it does not print raw responses, proposed text, or child-process logs. The hook still leaves generated documentation edits unstaged for human review.

Ruff lint, Ruff formatting, and all 57 offline tests passed. The terminal-reporting tests demonstrated a successful commit gate, a read-only preview, skipped verification and writes where not applicable, local/model/validation failures, unresolved requirements, and a human-review block. They used mocked checks and Bedrock responses in disposable Git repositories and verified that the index did not change. No live model run was required for this presentation-only change.

### A03 evidence-section validation

The reviewer can append plain Markdown paragraphs and lists to an existing, unambiguous implementation and evidence section. Additions are limited to 24 lines and 3,072 UTF-8 bytes per phase per review. The approved plan and conclusion are not replaced, and headings, structural markup, control markers, and sensitive-looking content are rejected. Proposals still pass the same bounded reconciliation and human-review gates; preview does not write changes.
