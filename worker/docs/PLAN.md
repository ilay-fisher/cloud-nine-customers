# Plan: Part 1, Worker & AI

## Week 1: local browser + SoM + first Bedrock call
- [x] Playwright headless, desktop + mobile, screenshot per step, video
- [x] Set-of-Mark injection + id → selector map
- [x] Personas, prompts, tool-use schema
- [x] Bedrock checked: not available in the student lab → Gemini provider (test-first)
- [ ] Repo on GitHub (org with Tal as owner) + CI green
- [ ] Later, when the team wants real calls: free Gemini key, one run against `demo_stub`, check model name in AI Studio

## Week 2: full loop, video, sleep, JSON (milestone: full local test on the demo site)
- [x] 8-10 step loop, sleep, loop guard, runtime budget, report.json + validator
- [ ] Run all 4 personas × desktop/mobile against the team's real `/demo-site` (mock now, Gemini later); save reports as frontend fixtures
- [ ] Hand `out/reports/...` sample to the frontend owner as the mock JSON
- [ ] Tune: if the model clicks wrong numbers, raise screenshot clarity (bigger labels) or add element list hints

## Week 3: cloud (milestone: first end-to-end run in AWS)
- [ ] Agree with infra owner: bucket name, table name + key attribute names, env var names (`S3_BUCKET`, `JOBS_TABLE`)
- [ ] Tests first for `storage.py` (moto or fake client), then try locally with Lab creds: `S3_BUCKET=... JOBS_TABLE=... python run.py`
- [ ] Fargate needs outbound internet to reach Gemini (public subnet + public IP or NAT): tell infra owner
- [ ] Pass `GEMINI_API_KEY` as a task-definition env var / secret, never in the image
- [ ] Gemini free-tier rate limit vs 3 parallel personas: measure; if 429s, add a shared delay or use a paid key for the demo
- [ ] `docker build -t ux-worker .` and run locally with `-e` vars + `~/.aws` mounted
- [ ] Push to ECR (us-east-1): `aws ecr get-login-password | docker login ...`, tag, push
- [ ] Fargate task definition uses **LabRole** as task role + execution role; 1 vCPU / 2-3 GB memory (Chromium)
- [ ] Replace the dummy container in Step Functions; run one job with 3 personas

## Token saving (done early, 13 Dec)
- [x] JPEG 768px, compact element list + UX hints, trimmed history, text-only mode, two model tiers, usage log
- [ ] With a key: compare tokens/cost of hybrid vs text on the demo site, pick defaults

## Week 4: tuning + edge cases (milestone: 3 personas in parallel, stable)
- [ ] Prompt tuning per persona (compare reports; personas should disagree in believable ways)
- [ ] Edge cases: cookie banners/modals, pages with 0 clickables, very long pages, site down, Gemini 429 rate limits
- [ ] CloudWatch log review; make sure every failure still writes a FAILED report + status

## Week 5: buffer
- [ ] Bug fixes, demo rehearsal with recorded sessions as backup
