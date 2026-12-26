import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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
    assert first.returncode and "Review unstaged" in first.stderr, first.stderr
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


def test_new_capability_and_repeated_proposal(repo):
    new = ROW.replace("DEV-01", "DEV-02").replace("staged check", "distinct outcome")
    proposal = Fake([op(before="", after=new)])
    with pytest.raises(ValueError, match="Review unstaged"):
        run(repo, proposal, apply=True)
    git(repo, "add", "BACKLOG.md")
    run(repo, proposal, apply=True)
    assert not git(repo, "diff", "--name-only").stdout
    assert (repo / "BACKLOG.md").read_text().count("DEV-02") == 1
