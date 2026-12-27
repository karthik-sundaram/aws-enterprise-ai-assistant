import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from project_review import cli
from project_review.cli import install
from project_review.model import RESULT, validate
from project_review.review import review
from project_review.snapshot import checks, git, records

ROOT = Path(__file__).resolve().parents[1]
PHASE = "phases/phase-00.md"
ROW = "| DEV-01 | staged check | V0 | tools | Planned | [Basis](phases/phase-00.md) |"
SETTINGS = {"max-context-bytes": 240000, "max-file-bytes": 65536}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    git(tmp_path, "init")
    for name, value in {
        "BACKLOG.md": f"Active: [Current]({PHASE})\nNext: verify\nBlocker: none\n\n{ROW}\n",
        PHASE: "# Plan\nMust pass.\n",
        "AGENTS.md": "Policy",
        "PROJECT.md": "Direction",
        "test_sample.py": "def test_staged():\n    assert True\n",
        ".githooks/pre-commit": (ROOT / ".githooks/pre-commit").read_text(),
    }.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value, encoding="utf8")
    git(tmp_path, "add", ".")
    return tmp_path


class Fake:
    def __init__(self, ops=(), extra=(), decision=False, missing=False):
        self.ops = list(ops)
        self.extra = list(extra)
        self.decision = decision
        self.missing = missing
        self.calls = []

    def __call__(self, stage, policy, data, schema):
        self.calls.append(stage)
        assert "UNSTAGED_ONLY" not in str(data)
        if stage == "identify impact":
            return dict(
                ids=["DEV-01"],
                phases=self.extra,
                paths=[],
                gaps=[],
                requirements=["Must pass."],
            )
        if stage == "independent evidence check":
            return dict(accepted=True, reason="checked")
        return dict(
            operations=self.ops,
            verified=[],
            uncertainty=[],
            decisions=["resolve intent"] if self.decision else [],
            criteria=[
                dict(
                    requirement="Must pass.",
                    outcome="missing" if self.missing else "met",
                    evidence=PHASE,
                )
            ],
        )


def op(path="BACKLOG.md", before=ROW, after=ROW.replace("Planned", "Implemented")):
    return dict(
        path=path, before=before, after=after, evidence=PHASE, reason="staged evidence"
    )


def run(repo, model, **kwargs):
    review(repo, model, SETTINGS, "trusted", runner=lambda tree: None, **kwargs)


def test_initial_snapshot(repo):
    (repo / "test_sample.py").write_text("UNSTAGED_ONLY")
    (repo / "secret.log").write_text("UNSTAGED_ONLY")
    fake = Fake()
    review(repo, fake, SETTINGS, "policy", runner=checks)
    assert len(fake.calls) == 2


def test_alternate_index(repo, monkeypatch):
    alternate = repo / ".git/other-index"
    shutil.copyfile(repo / ".git/index", alternate)
    git(repo, "rm", "--cached", "BACKLOG.md")
    monkeypatch.setenv("GIT_INDEX_FILE", str(alternate))
    run(repo, Fake())


def test_detect_race(repo):
    def racing(*args):
        git(repo, "rm", "--cached", "test_sample.py", check=False)
        return Fake()(*args)

    with pytest.raises(ValueError, match="Index or HEAD"):
        run(repo, racing)


def test_preview_and_retry(repo):
    original = (repo / "BACKLOG.md").read_bytes()
    run(repo, Fake([op()]))
    assert (repo / "BACKLOG.md").read_bytes() == original
    with pytest.raises(ValueError, match="Review unstaged"):
        run(repo, Fake([op()]), apply=True)
    assert git(repo, "show", ":BACKLOG.md").stdout == original.replace(b"\r\n", b"\n")
    git(repo, "add", "BACKLOG.md")
    run(repo, Fake(), apply=True)
    assert not git(repo, "diff", "--name-only").stdout


def test_dirty_target_all_or_none(repo):
    phase = (repo / PHASE).read_bytes()
    (repo / "BACKLOG.md").write_text("UNSTAGED_ONLY")
    with pytest.raises(ValueError, match="overlap"):
        run(repo, Fake([op(PHASE, "", "Observed change."), op()]), apply=True)
    assert (repo / PHASE).read_bytes() == phase


