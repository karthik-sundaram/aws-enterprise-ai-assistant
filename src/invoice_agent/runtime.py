"""Strands integration and per-request limits, independent of terminal I/O."""

import asyncio
import os
from contextvars import ContextVar
from threading import Lock
from time import monotonic

from botocore.config import Config
from strands import Agent, tool
from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent
from strands.models import BedrockModel
from strands.tools.executors import SequentialToolExecutor
from strands.types.exceptions import EventLoopException
from strands.types.tools import ToolContext

from enterprise_chat.bedrock import DEFAULT_MODEL, DEFAULT_REGION, MAX_TOKENS

from .service import Refusal, Task

APPROVAL_INTERRUPT = "invoice_approval"
MODEL_LIMIT = 5
TOOL_LIMIT = 10
ACTIVE_SECONDS = 60
CURRENT_BUDGET = ContextVar("invoice_agent_budget")
SYSTEM = (
    "You are a concise assistant for synthetic invoices. Use lookup_invoice for an "
    "invoice ID explicitly supplied in the current user request, never invent or "
    "correct an ID by guessing. Ask for clarification after a failed correction. "
    "For an explicit send request, call lookup_invoice, then draft_follow_up, then "
    "simulate_send for the same ID, each in its own turn. Do not stop at draft; "
    "simulate_send pauses for human approval. Do not ask the user to approve in "
    "chat or claim a send without a tool receipt. Do not retry denied, ineligible, "
    "or uncertain sends. Answer general questions without tools when possible."
)


class BudgetExceeded(RuntimeError):
    """A request exhausted its active time or dispatch budget."""


class Budget:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.calls = self.tools = self.requests = 0
        self.elapsed = 0.0
        self.started = None
        self.usage = {}

    def remaining(self):
        active = 0 if self.started is None else self.clock() - self.started
        return ACTIVE_SECONDS - self.elapsed - active

    def take(self, field, limit):
        with self.lock:
            if (
                self.started is None
                or self.remaining() <= 0
                or getattr(self, field) >= limit
            ):
                raise BudgetExceeded("Request budget exhausted.")
            setattr(self, field, getattr(self, field) + 1)

    def observe(self, usage):
        for field in ("inputTokens", "outputTokens"):
            if isinstance(usage.get(field), int):
                self.usage[field] = self.usage.get(field, 0) + usage[field]


class MeteredBedrock(BedrockModel):
    async def stream(self, *args, **kwargs):
        budget = CURRENT_BUDGET.get()
        async for event in super().stream(*args, **kwargs):
            budget.observe(event.get("metadata", {}).get("usage", {}))
            yield event


def bedrock_model():
    model = MeteredBedrock(
        region_name=os.getenv("AWS_REGION", DEFAULT_REGION),
        model_id=os.getenv("CHAT_MODEL_ID", DEFAULT_MODEL),
        max_tokens=MAX_TOKENS,
        streaming=False,
        use_native_token_count=False,
        boto_client_config=Config(
            connect_timeout=3,
            read_timeout=12,
            retries={"mode": "standard", "total_max_attempts": 1},
        ),
    )

    def before_send(**kwargs):
        # Count actual dispatches too, including any SDK compatibility fallback.
        CURRENT_BUDGET.get().take("requests", MODEL_LIMIT)

    model.client.meta.events.register("before-send.bedrock-runtime", before_send)
    return model


def tool_error(exc):
    return {"ok": False, "error": str(exc)}


