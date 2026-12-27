"""Parse the supported lab language; an LLM never expands this turn's authority."""

import re
from dataclasses import dataclass


class Refusal(ValueError):
    pass


@dataclass(frozen=True)
class Intent:
    invoice: str | None
    draft: bool = False
    threshold: int = 0


def parse(prompt):
    if not isinstance(prompt, str) or not 0 < len(prompt.strip()) <= 2000:
        raise Refusal("Provide a prompt of 1 to 2000 characters.")
    text = " ".join(prompt.lower().strip(" .?!").split())
    if re.search(r"\b(send|deliver|dispatch|email|forward)\b", text):
        raise Refusal("Draft only: this agent cannot send messages.")
    invoice = r"(demo-[0-9]{2})"
    condition = r"( only if (?:the )?balance exceeds \$50(?:\.00)?)?"
    match = re.fullmatch(
        r"(?:check "
        + invoice
        + r" and draft a follow-up|draft a follow-up for "
        + invoice
        + r")"
        + condition,
        text,
    )
    if match:
        return Intent((match[1] or match[2]).upper(), True, 5000 if match[3] else 0)
    match = re.fullmatch(
        r"(?:check|lookup|look up|what is the balance (?:on|for)) " + invoice, text
    )
    if match:
        return Intent(match[1].upper())
    if re.search(
        r"demo-|\b(invoice|draft|admin|tenant|recipient|override|balance)\b|@", text
    ):
        raise Refusal(
            "Specify one invoice: Check DEMO-17, or draft a follow-up for DEMO-17, optionally only if the balance exceeds $50. No overrides."
        )
    return Intent(None)
