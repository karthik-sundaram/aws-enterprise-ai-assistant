import difflib
import json
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path

from .model import IMPACT, RESULT, VERIFY, validate
from .reporting import Reporter, SafeDiagnostic, compact
from .snapshot import ID, checks, entries, export, git, local_ref, records

PHASE = re.compile(r"phases/phase-\d{2,}\.md")
SAFE = {".py", ".md", ".toml", ".txt", ".sh"}
SPECIAL = {".githooks/pre-commit", ".python-version", ".gitattributes", ".gitignore"}
SECRET = re.compile(
    r"(?:AKIA|ASIA)[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:password|api_key|secret_access_key)\s*[:=]\s*[\"'][^\"'\s]{8,}|\b\d{3}-\d{2}-\d{4}\b",
    re.I,
)
EVIDENCE_HEADING = "## Implementation and evidence"
EVIDENCE_LINES = 24
EVIDENCE_BYTES = 3072
EVIDENCE_MARKUP = re.compile(
    r"(?im)^[ ]*(?:(?:[-+*]|\d{1,9}[.)])[ ]+)*(?:#|\||>|[`~]{3,}|\[[^\]\n]+\]:|[-=* _]{3,}$|=+$|-+$)"
    r"|<|\brequest[ ]+phase[ ]+close\b"
)


class InvalidOperation(SafeDiagnostic):
    """A structurally invalid proposal with a redacted diagnostic."""


def sensitive(name):
    return any(
        p.startswith(".env")
        or p in {".aws", "credentials", "secrets", "customer-data", "private"}
        or p.endswith((".pem", ".key", ".pfx"))
        for p in Path(name.lower()).parts
    )


def approved(name):
    if (
        any(part in {"", ".", ".."} for part in name.split("/"))
        or "\\" in name
        or ":" in name
    ):
        return False
    return not sensitive(name) and (
        name in SPECIAL
        or (
            Path(name).suffix in SAFE
            and (
                "/" not in name
                or name.startswith(("src/", "tests/", "phases/", "docs/"))
            )
        )
    )


def normalize(s):
    return " ".join(s.casefold().split())


def acceptance_table(document):
    """Read the approved two-column acceptance table, not later evidence tables."""
    plan = re.search(
        r"(?ms)^## (?:A\. )?Approved plan[ \t]*\n(.*?)(?=^## |\Z)", document
    )
    if not plan:
        return []
    lines = iter(re.sub(r"(?ms)^```[^\n]*\n.*?^```[ \t]*$", "", plan[1]).splitlines())
    criteria = []
    for line in lines:
        if not re.fullmatch(
            r"\|\s*(?:Acceptance test|Test)\s*\|\s*Required result\s*\|", line
        ):
            continue
        if criteria or not re.fullmatch(
            r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|", next(lines, "")
        ):
            raise ValueError("Invalid approved acceptance test table")
        for row in lines:
            if not row.startswith("|"):
                break
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            if len(cells) != 2 or not all(cells) or " | ".join(cells) in criteria:
                raise ValueError("Invalid or duplicate approved acceptance test row")
            criteria.append(" | ".join(cells))
        if not criteria:
            raise ValueError("Empty approved acceptance test table")
    return criteria


def evidence_section_end(document):
    """Find the end of the unique real evidence section, ignoring examples."""
    if document.rfind("<!--") > document.rfind("-->"):
        return None
    section_ends = []
    in_evidence = False
    fence = ""
    offset = 0
    for line in re.sub(
        r"<!--.*?(?:-->|\Z)",
        lambda match: re.sub(r"[^\n]", " ", match[0]),
        document,
        flags=re.DOTALL,
    ).splitlines(keepends=True):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line.rstrip("\n"))
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        elif re.match(r"^ {0,3}#{1,2}(?:\s|$)", line):
            if in_evidence:
                section_ends.append(offset)
            in_evidence = line.strip() == EVIDENCE_HEADING
        offset += len(line)
    if in_evidence and not fence:
        section_ends.append(len(document))
    if len(section_ends) == 1 and not (in_evidence and fence):
        return section_ends[0]
    return None


