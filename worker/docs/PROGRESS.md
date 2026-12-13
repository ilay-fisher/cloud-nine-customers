# Progress log

## 2026-12-13: Weeks 1-2 scope built (local)
- Playwright session: desktop 1280×800 and mobile (iPhone 13 profile), video per run, screenshot per step.
- Set-of-Mark injector (`som.js`): visible + topmost check, numbered coloured boxes, id → selector map.
- LLM layer: mock (default), Bedrock Converse tool use, OpenAI-compatible.
- Agent loop with step cap, 2–3 s sleep, runtime budget, loop guard (+ warning to the model), host allow-list.
- Contract `report.json` + validator + `debug.json`; S3 upload and DynamoDB status code written but **untested** (no AWS yet).
- `demo_stub/`: 5-page Hebrew shop with the 4 planted issues, for local tests until `/demo-site` exists.
- Tests: 8 passing (loop guard, scoring/contract, Bedrock request/parse with fake client, full desktop + mobile runs with mock).
- Mock run on stub: 4 steps, goal reached, uxScore 77, 11 s with sleeps.



## 2026-12-13: Gemini provider, test-first; monorepo prepared
- ilay: Bedrock not available → Gemini. Wrote `tests/test_gemini.py` first (7 tests, red), then `GeminiLLM` (green).
  Covers request shape, header auth, image part, structured output, 429/5xx retry, schema-rejected fallback, no retry on 4xx.
- Local monorepo with CI workflow (`.github/workflows/worker-tests.yml`, runs pytest in the Playwright image).
- 15 tests passing. `docs/sample-report.json` added for the frontend mock.

- Screenshots now at CSS-pixel size (mobile 390 px instead of 1170) via a test-first change. 16 tests passing.
- Visual status page (flow + architecture diagrams): https://claude.ai/artifact/EY8zynvRNDNCTXmtg5VhcS (update it with progress).

**Not yet verified:** a real Gemini call (team stays on mock), S3/DynamoDB writes, Docker build, CI run on GitHub.

## 2026-12-13: token-saving observation (branch `feat/token-saving-observation`)
- Tests first (14 new, red commit), then implementation. 30 tests passing.
- Measured on the stub (step 8 with 7 steps of history): prompt text 1,820 → 1,345 chars (−26%);
  desktop image 1280×800 PNG 31 KB → 768×480 JPEG 12.6 KB (−64% pixels, −60% bytes). Mobile stays 390 px wide.
- Real token savings not measured yet (needs a Gemini key); `debug.json` now logs `usage` per run.
