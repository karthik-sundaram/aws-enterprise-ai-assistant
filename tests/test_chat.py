from copy import deepcopy
from io import StringIO

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

from enterprise_chat.bedrock import MAX_TOKENS, Bedrock
from enterprise_chat.cli import main, metrics
from enterprise_chat.prompt import SYSTEM_PROMPT
from enterprise_chat.session import Session


def buffered(text="Acknowledged.", stop="end_turn"):
    return {
        "output": {"message": {"content": [{"text": text}]}},
        "stopReason": stop,
        "usage": {"inputTokens": 10, "outputTokens": 3, "totalTokens": 13},
    }


class Client:
    def __init__(self):
        self.requests = []
        self.response = buffered()
        self.events = None

    def converse(self, **kwargs):
        self.requests.append(deepcopy(kwargs))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def converse_stream(self, **kwargs):
        self.requests.append(deepcopy(kwargs))
        return {"stream": self.events}


def request(turns):
    return {
        "modelId": "fixture",
        "system": [{"text": SYSTEM_PROMPT}],
        "messages": [
            {"role": role, "content": [{"text": text}]} for role, text in turns
        ],
        "inferenceConfig": {"maxTokens": MAX_TOKENS},
    }


def test_buffered_cli_multi_turn_and_reset():
    client = Client()
    backend = Bedrock(client, "fixture")
    prompts = iter(["  ", "first", "second", "/reset", "third", "/exit"])
    out, err = StringIO(), StringIO()
    assert (
        main(
            ["--no-stream"],
            backend_factory=lambda: backend,
            read=lambda _: next(prompts),
            out=out,
            err=err,
        )
        == 0
    )
    assert client.requests == [
        request([("user", "first")]),
        request(
            [("user", "first"), ("assistant", "Acknowledged."), ("user", "second")]
        ),
        request([("user", "third")]),
    ]
    assert out.getvalue().count("Acknowledged.") == 3
    assert out.getvalue().count("TTFT=unavailable") == 3
    assert "Session reset." in out.getvalue()
    assert not err.getvalue()
    Session(backend).ask("isolated")
    assert client.requests[-1] == request([("user", "isolated")])


def delta(text):
    return {"contentBlockDelta": {"delta": {"text": text}}}


def test_stream_incremental_history_and_trailing_usage():
    client = Client()
    seen = []
    timestamps = iter([10.0, 10.25, 12.0])

    def events():
        yield delta("")
        yield delta("$")
        assert seen == ["$"]
        yield delta("85")
        assert seen == ["$", "85"]
        yield {"messageStop": {"stopReason": "end_turn"}}
        yield {
            "metadata": {
                "usage": {"inputTokens": 4, "outputTokens": 2, "totalTokens": 6}
            }
        }

    client.events = events()
    backend = Bedrock(client, "fixture", clock=lambda: next(timestamps))
    session = Session(backend)
    answer = session.ask("balance", seen.append)
    assert (
        metrics(answer)
        == "[elapsed=2.000s TTFT=0.250s tokens input=4 output=2 total=6 stop=end_turn]"
    )
    backend.clock = lambda: 0
    session.ask("next")
    assert client.requests[0] == request([("user", "balance")])
    assert client.requests[-1] == request(
        [("user", "balance"), ("assistant", "$85"), ("user", "next")]
    )


def aws_error(code):
    return ClientError(
        {"Error": {"Code": code, "Message": "private context too long"}}, "Converse"
    )


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (aws_error("AccessDeniedException"), "access denied"),
        (aws_error("ThrottlingException"), "rate or quota"),
        (aws_error("ValidationException"), "/reset"),
        (ReadTimeoutError(endpoint_url="https://example.invalid"), "timed out"),
    ],
)
def test_aws_errors_are_safe_and_next_turn_recovers(error, expected):
    client = Client()
    out, err = StringIO(), StringIO()

    def prompts():
        yield "good"
        client.response = error
        yield "bad"
        client.response = buffered()
        yield "recovery"
        yield "/exit"

    sequence = prompts()
    assert (
        main(
            ["--no-stream"],
            backend_factory=lambda: Bedrock(client, "fixture"),
            read=lambda _: next(sequence),
            out=out,
            err=err,
        )
        == 0
    )
    assert expected in err.getvalue()
    assert "private" not in err.getvalue()
    assert client.requests[-1] == request(
        [("user", "good"), ("assistant", "Acknowledged."), ("user", "recovery")]
    )


@pytest.mark.parametrize(
    ("stop", "text", "label"),
    [
        ("max_tokens", "partial", "Truncated"),
        ("guardrail_intervened", "blocked", "Incomplete or blocked"),
        ("end_turn", "", "Incomplete or blocked"),
        (None, "partial", "Incomplete or blocked"),
    ],
)
def test_unsuccessful_stream_is_not_saved(stop, text, label):
    client = Client()

    def events():
        yield delta(text)
        if stop:
            yield {"messageStop": {"stopReason": stop}}

    client.events = events()
    out = StringIO()
    from enterprise_chat.cli import display_turn

    session = Session(Bedrock(client, "fixture"))
    display_turn(session, "discard", True, out)
    assert label in out.getvalue()
    assert (
        "tokens input=unavailable output=unavailable total=unavailable"
        in out.getvalue()
    )
    session.ask("recover")
    assert client.requests[-1] == request([("user", "recover")])


@pytest.mark.parametrize(
    "failure",
    [ReadTimeoutError(endpoint_url="https://example.invalid"), KeyboardInterrupt()],
)
def test_stream_failure_closes_and_is_not_replayed(failure):
    client = Client()
    closed = []

    def events():
        try:
            yield delta("partial")
            raise failure
        finally:
            closed.append(True)

    client.events = events()
    session = Session(Bedrock(client, "fixture"))
    seen = []
    with pytest.raises(type(failure)):
        session.ask("failed", seen.append)
    assert seen == ["partial"]
    assert closed == [True]
    session.ask("recover")
    assert len(client.requests) == 2
    assert client.requests[-1] == request([("user", "recover")])


@pytest.mark.parametrize("interrupt", [EOFError, KeyboardInterrupt])
def test_interactive_exit_without_call(interrupt):
    client = Client()

    def read(_):
        raise interrupt()

    assert (
        main(
            [],
            backend_factory=lambda: Bedrock(client, "fixture"),
            read=read,
            out=StringIO(),
        )
        == 0
    )
    assert not client.requests
