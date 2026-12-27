"""One isolated Strands turn. Never accept invoice facts from the model."""

import asyncio
import logging
import os
import re
from time import monotonic
from uuid import uuid4

from botocore.config import Config
from strands import Agent, tool
from strands.hooks import AfterModelCallEvent, BeforeModelCallEvent, BeforeToolCallEvent
from strands.models import BedrockModel
from strands.tools.executors import SequentialToolExecutor

from .events import emit, safe_id
from .gateway import connect
from .policy import Refusal, parse

DEFAULT_MODEL = "us.amazon.nova-2-lite-v1:0"
ID = re.compile(r"[0-9a-f]{32}")
SYSTEM = (
    "Draft-only synthetic invoice assistant. Never send or claim delivery. For invoice "
    "requests use lookup_invoice first, then draft_follow_up only when requested and eligible. "
    "Use the exact invoice ID from this turn. Do not retry errors. Return the grounded tool "
    "answer verbatim; answer general questions briefly without inventing invoice data."
)


def model_factory(region):
    return BedrockModel(
        region_name=region,
        model_id=os.getenv("CHAT_MODEL_ID", DEFAULT_MODEL),
        streaming=False,
        max_tokens=512,
        use_native_token_count=False,
        boto_client_config=Config(
            connect_timeout=3, read_timeout=15, retries={"total_max_attempts": 1}
        ),
    )


class Turn:
    def __init__(self, correlation):
        self.correlation = correlation
        self.calls = self.tools = 0
        self.model_start = self.start = monotonic()
        self.balance = self.draft = None
        self.error = None

    def log(self, event, start, status, **fields):
        emit(event, start, status, correlation_id=self.correlation, **fields)

    def register_hooks(self, registry):
        registry.add_callback(BeforeModelCallEvent, self.before_model)
        registry.add_callback(AfterModelCallEvent, self.after_model)
        registry.add_callback(BeforeToolCallEvent, self.before_tool)

    def before_model(self, event):
        if self.calls >= 5 or self.error:
            raise ValueError("Request stopped")
        self.calls += 1
        self.model_start = monotonic()
        self.log("model_call", self.model_start, "start", attempt=self.calls)

    def after_model(self, event):
        self.log(
            "model_complete",
            self.model_start,
            "error" if event.exception else "ok",
            attempt=self.calls,
        )

    def before_tool(self, event):
        if self.tools >= 6 or self.error:
            raise ValueError("Request stopped")
        self.tools += 1
        self.log(
            "tool_selection",
            monotonic(),
            "selected",
            attempt=self.tools,
            tool=event.tool_use["name"]
            if event.tool_use["name"] in {"lookup_invoice", "draft_follow_up"}
            else "unknown",
        )

    async def execute(self, prompt, intent, gateway, model):
        async def call(action, invoice_id):
            start = monotonic()
            status = "error"
            request_id = None
            try:
                if not intent.invoice or invoice_id != intent.invoice:
                    raise ValueError("Unauthorized tool input")
                if action == "draft" and (
                    not intent.draft
                    or self.balance is None
                    or self.balance <= intent.threshold
                ):
                    raise ValueError("Unauthorized draft")
                data = await gateway.call(action, invoice_id)
                request_id = safe_id(data.get("lambda_request_id"))
                if "error" in data:
                    self.error = (
                        "Invoice unavailable."
                        if data["error"] == "unavailable"
                        else "Invoice tool rejected the request."
                    )
                    raise ValueError("Tool refused")
                if (
                    data.get("invoice_id") != invoice_id
                    or data.get("currency") != "USD"
                    or type(data.get("balance_cents")) is not int
                ):
                    raise ValueError("Invalid invoice result")
                if action == "lookup":
                    self.balance = data["balance_cents"]
                else:
                    if (
                        data["balance_cents"] != self.balance
                        or data.get("status") != "draft_only"
                        or not all(
                            isinstance(data.get(k), str) and 0 < len(data[k]) <= 1000
                            for k in ("recipient", "subject", "body")
                        )
                    ):
                        raise ValueError("Invalid draft result")
                    self.draft = f"Draft only — not sent.\nTo: {data['recipient']}\nSubject: {data['subject']}\n{data['body']}"
                status = "ok"
                return data
            except Exception:
                self.error = (
                    self.error or "Invoice tool unavailable. No draft was delivered."
                )
                return {"error": "tool_failed"}
            finally:
                self.log(
                    "tool_complete",
                    start,
                    status,
                    attempt=self.tools,
                    tool=action,
                    lambda_request_id=request_id,
                )

        @tool
        async def lookup_invoice(invoice_id: str) -> dict:
            """Retrieve the balance through the invoice Gateway."""
            return await call("lookup", invoice_id)

        @tool
        async def draft_follow_up(invoice_id: str) -> dict:
            """Generate a draft only via Gateway, after a permitted lookup."""
            return await call("draft", invoice_id)

        agent = Agent(
            model=model,
            tools=[lookup_invoice, draft_follow_up] if intent.invoice else [],
            system_prompt=SYSTEM,
            hooks=[self],
            callback_handler=None,
            retry_strategy=None,
            context_manager=False,
            tool_executor=SequentialToolExecutor(),
        )
        result = await agent.invoke_async(prompt)
        if self.error or result.stop_reason != "end_turn":
            raise ValueError("Incomplete turn")
        if not intent.invoice:
            answer = str(result)
            if re.search(r"\$|\bDEMO-|\b(sent|delivered)\b", answer, re.I):
                raise Refusal(
                    "Provide an explicit invoice lookup or draft request. No messages are sent."
                )
            return answer
        if self.balance is None:
            raise ValueError("Missing remote lookup")
        amount = f"{'-' if self.balance < 0 else ''}${abs(self.balance) // 100}.{abs(self.balance) % 100:02d}"
        if intent.draft and self.balance > intent.threshold and not self.draft:
            raise ValueError("Missing remote draft")
        return self.draft or f"{intent.invoice}: {amount} outstanding." + (
            " No draft: balance does not meet the condition." if intent.draft else ""
        )


async def handle(payload, *, gateway_factory=connect, make_model=model_factory):
    correlation = payload.get("correlation_id") if isinstance(payload, dict) else None
    valid = isinstance(correlation, str) and ID.fullmatch(correlation)
    turn = Turn(correlation if valid else uuid4().hex)
    turn.log("start", turn.start, "start")
    ok = False
    try:
        if not valid or set(payload) != {"correlation_id", "prompt"}:
            raise Refusal("Invalid request envelope.")
        intent = parse(payload["prompt"])
        region = os.getenv("AWS_REGION", "us-east-2")
        async with asyncio.timeout(60):
            async with gateway_factory(
                os.environ["GATEWAY_URL"],
                region,
                os.environ["LOOKUP_TARGET"],
                os.environ["DRAFT_TARGET"],
            ) as gateway:
                answer = await turn.execute(
                    payload["prompt"], intent, gateway, make_model(region)
                )
        ok = True
    except Refusal as exc:
        answer = str(exc)
    except Exception:
        answer = turn.error or "Hosted agent or tools unavailable. Nothing was sent."
    if not ok:
        turn.log("failure", turn.start, "error")
    turn.log(
        "summary",
        turn.start,
        "ok" if ok else "error",
        model_calls=turn.calls,
        tool_calls=turn.tools,
    )
    return {
        "ok": ok,
        "answer": answer,
        "correlation_id": turn.correlation,
        "model_calls": turn.calls,
        "tool_calls": turn.tools,
    }


# The application logs only the allowlisted events above.
for namespace in ("strands", "mcp", "httpx2"):
    logger = logging.getLogger(namespace)
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
