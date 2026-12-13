# Plan: Part 1, Worker & AI

## Week 1: local browser + SoM + first Bedrock call
- [x] Playwright headless, desktop + mobile, screenshot per step, video
- [x] Set-of-Mark injection + id → selector map
- [x] Personas, prompts, tool-use schema
- [ ] **ilay:** open Learner Lab → Bedrock → Model access; note which vision models are enabled; run
      `python run.py --llm bedrock` once against `demo_stub` (≈ 10 small calls)
- [ ] If Bedrock is blocked: tell the team, pick an API key for `--llm openai`

## Week 2: full loop, video, sleep, JSON (milestone: full local test on the demo site)
- [x] 8-10 step loop, sleep, loop guard, runtime budget, report.json + validator
- [ ] Run all 4 personas × desktop/mobile against the team's real `/demo-site` with Bedrock; save reports as frontend fixtures
- [ ] Hand `out/reports/...` sample to the frontend owner as the mock JSON
- [ ] Tune: if the model clicks wrong numbers, raise screenshot clarity (bigger labels) or add element list hints

## Week 3: cloud (milestone: first end-to-end run in AWS)
- [ ] Agree with infra owner: bucket name, table name + key attribute names, env var names (`S3_BUCKET`, `JOBS_TABLE`)
- [ ] Test `storage.py` locally with Lab creds: `S3_BUCKET=... JOBS_TABLE=... python run.py --llm bedrock`
- [ ] `docker build -t ux-worker .` and run locally with `-e` vars + `~/.aws` mounted
- [ ] Push to ECR (us-east-1): `aws ecr get-login-password | docker login ...`, tag, push
- [ ] Fargate task definition uses **LabRole** as task role + execution role; 1 vCPU / 2-3 GB memory (Chromium)
- [ ] Replace the dummy container in Step Functions; run one job with 3 personas

## Week 4: tuning + edge cases (milestone: 3 personas in parallel, stable)
- [ ] Prompt tuning per persona (compare reports; personas should disagree in believable ways)
- [ ] Edge cases: cookie banners/modals, pages with 0 clickables, very long pages, site down, Bedrock throttling
- [ ] CloudWatch log review; make sure every failure still writes a FAILED report + status

## Week 5: buffer
- [ ] Bug fixes, demo rehearsal with recorded sessions as backup
