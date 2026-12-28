"""Generate Amazon States Language using direct Lambda integration."""


def definition(arn):
    def task(op, path=None, nxt=None, data="$", catch=True):
        s = dict(
            Type="Task",
            Resource=arn,
            Parameters={"op": op, "data.$": data},
            TimeoutSeconds=65,
            Retry=[
                dict(
                    ErrorEquals=[
                        "TemporaryFailure",
                        "Lambda.TooManyRequestsException",
                        "Lambda.ServiceException",
                        "ThrottlingException",
                    ],
                    IntervalSeconds=2,
                    BackoffRate=2,
                    MaxAttempts=2,
                )
            ],
        )
        if path:
            s["ResultPath"] = "$." + path
        if nxt:
            s["Next"] = nxt
        else:
            s["End"] = True
        if nxt and catch:
            s["Catch"] = fail
        return s

    fail = [dict(ErrorEquals=["States.ALL"], ResultPath="$.error", Next="Manual review")]
    topics = ["Technical", "Financial", "Risk"]
    states = {
        "Split in S3": task("prepare", "keys", "Read parts"),
        "Read parts": dict(
            Type="Map",
            ItemsPath="$.keys",
            MaxConcurrency=3,
            ItemSelector={
                "part.$": "$$.Map.Item.Value",
                "job.$": "$.job",
                "mode.$": "$.mode",
                "attempt.$": "$.attempt",
            },
            ItemProcessor=dict(
                ProcessorConfig={"Mode": "INLINE"},
                StartAt="Extract",
                States={"Extract": task("extract")},
            ),
            ResultPath="$.facts",
            Next="Plan",
            Catch=fail,
        ),
        "Plan": dict(
            Type="Choice",
            Choices=[
                dict(Variable="$.mode", StringEquals=m, Next=t)
                for m, t in [("single", "Compose"), ("serial", "Technical")]
            ],
            Default="Specialists",
        ),
        "Specialists": dict(
            Type="Parallel",
            Branches=[
                dict(StartAt=a + " review", States={a + " review": task(a)}) for a in topics
            ],
            ResultPath="$.notes",
            Next="Compose",
            Catch=fail,
        ),
        "Compose": task("report", "draft", "Evaluate"),
        "Evaluate": task("judge", "verdict", "Check"),
        "Check": dict(
            Type="Choice",
            Choices=[
                dict(Variable="$.verdict.ok", BooleanEquals=True, Next="Accept"),
                dict(Variable="$.attempt", NumericGreaterThanEquals=2, Next="Manual review"),
            ],
            Default="Revise",
        ),
        "Revise": dict(
            Type="Pass",
            Parameters={
                "job.$": "$.job",
                "mode.$": "$.mode",
                "facts.$": "$.facts",
                "verdict.$": "$.verdict",
                "attempt.$": "States.MathAdd($.attempt, 1)",
            },
            Next="Compose",
        ),
        "Accept": task("accepted"),
        "Manual review": task("manual"),
    }
    for a, nxt in zip(topics, topics[1:] + ["Compose"]):
        states[a] = task(a, a, nxt)
    return dict(StartAt="Split in S3", States=states, TimeoutSeconds=420)