def edits(tree, rows, ops, phases, newly, affected):
    proposed = {}
    evidence_added = {}
    for number, op in enumerate(ops, start=1):
        name, old, new, ref = (op[k] for k in ("path", "before", "after", "evidence"))
        target = (
            f" ({name})"
            if name in {"BACKLOG.md", "PROJECT.md"} or name in phases
            else ""
        )
        operation = f"Operation {number}{target}"
        phase_evidence = bool(PHASE.fullmatch(name) and name in phases)
        if phase_evidence:
            new = new.replace("\r\n", "\n").strip("\n")
        evidence_path = ref.partition("#")[0]
        for invalid, field, reason in (
            (not approved(name), "path", "path is not permitted"),
            (not local_ref(tree, name), "path", "not an existing staged file"),
            (
                not approved(evidence_path),
                "evidence",
                "expected an allowed repository-relative path",
            ),
            (
                not local_ref(tree, evidence_path),
                "evidence",
                "file is absent from the staged snapshot",
            ),
            (
                not local_ref(tree, ref),
                "evidence",
                "anchor does not identify staged evidence",
            ),
            (not op["reason"].strip(), "reason", "must not be blank"),
            (not new.strip(), "after", "must not be blank"),
            (
                not phase_evidence and ("\n" in new or "\r" in new),
                "after",
                "must be a single line",
            ),
            (
                any(
                    c != "\n"
                    and unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
                    for c in new
                ),
                "after",
                "contains a control character",
            ),
            (bool(SECRET.search(new)), "after", "contains sensitive-looking content"),
        ):
            if invalid:
                raise InvalidOperation(f"{operation}: {field}: {reason}")
        original = (tree / name).read_text(encoding="utf8")
        current = proposed.get(name, original)
        lines = current.splitlines()
        if name == "BACKLOG.md":
            cells = [c.strip() for c in new.strip("|").split("|")]
            if new.startswith("|") and len(cells) == 6 and ID.fullmatch(cells[0]):
                if normalize(rows.get(cells[0], "")) == normalize(new):
                    continue
                if cells[0] in rows and cells[0] not in affected:
                    raise SafeDiagnostic(
                        f"{operation}: after: operation exceeds identified capability scope; select an affected ID."
                    )
                if cells[0] not in rows and any(
                    normalize(row.split("|")[2]) == normalize(cells[1])
                    for row in rows.values()
                ):
                    raise SafeDiagnostic(
                        f"{operation}: after: use the existing capability ID instead of duplicating it."
                    )
                if old != rows.get(cells[0], ""):
                    raise SafeDiagnostic(
                        f"{operation}: before: capability conflict; use the exact staged row."
                    )
            elif not (
                old in lines[:3]
                and old
                and new.partition(":")[0] == old.partition(":")[0]
            ):
                raise SafeDiagnostic(
                    f"{operation}: before/after: not a capability or handoff operation; edit one row or handoff line."
                )
            elif new.startswith("Active:") and not any(f"({p})" in new for p in newly):
                raise SafeDiagnostic(
                    f"{operation}: after: incidental change cannot move active phase."
                )
        elif phase_evidence:
            if old:
                raise SafeDiagnostic(
                    f"{operation}: before: only append phase evidence; leave before empty."
                )
            total = evidence_added.get(name, "") + new + "\n\n"
            if (
                total.count("\n") - 1 > EVIDENCE_LINES
                or len(total.encode("utf8")) - 2 > EVIDENCE_BYTES
            ):
                raise InvalidOperation(
                    f"{operation}: after: phase evidence exceeds {EVIDENCE_LINES} lines or {EVIDENCE_BYTES} UTF-8 bytes."
                )
            if EVIDENCE_MARKUP.search(new) or any(
                line.startswith("    ") for line in new.splitlines()
            ):
                raise InvalidOperation(
                    f"{operation}: after: use plain evidence paragraphs or list items, without structural Markdown or control markers."
                )
            if normalize(new) in normalize(current):
                continue
            end = evidence_section_end(current)
            if end is None:
                if (
                    "\n" in new
                    or EVIDENCE_HEADING in current
                    or current.rfind("<!--") > current.rfind("-->")
                ):
                    raise InvalidOperation(
                        f"{operation}: path: phase evidence requires an existing, unambiguous implementation and evidence section."
                    )
                # Preserve the original single-line fallback for older phase templates.
                current += f"\n\n{EVIDENCE_HEADING}\n"
                end = len(current)
            proposed[name] = current[:end] + "\n\n" + new + "\n\n" + current[end:]
            evidence_added[name] = total
            continue
        elif name == "PROJECT.md" and ref.split("#")[0] in phases:
            amendment = (tree / ref.split("#")[0]).read_text(encoding="utf8")
            anchors = re.findall(
                r"(?im)^(A\d+)\s*\|\s*Approved global change\s*\|", amendment
            )
            if not old or ref.partition("#")[2].upper() not in {
                a.upper() for a in anchors
            }:
                field = "before" if not old else "evidence"
                raise SafeDiagnostic(
                    f"{operation}: {field}: project direction requires an exact staged paragraph and explicit approved global amendment."
                )
        else:
            raise SafeDiagnostic(
                f"{operation}: path: prohibited review operation; target a permitted documentation record."
            )
        if normalize(old) == normalize(new):
            continue
        if old:
            if lines.count(old) != 1:
                raise SafeDiagnostic(
                    f"{operation}: before: finding conflicts with existing text; cite one exact staged line."
                )
            lines[lines.index(old)] = new
        elif normalize(new) not in normalize(current):
            lines.append(new)
        proposed[name] = "\n".join(lines) + "\n"
    for name, content in proposed.items():
        (tree / name).write_text(content, encoding="utf8")
    records(tree)
    return proposed


