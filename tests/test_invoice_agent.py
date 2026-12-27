import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event

import pytest
from strands.models.model import Model

from invoice_agent.runtime import (
    MODEL_LIMIT,
    TOOL_LIMIT,
    Budget,
    BudgetExceeded,
    InvoiceAgent,
)
from invoice_agent.service import InvoiceService, Refusal, Task

REQUEST = "Check DEMO-17 and send a follow-up if the balance exceeds $50."


class ScriptedModel(Model):
    def __init__(self, steps):
        self.steps = iter(steps)
        self.calls = 0
        self.requests = []

    def update_config(self, **kwargs):
        pass

    def get_config(self):
        return {}

    def structured_output(self, *args, **kwargs):
        raise NotImplementedError

    async def stream(self, messages, *args, **kwargs):
        self.calls += 1
        self.requests.append(list(messages))
        step = next(self.steps)
        yield {"messageStart": {"role": "assistant"}}
        if isinstance(step, tuple):
            name, invoice = step
            yield {
                "contentBlockStart": {
                    "contentBlockIndex": 0,
                    "start": {
                        "toolUse": {"name": name, "toolUseId": f"tool-{self.calls}"}
                    },
                }
            }
            delta = {"toolUse": {"input": json.dumps({"invoice_id": invoice})}}
        else:
            delta = {"text": step}
        yield {"contentBlockDelta": {"contentBlockIndex": 0, "delta": delta}}
        yield {"contentBlockStop": {"contentBlockIndex": 0}}
        yield {
            "messageStop": {
                "stopReason": "tool_use" if isinstance(step, tuple) else "end_turn"
            }
        }


def steps(invoice="DEMO-17"):
    return [
        ("lookup_invoice", invoice),
        ("draft_follow_up", invoice),
        ("simulate_send", invoice),
        "Request handled.",
    ]


def prepared(service):
    task = Task.from_input(REQUEST)
    service.lookup(task, "DEMO-17")
    service.draft(task, "DEMO-17")
    return task, service.prepare(task, "DEMO-17")


def test_real_strands_interrupt_denial_approval_duplicate_and_reset():
    service = InvoiceService()
    model = ScriptedModel(steps() * 3 + ["General answer."])
    session = InvoiceAgent(service, model)
    reviewed = []

    def deny(draft):
        reviewed.append(draft)
        assert not service.outbox
        return False

    assert asyncio.run(session.run(REQUEST, deny))[1] is None
    assert not service.outbox
    assert reviewed[0].recipient == "supplier@example.invalid"
    assert reviewed[0].amount == 8500
    assert "$85.00" in reviewed[0].body and "DEMO-17" in reviewed[0].subject
    assert "8500" in str(model.requests[1])

    def approve(draft):
        assert draft == reviewed[0]
        assert not service.outbox
        assert session.budget.calls == 3
        return True

    receipt = asyncio.run(session.run(REQUEST, approve))[1]
    assert receipt.startswith("SIM-")
    assert session.budget.calls == 4 and session.budget.tools == 4
    session.reset()
    assert not session.agent.messages
    assert (
        asyncio.run(
            session.run(REQUEST, lambda draft: pytest.fail("Duplicate must not prompt"))
        )[1]
        == receipt
    )
    assert len(service.outbox) == 1
    assert (
        asyncio.run(
            session.run(
                "What is a credit?", lambda draft: pytest.fail("Unexpected approval")
            )
        )[1]
        is None
    )
    assert session.budget.tools == 0


@pytest.mark.parametrize("invoice_id", ["DEMO-18", "DEMO-19", "DEMO-20", "DEMO-99"])
def test_ineligible_or_unauthorized_never_prompts(invoice_id):
    service = InvoiceService()
    session = InvoiceAgent(service, ScriptedModel(steps(invoice_id)))
    prompt = f"Send a follow-up for {invoice_id}."
    asyncio.run(session.run(prompt, lambda draft: pytest.fail("Unexpected approval")))
    assert not service.outbox


