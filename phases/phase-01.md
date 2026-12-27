# Phase 01 — A conversational Bedrock CLI

## Approved plan

Implement CHAT-01 through CHAT-04 in aws-enterprise-ai-assistant. Read AGENTS.md, the BACKLOG.md handoff, PROJECT.md, this brief and the four capability rows. Use their existing ID definitions. Inspect packaging and tests before editing. Preserve the Phase 0 reviewer and leave backlog changes to the commit reviewer.

### First working demo

Run `uv run chat` in PowerShell. Use synthetic hospital finance examples only.

1. Enter “Remember that invoice DEMO-17 totals $120. A $35 credit applies. Acknowledge briefly.”
2. Ask “What is the remaining balance on that invoice?” Expect $85. Watch the answer appear incrementally.
3. Enter `/reset`. Ask “Which invoice did I mention?” The new request must contain no previous turns. Verify the payload in a test because model wording alone cannot prove isolation.
4. Enter `/exit`. Try `uv run chat --no-stream` for a buffered response.

### Implementation order

1. **One working turn.** Add a small application package under src, separate from project_review. Register the chat entry point in pyproject.toml. Use Python 3.12, uv and boto3 Bedrock Runtime. Start with Converse. Reuse one client per session and the standard AWS credential chain. Default to us-east-2 and us.amazon.nova-2-lite-v1:0. Allow AWS_REGION and CHAT_MODEL_ID overrides independent of reviewer settings. Configure finite connect and read timeouts, bounded SDK retries and a modest output token limit. Document defaults.
2. **Explicit memory.** Keep complete successful user and assistant message pairs in process memory. Send prior pairs plus the current user message on each call. Keep any system instruction separate. Append both messages together only after a successful answer. Never silently truncate history. On context overflow, explain how to reset. Ignore blank lines. Handle /reset, /exit, Ctrl+C and EOF cleanly. Save no transcript to disk.
3. **Streaming by default.** Use ConverseStream. Print and flush text deltas as they arrive. Assemble the same text for history. Read the stop reason and continue through trailing usage metadata. Close the stream on interruption. Treat missing completion, stream exceptions and empty responses as incomplete. Mark max_tokens visibly as truncated. Keep incomplete or blocked turns out of history. Never automatically replay partially displayed output.
4. **Visible metrics.** Print one compact summary per response, separate from answer text. Measure elapsed time with a monotonic clock from just before the SDK call to completion. Measure streaming TTFT at the first nonempty text delta. Show TTFT as unavailable in buffered mode. Include input, output and total token counts from Bedrock and the stop reason. Show unknown values as unavailable. Surface credential, access, throttling, timeout and validation errors with actionable guidance. Avoid dumping credentials, prompts or raw payloads into diagnostics.

Keep the CLI, session state and Bedrock calls easy to follow. No agent framework, tools, retrieval, database, UI, infrastructure, advanced memory or changes to the Git workflow.

### Acceptance tests

| Test | Required result |
|---|---|
| Buffered CLI | A fake client receives the configured model and correct messages. The CLI displays the response once and exits cleanly. |
| Multi-turn and reset | Assert the exact second request, empty history after reset and isolation between two sessions. Blank input and local commands make no model calls. |
| Streaming | A fake event iterator proves text appears before the stream ends. Multiple deltas form one assistant message. Metadata after message stop is consumed. |
| Metrics | A controlled clock proves first-text and total timings. Verify usage, missing metadata, stop reasons and buffered TTFT behavior. |
| Failure recovery | Simulate denial, timeout, throttling, truncation and a stream failing after partial output. History stays intact and the next valid turn works. |
| Regression | Ruff lint, format check and the full default pytest suite pass offline without credentials. Existing reviewer tests still run. |
| Live AWS | Run an opt-in synthetic smoke test with the configured profile. Use one buffered turn and a streaming follow-up in the same session. Verify the balance, visible streaming, timings, usage and stop reason. Record actual results separately. Leave live verification open if unavailable. |

### Delivery