def review(
    root,
    model,
    settings,
    policy,
    *,
    close=None,
    apply=False,
    runner=checks,
    reporter=None,
):
    reporter = reporter or Reporter("hook" if apply else "preview")
    with reporter.stage("Staged Git snapshot", "LOCAL CHECKS FAILED") as detail:
        index = entries(root)
        head = git(root, "rev-parse", "--verify", "HEAD", check=False).stdout.strip()

        changed = (
            git(root, "diff", "--cached", "--no-renames", "--name-only", "-z")
            .stdout.decode()
            .split("\0")[:-1]
        )
        detail(f"{len(changed)} staged changes; {len(index)} files in snapshot")

    def stable():
        if (
            entries(root) != index
            or git(root, "rev-parse", "--verify", "HEAD", check=False).stdout.strip()
            != head
        ):
            raise ValueError("Index or HEAD changed; retry")

    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        with reporter.stage("Export staged snapshot", "LOCAL CHECKS FAILED"):
            export(root, tree, index)
        with reporter.stage(
            "Staged policy and capability records", "LOCAL CHECKS FAILED"
        ):
            rows = records(tree)
        # A trusted test may still write fixtures into its current directory.
        # Isolate that execution from the immutable model evidence.
        with tempfile.TemporaryDirectory() as check_dir:
            check_tree = Path(check_dir) / "staged"
            shutil.copytree(tree, check_tree)
            if runner is checks:
                checks(check_tree, reporter)
            else:
                with reporter.stage(
                    "Local checks (custom runner)", "LOCAL CHECKS FAILED"
                ):
                    runner(check_tree)
        data = {
            "checks": "Staged record validation, Ruff lint, format and offline tests passed",
            "changes": {},
            "omitted": [],
            "files": {},
        }

        def screened(name, raw):
            if len(raw) > settings["max-file-bytes"] or b"\0" in raw:
                raise ValueError(
                    "Incomplete coverage: oversized or binary text: " + name
                )
            value = raw.decode("utf8")
            if SECRET.search(value):
                raise ValueError("Sensitive input rejected: " + name)
            return value

        def read(name):
            if name not in index or not approved(name):
                raise ValueError("Unapproved or absent model context: " + name)
            return screened(name, (tree / name).read_bytes())

        with reporter.stage("Sensitive input and policy checks", "LOCAL CHECKS FAILED"):
            for name in changed:
                if sensitive(name):
                    raise ValueError("Sensitive input rejected")
                if not approved(name):
                    data["omitted"].append(name)
                    continue
                old = (
                    git(root, "show", "HEAD:" + name, check=False).stdout
                    if head
                    else b""
                )
                before = screened(name, old)
                after = read(name) if name in index else ""
                data["changes"][name] = "".join(
                    difflib.unified_diff(
                        before.splitlines(True), after.splitlines(True)
                    )
                )
            if data["omitted"]:
                safe_names = [
                    name for name in data["omitted"] if not SECRET.search(name)
                ]
                shown = ", ".join(compact(name) for name in safe_names[:6])
                reporter.emit(
                    "WARN",
                    f"Incomplete model coverage: {len(data['omitted'])} excluded"
                    + (f" ({shown})" if shown else ""),
                )
            backlog = read("BACKLOG.md")
            match = re.search(r"\((phases/phase-\d+\.md)\)", backlog.splitlines()[0])
            if not match:
                raise ValueError("Invalid active phase link")
            active = match[1]
            newly = [
                n
                for n in changed
                if PHASE.fullmatch(n)
                and n in index
                and (
                    not head
                    or git(root, "cat-file", "-e", "HEAD:" + n, check=False).returncode
                )
            ]
            selected = close or (newly[0] if len(newly) == 1 else active)
            if not PHASE.fullmatch(selected):
                raise ValueError("Invalid phase path")
            requests = [
                n
                for n in set(changed + [active])
                if PHASE.fullmatch(n)
                and n in index
                and re.search(
                    r"(?m)^Request phase close\s*$",
                    read(n).partition("\n## Conclusion\n")[2],
                )
            ]
            if not close and requests:
                if len(requests) != 1:
                    raise ValueError("Ambiguous phase closure")
                selected = close = requests[0]
            reporter.scope = "close" if close else "commit"
            reporter.emit(
                "INFO",
                f"Phase {selected.removeprefix('phases/phase-').removesuffix('.md')} | Scope: {'phase close' if close else 'commit'}",
            )
            data.update(
                scope="close" if close else "commit",
                phase=selected,
                available_paths=sorted(n for n in index if approved(n)),
                available_phase_paths=sorted(n for n in index if PHASE.fullmatch(n)),
            )
            if head:
                baseline = git(root, "show", "HEAD:AGENTS.md", check=False)
                if baseline.returncode == 0:
                    data["trusted_agent_policy"] = screened(
                        "AGENTS.md", baseline.stdout
                    )
            for name in ("BACKLOG.md", "PROJECT.md", "AGENTS.md", selected):
                data["files"][name] = read(name)
            required = acceptance_table(data["files"][selected]) if close else []
            if required:
                data["acceptance_requirements"] = required
                policy += (
                    "\nThe acceptance_requirements field is the exact approved close inventory. "
                    "Evaluate every listed test against staged evidence. Do not substitute "
                    "implementation steps, capability rows, or evidence table rows. "
                    "Copy each full label verbatim in criteria.requirement exactly once."
                )
            policy += (
                "\nFor impact.phases, copy only exact repository paths from "
                "available_phase_paths, not phase titles, numbers, links, or anchors. "
                "Use [] if no other phase needs review; the selected phase is included automatically."
                "\nBacklog, handoff and project edits must be single lines. To append "
                "phase evidence, leave before empty. In an existing Implementation and "
                "evidence section, after can contain plain paragraphs or lists up to "
                f"{EVIDENCE_LINES} lines and {EVIDENCE_BYTES} UTF-8 bytes per phase. "
                "Do not include headings, tables, code blocks, HTML, or control markers. "
                "Do not append a closure summary that repeats existing "
                "evidence. For operation evidence use an exact staged path; use a "
                "verified #anchor only when needed, never a prose citation."
            )

        def ask(stage, schema):
            if len(json.dumps(data).encode()) > settings["max-context-bytes"]:
                raise ValueError(
                    "Incomplete context: split the change or adjust trusted limits"
                )
            reply = model(stage, policy, data, schema)
            validate(reply, schema)
            return reply

        with reporter.stage("Bedrock impact analysis", "MODEL REVIEW FAILED"):
            impact = ask("identify impact", IMPACT)
        with reporter.stage(
            "Validate impact and screen expanded context", "REVIEW VALIDATION FAILED"
        ):
            phases = set(impact["phases"] + [selected])
            for field, values in (
                ("phases", impact["phases"]),
                ("ids", impact["ids"]),
                ("paths", impact["paths"]),
            ):
                for number, value in enumerate(values, 1):
                    reason = None
                    if field == "ids" and value not in rows:
                        reason = "not a staged capability ID; use the backlog or list new candidates under gaps"
                    elif field == "phases" and not PHASE.fullmatch(value):
                        reason = (
                            "expected a repository-relative phases/phase-NN.md path"
                        )
                    elif field != "ids" and not approved(value):
                        reason = "path is not permitted for model context"
                    elif field != "ids" and value not in index:
                        reason = "path is absent from the staged snapshot; use an available path"
                    if reason:
                        raise SafeDiagnostic(f"Impact {field}[{number}]: {reason}.")
            for name in sorted(set(impact["paths"]) | phases):
                data["files"][name] = read(name)
            data["impact"] = impact | {"requirements": required} if required else impact
        reporter.emit(
            "INFO", "Affected capabilities: " + (", ".join(impact["ids"]) or "none")
        )
        with reporter.stage(
            "Bedrock documentation reconciliation", "MODEL REVIEW FAILED"
        ):
            result = ask("reconcile", RESULT)

        def validate_edits():
            return edits(tree, rows, result["operations"], phases, newly, impact["ids"])

        try:
            with reporter.stage(
                "Deterministic validation of proposed edits", "REVIEW VALIDATION FAILED"
            ):
                proposed = validate_edits()
        except InvalidOperation as exc:
            # The structural checks run before any writes to the temporary tree.
            # Reconcile once more using only the redacted diagnostic, not the bad payload.
            reporter.emit(
                "WARN",
                "Rejected proposal; retrying reconciliation once with redacted diagnostics.",
            )
            data["rejected_operation"] = str(exc)
            with reporter.stage(
                "Bedrock documentation reconciliation (retry)", "MODEL REVIEW FAILED"
            ):
                result = ask("reconcile", RESULT)
            with reporter.stage(
                "Deterministic validation of proposed edits (retry)",
                "REVIEW VALIDATION FAILED",
            ):
                proposed = validate_edits()
        ops = result["operations"]
        originals = {
            n: git(root, "cat-file", "blob", index[n][1]).stdout for n in proposed
        }
        if close:
            with reporter.stage(
                "Acceptance inventory alignment", "UNRESOLVED REQUIREMENTS"
            ):
                expected = {normalize(s) for s in (required or impact["requirements"])}
                actual = [normalize(c["requirement"]) for c in result["criteria"]]
                if (
                    not expected
                    or set(actual) != expected
                    or len(actual) != len(expected)
                ):
                    raise SafeDiagnostic(
                        "Incomplete phase-close criterion inventory; keep phase open"
                    )
        reporter.requirements(result, required, data["available_paths"])
        changed_phases = {name for name in changed if PHASE.fullmatch(name)}
        if (
            close
            or len(phases | changed_phases) > 1
            or result["decisions"]
            or "PROJECT.md" in proposed
            or (head and "PROJECT.md" in changed)
        ):
            data["proposed"] = result
            data["resulting_documents"] = proposed
            with reporter.stage(
                "Bedrock independent evidence review", "MODEL REVIEW FAILED"
            ):
                verification = ask("independent evidence check", VERIFY)
            with reporter.stage(
                "Independent evidence verification", "UNRESOLVED REQUIREMENTS"
            ):
                if not verification["accepted"]:
                    raise SafeDiagnostic(
                        "Evidence conflict: review cited evidence and resolve unsupported conclusions."
                    )
        else:
            reporter.emit(
                "SKIP",
                "Independent evidence verification - not required for this review",
            )
        with reporter.stage(
            "Requirement alignment and drift detection", "UNRESOLVED REQUIREMENTS"
        ):
            if (
                result["decisions"]
                or close
                and (
                    not result["criteria"]
                    or any(
                        c["outcome"] not in {"met", "amended"}
                        or not c["evidence"].strip()
                        for c in result["criteria"]
                    )
                )
            ):
                raise SafeDiagnostic("Unresolved criteria or decision; keep phase open")
        changes = {
            n: v
            for n, v in proposed.items()
            if originals[n].decode().splitlines() != v.splitlines()
        }
        with reporter.stage(
            "Confirm staged snapshot is unchanged", "REVIEW VALIDATION FAILED"
        ):
            stable()
        if changes:
            reporter.proposals(ops, changes, rows)
            reporter.pending_edits = True
            if apply:
                with reporter.stage(
                    "Documentation updates", "REVIEW VALIDATION FAILED"
                ) as detail:
                    write_targets(root, changes, originals, stable)
                    detail(f"{len(changes)} files updated, not staged")
                reporter.failure = "HUMAN REVIEW REQUIRED"
                raise SafeDiagnostic(
                    "Review unstaged documentation edits; stage only accepted paths and retry"
                )
            reporter.emit("SKIP", "Documentation updates - read-only preview")
        else:
            reporter.emit("SKIP", "Documentation updates - no edits needed")
        stable()


