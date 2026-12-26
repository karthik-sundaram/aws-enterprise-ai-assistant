import difflib
import json
import re
import shutil
import tempfile
from pathlib import Path

from .model import IMPACT, RESULT, VERIFY, validate
from .snapshot import ID, checks, entries, export, git, local_ref, records

PHASE = re.compile(r"phases/phase-\d{2,}\.md")
SAFE = {".py", ".md", ".toml", ".txt", ".sh"}
SPECIAL = {".githooks/pre-commit", ".python-version", ".gitattributes", ".gitignore"}
SECRET = re.compile(
    r"(?:AKIA|ASIA)[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:password|api_key|secret_access_key)\s*[:=]\s*[\"'][^\"'\s]{8,}|\b\d{3}-\d{2}-\d{4}\b",
    re.I,
)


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


def edits(tree, rows, ops, phases, newly, affected):
    proposed = {}
    for op in ops:
        name, old, new, ref = (op[k] for k in ("path", "before", "after", "evidence"))
        if (
            not approved(name)
            or not local_ref(tree, name)
            or not approved(ref.split("#")[0])
            or not local_ref(tree, ref)
            or not op["reason"].strip()
            or not new.strip()
            or "\n" in new
            or "\r" in new
            or SECRET.search(new)
        ):
            raise ValueError("Unsafe target, text or missing evidence")
        original = (tree / name).read_text(encoding="utf8")
        current = proposed.get(name, original)
        lines = current.splitlines()
        if name == "BACKLOG.md":
            cells = [c.strip() for c in new.strip("|").split("|")]
            if new.startswith("|") and len(cells) == 6 and ID.fullmatch(cells[0]):
                if normalize(rows.get(cells[0], "")) == normalize(new):
                    continue
                if cells[0] in rows and cells[0] not in affected:
                    raise ValueError("Operation exceeds identified capability scope")
                if cells[0] not in rows and any(
                    normalize(row.split("|")[2]) == normalize(cells[1])
                    for row in rows.values()
                ):
                    raise ValueError(
                        "Use the existing capability ID instead of duplicating it"
                    )
                if old != rows.get(cells[0], ""):
                    raise ValueError("Capability conflict: " + cells[0])
            elif not (
                old in lines[:3]
                and old
                and new.partition(":")[0] == old.partition(":")[0]
            ):
                raise ValueError("Not a capability or handoff operation")
            elif new.startswith("Active:") and not any(f"({p})" in new for p in newly):
                raise ValueError("Incidental change cannot move active phase")
        elif PHASE.fullmatch(name) and name in phases:
            if old or new.startswith(("#", "|")):
                raise ValueError("Only append phase evidence")
            if normalize(new) in normalize(current):
                continue
            # Examples inside the baseline (including fenced phase templates)
            # are not writable sections. Append rather than editing existing prose.
            tail = current.rstrip().split("\n## ")[-1]
            if not tail.startswith("Implementation and evidence\n"):
                current = current.rstrip() + "\n\n## Implementation and evidence\n"
            proposed[name] = current.rstrip() + "\n\n" + new + "\n"
            continue
        elif name == "PROJECT.md" and ref.split("#")[0] in phases:
            amendment = (tree / ref.split("#")[0]).read_text(encoding="utf8")
            anchors = re.findall(
                r"(?im)^(A\d+)\s*\|\s*Approved global change\s*\|", amendment
            )
            if not old or ref.partition("#")[2].upper() not in {
                a.upper() for a in anchors
            }:
                raise ValueError(
                    "Project direction requires an explicit approved global amendment"
                )
        else:
            raise ValueError("Prohibited review operation: " + name)
        if normalize(old) == normalize(new):
            continue
        if old:
            if lines.count(old) != 1:
                raise ValueError("Finding conflicts with existing text: " + name)
            lines[lines.index(old)] = new
        elif normalize(new) not in normalize(current):
            lines.append(new)
        proposed[name] = "\n".join(lines) + "\n"
    for name, content in proposed.items():
        (tree / name).write_text(content, encoding="utf8")
    records(tree)
    return proposed


