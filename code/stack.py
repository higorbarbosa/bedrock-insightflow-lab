from pathlib import Path
from flow import definition


def build():
    resources = {}

    def add(name, kind, **props):
        resources[name] = {"Type": "AWS::" + kind, "Properties": props}
        return {"Ref": name}

    def arn(name):
        return {"Fn::GetAtt": [name, "Arn"]}

    def sub(s):
        return {"Fn::Sub": s}

    def role(name, service, rules):
        policy = dict(
            Version="2012-10-17",
            Statement=[dict(Effect="Allow", Action=a, Resource=r) for a, r in rules],
        )
        add(
            name,
            "IAM::Role",
            AssumeRolePolicyDocument=dict(
                Version="2012-10-17",
                Statement=[
                    dict(
                        Effect="Allow",
                        Principal={"Service": service + ".amazonaws.com"},
                        Action="sts:AssumeRole",
                    )
                ],
            ),
            Policies=[dict(PolicyName="Lab", PolicyDocument=policy)],
        )
        return arn(name)

    bucket = add(
        "Docs",
        "S3::Bucket",
        PublicAccessBlockConfiguration=dict(
            BlockPublicAcls=True,
            IgnorePublicAcls=True,
            BlockPublicPolicy=True,
            RestrictPublicBuckets=True,
        ),
    )
    table = add(
        "Results",
        "DynamoDB::Table",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[dict(AttributeName=k, AttributeType="S") for k in ["job", "stage"]],
        KeySchema=[
            dict(AttributeName=k, KeyType=t) for k, t in [("job", "HASH"), ("stage", "RANGE")]
        ],
    )
    objects = sub("${Docs.Arn}/*")

    def function(name, handler, env, rules):
        fn = sub("${AWS::StackName}-" + name)
        group = add(
            name + "Logs",
            "Logs::LogGroup",
            LogGroupName=sub("/aws/lambda/${AWS::StackName}-" + name),
            RetentionInDays=1,
        )
        execution = role(
            name + "Role",
            "lambda",
            rules + [(["logs:CreateLogStream", "logs:PutLogEvents"], arn(name + "Logs"))],
        )
        return add(
            name,
            "Lambda::Function",
            FunctionName=fn,
            Runtime="python3.12",
            Timeout=55,
            MemorySize=256,
            Role=execution,
            Handler="index." + handler,
            Environment={"Variables": env},
            Code={"ZipFile": Path("code/worker.py").read_text()},
        )

    worker = function(
        "Analyst",
        "worker",
        dict(BUCKET=bucket, TABLE=table),
        [
            (["s3:GetObject", "s3:PutObject"], objects),
            ("s3:ListBucket", arn("Docs")),
            ("dynamodb:PutItem", arn("Results")),
            (
                "bedrock:InvokeModel",
                "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0",
            ),
        ],
    )
    flow = add(
        "Flow",
        "StepFunctions::StateMachine",
        StateMachineType="STANDARD",
        StateMachineName={"Ref": "AWS::StackName"},
        Definition=definition(arn("Analyst")),
        RoleArn=role("Orchestrator", "states", [("lambda:InvokeFunction", arn("Analyst"))]),
    )
    start = function(
        "Submit",
        "start",
        dict(BUCKET=bucket, MACHINE=flow),
        [("s3:PutObject", objects), ("states:StartExecution", flow)],
    )
    api = add("Api", "ApiGatewayV2::Api", ProtocolType="HTTP", Name={"Ref": "AWS::StackName"})
    add(
        "Integration",
        "ApiGatewayV2::Integration",
        ApiId=api,
        IntegrationType="AWS_PROXY",
        IntegrationUri=arn("Submit"),
        PayloadFormatVersion="2.0",
    )
    add(
        "Route",
        "ApiGatewayV2::Route",
        ApiId=api,
        RouteKey="POST /jobs",
        AuthorizationType="AWS_IAM",
        Target=sub("integrations/${Integration}"),
    )
    add(
        "Stage",
        "ApiGatewayV2::Stage",
        ApiId=api,
        StageName="$default",
        AutoDeploy=True,
        DefaultRouteSettings=dict(ThrottlingBurstLimit=2, ThrottlingRateLimit=1),
    )
    add(
        "Invoke",
        "Lambda::Permission",
        FunctionName=start,
        Action="lambda:InvokeFunction",
        Principal="apigateway.amazonaws.com",
        SourceArn=sub("arn:aws:execute-api:us-east-1:${AWS::AccountId}:${Api}/*/POST/jobs"),
    )
    return dict(
        Resources=resources,
        Outputs={
            k: dict(Value=v)
            for k, v in dict(
                Docs=bucket, Results=table, Api=api, Analyst=worker, Flow=flow
            ).items()
        },
    )
