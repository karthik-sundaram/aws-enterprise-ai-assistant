from bedrock_agentcore.runtime import BedrockAgentCoreApp

from invoice_agent.runtime import handle

app = BedrockAgentCoreApp()


@app.entrypoint
async def invoke(payload):
    return await handle(payload)


if __name__ == "__main__":
    app.run()
