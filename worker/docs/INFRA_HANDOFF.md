# Infra handoff: running the worker in AWS

For the owner of `infra-backend/`. One container = one persona run. It starts, browses, writes its results and exits.
**Tested:** locally in Docker (arm64) with the mock and once with Claude Haiku, and against a fake S3/DynamoDB. The tests also pass
on x86_64 in GitHub Actions. **Not tested:** real AWS, LabRole, this image on x86_64, several real runs in parallel.

## 1. Environment variables

| Name | Required | Example / default |
|---|---|---|
| `JOB_ID` | yes | `job-123` (becomes part of the S3 key) |
| `URL` | yes | public URL of the demo shop, never `localhost` |
| `GOAL` | yes | the goal text from the request |
| `PERSONA` | yes | `non_tech_user`, `impatient_mobile_shopper`, `skeptical_buyer` or `bargain_hunter` |
| `VIEWPORT` | yes | `desktop` or `mobile` (default `desktop`) |
| `S3_BUCKET` | yes | bucket name; empty = nothing is uploaded |
| `JOBS_TABLE` | yes | table name; empty = no status is written |
| `LLM_PROVIDER` | yes | `mock` for the first deploy, then `anthropic` or `gemini`. **The image defaults to `mock`** (simulated findings, no key needed) |
| `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` | for that provider | **secret** |
| `AWS_REGION` | no | `us-east-1` |

Leave the rest at their defaults, and do not set `MAX_RUNTIME_SECONDS` (default 100, see section 5); the full list is in `worker/.env.example`.
Put the key in Secrets Manager or SSM and reference it under `secrets` in the task definition. Never put it in the image,
in Terraform/CDK code, or in the Step Functions input (that is visible in the execution history).

## 2. S3 keys

Everything for one run is under `reports/{jobId}/{personaId}/`:

| File | Content type | Notes |
|---|---|---|
| `report.json` | `application/json` | the contract in `CONTEXT.md`; uploaded last, so if it is there its files are too |
| `step_1.png` … `step_10.png` | `image/png` | `screenshotKey` in the report |
| `session.webm` | `video/webm` | `videoKey` in the report; `null` if recording failed |
| `debug.json` | `application/json` | internal, do not show to users |

The report holds S3 **keys**, not URLs. Keep the bucket private; the API should return presigned URLs for the dashboard.

## 3. DynamoDB

Partition key `jobId` (S), sort key `itemType` (S) = `PERSONA#<personaId>`, for example `PERSONA#non_tech_user`.

| Attribute | Type | When |
|---|---|---|
| `status` | S | `RUNNING`, then `COMPLETED` or `FAILED` |
| `updatedAt` | N | every write, epoch seconds |
| `uxScore` | N | at the end, 0-100 |
| `reportKey` | S | at the end; missing if the upload failed (a `FAILED` write removes an older one, and `uxScore`) |
| `error` | S | only on `FAILED`, one line; removed on a new run |

The worker uses `UpdateItem`, so your own attributes on the row are kept. It never touches the `METADATA` row: the API or
Step Functions must create the job and mark it finished.
A killed or timed-out container cannot write `FAILED`. Add a `Catch` in Step Functions that sets it, or the row stays `RUNNING`.

## 4. ECS task

- **Size:** 1 vCPU, 2 GB. Measured peak was about 310 MB with 1 CPU and the mock LLM. Default ephemeral storage is enough.
- **Image:** about 1.1 GB compressed, 3.8 GB on disk. Runs as non-root `pwuser`. No ports, no load balancer.
- **Architecture:** Fargate defaults to `X86_64`, so the image must be `linux/amd64`, also when it is built on an
  Apple-silicon Mac; otherwise the task cannot start. Build and push it as `infra-backend/deploy.ps1` does, with a
  temporary buildx builder that does not unpack the base image (after `docker login` to ECR):

      docker buildx create --name ux-worker --driver docker-container
      docker buildx build --builder ux-worker --platform linux/amd64 --provenance=false --tag <ECR_REPO_URI>:latest --push worker/
      docker buildx rm ux-worker

  The amd64 image builds on the Mac, but Chromium
  crashed in it on the Mac under QEMU emulation, so make its first run in AWS with `LLM_PROVIDER=mock`. CI does run the
  worker tests on real x86_64 with the same base image. Alternative: an arm64 image with `runtimePlatform: ARM64`.
- **Task role (`LabRole`):** `s3:PutObject` on `reports/*` and `dynamodb:UpdateItem` on the table.
  **Execution role:** pull from ECR, write logs, read the secret. Check that LabRole can do all of these.
- **Logs:** stdout, `awslogs` driver.
- **Exit codes:** `0` = `COMPLETED`, also when the persona did not reach its goal. Anything else = failed.
  Exit `1` also means: the run finished and uploaded its report, but the final status could not be written
  to DynamoDB, so the row may still say `RUNNING`. The Step Functions `Catch` must mark it failed.

## 5. Step Functions timeout

The work plan says `TimeoutSeconds: 180` and `MaxConcurrency: 3`. The deployed state machine uses 420 since 2026-12-23,
which an earlier version of this document suggested. The worker is built to fit 180, so both work; the group decides.
With `ecs:runTask.sync`, `TimeoutSeconds` counts the whole wait for the task, so it also includes Fargate start-up and pulling the 1.1 GB image. That is why the worker's own
budget is 100 s: steps end by 75 s, the summary by 100 s, and in the worst case browsing ends at about 109 s, plus closing
the browser and the upload. If start-up takes 60 s, that worst case leaves only about 11 s.
**Please measure the time from task start to the first log line** in the first cloud run. If it is much over 60 s, lower
`MAX_RUNTIME_SECONDS` or raise the timeout.
Use a `Catch` inside the Map, so one failed persona does not fail the other two.

## 6. Network

Outbound HTTPS (443) only, no inbound rules:

- the LLM: `api.anthropic.com` or `generativelanguage.googleapis.com`
- S3, DynamoDB, ECR, CloudWatch Logs, and Secrets Manager or SSM
- the demo shop URL. It needs an SPA fallback: unknown paths such as `/checkout` must return `index.html`

Simplest in the lab: public subnet with `assignPublicIp: ENABLED`. A private subnet needs a NAT gateway, which costs money.
Bedrock is not needed.

## 7. Please confirm

1. ~~Sort key, bucket and table names~~: `itemType`; the names come from `S3_BUCKET` and `JOBS_TABLE`.
2. Outbound internet works from Fargate in the Learner Lab.
3. LabRole covers the permissions in section 4.
4. The public URL of the demo shop.
5. Where the API key will be stored, and who creates it.

## First test

Run one task with `LLM_PROVIDER=mock`. Expect exit code 0, `report.json` in S3 and a `COMPLETED` row. Only then add the key.