@pytest.mark.parametrize(
    "name", ["PROJECT.md", "AGENTS.md", "test_sample.py", "../escape"]
)
def test_prohibited(repo, name):
    with pytest.raises(ValueError):
        run(repo, Fake([op(name)]), apply=True)


def test_sensitive(repo):
    (repo / ".env").write_text("private")
    git(repo, "add", ".env")
    fake = Fake()
    with pytest.raises(ValueError, match="Sensitive"):
        run(repo, fake)
    assert not fake.calls


def test_phase_close(repo):
    run(repo, Fake(missing=True))
    with pytest.raises(ValueError, match="keep phase open"):
        run(repo, Fake(missing=True), close=PHASE)
    (repo / PHASE).write_text(
        "## Approved plan\nMust pass.\n## Conclusion\nRequest phase close\n"
    )
    git(repo, "add", PHASE)
    with pytest.raises(ValueError, match="keep phase open"):
        run(repo, Fake(missing=True), apply=True)


def test_disputed_intent(repo):
    with pytest.raises(ValueError, match="decision"):
        run(repo, Fake(decision=True), apply=True)


def test_cross_phase(repo):
    extra = ["phases/phase-01.md", "phases/phase-02.md"]
    for path in extra:
        (repo / path).write_text("Approved brief")
    git(repo, "add", "phases")
    fake = Fake(
        [
            op(PHASE, "", "Observed change; see approved amendment A01."),
            op(extra[0], "", "See phase-00.md A01."),
        ],
        extra,
    )
    with pytest.raises(ValueError, match="Review unstaged"):
        run(repo, fake, apply=True)
    assert len(fake.calls) == 3
    assert not git(repo, "diff", "--", "BACKLOG.md").stdout


def test_invalid_response_and_outage(repo):
    with pytest.raises(ValueError):
        validate({"operations": []}, RESULT)

    def outage(*args):
        raise RuntimeError("unavailable")

    with pytest.raises(RuntimeError, match="unavailable"):
        run(repo, outage, apply=True)
    assert not git(repo, "diff", "--name-only").stdout


def test_invalid_evidence(repo):
    (repo / "BACKLOG.md").write_text(
        (repo / "BACKLOG.md").read_text().replace("Planned", "Verified")
    )
    with pytest.raises(ValueError, match="decisive evidence"):
        records(repo)


def test_existing_hook(repo):
    (repo / ".git/hooks/pre-commit").write_text("custom")
    with pytest.raises(ValueError, match="Existing"):
        install(repo)


def test_real_git_hook(repo):
    # Only the provider is replaced. Git invokes the versioned hook and real CLI.
    install(repo)
    install(repo)
    shim = repo / ".git/test-provider"
    shim.mkdir()
    (shim / "sitecustomize.py").write_text(
        "from project_review import cli\n"
        "def factory(settings):\n"
        "    def model(stage,policy,data,schema):\n"
        "        if stage=='identify impact': return dict(ids=['DEV-01'],phases=[],paths=[],gaps=[],requirements=[])\n"
        "        row=next(r for r in data['files']['BACKLOG.md'].splitlines() if r.startswith('| DEV-01'))\n"
        "        ops=[dict(path='BACKLOG.md',before=row,after=row.replace('Planned','Implemented'),reason='test',evidence=data['phase'])] if 'Planned' in row else []\n"
        "        return dict(operations=ops,verified=[],uncertainty=[],decisions=[],criteria=[])\n"
        "    return model\n"
        "cli.Bedrock=factory\n",
        encoding="utf8",
    )
    # Invoke Git's hook dispatcher without creating even a disposable commit.
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join([str(shim), str(ROOT / "src")]),
        "UV_PROJECT_ENVIRONMENT": str(Path(sys.executable).parent.parent),
        "UV_NO_PROJECT": "1",
        "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
    }

    sentinel = repo / ".githooks/prepare-commit-msg"
    sentinel.write_bytes(b"#!/bin/sh\necho PRECOMMIT_PASSED >&2\nexit 1\n")
    sentinel.chmod(0o755)

    def invoke():
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "-m",
                "fixture",
            ],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    first = invoke()
    assert first.returncode and "HUMAN REVIEW REQUIRED" in first.stderr, first.stderr
    git(repo, "add", "BACKLOG.md")
    retry = invoke()
    assert "PRECOMMIT_PASSED" in retry.stderr, retry.stderr
    assert git(repo, "rev-parse", "--verify", "HEAD", check=False).returncode


