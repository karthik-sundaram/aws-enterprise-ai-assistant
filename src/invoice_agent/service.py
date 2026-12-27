"""Trusted invoice data, exact-payload approvals, and a process-local outbox."""

import re
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from uuid import uuid4

THRESHOLD = 5000
APPROVAL_SECONDS = 120
INVOICE_ID = re.compile(r"DEMO-[0-9]{2}")
SEND_REQUEST = re.compile(
    r"(?:check (DEMO-[0-9]{2}) and send a follow-up(?: if the balance exceeds \$50)?"
    r"|send a follow-up for (DEMO-[0-9]{2}))[.!]?",
    re.IGNORECASE,
)


class Refusal(ValueError):
    """A safe, actionable error suitable for tool output."""


@dataclass(frozen=True)
class Invoice:
    tenant: str
    cycle: str
    supplier: str
    billed: int
    credits: int = 0
    payments: int = 0

    @property
    def balance(self):
        return self.billed - self.credits - self.payments


@dataclass(frozen=True)
class Draft:
    actor: str
    tenant: str
    invoice_id: str
    cycle: str
    amount: int
    recipient: str
    subject: str
    body: str

    @property
    def key(self):
        return self.tenant, self.invoice_id, self.cycle


@dataclass(frozen=True)
class Approval:
    version: str
    draft: Draft
    expires: float


@dataclass
class Task:
    ids: frozenset[str]
    send_id: str | None
    active: bool = True
    denied: bool = False
    lookup_failures: int = 0
    seen: set[str] = field(default_factory=set)
    draft: Draft | None = None
    pending: Approval | None = None
    grant: Approval | None = None
    receipt: str | None = None

    @classmethod
    def from_input(cls, text):
        ids = frozenset(re.findall(r"\bDEMO-[0-9]{2}\b", text.upper()))
        intent = SEND_REQUEST.fullmatch(text.strip())
        return cls(ids, next(iter(ids)) if intent and len(ids) == 1 else None)


class InvoiceService:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.actor = "demo-analyst"
        self.tenants = {"demo-analyst": "hospital-demo"}
        self.invoices = {
            "DEMO-17": Invoice("hospital-demo", "2026-12", "lab", 12000, 3500),
            "DEMO-18": Invoice(
                "hospital-demo", "2026-12", "lab", 12000, payments=12000
            ),
            "DEMO-19": Invoice("hospital-demo", "2026-12", "lab", 5000),
            "DEMO-20": Invoice("other-hospital", "2026-12", "lab", 9200),
        }
        self.contacts = {("hospital-demo", "lab"): "supplier@example.invalid"}
        self.lock = Lock()
        self.ledger = {}
        self.outbox = []

    def _invoice(self, task, invoice_id):
        if (
            not task.active
            or not isinstance(invoice_id, str)
            or not INVOICE_ID.fullmatch(invoice_id)
            or invoice_id not in task.ids
        ):
            raise Refusal(
                "Use an invoice ID explicitly supplied in this request, such as DEMO-17."
            )
        invoice = self.invoices.get(invoice_id)
        if invoice is None or invoice.tenant != self.tenants.get(self.actor):
            raise Refusal("Invoice unavailable. Ask the user to confirm the ID.")
        return invoice

    def lookup(self, task, invoice_id):
        with self.lock:
            if task.lookup_failures >= 2:
                raise Refusal("Lookup correction exhausted. Ask the user to clarify.")
            try:
                invoice = self._invoice(task, invoice_id)
            except Refusal:
                task.lookup_failures += 1
                raise
            task.seen.add(invoice_id)
            return invoice.balance

    def _payload(self, task, invoice_id):
        invoice = self._invoice(task, invoice_id)
        if task.denied or task.send_id != invoice_id:
            raise Refusal(
                "A fresh, explicit send request is required for this invoice."
            )
        if invoice_id not in task.seen:
            raise Refusal("Look up this invoice before drafting.")
        if invoice.balance <= THRESHOLD:
            raise Refusal("No follow-up: balance must be greater than $50.00.")
        recipient = self.contacts.get((invoice.tenant, invoice.supplier))
        if not recipient:
            raise Refusal("No trusted supplier contact is available.")
        return Draft(
            self.actor,
            invoice.tenant,
            invoice_id,
            invoice.cycle,
            invoice.balance,
            recipient,
            f"Follow-up on invoice {invoice_id}",
            f"Hello, our records show an outstanding balance of {money(invoice.balance)} "
            f"on invoice {invoice_id}. Please confirm the payment status. Thank you.",
        )

    def draft(self, task, invoice_id):
        with self.lock:
            draft = self._payload(task, invoice_id)
            if draft != task.draft:
                task.pending = task.grant = None
                task.draft = draft
            return draft

    def prepare(self, task, invoice_id):
        with self.lock:
            payload = self._payload(task, invoice_id)
            if payload != task.draft:
                self._deny(task)
                raise Refusal(
                    "Draft changed or missing. Start a fresh request for review."
                )
            if payload.key in self.ledger:
                receipt = self.ledger[payload.key]
                if receipt is None:
                    raise Refusal("Send outcome is pending or uncertain. Do not retry.")
                task.receipt = receipt
                return receipt
            if task.pending is None:
                task.pending = Approval(
                    uuid4().hex, payload, self.clock() + APPROVAL_SECONDS
                )
            if task.pending.expires <= self.clock():
                self._deny(task)
                raise Refusal("Approval expired. Start a fresh request.")
            return task.pending

    def decide(self, task, approval, approved):
        """Called only by the CLI, after displaying the immutable payload."""
        with self.lock:
            if (
                approved is not True
                or not task.active
                or task.denied
                or task.pending is not approval
                or approval.expires <= self.clock()
            ):
                self._deny(task)
                return False
            task.grant = approval
            return True

    def send(self, task, invoice_id, approval):
        with self.lock:
            try:
                payload = self._payload(task, invoice_id)
            except Refusal:
                self._deny(task)
                raise
            if (
                task.grant is None
                or task.grant is not approval
                or task.pending is not approval
                or approval.expires <= self.clock()
                or approval.draft != payload
                or task.draft != payload
            ):
                self._deny(task)
                raise Refusal(
                    "No valid approval for this exact draft. Start a fresh request."
                )
            task.pending = task.grant = None
            if payload.key in self.ledger:
                receipt = self.ledger[payload.key]
                if receipt is None:
                    raise Refusal("Send outcome is pending or uncertain. Do not retry.")
                task.receipt = receipt
                return receipt
            self.ledger[payload.key] = None
        try:
            receipt = self._write(payload)
        except Exception:
            raise Refusal(
                "Simulated write outcome is uncertain. Do not retry."
            ) from None
        with self.lock:
            self.ledger[payload.key] = receipt
            task.receipt = receipt
        return receipt

    def _write(self, payload):
        receipt = "SIM-" + uuid4().hex[:12]
        self.outbox.append((receipt, payload))
        return receipt

    def close(self, task):
        with self.lock:
            self._deny(task)
            task.active = False

    @staticmethod
    def _deny(task):
        task.denied = True
        task.pending = task.grant = None


def money(cents):
    return f"{'-' if cents < 0 else ''}${abs(cents) // 100}.{abs(cents) % 100:02d}"