def review(root, model, settings, policy, *, close=None, apply=False, runner=checks):
    index = entries(root)
    head = git(root, "rev-parse", "--verify", "HEAD", check=False).stdout.strip()

    def stable():
        if (
            entries(root) != index
            or git(root, "rev-parse", "--verify", "HEAD", check=False).stdout.strip()
            != head
        ):
            raise ValueError("Index or HEAD changed; retry")

    changed = (
        git(root, "diff", "--cached", "--no-renames", "--name-only", "-z")
        .stdout.decode()
        .split("\0")[:-1]
    )
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        export(root, tree, index)
        rows = records(tree)
        # A trusted test may still write fixtures into its current directory.
        # Isolate that execution from the immutable model evidence.
        with tempfile.TemporaryDirectory() as check_dir:
            check_tree = Path(check_dir) / "staged"
            shutil.copytree(tree, check_tree)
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

        for name in changed:
            if sensitive(name):
                raise ValueError("Sensitive input rejected")
            if not approved(name):
                data["omitted"].append(name)
                continue
            old = git(root, "show", "HEAD:" + name, check=False).stdout if head else b""
            before = screened(name, old)
            after = read(name) if name in index else ""
            data["changes"][name] = "".join(
                difflib.unified_diff(before.splitlines(True), after.splitlines(True))
            )
        if data["omitted"]:
            print(
                "Incomplete model coverage (excluded files):",
                ", ".join(data["omitted"]),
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
        data.update(
            scope="close" if close else "commit",
            phase=selected,
            available_paths=sorted(n for n in index if approved(n)),
        )
        if head:
            baseline = git(root, "show", "HEAD:AGENTS.md", check=False)
            if baseline.returncode == 0:
                data["trusted_agent_policy"] = screened("AGENTS.md", baseline.stdout)
        for name in ("BACKLOG.md", "PROJECT.md", "AGENTS.md", selected):
            data["files"][name] = read(name)

        def ask(stage, schema):
            if len(json.dumps(data).encode()) > settings["max-context-bytes"]:
                raise ValueError(
                    "Incomplete context: split the change or adjust trusted limits"
                )
            reply = model(stage, policy, data, schema)
            validate(reply, schema)
            return reply

        impact = ask("identify impact", IMPACT)
        phases = set(impact["phases"] + [selected])
        if any(not PHASE.fullmatch(n) for n in phases) or any(
            n not in rows for n in impact["ids"]
        ):
            raise ValueError("Unknown impacted phase or capability")
        for name in sorted(set(impact["paths"]) | phases):
            data["files"][name] = read(name)
        data["impact"] = impact
        result = ask("reconcile", RESULT)
        for k in ("verified", "uncertainty", "decisions", "criteria"):
            for item in result[k]:
                print(k, item)
        ops = result["operations"]
        originals = {
            n: (tree / n).read_bytes() for n in index if n in {o["path"] for o in ops}
        }
        proposed = edits(tree, rows, ops, phases, newly, impact["ids"])
        if close:
            expected = {normalize(s) for s in impact["requirements"]}
            actual = [normalize(c["requirement"]) for c in result["criteria"]]
            if not expected or set(actual) != expected or len(actual) != len(expected):
                raise ValueError(
                    "Incomplete phase-close criterion inventory; keep phase open"
                )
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
            verification = ask("independent evidence check", VERIFY)
            if not verification["accepted"]:
                raise ValueError("Evidence conflict: " + verification["reason"])
        if (
            result["decisions"]
            or close
            and (
                not result["criteria"]
                or any(
                    c["outcome"] not in {"met", "amended"} or not c["evidence"].strip()
                    for c in result["criteria"]
                )
            )
        ):
            raise ValueError("Unresolved criteria or decision; keep phase open")
        changes = {
            n: v
            for n, v in proposed.items()
            if originals[n].decode().splitlines() != v.splitlines()
        }
        stable()
        if changes:
            for op in ops:
                print(op["path"], op["reason"], "\n-", op["before"], "\n+", op["after"])
            if apply:
                write_targets(root, changes, originals, stable)
                raise ValueError(
                    "Review unstaged documentation edits; stage only accepted paths and retry"
                )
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
            raise ValueError("Unsafe or missing working target: " + name)
        raw = target.read_bytes()
        if git(root, "diff-files", "--quiet", "--", name, check=False).returncode:
            raise ValueError("Unstaged overlap; suggestion only: " + name)
        if raw.replace(b"\r\n", b"\n") != originals[name].replace(b"\r\n", b"\n"):
            raise ValueError("Unstaged overlap; suggestion only: " + name)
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
