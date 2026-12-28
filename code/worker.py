"""One file, two separate Lambda execution roles. Synthetic text only."""

import json, os, time, uuid, re
import boto3
from botocore.config import Config

MODEL = "amazon.nova-micro-v1:0"
AREAS = ["Technical", "Financial", "Risk"]
MODES = ["single", "serial", "parallel", "repair", "retry", "fallback", "reject", "large"]


def client(name):
    return boto3.client(name, config=Config(read_timeout=40, retries={"total_max_attempts": 1}))


def store():
    return boto3.resource("dynamodb").Table(os.environ["TABLE"])


def write(key, data):
    client("s3").put_object(Bucket=os.environ["BUCKET"], Key=key, Body=data.encode())


def read(key):
    return client("s3").get_object(Bucket=os.environ["BUCKET"], Key=key)["Body"].read().decode()


def start(event, context):
    req = json.loads(event.get("body") or "{}")
    mode, text = req["mode"], req["text"]
    if mode not in MODES or not isinstance(text, str) or not 1 <= len(text.encode()) <= 12000:
        return {"statusCode": 400, "body": "Expected 1-12000 bytes and a supported mode"}
    job = uuid.uuid4().hex[:12]
    if mode == "large":
        text += "\n" + (" " * 1023 + "\n") * 270
    key = job + "/proposal.txt"
    write(key, text)
    payload = dict(job=job, key=key, mode=mode, size=len(text.encode()), attempt=0)
    client("stepfunctions").start_execution(
        stateMachineArn=os.environ["MACHINE"], name=job, input=json.dumps(payload)
    )
    return {"statusCode": 202, "body": json.dumps(payload)}


def ask(job, label, prompt, limit=240):
    t = time.monotonic()
    res = client("bedrock-runtime").converse(
        modelId=MODEL,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"temperature": 0, "maxTokens": limit},
    )
    u = res["usage"]
    item = dict(
        job=job,
        stage=label,
        ms=round((time.monotonic() - t) * 1000),
        tokensIn=u["inputTokens"],
        tokensOut=u["outputTokens"],
    )
    store().put_item(Item=item)
    print(json.dumps(item))
    if res["stopReason"] == "max_tokens":
        raise ValueError("Truncated output")
    return res["output"]["message"]["content"][0]["text"].strip()


class TemporaryFailure(Exception):
    pass


def worker(event, context):
    op, x = event["op"], event["data"]
    job, mode, n = x["job"], x["mode"], x["attempt"]
    if op == "prepare":
        doc = read(x["key"])
        keys = []
        for idx in range(0, len(doc), 98304):
            key = job + "/part-" + str(idx // 98304)
            write(key, doc[idx : idx + 98304])
            keys.append(key)
        return keys
    if op == "extract":
        # Read each part, drop blank padding and retain only tagged evidence.
        return [
            s[:400]
            for s in read(x["part"]).splitlines()
            if any(s.startswith(a + " |") for a in AREAS)
        ][:3]
    facts = "\n".join(s for group in x["facts"] for s in group)
    if op in AREAS:
        if op == "Risk" and mode in ("retry", "fallback"):
            mark = job + "/first-attempt"
            if (
                mode == "fallback"
                or not client("s3").list_objects_v2(Bucket=os.environ["BUCKET"], Prefix=mark)[
                    "KeyCount"
                ]
            ):
                write(mark, "injected")
                raise TemporaryFailure("Controlled test before inference")
        return ask(
            job,
            op,
            "Use only this proposal. Return one short sentence about the "
            + op
            + " terms. Preserve numbers and qualifications.\n"
            + facts,
        )
    if op == "report":
        notes = x.get("notes", [])
        if mode == "serial" and n == 0:
            notes = [x[a] for a in AREAS]
        prior = x.get("verdict", {}).get("reason", "")
        prompt = (
            "Write three concise lines in English starting exactly with Technical:, "
            "Financial:, Risk:. Preserve prices, retention and recovery target. "
            "Use only the proposal. No preamble.\nProposal:\n"
            + facts
            + "\nAnalyst notes:\n"
            + "\n".join(notes)
            + "\nReview feedback: "
            + prior
        )
        draft = ask(job, "Draft " + str(n), prompt)
        if (mode == "repair" and n == 0) or mode == "reject":
            draft = "Technical: Daily backups only."  # deterministic fault injection
        key = job + "/draft-" + str(n) + ".txt"
        write(key, draft)
        return key
    if op == "judge":
        draft = read(x["draft"])
        review = ask(
            job,
            "Review " + str(n),
            "Check this report against the source. "
            "Require all three topics and no invented facts. Write PASS or FAIL alone on the first line, "
            "then give one short reason.\nSOURCE:\n" + facts + "\nREPORT:\n" + draft,
            150,
        )
        missing = checks(draft)
        ok = not missing and passed(review)
        return dict(
            ok=ok, reason=("Missing " + ", ".join(missing) + ". " if missing else "") + review
        )
    if op in ("accepted", "manual"):
        item = dict(
            job=job,
            stage="Decision",
            status=op,
            attempt=n,
            mode=mode,
            reason=x.get("verdict", {}).get("reason", "Dependency unavailable"),
        )
        store().put_item(Item=item)
        return item
    raise ValueError(op)


def checks(draft):
    # Fixture-specific checks. Presence alone cannot establish factual correctness.
    text = draft.lower().replace(",", "")
    return [
        k
        for k, pattern in [
            ("retention", r"\b35[ -]+days?\b"),
            ("price", r"\b2400\b"),
            ("recovery", r"\b8[ -]+hours?\b"),
        ]
        if not re.search(pattern, text)
    ]


def passed(review):
    # Accept an isolated decision with optional Markdown emphasis. Fail closed.
    lines = review.strip().splitlines()
    if not lines or re.search(r"\bFAIL\b", review, re.I):
        return False
    return lines[0].strip().upper() in ("PASS", "**PASS**", "PASS.", "**PASS**.")
