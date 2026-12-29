# Hands-on | Orchestrating multi-step generative AI workflows with Amazon Bedrock and AWS Step Functions

**English** · [Português (Brasil)](README.pt-BR.md)

When an application uses a model to review a document, the first useful answer often arrives quickly. The harder part is deciding what happens next. If the answer leaves out a price, should the application ask again? If a dependency is down, should it keep trying or hand the case to a person?

In **InsightFlow AI**, you’ll run the same proposal through a single drafting prompt, a sequence of specialists and three parallel branches. Then you’ll deliberately break the report and one dependency. By the end, you’ll be able to follow a decision from an HTTP response to the exact state that accepted the report or requested human review.

**Intermediate · 45–60 min · us-east-1 · Standalone lab · AIP-C01 Skill 2.5.5**

## The use case

Northwind Retail is comparing backup providers. Atlas Supply offers 35 days of retention for USD 2,400 per month. Its eight-hour recovery target sounds reassuring until you notice the qualification in the [proposal](samples/atlas.txt). There’s no guarantee and no service credit. Replacing “target” with “guarantee” would change what the buyer thinks they’re buying.

Procurement needs a short technical, financial and risk assessment. We’ll keep the report in English so you can compare it with the source line by line. An accepted draft still needs a buyer’s decision. No step signs a contract or contacts a vendor.

## Architecture and request flow

![InsightFlow AI request flow from the signed client to the decision ledger](architecture/flow-en.png)

[Editable SVG](architecture/flow-en.svg) · [Python](code/worker.py) · [Amazon States Language](code/flow.py)

<details><summary>Mermaid</summary>

```mermaid
flowchart LR
   C[CloudShell] --> G[API Gateway] --> S[Submit Lambda]
   S --> B[(S3)]
   S --> F[Step Functions Standard]
   F --> A[Analyst Lambda]
   A <--> B
   A --> M[Bedrock Converse]
   A --> D[(DynamoDB)]
   A --> L[CloudWatch Logs]
```

</details>

1. **Submit.** A Python client in AWS CloudShell signs `POST /jobs` with temporary credentials. API Gateway checks AWS IAM authorization. A 202 acknowledges submission. It says nothing about the quality of the eventual report.
2. **Start.** API Gateway invokes the Submit Lambda. The function checks the mode and input size and creates a job ID.
3. **Store.** Submit writes the proposal to a private S3 bucket under that ID. The large-file exercise adds blank lines here, after the request reaches Lambda.
4. **Orchestrate.** Submit starts a Standard workflow with the object key, mode, byte count, ID and revision counter. The workflow keeps a history you can inspect after it finishes.
5. **Dispatch.** Step Functions calls Analyst with a different operation for each task. Map handles similar items. Parallel assigns different jobs to a fixed set of branches. Choice decides what happens next.
6. **Read and write.** Analyst splits the source in S3, extracts tagged lines and saves each draft under a separate key. Only small extracts and references travel between states.
7. **Infer.** Analyst uses Bedrock Converse with Amazon Nova Micro for specialist notes, synthesis and a separate evaluation. The same model plays different roles. The evaluator can share the writer’s blind spots.
8. **Trace.** DynamoDB holds usage by job and stage plus the final decision. CloudWatch Logs records timings and token counts. The client combines those records with execution history and S3 drafts.

## Prerequisites

