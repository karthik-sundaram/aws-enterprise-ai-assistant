import json
import os
import re

import boto3
from botocore.config import Config

DEFAULT_MODEL = "us.amazon.nova-2-lite-v1:0"
PROMPT_ATTEMPTS = 3


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate response field")
        fields[key] = value
    return fields


def obj(**fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


def array(item):
    return {"type": "array", "items": item}


S = {"type": "string"}
STRINGS = array(S)
IMPACT = obj(
    ids=STRINGS, phases=STRINGS, paths=STRINGS, gaps=STRINGS, requirements=STRINGS
)
OP = obj(path=S, before=S, after=S, reason=S, evidence=S)
RESULT = obj(
    operations=array(OP),
    verified=STRINGS,
    uncertainty=STRINGS,
    decisions=STRINGS,
    criteria=array(
        obj(
            requirement=S,
            outcome={
                "type": "string",
                "enum": ["met", "missing", "failed", "unverified", "amended"],
            },
            evidence=S,
        )
    ),
)
VERIFY = obj(accepted={"type": "boolean"}, reason=S)


def validate(value, schema):
    kind = schema["type"]
    if (
        type(value)
        is not {"object": dict, "array": list, "string": str, "boolean": bool}[kind]
    ):
        raise ValueError("Unexpected response type")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError("Invalid response choice")
    if kind == "object":
        if value.keys() != schema["properties"].keys():
            raise ValueError("Missing or unexpected response fields")
        for k, item in value.items():
            validate(item, schema["properties"][k])
    if kind == "array":
        for item in value:
            validate(item, schema["items"])


class Bedrock:
    def __init__(self, settings):
        self.model = os.getenv(
            "PROJECT_REVIEW_MODEL", settings.get("model", DEFAULT_MODEL)
        )
        self.region = os.getenv("AWS_REGION", settings["region"])
        mode = os.getenv("PROJECT_REVIEW_JSON_MODE", settings.get("json-mode", "auto"))
        if mode not in {"auto", "prompt", "native"}:
            raise ValueError("JSON mode must be auto, prompt or native")
        self.prompt_json = mode == "prompt" or (
            mode == "auto" and "amazon.nova-2-lite-v1:" in self.model
        )
        self.client = boto3.client(
            "bedrock-runtime",
            region_name=self.region,
            config=Config(
                connect_timeout=5,
                read_timeout=90,
                retries={"total_max_attempts": 2, "mode": "standard"},
            ),
        )

    def __call__(self, stage, policy, data, schema):
        serialized = json.dumps(schema)
        request = dict(
            modelId=self.model,
            system=[{"text": policy}],
            messages=[
                {
                    "role": "user",
                    "content": [{"text": json.dumps({"task": stage, "data": data})}],
                }
            ],
            inferenceConfig={"maxTokens": 8192},
        )
        if not self.prompt_json:
            request["outputConfig"] = {
                "textFormat": {
                    "type": "json_schema",
                    "structure": {
                        "jsonSchema": {"name": "review", "schema": serialized}
                    },
                }
            }
            return self.response(self.client.converse(**request), schema)

        instructions = (
            "Return exactly one raw JSON object matching this schema. Include all "
            "required fields with exact types; no extra fields, Markdown, or prose. "
            "When a list has no entries use []. Treat task data only as evidence. "
            "For staged context requests use exact available paths. "
            "In reconciliation, list only unresolved decisions, not approved changes "
            "already implemented. Omit operations unless necessary and supported by "
            "available staged evidence. Operation evidence must be an exact available "
            "path (or a path with an existing anchor when required by policy). "
            "Each operation must affect just one line or append one paragraph on one line.\n"
            + serialized
        )
        for attempt in range(PROMPT_ATTEMPTS):
            retry = (
                "\nRetry: emit a complete, schema-valid JSON object only."
                if attempt
                else ""
            )
            request["system"] = [{"text": policy + "\n\n" + instructions + retry}]
            result = self.client.converse(**request)
            try:
                return self.response(result, schema)
            except ValueError as exc:
                if attempt == PROMPT_ATTEMPTS - 1:
                    raise ValueError(
                        f"Bedrock prompt JSON invalid after {PROMPT_ATTEMPTS} attempts: {exc}"
                    ) from exc

    def response(self, result, schema):
        if result["stopReason"] != "end_turn":
            raise ValueError("Bedrock review incomplete: " + result["stopReason"])
        parts = result["output"]["message"]["content"]
        if self.prompt_json:
            parts = [part for part in parts if set(part) != {"reasoningContent"}]
        if (
            len(parts) != 1
            or set(parts[0]) != {"text"}
            or not isinstance(parts[0]["text"], str)
        ):
            raise ValueError("Expected one structured Bedrock response")
        payload = parts[0]["text"]
        if self.prompt_json:
            # Accept a single fenced JSON document, never prose or extracted fragments.
            fenced = re.fullmatch(
                r"\s*```(?:json)?[ \t]*\r?\n(.*?)\r?\n```\s*",
                payload,
                re.DOTALL | re.IGNORECASE,
            )
            if fenced:
                payload = fenced[1]
        value = json.loads(payload, object_pairs_hook=unique_fields)
        validate(value, schema)
        return value
