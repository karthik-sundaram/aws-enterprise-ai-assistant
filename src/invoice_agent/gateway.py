"""Fresh SigV4 signature per final HTTPS request; one MCP session per turn."""

import json
import re
from contextlib import asynccontextmanager

import boto3
import httpx2
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class GatewayAuth(httpx2.Auth):
    requires_request_body = True

    def __init__(self, url, region, session):
        self.url, self.region, self.session = url, region, session

    def auth_flow(self, request):
        if str(request.url) != self.url:
            raise ValueError("Unexpected signing destination")
        credentials = self.session.get_credentials().get_frozen_credentials()
        signed = AWSRequest(
            method=request.method,
            url=self.url,
            data=request.content,
            headers=dict(request.headers),
        )
        SigV4Auth(credentials, "bedrock-agentcore", self.region).add_auth(signed)
        request.headers.update(dict(signed.headers))
        yield request


class Gateway:
    def __init__(self, session, names):
        self.session, self.names = session, names

    @classmethod
    async def discover(cls, session, lookup_target, draft_target):
        await session.initialize()
        listing = await session.list_tools()
        names = {
            "lookup": lookup_target + "___lookup_invoice",
            "draft": draft_target + "___draft_follow_up",
        }
        actual = [tool.name for tool in listing.tools]
        if listing.next_cursor or sorted(actual) != sorted(names.values()):
            raise ValueError("Unexpected Gateway tool inventory")
        return cls(session, names)

    async def call(self, action, invoice):
        response = await self.session.call_tool(
            self.names[action], {"invoice_id": invoice}, read_timeout_seconds=12
        )
        if response.is_error:
            raise ValueError("Gateway tool error")
        result = response.structured_content
        if (
            result is None
            and len(response.content) == 1
            and response.content[0].type == "text"
        ):
            result = json.loads(response.content[0].text)
        if not isinstance(result, dict):
            raise ValueError("Invalid tool result")
        return result


@asynccontextmanager
async def connect(url, region, lookup_target, draft_target):
    if not re.fullmatch(
        r"https://[a-z0-9-]+\.gateway\.bedrock-agentcore\."
        + re.escape(region)
        + r"\.amazonaws\.com/mcp",
        url,
    ):
        raise ValueError("Invalid Gateway URL or region")
    auth = GatewayAuth(url, region, boto3.Session())
    async with httpx2.AsyncClient(
        auth=auth, timeout=12, follow_redirects=False
    ) as client:
        async with streamable_http_client(url, http_client=client) as streams:
            async with ClientSession(*streams) as session:
                yield await Gateway.discover(session, lookup_target, draft_target)
