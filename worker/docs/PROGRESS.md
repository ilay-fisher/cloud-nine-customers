# Progress log

## 2026-12-13: Weeks 1-2 scope built (local)
- Playwright session: desktop 1280×800 and mobile (iPhone 13 profile), video per run, screenshot per step.
- Set-of-Mark injector (`som.js`): visible + topmost check, numbered coloured boxes, id → selector map.
- LLM layer: Bedrock Converse tool use, OpenAI-compatible fallback, mock provider.
- Agent loop with step cap, 2–3 s sleep, runtime budget, loop guard (+ warning to the model), host allow-list.
- Contract `report.json` + validator + `debug.json`; S3 upload and DynamoDB status code written but **untested** (no AWS yet).
- `demo_stub/`: 5-page Hebrew shop with the 4 planted issues, for local tests until `/demo-site` exists.
- Tests: 8 passing (loop guard, scoring/contract, Bedrock request/parse with fake client, full desktop + mobile runs with mock).
- Mock run on stub: 4 steps, goal reached, uxScore 77, 11 s with sleeps.

**Not yet verified:** a real Bedrock call (needs Learner Lab creds), S3/DynamoDB writes, Docker build.
