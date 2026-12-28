"""Thin authenticated AgentCore Runtime client; no local invoice fallback."""

import json
import os
from contextlib import closing
from time import monotonic
from uuid import uuid4

import boto3
from botocore.config import Config


def invoke(client, arn, qualifier, session, prompt, correlation):
    reply = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        qualifier=qualifier,
        runtimeSessionId=session,
        contentType="application/json",
        accept="application/json",
        payload=json.dumps({"prompt": prompt, "correlation_id": correlation}).encode(),
    )
    stream = reply.get("response")
    if stream is None:
        raise ValueError("Missing Runtime response")
    with closing(stream):
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Oversized response")
    data = json.loads(raw)
    if (
        data.get("correlation_id") != correlation
        or type(data.get("ok")) is not bool
        or not isinstance(data.get("answer"), str)
    ):
        raise ValueError("Invalid response envelope")
    return data


def interactive(client, arn, qualifier, read=input, write=print):
    session = str(uuid4())
    write(
        "Hosted synthetic invoice agent: lookup and draft only. Cannot send messages."
    )
    try:
        while True:
            prompt = read("You> ").strip()
            if not prompt:
                continue
            if prompt == "/exit":
                return 0
            if prompt == "/reset":
                session = str(uuid4())
                write("New Runtime session.")
                continue
            if len(prompt) > 2000:
                write("Use at most 2000 characters.")
                continue
            cid, start = uuid4().hex, monotonic()
            data = {}
            try:
                data = invoke(client, arn, qualifier, session, prompt, cid)
                write(data["answer"])
            except Exception:
                write(
                    "Invocation failed. Check Runtime readiness, region, credentials, and invocation permissions."
                )
            write(
                f"[correlation={cid} elapsed={monotonic() - start:.2f}s model={data.get('model_calls', 'unavailable')} tools={data.get('tool_calls', 'unavailable')}]"
            )
    except (EOFError, KeyboardInterrupt):
        return 0


def main():
    arn = os.getenv("AGENT_RUNTIME_ARN")
    if not arn:
        print("Set AGENT_RUNTIME_ARN from the deployed stack outputs.")
        return 1
    try:
        client = boto3.client(
            "bedrock-agentcore",
            region_name=os.getenv("AWS_REGION", "us-east-2"),
            config=Config(
                connect_timeout=5, read_timeout=75, retries={"total_max_attempts": 1}
            ),
        )
        return interactive(client, arn, os.getenv("AGENT_QUALIFIER", "DEFAULT"))
    except Exception:
        print(
            "Could not initialize AWS client. Check the configured profile and region."
        )
        return 1
