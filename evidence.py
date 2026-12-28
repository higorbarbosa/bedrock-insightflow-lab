"""Read-only checks for this deployment. Run in CloudShell after the experiments."""

import sys, json, pathlib
import lab

c = lab.config()


def load(mode):
    return json.loads(pathlib.Path("result-" + mode + ".json").read_text())


cmd = sys.argv[1]
if cmd == "resources":
    for r in lab.cf.list_stack_resources(StackName=c["id"])["StackResourceSummaries"]:
        print("%-18s %-40s %s" % (r["LogicalResourceId"], r["ResourceType"], r["ResourceStatus"]))
elif cmd == "route":
    r = lab.session.client("apigatewayv2").get_routes(ApiId=c["Api"])["Items"][0]
    print(r["RouteKey"], r["AuthorizationType"], r["Target"])
    fn = lab.session.client("lambda").get_function_configuration(FunctionName=c["Analyst"])
    for key in ["FunctionName", "Handler", "Runtime", "MemorySize", "Timeout", "State"]:
        print(key, fn[key])
elif cmd == "flow":
    r = lab.sf.describe_state_machine(stateMachineArn=c["Flow"])
    print(r["name"], r["type"], r["status"])
    for k, v in json.loads(r["definition"])["States"].items():
        print(
            "%-20s %-12s %s"
            % (k, v["Type"], v.get("Next", "END" if v.get("End") else "conditional"))
        )
elif cmd == "jobs":
    for e in lab.sf.list_executions(stateMachineArn=c["Flow"])["executions"]:
        print(e["name"], e["status"], str(e["startDate"])[:19])
elif cmd == "objects":
    for mode in ["large", "repair", "reject"]:
        for obj in lab.s3.list_objects_v2(Bucket=c["Docs"], Prefix=load(mode)["job"] + "/")[
            "Contents"
        ]:
            print(mode, obj["Key"], obj["Size"], "bytes")
elif cmd == "policy":
    states = json.loads(lab.sf.describe_state_machine(stateMachineArn=c["Flow"])["definition"])[
        "States"
    ]
    print(json.dumps(states["Check"], indent=2))
elif cmd == "retry":
    risk = json.loads(lab.sf.describe_state_machine(stateMachineArn=c["Flow"])["definition"])[
        "States"
    ]["Specialists"]
    print(
        "Risk review", json.dumps(risk["Branches"][2]["States"]["Risk review"]["Retry"], indent=2)
    )
    print("Parallel fallback", risk["Catch"])
elif cmd == "ledger":
    r = load("repair")
    print("DynamoDB /", c["Results"])
    print(lab.result(c, r["job"])["reason"])
    for item in lab.result(c, r["job"])["usage"]:
        print(item)
elif cmd in lab.MODES:
    x = load(cmd)
    print(cmd, x["job"], x["status"], x["ms"], "ms")
    print("Stage                         ms     input    output")
    for u in x["usage"]:
        print("%-24s%8d%10d%10d" % (u["stage"], u["ms"], u["tokensIn"], u["tokensOut"]))
    print("State transitions / elapsed ms")
    for ms, state in x["trail"]:
        print("%6d   %s" % (ms, state))
else:
    raise SystemExit("Unknown view")
