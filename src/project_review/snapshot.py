"""Read Git objects, never checkout filters or working-tree source."""

import os
import re
import subprocess
import sys
from pathlib import PurePosixPath, PureWindowsPath

from .reporting import Reporter, SafeDiagnostic


def git(root, *args, check=True):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=check)


def entries(root):
    result = {}
    for entry in git(root, "ls-files", "--stage", "-z").stdout.split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, oid, stage = meta.decode().split()
        name = raw.decode()
        if (
            stage != "0"
            or mode not in {"100644", "100755"}
            or any(
                part in {".", "..", ""}
                or part.lower() == ".git"
                or PureWindowsPath(part).is_reserved()
                or part.endswith((" ", "."))
                for part in name.split("/")
            )
            or "\\" in name
            or ":" in name
            or PurePosixPath(name).is_absolute()
        ):
            raise ValueError(
                "Unsafe or unresolved index entry; inspect git ls-files --stage"
            )
        result[name] = mode, oid
    return result


def export(root, dest, index):
    for name, (mode, oid) in index.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git(root, "cat-file", "blob", oid).stdout)
        if mode == "100755":
            target.chmod(0o755)


def checks(tree, reporter=None):
    reporter = reporter or Reporter()
    env = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG")
        if key in os.environ
    }
    env.update(
        AWS_EC2_METADATA_DISABLED="true",
        AWS_CONFIG_FILE=os.devnull,
        AWS_SHARED_CREDENTIALS_FILE=os.devnull,
        PYTHONPATH=os.pathsep.join([str(tree / "src"), str(tree)]),
    )
    for label, args in (
        ("Ruff lint", ["ruff", "check", "."]),
        ("Ruff formatting", ["ruff", "format", "--check", "."]),
        ("Pytest", ["pytest", "-q"]),
    ):
        with reporter.stage(label, "LOCAL CHECKS FAILED") as detail:
            result = subprocess.run(
                [sys.executable, "-m", *args],
                cwd=tree,
                env=env,
                capture_output=True,
                timeout=180,
            )
            if reporter.verbose:
                reporter.emit("INFO", f"{label}: process exit {result.returncode}")
            counts = []
            if label == "Pytest":
                lines = result.stdout.decode(errors="replace").strip().splitlines()
                if lines and re.fullmatch(
                    r"[= \w.,]+ in \d+(?:\.\d+)?s[ =]*", lines[-1]
                ):
                    counts = re.findall(
                        r"\b\d+ (?:passed|failed|skipped|errors?|xfailed|xpassed|deselected|warnings?)\b",
                        lines[-1],
                    )
                    if counts and not result.returncode:
                        detail(", ".join(counts))
            if result.returncode:
                suffix = f" ({', '.join(counts)})" if counts else ""
                raise SafeDiagnostic(
                    f"Staged {' '.join(args)} failed{suffix}; reproduce on staged source."
                )


ID = re.compile(r"[A-Z][A-Z0-9]*-\d{2,}")
STATUSES = {
    "Planned",
    "In progress",
    "Implemented",
    "Verified",
    "Deferred",
    "Blocked",
    "Superseded",
}


def records(tree):
    content = (tree / "BACKLOG.md").read_text(encoding="utf8")
    lines = content.splitlines()
    if [line.partition(":")[0] for line in lines[:3]] != ["Active", "Next", "Blocker"]:
        raise ValueError("Restore the three backlog handoff lines")
    pointer = re.fullmatch(r"Active: \[[^\]]+\]\((phases/phase-\d{2,}\.md)\)", lines[0])
    if not pointer or not local_ref(tree, pointer[1]):
        raise ValueError("Invalid active phase link")
    rows = {}
    for line in lines:
        if not line.startswith("|") or line.startswith(("| ID |", "|---")):
            continue
        cells = [v.strip() for v in line.strip("|").split("|")]
        if (
            len(cells) != 6
            or not all(cells)
            or not ID.fullmatch(cells[0])
            or cells[0] in rows
            or cells[4] not in STATUSES
        ):
            raise ValueError(f"Invalid backlog row: {cells[0]}")
        refs = re.findall(r"\[[^\]]+\]\(([^)]+)\)", cells[5])
        if not refs or any(not local_ref(tree, ref) for ref in refs):
            raise ValueError(f"Missing local decision/evidence: {cells[0]}")
        if cells[4] == "Verified" and cells[5].startswith("[Basis]"):
            raise ValueError(f"Verified requires decisive evidence: {cells[0]}")
        rows[cells[0]] = line
    if not rows:
        raise ValueError("Missing capability index")
    return rows


def local_ref(tree, ref):
    name, _, anchor = ref.partition("#")
    if (
        not name
        or ":" in name
        or "\\" in name
        or any(p in {"", ".", ".."} for p in name.split("/"))
    ):
        return False
    path = (tree / name).resolve()
    if not path.is_relative_to(tree.resolve()) or not path.is_file():
        return False
    if anchor and path.suffix == ".md":
        lines = path.read_text(encoding="utf8").splitlines()
        for line in lines:
            if line.startswith("#"):
                title = line.lstrip("#").strip().lower()
                if re.sub(r"[^\w -]", "", title).replace(" ", "-") == anchor.lower():
                    return True
            if (
                re.match(r"^A\d+\s*\|", line)
                and line.partition("|")[0].strip().lower() == anchor.lower()
            ):
                return True
        return False
    return True
