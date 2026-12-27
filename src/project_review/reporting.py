"""Terminal reporting without echoing provider payloads or child output."""

import re
import sys
from contextlib import contextmanager
from time import monotonic


class SafeDiagnostic(ValueError):
    """An error whose message was assembled from safe, local details."""


def compact(value, limit=88):
    text = " ".join("".join(c if c.isprintable() else " " for c in value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Reporter:
    def __init__(self, mode="preview", verbose=False):
        self.mode = mode
        self.scope = "commit"
        self.verbose = verbose
        self.started = monotonic()
        self.failure = None
        self.pending_edits = False

    def emit(self, status, message):
        encoding = sys.stdout.encoding
        if encoding and not encoding.lower().startswith("utf"):
            message = (
                message.replace("—", "-")
                .encode(encoding, errors="replace")
                .decode(encoding)
            )
        print(f"[{status}] {message}", flush=True)

    @contextmanager
    def stage(self, label, category):
        self.emit("RUN", label)
        start = monotonic()
        details = []
        try:
            yield details.append
        except Exception as exc:
            self.failure = category
            self.emit("FAIL", f"{label} ({monotonic() - start:.2f}s)")
            if isinstance(exc, SafeDiagnostic):
                self.emit("INFO", str(exc))
            if self.verbose:
                self.emit("INFO", f"Exception type: {type(exc).__name__}")
            raise
        else:
            suffix = f" - {'; '.join(details)}" if details else ""
            self.emit("PASS", f"{label} ({monotonic() - start:.2f}s){suffix}")

    def finish(self, error=None):
        elapsed = f"Total: {monotonic() - self.started:.2f}s."
        if error is None:
            if self.mode == "hook":
                decision = "REVIEW PASSED — COMMIT ALLOWED"
                action = "Git may continue the commit."
            elif self.pending_edits:
                decision = "PREVIEW PASSED — HUMAN REVIEW REQUIRED"
                action = (
                    "No files changed. Review the proposed paths before committing."
                )
            else:
                decision = (
                    "PHASE-CLOSE REVIEW PASSED"
                    if self.scope == "close"
                    else "REVIEW PREVIEW PASSED"
                )
                action = (
                    "No files changed."
                    if self.mode == "preview"
                    else "Local setup completed."
                )
            self.emit(
                "HITL" if self.pending_edits else "PASS",
                f"{decision}. {action} {elapsed}",
            )
            return

        category = self.failure or "REVIEW VALIDATION FAILED"
        if not self.failure and isinstance(error, SafeDiagnostic):
            self.emit("INFO", str(error))
        if self.failure and category != "HUMAN REVIEW REQUIRED":
            self.emit("SKIP", "Any remaining stages were not run")
        prefix = (
            "COMMIT BLOCKED"
            if self.mode == "hook"
            else (
                "PHASE-CLOSE REVIEW BLOCKED"
                if self.scope == "close"
                else "REVIEW BLOCKED"
            )
        )
        actions = {
            "LOCAL CHECKS FAILED": "Run the failed check locally against the staged source, fix it, and retry.",
            "REVIEW VALIDATION FAILED": "Inspect the failed stage and staged files, then retry.",
            "HUMAN REVIEW REQUIRED": "Review unstaged changes with git diff. Stage only accepted edits and retry.",
            "UNRESOLVED REQUIREMENTS": "Resolve the unmet requirements or decisions before requesting closure again.",
            "MODEL REVIEW FAILED": "Check Bedrock access and availability, then retry.",
        }
        self.emit(
            "HITL" if category == "HUMAN REVIEW REQUIRED" else "FAIL",
            f"{prefix} — {category}. {actions[category]} {elapsed}",
        )

    def requirements(self, result, approved_labels, paths):
        labels = {
            " ".join(s.casefold().split()): s.split(" | ", 1)[0]
            for s in approved_labels
        }
        for number, criterion in enumerate(result["criteria"], 1):
            key = " ".join(criterion["requirement"].casefold().split())
            label = compact(labels.get(key, f"Criterion {number}"))
            evidence = ", ".join(
                path
                for path in paths
                if re.search(
                    r"(?<![\w./-])" + re.escape(path) + r"(?![\w./-])",
                    criterion["evidence"],
                )
            )
            outcome = criterion["outcome"]
            self.emit(
                "INFO" if outcome in {"met", "amended"} else "WARN",
                f"{label}: {outcome} (model finding); evidence: {compact(evidence) if evidence else 'no staged path cited'}",
            )
        for field in ("verified", "uncertainty", "decisions"):
            if result[field]:
                self.emit(
                    "WARN" if field != "verified" else "INFO",
                    f"{field.capitalize()}: {len(result[field])}",
                )

    def proposals(self, operations, changes, rows):
        for number, op in enumerate(operations, 1):
            path = op["path"]
            if path not in changes:
                continue
            if path == "BACKLOG.md":
                identifier = (
                    op["after"].split("|")[1].strip()
                    if op["after"].startswith("|")
                    else ""
                )
                reason = (
                    f"align capability {identifier} with staged evidence"
                    if identifier in rows
                    else "reconcile capability or handoff with staged evidence"
                )
            elif path == "PROJECT.md":
                reason = "record an explicitly approved global amendment"
            else:
                reason = "add phase evidence"
            evidence = op["evidence"].partition("#")[0]
            self.emit(
                "HITL",
                f"Operation {number}: {path} - {reason}; evidence: {compact(evidence)}",
            )
