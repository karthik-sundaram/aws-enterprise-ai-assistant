"""CloudFormation-only lab: no account lookup, deployment, or custom resources."""

import os
from pathlib import Path

from aws_cdk import App, ArnFormat, CfnOutput, Environment, RemovalPolicy, Stack
from aws_cdk import aws_bedrockagentcore as ac
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as fn
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3_assets as assets

ART = Path(__file__).resolve().parents[1] / "build/phase3"
REGION = os.getenv("AWS_REGION", "us-east-2")
MODEL = os.getenv("CHAT_MODEL_ID", "us.amazon.nova-2-lite-v1:0")
NAME = "InvoiceLab"
GATE = "invoice-lab"


class InvoiceStack(Stack):
    def __init__(self, scope, name, **kwargs):
        super().__init__(scope, name, **kwargs)

        def arn(service, resource, suffix):
            return self.format_arn(
                service=service,
                resource=resource,
                resource_name=suffix,
                arn_format=ArnFormat.SLASH_RESOURCE_NAME,
            )

        def role(label, service, source=None):
            conditions = (
                {
                    "StringEquals": {"aws:SourceAccount": self.account},
                    "ArnLike": {"aws:SourceArn": source},
                }
                if source
                else {}
            )
            return iam.Role(
                self,
                label,
                role_name=f"InvoiceLab-{label}",
                assumed_by=iam.ServicePrincipal(service, conditions=conditions),
            )

        def grant(principal, actions, resources):
            principal.add_to_policy(
                iam.PolicyStatement(actions=actions, resources=resources)
            )

        def group(label, path):
            return logs.LogGroup(
                self,
                label,
                log_group_name=path,
                retention=logs.RetentionDays.ONE_WEEK,
                removal_policy=RemovalPolicy.DESTROY,
            )

        def output(key, value):
            CfnOutput(self, key, value=value)

        runtime_role = role(
            "RuntimeRole",
            "bedrock-agentcore.amazonaws.com",
            arn("bedrock-agentcore", "runtime", NAME + "-*"),
        )
        gateway_role = role(
            "GatewayRole",
            "bedrock-agentcore.amazonaws.com",
            arn("bedrock-agentcore", "gateway", GATE + "-*"),
        )
        gateway = ac.CfnGateway(
            self,
            "Gateway",
            name=GATE,
            protocol_type="MCP",
            authorizer_type="AWS_IAM",
            role_arn=gateway_role.role_arn,
        )
        gw_logs = group(
            "GatewayLogs", "/aws/vendedlogs/bedrock-agentcore/gateway/invoice-lab"
        )
        source = logs.CfnDeliverySource(
            self,
            "GatewayLogSource",
            name="invoice-lab-source",
            log_type="APPLICATION_LOGS",
            resource_arn=gateway.attr_gateway_arn,
        )
        dest = logs.CfnDeliveryDestination(
            self,
            "GatewayLogDestination",
            name="invoice-lab-destination",
            destination_resource_arn=gw_logs.log_group_arn,
            output_format="json",
        )
        logs.CfnDelivery(
            self,
            "GatewayDelivery",
            delivery_source_name=source.name,
            delivery_destination_arn=dest.attr_arn,
            record_fields=["event_timestamp", "resource_arn", "request_id"],
        ).add_dependency(source)
        targets = []
        for action, tool in (
            ("lookup", "lookup_invoice"),
            ("draft", "draft_follow_up"),
        ):
            name = "invoice-lab-" + action
            target_name = action
            log = group(action + "Logs", "/aws/lambda/" + name)
            worker = role(action + "Role", "lambda.amazonaws.com")
            grant(
                worker,
                ["logs:CreateLogStream", "logs:PutLogEvents"],
                [log.log_group_arn + ":*"],
            )
            asset = assets.Asset(
                self, action + "Asset", path=str(ART / (action + ".zip"))
            )
            function = fn.CfnFunction(
                self,
                action + "Function",
                function_name=name,
                runtime="python3.12",
                architectures=["arm64"],
                handler="invoice_agent.handlers." + action,
                role=worker.role_arn,
                timeout=8,
                code=fn.CfnFunction.CodeProperty(
                    s3_bucket=asset.s3_bucket_name,
                    s3_key=asset.s3_object_key,
                ),
            )
            function.node.add_dependency(log)
            grant(gateway_role, ["lambda:InvokeFunction"], [function.attr_arn])
            target = ac.CfnGatewayTarget(
                self,
                action + "Target",
                gateway_identifier=gateway.attr_gateway_identifier,
                name=target_name,
                credential_provider_configurations=[
                    ac.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                        credential_provider_type="GATEWAY_IAM_ROLE"
                    )
                ],
                target_configuration=ac.CfnGatewayTarget.TargetConfigurationProperty(
                    mcp=ac.CfnGatewayTarget.McpTargetConfigurationProperty(
                        lambda_=ac.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                            lambda_arn=function.attr_arn,
                            tool_schema=ac.CfnGatewayTarget.ToolSchemaProperty(
                                inline_payload=[
                                    ac.CfnGatewayTarget.ToolDefinitionProperty(
                                        name=tool,
                                        description=(
                                            "Read synthetic invoice balance"
                                            if action == "lookup"
                                            else "Generate a synthetic draft; never send"
                                        ),
                                        input_schema=ac.CfnGatewayTarget.SchemaDefinitionProperty(
                                            type="object",
                                            properties={
                                                "invoice_id": ac.CfnGatewayTarget.SchemaDefinitionProperty(
                                                    type="string"
                                                )
                                            },
                                            required=["invoice_id"],
                                        ),
                                    )
                                ]
                            ),
                        )
                    )
                ),
            )
            target.node.add_dependency(gateway_role.node.find_child("DefaultPolicy"))
            targets.append(target)
            output(action + "TargetName", target_name)
            output(action + "LogGroup", log.log_group_name)
        archive = assets.Asset(self, "RuntimeAsset", path=str(ART / "runtime.zip"))
        grant(
            runtime_role,
            ["s3:GetObject"],
            [archive.bucket.arn_for_objects(archive.s3_object_key)],
        )
        grant(
            runtime_role,
            ["bedrock-agentcore:InvokeGateway"],
            [gateway.attr_gateway_arn],
        )
        if MODEL == "us.amazon.nova-2-lite-v1:0" and REGION == "us-east-2":
            destinations = ["us-east-1", "us-east-2", "us-west-2"]
        else:
            destinations = os.environ["MODEL_DESTINATION_REGIONS"].split(",")
        base = MODEL.removeprefix("us.")
        model_arns = [
            f"arn:{self.partition}:bedrock:{r}::foundation-model/{base}"
            for r in destinations
        ]
        if base != MODEL:
            model_arns.append(arn("bedrock", "inference-profile", MODEL))
        grant(runtime_role, ["bedrock:InvokeModel"], model_arns)
        log_prefix = f"arn:{self.partition}:logs:{self.region}:{self.account}:log-group:/aws/bedrock-agentcore/runtimes/{NAME}-*"
        grant(
            runtime_role,
            ["logs:CreateLogGroup", "logs:DescribeLogStreams"],
            [log_prefix],
        )
        # PutResourcePolicy is a CloudWatch Logs account-level API and
        # does not support resource-level permissions.
        grant(runtime_role, ["logs:PutResourcePolicy"], ["*"])
        grant(
            runtime_role,
            ["logs:CreateLogStream", "logs:PutLogEvents"],
            [log_prefix + ":log-stream:*"],
        )
        grant(
            runtime_role,
            ["logs:DescribeLogGroups"],
            [f"arn:{self.partition}:logs:{self.region}:{self.account}:*"],
        )
        runtime = ac.CfnRuntime(
            self,
            "Runtime",
            agent_runtime_name=NAME,
            role_arn=runtime_role.role_arn,
            agent_runtime_artifact=ac.CfnRuntime.AgentRuntimeArtifactProperty(
                code_configuration=ac.CfnRuntime.CodeConfigurationProperty(
                    code=ac.CfnRuntime.CodeProperty(
                        s3=ac.CfnRuntime.S3LocationProperty(
                            bucket=archive.s3_bucket_name,
                            prefix=archive.s3_object_key,
                        )
                    ),
                    runtime="PYTHON_3_12",
                    entry_point=["main.py"],
                )
            ),
            network_configuration={"networkMode": "PUBLIC"},
            protocol_configuration="HTTP",
            environment_variables={
                "GATEWAY_URL": gateway.attr_gateway_url,
                "LOOKUP_TARGET": "lookup",
                "DRAFT_TARGET": "draft",
                "CHAT_MODEL_ID": MODEL,
            },
        )
        runtime.node.add_dependency(
            runtime_role.node.find_child("DefaultPolicy"), *targets
        )
        caller = iam.ManagedPolicy(
            self,
            "InvokePolicy",
            managed_policy_name="InvoiceLab-Invoke",
            statements=[
                iam.PolicyStatement(
                    actions=["bedrock-agentcore:InvokeAgentRuntime"],
                    resources=[
                        runtime.attr_agent_runtime_arn,
                        runtime.attr_agent_runtime_arn + "/runtime-endpoint/DEFAULT",
                    ],
                )
            ],
        )
        for key, value in {
            "Region": self.region,
            "RuntimeArn": runtime.attr_agent_runtime_arn,
            "RuntimeId": runtime.attr_agent_runtime_id,
            "Qualifier": "DEFAULT",
            "GatewayUrl": gateway.attr_gateway_url,
            "GatewayId": gateway.attr_gateway_identifier,
            "GatewayLogGroup": gw_logs.log_group_name,
            "RuntimeLogGroup": f"/aws/bedrock-agentcore/runtimes/{runtime.attr_agent_runtime_id}-DEFAULT",
            "CallerPolicyArn": caller.managed_policy_arn,
        }.items():
            output(key, value)


if __name__ == "__main__":
    app = App(outdir=os.getenv("CDK_OUTDIR", "cdk.out"))
    InvoiceStack(app, "InvoiceLab", env=Environment(region=REGION))
    app.synth()
