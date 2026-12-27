import argparse
import re
import sys

from .bedrock import AWS_ERRORS, Bedrock, guidance
from .session import Session


def metrics(answer):
    def timing(value):
        return "unavailable" if value is None else f"{value:.3f}s"

    def count(key):
        value = answer.usage.get(key)
        return "unavailable" if value is None else value

    return (
        f"[elapsed={timing(answer.elapsed)} TTFT={timing(answer.ttft)} "
        f"tokens input={count('inputTokens')} output={count('outputTokens')} "
        f"total={count('totalTokens')} stop={answer.stop or 'unavailable'}]"
    )


def display_turn(session, prompt, stream, out):
    deltas = 0

    def emit(text):
        nonlocal deltas
        print(text, end="", file=out, flush=True)
        deltas += 1

    try:
        answer = session.ask(prompt, emit if stream else None)
    finally:
        if deltas:
            print(file=out)
    if not stream and answer.text:
        print(answer.text, file=out)
    print(metrics(answer), file=out)
    if not answer.complete:
        reason = (
            "Truncated (max_tokens)"
            if answer.stop == "max_tokens"
            else "Incomplete or blocked response"
        )
        print(f"{reason}; turn not saved.", file=out)
    return answer, deltas


def interactive(session, stream, read, out, err):
    try:
        while True:
            prompt = read("You> ").strip()
            if not prompt:
                continue
            if prompt == "/exit":
                return 0
            if prompt == "/reset":
                session.reset()
                print("Session reset.", file=out)
                continue
            try:
                display_turn(session, prompt, stream, out)
            except AWS_ERRORS as exc:
                print(f"{guidance(exc)} Turn not saved.", file=err)
    except (EOFError, KeyboardInterrupt):
        print(file=out)
        return 0


def smoke(session, out):
    first, _ = display_turn(
        session,
        "Remember that invoice DEMO-17 totals $120. A $35 credit applies. Acknowledge briefly.",
        False,
        out,
    )
    if not first.complete:
        return False
    second, deltas = display_turn(
        session,
        "What is the remaining balance on that invoice?",
        True,
        out,
    )
    usage_keys = {"inputTokens", "outputTokens", "totalTokens"}
    passed = (
        second.complete
        and re.search(r"(?<![\d.])85(?:\.00)?(?!\d|\.\d)", second.text) is not None
        and deltas > 0
        and first.elapsed >= 0
        and first.ttft is None
        and second.ttft is not None
        and 0 <= second.ttft <= second.elapsed
        and all(
            all(isinstance(answer.usage.get(key), int) for key in usage_keys)
            for answer in (first, second)
        )
    )
    print(
        f"Synthetic smoke {'passed' if passed else 'failed'}; streamed text deltas: {deltas}.",
        file=out,
    )
    return passed


def main(argv=None, *, backend_factory=None, read=None, out=None, err=None):
    parser = argparse.ArgumentParser(
        description="Chat with Bedrock using synthetic examples."
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--no-stream", action="store_true", help="Use buffered Converse")
    modes.add_argument(
        "--smoke", action="store_true", help="Run two live synthetic turns"
    )
    args = parser.parse_args(argv)
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    try:
        backend = (backend_factory or Bedrock.from_environment)()
        session = Session(backend)
        if args.smoke:
            print(
                f"Synthetic Bedrock smoke: {backend.model_id} in {backend.client.meta.region_name}",
                file=out,
                flush=True,
            )
            return 0 if smoke(session, out) else 1
        return interactive(session, not args.no_stream, read or input, out, err)
    except AWS_ERRORS as exc:
        print(guidance(exc), file=err)
        return 1
    except KeyboardInterrupt:
        print(file=out)
        return 130 if args.smoke else 0
