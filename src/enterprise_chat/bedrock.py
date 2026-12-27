"""Text-only Bedrock Runtime adapter."""

import os
from contextlib import closing
from dataclasses import dataclass
from time import monotonic

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    NoCredentialsError,
    ParamValidationError,
    PartialCredentialsError,
    ReadTimeoutError,
)

from .prompt import SYSTEM_PROMPT

DEFAULT_REGION = "us-east-2"
DEFAULT_MODEL = "us.amazon.nova-2-lite-v1:0"
MAX_TOKENS = 512


@dataclass(frozen=True)
class Answer:
    text: str
    stop: str | None
    usage: dict
    elapsed: float
    ttft: float | None = None

    @property
    def complete(self):
        return self.stop in {"end_turn", "stop_sequence"} and bool(self.text.strip())


class Bedrock:
    def __init__(self, client, model_id, clock=monotonic):
        self.client = client
        self.model_id = model_id
        self.clock = clock

    @classmethod
    def from_environment(cls):
        client = boto3.client(
            "bedrock-runtime",
            region_name=os.getenv("AWS_REGION", DEFAULT_REGION),
            config=Config(
                connect_timeout=5,
                read_timeout=45,
                retries={"mode": "standard", "total_max_attempts": 2},
            ),
        )
        return cls(client, os.getenv("CHAT_MODEL_ID", DEFAULT_MODEL))

    def ask(self, messages, emit=None):
        request = dict(
            modelId=self.model_id,
            messages=messages,
            system=[{"text": SYSTEM_PROMPT}],
            inferenceConfig={"maxTokens": MAX_TOKENS},
        )
        if emit is None:
            start = self.clock()
            response = self.client.converse(**request)
            elapsed = self.clock() - start
            blocks = response.get("output", {}).get("message", {}).get("content", [])
            return Answer(
                "".join(block.get("text", "") for block in blocks),
                response.get("stopReason"),
                response.get("usage", {}),
                elapsed,
            )

        chunks = []
        stop = None
        usage = {}
        ttft = None
        start = self.clock()
        with closing(self.client.converse_stream(**request)["stream"]) as events:
            for event in events:
                if "contentBlockDelta" in event:
                    text = event["contentBlockDelta"]["delta"].get("text", "")
                    if text:
                        if ttft is None:
                            ttft = self.clock() - start
                        chunks.append(text)
                        emit(text)
                elif "messageStop" in event:
                    stop = event["messageStop"].get("stopReason")
                elif "metadata" in event:
                    usage = event["metadata"].get("usage", {})
        return Answer("".join(chunks), stop, usage, self.clock() - start, ttft)


AWS_ERRORS = (BotoCoreError, ClientError, TimeoutError)


def guidance(error):
    if isinstance(error, (NoCredentialsError, PartialCredentialsError)):
        return "AWS credentials are unavailable. Sign in to your AWS profile and retry."
    if isinstance(error, (ConnectTimeoutError, ReadTimeoutError, TimeoutError)):
        return "Bedrock timed out. Check connectivity and retry manually."
    if isinstance(error, ParamValidationError):
        return "Invalid request configuration. Check AWS_REGION and CHAT_MODEL_ID."
    if isinstance(error, ClientError):
        details = error.response.get("Error", {})
        code = details.get("Code", "").lower()
        if code in {
            "expiredtoken",
            "expiredtokenexception",
            "unrecognizedclientexception",
            "invalidsignatureexception",
        }:
            return "AWS authentication failed. Refresh your AWS profile and retry."
        if code in {"accessdeniedexception", "unauthorizedexception"}:
            return "Bedrock access denied. Check model access and IAM permissions for InvokeModel and InvokeModelWithResponseStream."
        if code in {"throttlingexception", "servicequotaexceededexception"}:
            return "Bedrock rate or quota limit reached. Wait and retry manually."
        if code in {"modeltimeoutexception", "requesttimeout"}:
            return "Bedrock timed out. Retry manually."
        if code == "validationexception":
            message = details.get("Message", "").lower()
            if any(
                term in message
                for term in (
                    "context",
                    "too long",
                    "too many tokens",
                    "input length",
                    "input token",
                    "maximum length",
                )
            ):
                return "The request may exceed the model context limit. Use /reset and try a shorter prompt."
            return "Bedrock rejected the request. Check model compatibility and region, or use /reset if the context is too large."
        if code == "resourcenotfoundexception":
            return "Bedrock model or profile not found. Check CHAT_MODEL_ID and AWS_REGION."
    return "Bedrock request did not complete. Check your AWS profile and service availability; retry manually."