def test_lookup_correction_and_explicit_intent():
    service = InvoiceService()
    task = Task.from_input("Check DEMO-17; do not send a follow-up.")
    with pytest.raises(Refusal):
        service.lookup(task, "bad")
    assert service.lookup(task, "DEMO-17") == 8500
    with pytest.raises(Refusal, match="explicit send"):
        service.draft(task, "DEMO-17")
    with pytest.raises(Refusal):
        service.lookup(task, "DEMO-12")
    with pytest.raises(Refusal, match="correction exhausted"):
        service.lookup(task, "DEMO-17")


@pytest.mark.parametrize(
    "change", ["recipient", "body", "balance", "expiry", "no-grant", "denial"]
)
def test_exact_approval_failures(change):
    ticks = [0]
    service = InvoiceService(clock=lambda: ticks[0])
    task, approval = prepared(service)
    if change != "no-grant":
        service.decide(task, approval, change != "denial")
    if change == "recipient":
        service.contacts[("hospital-demo", "lab")] = "new@example.invalid"
    elif change == "body":
        task.draft = replace(task.draft, body="Different body")
    elif change == "balance":
        service.invoices["DEMO-17"] = replace(service.invoices["DEMO-17"], payments=1)
    elif change == "expiry":
        ticks[0] = 121
    with pytest.raises(Refusal):
        service.send(task, "DEMO-17", approval)
    assert not service.outbox


def test_concurrent_reservation_and_uncertain_outcome(monkeypatch):
    service = InvoiceService()
    task, approval = prepared(service)
    other, second = prepared(service)
    service.decide(task, approval, True)
    service.decide(other, second, True)
    started, release = Event(), Event()
    write = service._write

    def wait_for_other(payload):
        started.set()
        assert release.wait(3)
        return write(payload)

    monkeypatch.setattr(service, "_write", wait_for_other)
    with ThreadPoolExecutor() as pool:
        receipt = pool.submit(service.send, task, "DEMO-17", approval)
        try:
            assert started.wait(3)
            with pytest.raises(Refusal, match="pending or uncertain"):
                service.send(other, "DEMO-17", second)
        finally:
            release.set()
        completed = receipt.result()
        assert service.prepare(other, "DEMO-17") == completed
    assert len(service.outbox) == 1

    service = InvoiceService()
    task, approval = prepared(service)
    service.decide(task, approval, True)

    def fail(payload):
        raise OSError("fixture failure")

    monkeypatch.setattr(service, "_write", fail)
    with pytest.raises(Refusal, match="uncertain"):
        service.send(task, "DEMO-17", approval)
    other = Task.from_input(REQUEST)
    service.lookup(other, "DEMO-17")
    service.draft(other, "DEMO-17")
    with pytest.raises(Refusal, match="Do not retry"):
        service.prepare(other, "DEMO-17")
    assert not service.outbox


def test_repeated_bad_calls_and_concurrent_counter():
    model = ScriptedModel([("lookup_invoice", "invalid")] * (MODEL_LIMIT + 2))
    session = InvoiceAgent(InvoiceService(), model)
    with pytest.raises(BudgetExceeded):
        asyncio.run(
            session.run(REQUEST, lambda draft: pytest.fail("Unexpected approval"))
        )
    assert session.budget.calls == model.calls == MODEL_LIMIT
    assert session.budget.tools == MODEL_LIMIT

    budget = Budget()
    budget.started = budget.clock()

    def attempt(_):
        try:
            budget.take("tools", TOOL_LIMIT)
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor() as pool:
        assert sum(pool.map(attempt, range(20))) == TOOL_LIMIT
    assert not budget.usage
    budget.observe({"outputTokens": 0})
    assert budget.usage == {"outputTokens": 0}


def test_exiting_at_interrupt_clears_pending_and_conversation():
    service = InvoiceService()
    session = InvoiceAgent(service, ScriptedModel(steps()[:3]))

    def exit_prompt(draft):
        raise EOFError

    with pytest.raises(EOFError):
        asyncio.run(session.run(REQUEST, exit_prompt))
    assert session.task is None
    assert not service.outbox and not session.agent.messages
