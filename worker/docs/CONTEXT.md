# Context: Cloud Nine Customers, Part 1 (Worker & AI)

**Project:** University cloud course, Group T (3 people). Product: give a URL + goal, AI personas browse
the site in parallel, the dashboard shows a friction report, video and timeline.
**My part (ilay):** the worker / bot engine in `/worker`. Other parts: cloud infra + API (`/infra-backend`),
dashboard + demo shop (`/frontend`, `/demo-site`).

## Constraints
- AWS Academy Learner Lab: **us-east-1 only**, **LabRole only** (no new IAM roles), CLI creds expire every **4 h**.
- Develop and test locally first; only test against the team's own demo site.
- Mandatory safety: ≤ 10 steps, 2–3 s sleep between steps, stop on loops.
- Fargate: Step Functions Map with `MaxConcurrency: 3`, `TimeoutSeconds: 180` per task in the work plan (420 deployed) → worker budget 100 s, because the 180 s also covers container start-up.
- **Bedrock is NOT available in the student lab.** LLM = Gemini (free tier) for production/PoC, maybe a small paid
  budget later. For now the team runs only the **mock** LLM; Claude does the testing.

## Shared contract
Job request (`POST /jobs`):
```json
{"url": "...", "goal": "מצא מוצר מתחת ל-100 ש\"ח והגע למסך התשלום", "viewport": "desktop",
 "personas": ["non_tech_user", "impatient_mobile_shopper", "skeptical_buyer"]}
```
Each persona runs as its own container with env `JOB_ID, URL, GOAL, PERSONA, VIEWPORT` (+ `S3_BUCKET, JOBS_TABLE, GEMINI_API_KEY`).

Report `s3://<bucket>/reports/{jobId}/{personaId}/report.json`:
```json
{"jobId": "job-123", "personaId": "non_tech_user", "status": "COMPLETED", "uxScore": 62,
 "videoKey": "reports/job-123/non_tech_user/session.webm", "summary": "...",
 "steps": [{"stepNumber": 1, "screenshotKey": "reports/job-123/non_tech_user/step_1.png",
            "thought": "...", "action": {"type": "click", "elementId": 7},
            "frictionSeverity": "MEDIUM", "issueDescription": "...", "recommendation": "..."}]}
```
Worker additions (tell the frontend): `status` is `COMPLETED` or `FAILED`; `action.type` is one of
`click|type|select|scroll|back|done|give_up`; `elementId` is `null` for scroll/back/done/give_up;
`action.value` appears only for type/select/scroll; `videoKey` is `null` if recording failed.
`debug.json` (stop reason, scores, timings) sits next to the report and is not part of the contract.

## DynamoDB (confirmed by the infra owner)
Table `CloudNineJobs`, partition key `jobId`, sort key `itemType`: `METADATA` | `PERSONA#<personaId>`. Worker writes on its persona row:
`status` RUNNING → COMPLETED/FAILED, `updatedAt` (N), `uxScore` (N), `reportKey` (S), and on FAILED `error` (S, one line).
After an upload failure there is no `reportKey`. A new run of the same row removes `error`.
The worker never writes the `METADATA` row. The API Lambdas find persona rows by the `PERSONA#` prefix.