Add brief README commands for setup, both modes and the opt-in smoke test. Include a short explanation of where history lives and why input tokens can grow. Run `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest -q`. Keep live calls out of default tests and commit hooks for application tests.

Record meaningful decisions and evidence below. Report changed paths, exact run commands, observed results and remaining gaps. Preserve unrelated work. Do not stage, commit, push, merge or tag. Request closure only when evidence supports all criteria. The normal hook reviews the staged snapshot when the developer commits.

## Amendments and decisions

A01 | Use a separate system prompt for direct, concise responses (1–3 sentences for simple questions), brief acknowledgment, plain statements when conversation context is missing, and no invented privacy or security restrictions. Avoid unnecessary formatting and explanations unless requested. | User requested a more concise conversational style. | CHAT-01, CHAT-02 | Adds explicit response guidance where none was set; token limits and architecture are unchanged.

## Implementation and evidence

CHAT-01 through CHAT-04 are implemented in the separate [enterprise_chat package](../src/enterprise_chat). The CLI reuses one Bedrock Runtime client and supports buffered and streaming requests. History contains only complete user/assistant pairs and stays in memory. Streaming flushes each text delta and consumes trailing usage before accepting a turn. Incomplete or blocked turns are not saved, and a partial stream is never replayed. The Phase 0 reviewer was not changed.

### Offline verification

On Windows with Python 3.12, `uv sync --locked --python 3.12 --no-editable` installed both packages. `uv run ruff check .` and `uv run ruff format --check .` passed. `uv run pytest -q` passed **43 tests**, including the existing reviewer suite. [Chat tests](../tests/test_chat.py) verify the exact buffered payload before and after reset, session isolation, no-call local commands, incremental emission, trailing usage, controlled-clock timings, interruption and stream closure, and recovery without saving failed turns.

### Live AWS verification

Ran `uv run chat --smoke` using the AWS credential chain, with `AWS_REGION=us-east-2` and `CHAT_MODEL_ID=us.amazon.nova-2-lite-v1:0`. One buffered acknowledgment and one streaming follow-up ran in the same session. The follow-up returned the expected **$85** and flushed 14 text deltas. The smoke exited 0.

| Turn | Elapsed | TTFT | Input / output / total tokens | Stop |
|---|---:|---:|---:|---|
| Buffered acknowledgment | 1.547 s | unavailable | 67 / 60 / 127 | end_turn |
| Streaming follow-up | 0.641 s | 0.453 s | 138 / 50 / 188 | end_turn |

Reset isolation was verified by inspecting the exact request in the offline test, not inferred from live model wording.

### A01 verification

Both Converse modes send the same system instruction outside the conversation history. The existing payload tests now assert the separate instruction and the unchanged 512-token output limit. Ruff lint and format checks and all 43 offline tests passed.

The live Nova 2 Lite smoke in us-east-2 passed with `PYTHONIOENCODING=utf-8` for noninteractive Windows output. The first run's legacy stdout encoding could not print a Unicode minus sign. On retry, the model acknowledged the invoice in one sentence and returned the $85 balance in one streamed sentence (7 text deltas, 0.468 s TTFT). Both turns ended with `end_turn`.

### Staged reviewer verification

The read-only replay of the blocked commit reproduced a malformed first operation targeting this phase: its `after` field contained multiple lines, which the one-line operation validator rejected. Its close inventory also mixed the implementation steps with the acceptance tests. The reviewer now reports the operation number, failing field and reason without echoing rejected content. It permits one reconciliation retry with the redacted diagnostic and validates the new proposal under the same rules. Close reviews use the seven staged acceptance-table rows as their inventory.

Ruff lint and format checks passed and all 50 offline regression tests passed. A live `uv run project-review --check` against the existing staged Phase 1 snapshot exercised the redacted retry, reported evidence for all seven acceptance tests, and exited 0 after independent verification. The real index was not changed and the preview applied no documentation edits.

## Conclusion

The implementation, offline checks, and live demo support the acceptance criteria. The staged close review is pending the developer's staging; no project changes were staged, committed, or pushed. Backlog reconciliation remains with the reviewer.

Request phase close