- [ ] Sign in to an [AWS sandbox account](https://console.aws.amazon.com/), select **US East (N. Virginia)** and verify that you can invoke [Nova Micro](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html) in us-east-1. Use synthetic data only. Check Bedrock request quotas for three overlapping calls.
- [ ] Use a lab role that can open CloudShell, deploy and delete the resources in [stack.py](code/stack.py) through CloudFormation, create and pass the three lab roles, invoke this API and read its logs, objects, table and workflow history. Cleanup needs permission to empty the lab bucket. The first use of API Gateway may require creating a service-linked role. Leave shared roles alone.
- [ ] Open [CloudShell](https://us-east-1.console.aws.amazon.com/cloudshell/home?region=us-east-1) from the console toolbar. Choose the standard environment with internet access. Wait for the shell prompt. Git, Python 3, Boto3 and AWS CLI are already available. Keep this directory until cleanup. No earlier lab, local installation or access key is required.

**Cost planning · December 2026, us-east-1.** Allow USD 0–1 for one short pass through these small samples with immediate cleanup. This is an estimate, not a billing statement or a spending cap. Check [Bedrock pricing](https://aws.amazon.com/bedrock/pricing/) and [Standard transitions](https://aws.amazon.com/step-functions/pricing/). API calls, Lambda, storage, DynamoDB and logs can also incur charges. Stored data remains billable until removed.

## Hands-on

### 1. Inspect the proposal and run the tests

#### Explore the project

📂 **bedrock-insightflow-lab/**<br>
├─ 📄 [`samples/atlas.txt`](samples/atlas.txt) — sample proposal<br>
├─ 📄 [`code/flow.py`](code/flow.py) — defines the workflow<br>
└─ 📄 [`code/worker.py`](code/worker.py) — executes review steps

☁️ **What gets created** · `lab.py deploy` — API Gateway accepts proposals. Step Functions coordinates Lambda tasks, S3 holds documents and DynamoDB records progress.

```bash
git --version
python3 -V
aws --version
git clone https://github.com/higorbarbosa/bedrock-insightflow-lab.git insightflow
cd insightflow
ls -1
```

Check that the listing includes `samples`. If it’s missing, check your directory with `pwd` before continuing.

```bash
cat samples/atlas.txt
python3 -m unittest discover tests
```

Expect four passing tests. Open [worker.py](code/worker.py) and find `checks` and `passed`. One checks three numeric patterns for this particular fixture. The other accepts an isolated PASS with limited punctuation or Markdown emphasis. Neither proves the supplier’s terms are accurate.

**Why test formatting?** In our first run, the evaluator put PASS in bold. Our original parser treated it as a rejection and used both revisions. We fixed the parser, added regression tests and reran the comparison. The next two images document that first run, excluded from the eight retained results.

![A bold PASS sent a valid draft to manual review in the original implementation.](images/verdict.png)

*A bold PASS sent a valid draft to manual review in the original implementation.*

![The original draft preserved the recovery target and the absence of a guarantee.](images/draft.png)

*The original draft preserved the recovery target and the absence of a guarantee.*

### 2. Deploy and verify the access boundary

Read [lab.py](lab.py) before you start. It synthesizes a CloudFormation template in memory and saves the stack ID in a private local file, `run.json`. Keep that file out of Git. You can inspect the template without deploying it.

```bash
python3 -c 'from lab import build,json; print(json.dumps(build(),indent=2))'
python3 lab.py deploy
python3 lab.py status
python3 evidence.py resources
python3 evidence.py route
```

Wait for **CREATE_COMPLETE**. In CloudFormation → Stacks, open the printed name and compare **Resources** with the first screen. We updated the two functions during the parser fix, so you may see CREATE_COMPLETE where our run shows UPDATE_COMPLETE.

![CloudFormation manages 15 resources, including both log groups.](images/resources.png)

*CloudFormation manages 15 resources, including both log groups.*

![AWS_IAM protects POST /jobs. Analyst runs with 256 MB and a 55-second timeout.](images/route.png)

*AWS_IAM protects POST /jobs. Analyst runs with 256 MB and a 55-second timeout.*

Open API Gateway → APIs → your API → Routes → POST /jobs. Keep **AWS_IAM** enabled. Choosing NONE would allow unsigned submissions to trigger paid work. The Submit role can start this workflow. Only Analyst has permission to invoke the specified model.

### 3. Read the workflow before running it

```bash
python3 evidence.py flow
python3 evidence.py policy
python3 evidence.py retry
```

In [flow.py](code/flow.py), follow **Plan**. The single route jumps to Compose. The serial route runs Technical, Financial and Risk in order. The default branch starts three independent tasks in Parallel. Compose consumes their notes and the extracted facts. Evaluate reads the draft and evidence in a separate call.

![The deployed state types show where execution can branch or return.](images/workflow.png)

*The deployed state types show where execution can branch or return.*

![Check tests acceptance first. A failed third draft goes to Manual review.](images/policy.png)

*Check tests acceptance first. A failed third draft goes to Manual review.*

![Two retries allow three attempts. The Parallel state catches a branch failure.](images/retry-policy.png)

*Two retries allow three attempts. The Parallel state catches a branch failure.*

**Revision and retry solve different problems.** Revise passes feedback to a new drafting prompt without rerunning the specialists. Retry repeats a failed task after two and four seconds. Catch routes a persistent dependency failure to a person. This fallback has no second model and no shared circuit breaker.

### 4. Compare the same proposal three ways

```bash
python3 lab.py single serial parallel
python3 evidence.py single
python3 evidence.py serial
python3 evidence.py parallel
```

Each mode starts a separate job. Copy the ID after **HTTP 202**. The client polls until completion and writes one result file per mode. Running a mode again replaces its local file. The cloud keeps a separate execution.

![One drafting prompt plus one evaluator explains the two recorded calls.](images/single.png)

*One drafting prompt plus one evaluator explains the two recorded calls.*

![Each specialist starts after the previous one completes.](images/serial.png)

*Each specialist starts after the previous one completes.*

![Compare the entry times for the three reviews. All started at 691 ms in this run.](images/parallel.png)

*Compare the entry times for the three reviews. All started at 691 ms in this run.*

Open Step Functions → State machines → the name printed by status → **Executions**. Match the job ID, then open **Table view** and **State view**. The timeline distinguishes concurrent tasks from a sequence. The screenshots below include our development run and later experiments.

![Match the execution name to the ID returned by the client.](images/executions.png)

*Match the execution name to the ID returned by the client.*

![In the repair run, all three specialists started together before the first draft.](images/timeline.png)

*In the repair run, all three specialists started together before the first draft.*

### 5. Force a revision, then exhaust the budget

```bash
python3 lab.py repair reject
python3 evidence.py repair
python3 evidence.py reject
```

In repair, the worker replaces the first model result with “Technical: Daily backups only.” The model still ran and incurred usage. The deterministic checks now identify three missing facts, and a separate prompt asks the model to explain the gaps. Inspect **Graph view** and select **Execution input and output** to see the final counter.

![Follow the green path through Check and back to Compose via Revise.](images/graph.png)

*Follow the green path through Check and back to Compose via Revise.*

![The second draft passed. Only drafting and evaluation repeated.](images/repair.png)

*The second draft passed. Only drafting and evaluation repeated.*

![Attempt 1 means one revision after the original draft.](images/corrected.png)

*Attempt 1 means one revision after the original draft.*

In reject, the worker substitutes the incomplete text on every pass. Check the sequence of timestamps. Three specialists plus three drafts and three evaluations account for nine responses. The state machine stops even if the judge keeps asking for changes.

![The revision counter stops at two. The last decision is manual.](images/reject.png)

*The revision counter stops at two. The last decision is manual.*

### 6. Separate a temporary failure from a persistent one

```bash
python3 lab.py retry fallback
python3 evidence.py fallback
python3 evidence.py jobs
```

In retry, Risk writes a marker to S3 and raises TemporaryFailure before the first model call. The second attempt sees the marker and proceeds. In fallback, all three attempts fail before inference. The other two specialists can still incur usage. Open the fallback execution and compare the failed branch with the final output.

![The spacing between failures includes the two- and four-second backoff intervals.](images/fallback.png)

*The spacing between failures includes the two- and four-second backoff intervals.*

![The Risk branch failed. The other two specialists completed their work.](images/caught.png)

*The Risk branch failed. The other two specialists completed their work.*

![The output says manual and explains that a dependency was unavailable.](images/manual.png)

*The output says manual and explains that a dependency was unavailable.*

![SUCCEEDED means the workflow handled the exception. Check the decision before releasing any report.](images/jobs.png)

*SUCCEEDED means the workflow handled the exception. Check the decision before releasing any report.*

### 7. Cross the 256 KiB boundary

```bash
python3 lab.py limit
python3 lab.py large
python3 evidence.py large
python3 evidence.py objects
```

The first command tries to start an execution with 270,000 characters of ASCII padding inside JSON. Expect a validation error. The [Step Functions quota](https://docs.aws.amazon.com/step-functions/latest/dg/service-quotas.html) is 262,144 UTF-8 bytes for execution, task and state input or output. A pointer only helps if intermediate results also stay small.

![Our direct request failed validation. The S3-backed job completed with a larger source.](images/limit.png)

*Our direct request failed validation. The S3-backed job completed with a larger source.*

The large mode expands the same 340-byte fixture to 276,821 bytes in S3. Map reads three parts with MaxConcurrency set to 3. The extractor discards blank lines and keeps short tagged facts. The padding tests transport only. It does not test comprehension of a long contract. For arbitrary documents, preserve complete records across chunk boundaries and retain page references.

![Three Extract entries appear before the specialist tasks.](images/large.png)

*Three Extract entries appear before the specialist tasks.*

![S3 contains the source, the parts and a separate object per draft. Compare repair and reject.](images/objects.png)

*S3 contains the source, the parts and a separate object per draft. Compare repair and reject.*

### 8. Reconcile the evidence

```bash
python3 evidence.py ledger
python3 lab.py logs
python3 lab.py summary
```

In DynamoDB → Explore items, choose the Results table printed by status. Query by **job** using the repair ID. The sort key **stage** distinguishes specialists, drafts, evaluations and the Decision item. In CloudWatch → Log groups, open the Analyst group and look for the same ID. Wait a moment if logs are still arriving.

![Each recorded model response has input tokens, output tokens and duration in milliseconds.](images/ledger.png)

*Each recorded model response has input tokens, output tokens and duration in milliseconds.*

![The last ten CloudWatch events can span several jobs. Match the ID before comparing values.](images/logs.png)

*The last ten CloudWatch events can span several jobs. Match the ID before comparing values.*

![The client keeps one local JSON file per mode. These are our eight retained runs.](images/results.png)

*The client keeps one local JSON file per mode. These are our eight retained runs.*

| Mode | Decision | Workflow ms | Calls | Input tokens | Output tokens |
|---|---|---:|---:|---:|---:|
| single | accepted | 4574 | 2 | 282 | 83 |
| serial | accepted | 4622 | 5 | 613 | 156 |
| parallel | accepted | 5327 | 5 | 607 | 150 |
| repair | accepted | 4793 | 7 | 858 | 244 |
| reject | manual | 6610 | 9 | 1039 | 337 |
| retry | accepted | 5940 | 5 | 607 | 150 |
| fallback | manual | 7942 | 2 | 174 | 47 |
| large | accepted | 4142 | 5 | 607 | 150 |

**What surprised us.** The parallel run took 705 ms longer than the serial run. All three branches entered at 691 ms, but synthesis waited until 3,138 ms. The slowest branch and orchestration overhead matter. One observation per mode cannot establish a performance advantage. Repeat with the same model and documents, alternate the order and save each result before rerunning.

The three normal paths preserved the target and the lack of a guarantee. Across eight jobs, the ledger recorded **4,787 input and 1,317 output tokens**. For a token estimate, multiply each count by the applicable per-token price and add the two amounts. The separate parser investigation added 887 input and 289 output tokens. Counts cover recorded responses, not all possible billable retries. Workflow duration excludes the client’s polling and upload time.

### 9. Explore the reports in InsightFlow AI

```bash
python3 dashboard.py
```

From CloudShell choose **Actions → Download file**. Paste the absolute path printed by the command and select Download. Open **insightflow.html** locally. The saved viewer makes no AWS calls. To explore our [recorded runs](samples/runs.json) without deploying anything, clone the repository on a computer with Python 3.10+ and run `python3 dashboard.py --sample` instead. Both exports write the same file, so rename your own report first.

![Compare decision, duration and tokens before opening a job.](images/panel-compare.png)

*Compare decision, duration and tokens before opening a job.*

![Single shows the draft and the independent evaluation call.](images/panel-one.png)

*Single shows the draft and the independent evaluation call.*

Choose **serial** and **parallel**. Check the wording of the risk assessment before comparing speed. A faster summary that turns a target into a contractual promise would fail the procurement team’s review.

![Serial starts the next analysis only after the previous one returns.](images/panel-sequence.png)

*Serial starts the next analysis only after the previous one returns.*

![Parallel shows the slowest model calls in this sample. The stage table is sorted by key, not execution order.](images/panel-concurrent.png)

*Parallel shows the slowest model calls in this sample. The stage table is sorted by key, not execution order.*

Select **repair → Earlier draft 1**. Read both versions, then switch to **reject** and find the missing terms in the review. Would you accept a report that included the three numbers but switched the units? Try that case in a unit test before trusting a numeric check.

![The original omitted the financial and risk assessments. The revision restored them.](images/panel-revised.png)

*The original omitted the financial and risk assessments. The revision restored them.*

![The reviewer still reports missing facts after two revisions.](images/panel-rejected.png)

*The reviewer still reports missing facts after two revisions.*

![Retry recovered without a content revision. The failed attempt never reached Bedrock.](images/panel-recovered.png)

*Retry recovered without a content revision. The failed attempt never reached Bedrock.*

![Fallback has no draft to download. The two completed specialist calls still appear.](images/panel-unavailable.png)

*Fallback has no draft to download. The two completed specialist calls still appear.*

![Select large → Download report. Check the job ID and the recovery clause in report.txt.](images/panel-document.png)

*Select large → Download report. Check the job ID and the recovery clause in report.txt.*

**Optional live mode.** If you deploy locally instead of CloudShell, use a current Python 3 installation, install Boto3 in a virtual environment, and sign in with [AWS CLI v2 and IAM Identity Center](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html). Use the same profile and directory for deployment, the server and cleanup. The loopback server signs requests outside the browser. Only run it on your own machine. This optional path uses the same backend. We tested the CloudShell and exported HTML path against AWS.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install boto3
aws configure sso --profile insightflow
export AWS_PROFILE=insightflow
aws sso login
python3 lab.py deploy
python3 dashboard.py --serve
```

Open http://127.0.0.1:8777 and upload **samples/atlas.txt**. Select a mode and click Run analysis. Each submission costs money. Use only synthetic UTF-8 text under 12,000 bytes with the three original tags and numeric terms. This example has no PDF parser. Wait for completion and stop the local server with Ctrl+C before cleanup.

### 10. Remove the resources

```bash
python3 lab.py cleanup
```

Save the report first. In the deployment directory, cleanup verifies the stack ID, name and tag, checks for running executions, empties the lab bucket and deletes the stack. Never put unrelated objects in this bucket. Open CloudFormation → Stacks, filter by **Deleted** and match the original name. Inspect the resource list. Remove local result files and the disposable clone when finished.

![We confirmed DELETE_COMPLETE on the stack and all 15 managed resources.](images/cleanup.png)

*We confirmed DELETE_COMPLETE on the stack and all 15 managed resources.*

## What would change with agents?

Here the developer decides which tasks run, in which order and how many times. The model generates text within that plan. A [Strands agent](https://strandsagents.com/) would be useful if a reviewer needed to select tools dynamically, for example to look up a missing supplier certificate. [Agent Squad](https://github.com/awslabs/agent-squad) can route a conversation to specialist agents. Neither framework is deployed here. Keep spending limits and purchase authorization outside model discretion.

## Troubleshooting

- **403** — Check the selected role, temporary credentials and execute-api:Invoke permission. A new route may need a few seconds to propagate. Check for an existing execution before resubmitting.
- **Unexpected manual decision** — Open the failed task’s event in Step Functions. Check model access, quotas and the Analyst log group. A caught error can still produce SUCCEEDED. A verdict with unexpected formatting also fails closed.
- **Interrupted cleanup** — Check the stack first. If still active, wait for jobs to finish and retry cleanup. If run.json is lost, identify the exact tagged stack, empty only its Docs bucket and delete that stack from CloudFormation.

## Exam tips · AIP-C01

- **Map or Parallel?** Use Map for a variable number of parts with the same processing logic. Choose Parallel for a known set of different analyses.
- **Retry or Choice?** [Retry and Catch](https://docs.aws.amazon.com/step-functions/latest/dg/concepts-error-handling.html) handle execution errors. Choice can reject a technically successful response that omitted a required field.
- **Large payload?** Use an S3 key and bound the result of every transformation, including the combined Map output.

## Summary

Atlas offered a recovery target. The buyer still needs to decide whether that’s sufficient. The most useful evidence in this lab is the path from that original clause to a draft, a review and an explicit decision. Start with one prompt, then add a step when you can explain which failure it catches and how you’ll measure the trade-off.