@pytest.mark.parametrize(
    ("prior", "next_status"),
    [("Deferred", "In progress"), ("Verified", "Blocked")],
)
def test_pull_forward_or_regression(repo, prior, next_status):
    old = ROW.replace("Planned", prior).replace("[Basis]", "[Test evidence]")
    updated = old.replace(prior, next_status)
    source = (repo / "BACKLOG.md").read_text().replace(ROW, old)
    (repo / "BACKLOG.md").write_text(source)
    git(repo, "add", "BACKLOG.md")
    with pytest.raises(ValueError, match="Review unstaged"):
        run(repo, Fake([op(before=old, after=updated)]), apply=True)
    assert (repo / "BACKLOG.md").read_text() == source.replace(old, updated)


def test_approved_amendment_is_preserved(repo):
    original = "# Plan\n## Amendments and decisions\nA01 | Approved change | Narrow staged check | DEV-01\n"
    (repo / PHASE).write_text(original)
    git(repo, "add", PHASE)
    with pytest.raises(ValueError, match="Review unstaged"):
        run(
            repo,
            Fake([op(PHASE, "", "Test covers the narrowed A01 requirement.")]),
            apply=True,
        )
    assert (repo / PHASE).read_text().startswith(original)


def test_equivalent_phase_record_not_repeated(repo):
    repeated = op(PHASE, "", "Must pass.")
    run(repo, Fake([repeated]), apply=True)
    assert not git(repo, "diff", "--name-only").stdout


def test_complete_inventory_required(repo):
    def omit(stage, policy, data, schema):
        answer = Fake()(stage, policy, data, schema)
        if stage == "identify impact":
            answer["requirements"].append("Criterion not present in this diff")
        return answer

    with pytest.raises(ValueError, match="criterion inventory"):
        run(repo, omit, close=PHASE)


def test_close_inventory_comes_from_staged_acceptance_table(repo):
    phase = """## Approved plan

### Implementation order

1. Must pass.

### Acceptance tests

| Test | Required result |
|---|---|
| Reset | Exclude previous messages |
| Live AWS | Verify a synthetic response |

## Implementation and evidence

| Test | Required result |
|---|---|
| Unrelated | Not an acceptance criterion |
"""
    (repo / PHASE).write_text(phase, encoding="utf8")
    git(repo, "add", PHASE)
    (repo / PHASE).write_text("UNSTAGED_ONLY", encoding="utf8")
    required = [
        "Reset | Exclude previous messages",
        "Live AWS | Verify a synthetic response",
    ]

    def reconcile(stage, policy, data, schema):
        assert data["acceptance_requirements"] == required
        reply = Fake()(stage, policy, data, schema)
        if stage == "reconcile":
            assert data["impact"]["requirements"] == required
            reply["criteria"] = [
                {"requirement": label, "outcome": "met", "evidence": PHASE}
                for label in required
            ]
        return reply

    with pytest.raises(ValueError, match="criterion inventory"):
        run(repo, Fake(), close=PHASE)
    run(repo, reconcile, close=PHASE)


@pytest.mark.parametrize(
    ("field", "value", "diagnostic"),
    [
        (
            "evidence",
            "phases/phase-00.md#redacted-not-a-heading",
            "anchor does not identify staged evidence",
        ),
        ("evidence", "redacted-absent.md", "file is absent from the staged snapshot"),
        ("path", "../redacted-outside.md", "path is not permitted"),
        ("after", "redacted-first\nredacted-second", "must be a single line"),
        ("reason", " ", "must not be blank"),
    ],
)
def test_rejected_operation_diagnostics_are_redacted(
    repo, field, value, diagnostic, capsys
):
    operation = op()
    operation[field] = value
    with pytest.raises(
        ValueError, match=rf"Operation 1.*: {field}: {diagnostic}"
    ) as exc:
        run(repo, Fake([operation]), apply=True)
    assert "redacted-" not in str(exc.value) + capsys.readouterr().out
    assert not git(repo, "diff", "--name-only").stdout


