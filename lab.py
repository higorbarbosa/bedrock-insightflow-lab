"""Run from the repository root. No permanent access keys."""

import json, uuid, time, sys, pathlib, urllib.request, urllib.error
import boto3
from botocore.awsrequest import AWSRequest
from botocore.auth import SigV4Auth

sys.path.insert(0, "code")
from stack import build
from worker import MODES

region = "us-east-1"
session = boto3.Session(region_name=region)
cf = session.client("cloudformation")
sf = session.client("stepfunctions")
s3 = session.client("s3")
path = pathlib.Path("run.json")
sample = pathlib.Path("samples/atlas.txt").read_text()


def deploy():
    if path.exists():
        sys.exit("Existing run.json. Use status or cleanup first.")
    name = "insightflow-" + uuid.uuid4().hex[:8]
    template = json.dumps(build())
    cf.validate_template(TemplateBody=template)
    sid = cf.create_stack(
        StackName=name,
        TemplateBody=template,
        Capabilities=["CAPABILITY_IAM"],
        Tags=[dict(Key="Lab", Value="InsightFlow")],
    )["StackId"]
    path.write_text(json.dumps(dict(name=name, id=sid)))
    print("Creating", name, region, flush=True)
    cf.get_waiter("stack_create_complete").wait(StackName=sid, WaiterConfig={"Delay": 5})


def config():
    run = json.loads(path.read_text())
    stack = cf.describe_stacks(StackName=run["id"])["Stacks"][0]
    if not (
        stack["StackName"] == run["name"]
        and run["name"].startswith("insightflow-")
        and stack["StackId"] == run["id"]
        and dict(Key="Lab", Value="InsightFlow") in stack["Tags"]
    ):
        raise RuntimeError("Unexpected stack")
    return dict(
        name=run["name"],
        id=run["id"],
        status=stack["StackStatus"],
        **{v["OutputKey"]: v["OutputValue"] for v in stack.get("Outputs", [])},
    )


def submit(c, mode, text):
    assert mode in MODES
    url = "https://" + c["Api"] + ".execute-api.us-east-1.amazonaws.com/jobs"
    data = json.dumps(dict(mode=mode, text=text)).encode()
    req = AWSRequest(
        method="POST", url=url, data=data, headers={"Content-Type": "application/json"}
    )
    SigV4Auth(session.get_credentials().get_frozen_credentials(), "execute-api", region).add_auth(
        req
    )
    with urllib.request.urlopen(
        urllib.request.Request(url, data, dict(req.headers)), timeout=30
    ) as r:
        return json.load(r)


def execution(c, j):
    return c["Flow"].replace(":stateMachine:", ":execution:") + ":" + j


def history(c, j):
    pages = sf.get_paginator("get_execution_history").paginate(executionArn=execution(c, j))
    return [e for p in pages for e in p["events"]]


def result(c, j):
    ex = sf.describe_execution(executionArn=execution(c, j))
    events = history(c, j)
    trail = []
    for e in events:
        t = e["type"]
        if t.endswith("StateEntered") or t.endswith("Failed"):
            detail = e.get("stateEnteredEventDetails", {})
            trail.append(
                [
                    round((e["timestamp"] - ex["startDate"]).total_seconds() * 1000),
                    detail.get("name", t),
                ]
            )
    if ex["status"] == "RUNNING":
        return dict(job=j, status="RUNNING", trail=trail)
    if ex["status"] != "SUCCEEDED":
        raise RuntimeError((j, ex.get("error"), trail[-4:]))
    rows = (
        boto3.resource("dynamodb", region_name=region)
        .Table(c["Results"])
        .query(
            KeyConditionExpression="job = :j",
            ExpressionAttributeValues={":j": j},
            ConsistentRead=True,
        )["Items"]
    )
    usage = [
        {k: int(v) if k in ["ms", "tokensIn", "tokensOut"] else v for k, v in r.items()}
        for r in rows
        if "ms" in r
    ]
    data = json.loads(ex["output"])
    drafts = [
        s3.get_object(Bucket=c["Docs"], Key=f"{j}/draft-{n}.txt")["Body"].read().decode()
        for n in range(data["attempt"] + 1)
        if any(r["stage"] == "Draft " + str(n) for r in usage)
    ]
    return dict(
        **data,
        bytes=json.loads(ex["input"])["size"],
        usage=usage,
        trail=trail,
        drafts=drafts,
        ms=round((ex["stopDate"] - ex["startDate"]).total_seconds() * 1000),
        calls=len(usage),
        input=sum(r["tokensIn"] for r in usage),
        output=sum(r["tokensOut"] for r in usage),
    )


def run(c, mode, text):
    info = submit(c, mode, text)
    j = info["job"]
    print("HTTP 202", j, mode, info["size"], "bytes", flush=True)
    time.sleep(2)
    while True:
        data = result(c, j)
        if data["status"] != "RUNNING":
            break
        time.sleep(2)
    pathlib.Path("result-" + mode + ".json").write_text(json.dumps(data, indent=2))
    print(
        data["status"],
        data["ms"],
        "ms | calls",
        data["calls"],
        "| tokens",
        data["input"],
        data["output"],
    )
    print(" > ".join(t[1] for t in data["trail"]))
    print(data["reason"])


def cleanup(c):
    if (
        "Flow" in c
        and sf.list_executions(stateMachineArn=c["Flow"], statusFilter="RUNNING")["executions"]
    ):
        sys.exit("Wait for active jobs")
    if "Docs" in c:
        bucket = boto3.resource("s3", region_name=region).Bucket(c["Docs"])
        bucket.objects.all().delete()
        if list(bucket.objects.limit(1)):
            sys.exit("Bucket still contains data")
        print("Emptied", c["Docs"])
    cf.delete_stack(StackName=c["id"])
    cf.get_waiter("stack_delete_complete").wait(StackName=c["id"], WaiterConfig={"Delay": 5})
    print(c["name"], "DELETE_COMPLETE")
    for r in cf.list_stack_resources(StackName=c["id"])["StackResourceSummaries"]:
        print(r["LogicalResourceId"], r["ResourceStatus"])
    path.unlink()


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "deploy":
        deploy()
    c = config()
    if cmd in ["deploy", "status"]:
        print(c["name"], c["status"], region)
        for k in ["Docs", "Results", "Api", "Analyst"]:
            print(k, c.get(k))
    elif cmd == "cleanup":
        cleanup(c)
    elif cmd == "limit":
        try:
            sf.start_execution(
                stateMachineArn=c["Flow"], input=json.dumps({"padding": "x" * 270000})
            )
        except Exception as e:
            if not any(
                v in str(e) for v in ["262144", "InvalidExecutionInput", "ValidationException"]
            ):
                raise
            print("270 KB inline rejected:", type(e).__name__, "| maximum 262144 bytes")
    elif cmd == "logs":
        for row in session.client("logs").filter_log_events(
            logGroupName="/aws/lambda/" + c["Analyst"], filterPattern="{ $.job = * }"
        )["events"][-10:]:
            print(row["message"].strip())
    elif cmd == "summary":
        for f in sorted(pathlib.Path(".").glob("result-*.json")):
            r = json.loads(f.read_text())
            print(
                "%-10s %-10s %6d ms %2d calls %5d in %4d out %7d bytes"
                % tuple(
                    r[k] for k in ["mode", "status", "ms", "calls", "input", "output", "bytes"]
                )
            )
    else:
        for mode in sys.argv[1:]:
            run(c, mode, sample)
