import argparse
import os
import re
import tomllib
from pathlib import Path

from .model import DEFAULT_MODEL, IMPACT, RESULT, VERIFY, Bedrock, validate
from .reporting import Reporter, SafeDiagnostic
from .review import review
from .snapshot import git


def trusted(root, name, bootstrap):
    result = git(root, "show", "HEAD:" + name, check=False)
    return result.stdout.decode() if not result.returncode else bootstrap


def hook_status(root):
    result = git(root, "config", "--get", "core.hooksPath", check=False)
    return result.stdout.decode().strip()


def install(root):
    configured = hook_status(root)
    if configured and configured != ".githooks":
        raise SafeDiagnostic(
            "Existing core.hooksPath; integrate explicitly instead of replacing it"
        )
    hooks = Path(git(root, "rev-parse", "--git-path", "hooks").stdout.decode().strip())
    hooks = root / hooks
    if (
        not configured
        and hooks.exists()
        and any(p.is_file() and not p.name.endswith(".sample") for p in hooks.iterdir())
    ):
        raise SafeDiagnostic(
            "Existing Git hooks; integrate explicitly instead of hiding them"
        )
    hook = root / ".githooks/pre-commit"
    if not hook.is_file() or hook.is_symlink():
        raise SafeDiagnostic("Missing versioned hook")
    hook.chmod(hook.stat().st_mode | 0o111)
    git(root, "config", "--local", "core.hooksPath", ".githooks")


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("check", "hook", "smoke", "install", "status"):
        modes.add_argument("--" + mode, action="store_true")
    modes.add_argument("--close", metavar="PHASE")
    parser.add_argument(
        "--verbose", action="store_true", help="Show additional redacted diagnostics"
    )
    args = parser.parse_args()
    reporter = Reporter(
        "hook" if args.hook else "preview" if args.check else "setup",
        args.verbose,
    )
    if args.close:
        reporter.scope = "close"
    try:
        root = Path(
            git(Path.cwd(), "rev-parse", "--show-toplevel").stdout.decode().strip()
        )
        if args.status:
            active = hook_status(root) == ".githooks" and os.access(
                root / ".githooks/pre-commit", os.X_OK
            )
            print("Hook active" if active else "Hook inactive")
            return 0 if active else 1
        defaults = {
            "model": DEFAULT_MODEL,
            "region": "us-east-2",
            "max-file-bytes": 65536,
            "max-context-bytes": 240000,
        }
        config = (
            tomllib.loads(trusted(root, "pyproject.toml", ""))
            .get("tool", {})
            .get("project-review", {})
        )
        settings = defaults | config
        policy = trusted(
            root,
            "src/project_review/policy.txt",
            Path(__file__).with_name("policy.txt").read_text(encoding="utf8"),
        )
        model_id = os.getenv("PROJECT_REVIEW_MODEL", settings["model"])
        region = os.getenv("AWS_REGION", settings["region"])
        display_model = (
            model_id
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,100}", model_id)
            else "custom target"
        )
        display_region = (
            region
            if re.fullmatch(r"[a-z]{2}(?:-[a-z]+)+-\d+", region)
            else "custom region"
        )
        reporter.emit("INFO", f"Bedrock: {display_model} | Region: {display_region}")
        if args.smoke or args.install:
            model = Bedrock(settings)
            synthetic = {
                "scope": "commit",
                "changes": {"example.md": "Synthetic spelling correction only."},
                "available_paths": ["example.md"],
                "checks": "Synthetic fixture; no application code changed.",
            }
            for stage, key, schema in (
                ("identify impact", "impact", IMPACT),
                ("reconcile", "proposed", RESULT),
                ("independent evidence check", "verification", VERIFY),
            ):
                with reporter.stage(f"Synthetic {stage}", "MODEL REVIEW FAILED"):
                    reply = model(stage, policy, synthetic, schema)
                    validate(reply, schema)
                    synthetic[key] = reply
            if (
                not synthetic["verification"]["accepted"]
                or synthetic["proposed"]["decisions"]
            ):
                reporter.failure = "UNRESOLVED REQUIREMENTS"
                raise SafeDiagnostic("Synthetic review had an unresolved finding")
            if args.install:
                review(root, model, settings, policy, reporter=reporter)
                with reporter.stage("Install local hook", "LOCAL CHECKS FAILED"):
                    install(root)
            reporter.finish()
            return 0

        def invoke(*params):
            return Bedrock(settings)(*params)

        review(
            root,
            invoke,
            settings,
            policy,
            close=args.close,
            apply=args.hook,
            reporter=reporter,
        )
        reporter.finish()
        return 0
    except Exception as exc:
        reporter.finish(exc)
        return 1