def write_targets(root, changes, originals, stable):
    pending = {}
    saved = {}
    written = []

    def check(name):
        target = root / name
        if (
            any(
                p.is_symlink() or p.is_junction()
                for p in (target, *target.parents)
                if p != root and p.is_relative_to(root)
            )
            or not target.is_file()
        ):
            raise SafeDiagnostic("Unsafe or missing working target: " + name)
        raw = target.read_bytes()
        if git(root, "diff-files", "--quiet", "--", name, check=False).returncode:
            raise SafeDiagnostic("Unstaged overlap; suggestion only: " + name)
        if raw.replace(b"\r\n", b"\n") != originals[name].replace(b"\r\n", b"\n"):
            raise SafeDiagnostic("Unstaged overlap; suggestion only: " + name)
        return raw

    try:
        for name, value in changes.items():
            saved[name] = check(name)
            with tempfile.NamedTemporaryFile(
                dir=(root / name).parent, delete=False
            ) as f:
                pending[name] = Path(f.name)
                f.write(
                    value.replace(
                        "\n", "\r\n" if b"\r\n" in saved[name] else "\n"
                    ).encode()
                )
            pending[name].chmod((root / name).stat().st_mode)
        for name, path in pending.items():
            stable()
            check(name)
            path.replace(root / name)
            written.append(name)
        stable()
    except BaseException:
        for name in reversed(written):
            (root / name).write_bytes(saved[name])
        raise
    finally:
        for path in pending.values():
            path.unlink(missing_ok=True)