def test_invalid_operation_gets_one_redacted_reconciliation_retry(repo, capsys):
    bad = op(after="redacted-first\nredacted-second")
    fake = Fake([bad])

    def repair(stage, policy, data, schema):
        assert "redacted-first" not in str(data)
        if "rejected_operation" in data:
            assert "after: must be a single line" in data["rejected_operation"]
            fake.ops = [op()]
        return fake(stage, policy, data, schema)

    run(repo, repair)
    assert fake.calls == ["identify impact", "reconcile", "reconcile"]
    assert "Rejected proposal; retrying reconciliation" in capsys.readouterr().out
    assert not git(repo, "diff", "--name-only").stdout


def test_new_capability_and_repeated_proposal(repo):
    new = ROW.replace("DEV-01", "DEV-02").replace("staged check", "distinct outcome")
    proposal = Fake([op(before="", after=new)])
    with pytest.raises(ValueError, match="Review unstaged"):
        run(repo, proposal, apply=True)
    git(repo, "add", "BACKLOG.md")
    run(repo, proposal, apply=True)
    assert not git(repo, "diff", "--name-only").stdout
    assert (repo / "BACKLOG.md").read_text().count("DEV-02") == 1


EVIDENCE_PHASE = (
    "# Phase\n## Approved plan\nOriginal plan and acceptance criteria.\n"
    "```md\n## Implementation and evidence\nTemplate, not a target.\n```\n"
    "## Implementation and evidence\nExisting evidence.\n"
    "## Conclusion\nRequest phase close\n"
)


def test_multiline_phase_evidence_stays_inside_section_and_unstaged(repo):
    (repo / PHASE).write_text(EVIDENCE_PHASE, encoding="utf8")
    git(repo, "add", PHASE)
    addition = "Checks passed.\r\n\r\n- Recorded the synthetic result.\r\n- Preserved the plan."
    with pytest.raises(ValueError, match="Review unstaged"):
        run(repo, Fake([op(PHASE, "", addition)]), apply=True)
    actual = (repo / PHASE).read_text(encoding="utf8")
    assert actual == EVIDENCE_PHASE.replace(
        "## Conclusion", "\n\n" + addition.replace("\r\n", "\n") + "\n\n## Conclusion"
    )
    assert git(repo, "show", f":{PHASE}").stdout == EVIDENCE_PHASE.encode()


@pytest.mark.parametrize(
    "payload",
    [
        "First line\n## Approved plan\nReplace it.",
        "First line\n- 1. # Nested heading",
        "First line\nInjected heading\n---\nNew plan.",
        "First line\nRequest phase close",
        "First line\n~~~md\nHidden markup\n~~~",
        "First line\n<!-- injected -->",
        "First line\n\x1b[31mControl",
        "First line\n" + "AK" + "IA" + "A" * 16,
        "a\n" * 24 + "one more",
        "First line\n" + "a" * 3072,
    ],
)
def test_rejects_unsafe_or_oversized_phase_evidence(repo, payload):
    (repo / PHASE).write_text(EVIDENCE_PHASE, encoding="utf8")
    git(repo, "add", PHASE)
    with pytest.raises(ValueError, match="Operation 1.*: after:"):
        run(repo, Fake([op(PHASE, "", payload)]), apply=True)
    assert not git(repo, "diff", "--name-only").stdout