class InvoiceAgent:
    def __init__(self, service, model, clock=monotonic):
        self.service = service
        self.clock = clock
        self.task = None
        self.budget = None

        @tool
        def lookup_invoice(invoice_id: str) -> dict:
            """Look up the outstanding cents for a synthetic invoice supplied by the user."""
            try:
                return {
                    "ok": True,
                    "balance_cents": service.lookup(self.task, invoice_id),
                }
            except Refusal as exc:
                return tool_error(exc)

        @tool
        def draft_follow_up(invoice_id: str) -> dict:
            """Prepare the trusted follow-up draft for this invoice, without sending."""
            try:
                service.draft(self.task, invoice_id)
                return {"ok": True, "draft_ready": True}
            except Refusal as exc:
                return tool_error(exc)

        @tool(context=True)
        def simulate_send(invoice_id: str, tool_context: ToolContext) -> dict:
            """Request human approval, then simulate one follow-up for this invoice."""
            try:
                pending = service.prepare(self.task, invoice_id)
                if isinstance(pending, str):
                    return {"ok": True, "receipt": pending, "duplicate": True}
                approved = tool_context.interrupt(
                    APPROVAL_INTERRUPT, reason=pending.version
                )
                if approved is not True:
                    return {"ok": False, "error": "Human approval denied."}
                return {
                    "ok": True,
                    "receipt": service.send(self.task, invoice_id, pending),
                }
            except Refusal as exc:
                return tool_error(exc)

        self.agent = Agent(
            model=model,
            tools=[lookup_invoice, draft_follow_up, simulate_send],
            system_prompt=SYSTEM,
            callback_handler=None,
            context_manager=False,
            tool_executor=SequentialToolExecutor(),
            retry_strategy=None,
            hooks=[self],
        )
        self.initial = self.agent.take_snapshot(preset="session")

    def register_hooks(self, registry):
        registry.add_callback(BeforeModelCallEvent, self.before_model)
        registry.add_callback(BeforeToolCallEvent, self.before_tool)

    def before_model(self, event):
        self.budget.take("calls", MODEL_LIMIT)

    def before_tool(self, event):
        self.budget.take("tools", TOOL_LIMIT)
        args = event.tool_use.get("input", {})
        if event.tool_use["name"] == "lookup_invoice" and (
            not isinstance(args, dict)
            or set(args) != {"invoice_id"}
            or not isinstance(args.get("invoice_id"), str)
        ):
            try:
                self.service.lookup(self.task, "")
            except Refusal as exc:
                event.cancel_tool = str(exc)

    async def _invoke(self, prompt):
        budget = self.budget
        budget.started = self.clock()
        scope = CURRENT_BUDGET.set(budget)
        try:
            async with asyncio.timeout(budget.remaining()):
                return await self.agent.invoke_async(prompt)
        except EventLoopException as exc:
            if isinstance(exc.__cause__, BudgetExceeded):
                raise BudgetExceeded("Request budget exhausted.") from None
            raise
        finally:
            budget.elapsed += self.clock() - budget.started
            budget.started = None
            CURRENT_BUDGET.reset(scope)

    async def run(self, prompt, approve):
        if self.task is not None:
            raise RuntimeError("An invoice request is already active.")
        checkpoint = self.agent.take_snapshot(preset="session")
        task = self.task = Task.from_input(prompt)
        self.budget = Budget(self.clock)
        completed = False
        try:
            result = await self._invoke(prompt)
            while result.stop_reason == "interrupt":
                pending = task.pending
                interrupts = result.interrupts or []
                if (
                    pending is None
                    or len(interrupts) != 1
                    or interrupts[0].name != APPROVAL_INTERRUPT
                    or interrupts[0].reason != pending.version
                ):
                    raise Refusal("Approval could not be matched; no send authorized.")
                decision = self.service.decide(task, pending, approve(pending.draft))
                result = await self._invoke(
                    [
                        {
                            "interruptResponse": {
                                "interruptId": interrupts[0].id,
                                "response": decision,
                            }
                        }
                    ]
                )
            completed = True
            return str(result), task.receipt
        finally:
            self.service.close(task)
            self.task = None
            if not completed:
                self.agent.load_snapshot(checkpoint)

    def reset(self):
        if self.task is not None:
            self.service.close(self.task)
        self.agent.load_snapshot(self.initial)
