from time import monotonic

from .events import emit, safe_id
from .service import resolve


def handle(event, context, *, draft):
    start = monotonic()
    result = resolve(event, draft=draft)
    custom = getattr(getattr(context, "client_context", None), "custom", None) or {}
    request_id = safe_id(getattr(context, "aws_request_id", None))
    emit(
        "lambda_complete",
        start,
        result.get("error", "ok"),
        tool="draft" if draft else "lookup",
        lambda_request_id=request_id,
        gateway_request_id=safe_id(custom.get("bedrockAgentCoreAwsRequestId")),
        mcp_message_id=safe_id(custom.get("bedrockAgentCoreMcpMessageId")),
    )
    return {**result, "lambda_request_id": request_id}


def lookup(event, context):
    return handle(event, context, draft=False)


def draft(event, context):
    return handle(event, context, draft=True)
