from types import SimpleNamespace

import pytest

from project_review.model import IMPACT, Bedrock, validate


@pytest.mark.parametrize(
    "stop,blocks,reason",
    [
        ("max_tokens", [{"text": "{}"}], "incomplete"),
        ("end_turn", [{"text": "{}"}, {"text": "{}"}], "one structured"),
        ("end_turn", [{"text": "not JSON"}], "Expecting value"),
    ],
)
def test_provider_fails_closed(stop, blocks, reason):
    model = object.__new__(Bedrock)
    model.model = "fixture"
    model.prompt_json = False

    def converse(**request):
        assert request["outputConfig"]["textFormat"]["type"] == "json_schema"
        assert "toolConfig" not in request
        return {"stopReason": stop, "output": {"message": {"content": blocks}}}

    model.client = SimpleNamespace(converse=converse)
    with pytest.raises(ValueError, match=reason):
        model("identify impact", "trusted", {}, IMPACT)


def test_schema_rejects_unknown_fields():
    candidate = {key: [] for key in IMPACT["required"]}
    candidate["command"] = "untrusted"
    with pytest.raises(ValueError, match="unexpected"):
        validate(candidate, IMPACT)


@pytest.mark.parametrize("valid_last", [True, False])
def test_prompt_json_bounded_retry(monkeypatch, valid_last):
    import json

    from project_review import model as adapter

    requests = []
    valid = json.dumps({key: [] for key in IMPACT["required"]})
    answers = iter(
        [
            '{"ids":[],"ids":[]}',
            valid + " extra prose",
            "```json\n" + valid + "\n```" if valid_last else "{}",
        ]
    )

    def converse(**request):
        requests.append(request)
        return {
            "stopReason": "end_turn",
            "output": {
                "message": {
                    "content": [{"reasoningContent": {}}, {"text": next(answers)}]
                }
            },
        }

    monkeypatch.delenv("PROJECT_REVIEW_MODEL", raising=False)
    monkeypatch.delenv("PROJECT_REVIEW_JSON_MODE", raising=False)
    monkeypatch.setattr(
        adapter.boto3, "client", lambda *args, **kw: SimpleNamespace(converse=converse)
    )
    provider = Bedrock({"region": "us-east-2"})
    if valid_last:
        assert provider("identify impact", "trusted", {}, IMPACT) == json.loads(valid)
    else:
        with pytest.raises(ValueError, match="invalid after 3 attempts"):
            provider("identify impact", "trusted", {}, IMPACT)
    assert len(requests) == 3
    assert all("outputConfig" not in request for request in requests)
    assert all(request["modelId"] == adapter.DEFAULT_MODEL for request in requests)
    assert requests[0]["messages"] == requests[-1]["messages"]
    assert "Retry:" in requests[-1]["system"][0]["text"]