def test_multiline_cannot_create_evidence_section_or_replace_plan(repo):
    with pytest.raises(ValueError, match="requires an existing"):
        run(repo, Fake([op(PHASE, "", "First line\nSecond line")]))
    (repo / PHASE).write_text(EVIDENCE_PHASE, encoding="utf8")
    git(repo, "add", PHASE)
    with pytest.raises(ValueError, match="before: only append"):
        run(
            repo,
            Fake(
                [
                    op(
                        PHASE,
                        "Original plan and acceptance criteria.",
                        "First line\nSecond line",
                    )
                ]
            ),
        )


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("ids", "UNKNOWN-23", "not a staged capability ID"),
        ("phases", "../outside.md", "expected a repository-relative"),
        ("phases", "phases/phase-99.md", "absent from the staged snapshot"),
        ("paths", "src/missing.py", "absent from the staged snapshot"),
        ("paths", ".env", "not permitted for model context"),
    ],
)
def test_invalid_impact_reports_field_without_echoing_value(repo, field, value, reason):
    fake = Fake()

    def bad_impact(stage, policy, data, schema):
        result = fake(stage, policy, data, schema)
        result[field] = [value]
        return result

    with pytest.raises(ValueError, match=rf"Impact {field}\[1\]: .*{reason}") as error:
        run(repo, bad_impact)
    assert value not in str(error.value)
    assert fake.calls == ["identify impact"]


@pytest.mark.parametrize(
    ("scenario", "expected", "code"),
    [
        ("pass", "REVIEW PASSED — COMMIT ALLOWED", 0),
        ("preview", "REVIEW PREVIEW PASSED", 0),
        ("local", "COMMIT BLOCKED — LOCAL CHECKS FAILED", 1),
        ("model", "COMMIT BLOCKED — MODEL REVIEW FAILED", 1),
        ("validation", "COMMIT BLOCKED — REVIEW VALIDATION FAILED", 1),
        ("human", "COMMIT BLOCKED — HUMAN REVIEW REQUIRED", 1),
        ("unresolved", "COMMIT BLOCKED — UNRESOLVED REQUIREMENTS", 1),
    ],
)
def test_terminal_reporting(repo, monkeypatch, capsys, scenario, expected, code):
    original_run = subprocess.run
    fake = Fake(
        [op()]
        if scenario == "human"
        else [op("../private-fixture.md")]
        if scenario == "validation"
        else [],
        decision=scenario == "unresolved",
    )

    def run_checks(args, **kwargs):
        if args[0] != sys.executable:
            return original_run(args, **kwargs)
        failed = scenario == "local" and args[2] == "ruff"
        output = (
            b"private subprocess content\n3 passed, 1 skipped in 0.42s\n"
            if args[2] == "pytest"
            else b"private subprocess content"
        )
        return subprocess.CompletedProcess(args, int(failed), stdout=output, stderr=b"")

    def provider(*args):
        if scenario == "model":
            raise RuntimeError("private model payload")
        return fake(*args)

    monkeypatch.chdir(repo)
    monkeypatch.setattr(subprocess, "run", run_checks)
    monkeypatch.setattr(cli, "Bedrock", lambda settings: provider)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "project-review",
            "--check" if scenario == "preview" else "--hook",
            "--verbose",
        ],
    )
    staged = git(repo, "ls-files", "--stage").stdout
    assert cli.main() == code
    console = capsys.readouterr().out
    assert expected in console
    assert "private" not in console
    assert "{'requirement'" not in console
    assert "[RUN] Staged Git snapshot" in console
    assert "Total:" in console
    assert git(repo, "ls-files", "--stage").stdout == staged
    if scenario == "local":
        assert "[FAIL] Ruff lint" in console and "[PASS] Ruff lint" not in console
        assert "[RUN] Bedrock impact analysis" not in console
    else:
        assert console.index("[PASS] Pytest") < console.index(
            "[RUN] Bedrock impact analysis"
        )
        assert "3 passed, 1 skipped" in console
    if scenario in {"pass", "preview"}:
        assert "[SKIP] Independent evidence verification" in console
        assert "[SKIP] Documentation updates" in console
    if scenario == "validation":
        assert "Operation 1: path: path is not permitted" in console
    assert bool(git(repo, "diff", "--name-only").stdout) == (scenario == "human")
    print(f"\n--- {scenario} ---\n{console}", end="")
