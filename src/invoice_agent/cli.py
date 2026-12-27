"""Terminal interface to the synthetic invoice agent."""

import argparse
import asyncio
import logging

from .runtime import BudgetExceeded, InvoiceAgent, bedrock_model
from .service import InvoiceService, Refusal, money


def approve(draft):
    print(f"Simulated follow-up\nTo: {draft.recipient}\nAmount: {money(draft.amount)}")
    print(f"Subject: {draft.subject}\nBody: {draft.body}")
    return (
        input("Type approve to authorize this exact draft (anything else denies): ")
        .strip()
        .lower()
        == "approve"
    )


async def interactive():
    service = InvoiceService()
    session = InvoiceAgent(service, bedrock_model())
    print("Synthetic data only; no real messages are sent.")
    print("Try: Check DEMO-17 and send a follow-up if the balance exceeds $50.")
    print("Use /reset to clear conversation or /exit to quit.")
    while True:
        prompt = input("You> ").strip()
        if not prompt:
            continue
        if prompt == "/exit":
            return 0
        if prompt == "/reset":
            session.reset()
            print("Conversation cleared; simulated send ledger retained.")
            continue
        try:
            text, receipt = await session.run(prompt, approve)
            print(text)
            if receipt:
                print(
                    f"Simulated receipt: {receipt} | outbox entries: {len(service.outbox)}"
                )
            else:
                print(
                    f"No simulated send for this request | outbox entries: {len(service.outbox)}"
                )
        except (BudgetExceeded, TimeoutError):
            print("Request budget exhausted. No further actions were authorized.")
        except Refusal as exc:
            print(exc)
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:
            print(
                "The request could not complete. Check your AWS profile, model access, and connectivity."
            )
        finally:
            budget = session.budget
            if budget:
                print(
                    f"[model calls={budget.calls} tools={budget.tools} active={budget.elapsed:.2f}s "
                    f"observed input={budget.usage.get('inputTokens', 'unavailable')} "
                    f"output={budget.usage.get('outputTokens', 'unavailable')}]"
                )


def main():
    argparse.ArgumentParser(
        description="Run the opt-in synthetic Bedrock invoice demo."
    ).parse_args()
    # Do not emit SDK diagnostics containing model or tool payloads.
    logger = logging.getLogger("strands")
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    try:
        return asyncio.run(interactive())
    except (EOFError, KeyboardInterrupt):
        print("\nSession closed.")
        return 0
    except Exception:
        print(
            "Could not initialize Bedrock. Check AWS_PROFILE, AWS_REGION, and CHAT_MODEL_ID."
        )
        return 1
