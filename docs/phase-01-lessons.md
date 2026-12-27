# Phase 01 · Conversational chat with Amazon Bedrock

[Code snapshot · 290e956](https://github.com/karthik-sundaram/aws-enterprise-ai-assistant/commit/290e956b9d6d7b6cd1f4ba877990b54f6691449b) · CHAT-01–04 · Run commands from the repository root.

**How does the chatbot know which invoice you mean?** Python sends the previous conversation with each question. Bedrock generates the reply. Reusing the same AWS client saves setup work. The Python session supplies the memory.

## Follow one invoice through the code

Run `uv run chat` with AWS credentials configured. Use synthetic data.

| You enter | What the application sends |
|---|---|
| “Invoice DEMO-17 is $120 with a $35 credit.” | One user message. After a complete reply, Python saves the question and answer together. |
| “What is the outstanding balance?” | Three messages — the original invoice, the assistant’s reply and the new question. Nova has the context to answer **$85**. |
| `/reset` | No AWS request. Python clears the session history. |
| “What was the invoice number?” | Only this new question. The system instruction still applies. |

The $85 is a model-generated answer using the supplied figures. Phase 1 has no invoice database or calculator tool. A later tool can look up the actual balance.

## Where to look when you return

Start with **Session.ask**. Its two decisions explain most of the behavior.

```python
answer = self.backend.ask([*self._history, user], emit)
if answer.complete:
    self._history.extend((user, message("assistant", answer.text)))
```

| Question | Open this code |
|---|---|
| How does the command start? | [pyproject.toml](../pyproject.toml) maps `chat` to [cli.py](../src/enterprise_chat/cli.py) → `main()`. It creates one client and one session. |
| Where does memory live? | [session.py](../src/enterprise_chat/session.py) → `Session.ask()` and `reset()`. History lives in RAM and disappears on exit. |
| Which AWS services and settings matter? | [bedrock.py](../src/enterprise_chat/bedrock.py) → `Bedrock.from_environment()`. Boto3 uses the AWS credential chain and Bedrock Runtime. Defaults are `AWS_REGION=us-east-2` and `CHAT_MODEL_ID=us.amazon.nova-2-lite-v1:0`. |
| How do I change response style? | [prompt.py](../src/enterprise_chat/prompt.py) → `SYSTEM_PROMPT`. The adapter sends it separately from message history. It asks for concise replies. |
| Where do streaming and timing happen? | [bedrock.py](../src/enterprise_chat/bedrock.py) → `Bedrock.ask()` reads events. [cli.py](../src/enterprise_chat/cli.py) → `display_turn()` immediately prints each text fragment. |

## Read the numbers

In the [recorded live demo](../phases/phase-01.md#live-aws-verification), the streamed follow-up showed its first text after **0.453 s** and finished after **0.641 s**. The user could start reading 188 ms before completion. This is one observation, not a benchmark.

- **TTFT** measures time to the first nonempty text fragment. Buffered `converse()` returns the whole answer at once, so TTFT is unavailable.
- **Elapsed time** includes reading the stream through its last event. In `converse_stream()`, keep reading after `messageStop` because token usage can arrive later in `metadata`.
- **Input tokens** grew from 67 to 138 despite the shorter follow-up. Each saved reply becomes part of the next input. Concise answers help twice.
- **Stop reason** determines whether visible text becomes memory. Only nonblank replies ending in `end_turn` or `stop_sequence` qualify. At the 512-token output cap, `max_tokens` leaves the partial answer on screen and excludes both messages from history.

## Revisit in two minutes

```powershell
uv run pytest -q tests/test_chat.py  # Offline, inspect payloads and failure recovery
uv run chat --no-stream             # Live, buffered conversation
uv run chat --smoke                 # Live, two synthetic turns with a balance check
```

The offline [reset test](../tests/test_chat.py) checks the exact next request. That proves the old invoice was omitted even if the model guesses an invoice number. The smoke test exercises real AWS calls and can incur usage charges.

**If buffered chat works but streaming fails**, check access to `bedrock:InvokeModelWithResponseStream` alongside `bedrock:InvokeModel`. The client uses 5-second connect and 45-second read timeouts, with at most two SDK attempts. A failed partial stream is never automatically replayed.
