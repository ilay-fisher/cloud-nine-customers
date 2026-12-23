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

## 2026-12-13: first runs on a real website (demoblaze.com)
- Cloud env "cloud-nine-customers" allows only demoblaze.com hosts. Goal: "Find a phone under $400 and reach checkout".
- `demoblaze-001`, mock LLM: plumbing and Set-of-Mark work on a real site, but the mock clicked the logo and scrolled until stopped. uxScore 14 (desktop + mobile).
- New `handoff` provider (test-first: red 5 tests, then green): pauses each step, writes `step_N.png` + `step_N.prompt.txt`, waits for `step_N.decision.json`. Claude acts as the persona brain until there is an API key.
- `demoblaze-002`, Claude as brain: non_tech_user desktop reached checkout in 5 steps (uxScore 77); impatient_mobile_shopper mobile in 7 steps (uxScore 40). Run with `MAX_RUNTIME_SECONDS=1800` because think time counts.
- Bug found and fixed test-first: SoM gave the Name box the label "Total: 360" because demoblaze has two `<label for="name">`. Now the label next to (or wrapping) the field wins. Checked live on demoblaze: Name, Country, City, Credit card, Month, Year.
- Results on the status page (#real); raw files in project files `part1-worker/demo/demoblaze*/`. 24 tests passing.

## 2026-12-13: token-saving observation (branch `feat/token-saving-observation`)
- Tests first (14 new, red commit), then implementation. 30 tests passing.
- Measured on the stub (step 8 with 7 steps of history): prompt text 1,820 → 1,345 chars (−26%);
  desktop image 1280×800 PNG 31 KB → 768×480 JPEG 12.6 KB (−64% pixels, −60% bytes). Mobile stays 390 px wide.
- Real token savings not measured yet (needs a Gemini key); `debug.json` now logs `usage` per run.

## 2026-12-22: PRs combined, failure paths, Claude API provider, review fixes (local branch, not pushed)
- Merged the handoff and token-saving work; handoff now runs end to end.
- S3/DynamoDB code tested with moto. Upload, setup and crash failures end as `FAILED` with a short `error`.
- LLM calls are capped by the runtime budget (tested with a fake clock).
- New `anthropic` provider; Gemini defaults updated.
- Fixed: lost prices, false low-contrast hints (oklab/oklch), label choice, review findings, mock finishing with an empty cart.
- **Not verified:** any real LLM or AWS call, Docker build, CI on GitHub.

## 2026-12-22: single-page apps and follow-ups
- Screenshots wait for a quiet DOM after `goto` and every action, so client-side navigation is captured.
- Mock on the built `demo-site`: desktop reaches checkout with one product in 4 steps (uxScore 77), mobile in 6 (59).
- Non-numeric settings end as `FAILED`; a new or successful attempt removes the old `error`.
- Fixed: successful runs were writing an `error` attribute. `anthropic` pinned to 2.25.0.
- Reviewer defects fixed: trickling replies, lone surrogates, unwritable output folder, action fields and casing per contract, partly covered elements.

## 2026-12-23: first real LLM run (Claude Haiku), CI green
- `non_tech_user`, desktop, built `demo-site`, in Docker: checkout with one product in 4 steps, uxScore 64, 30.3 s,
  exit 0, valid report. 5 calls, 11,202 input + 1,798 output tokens (about $0.002). The key is not in the output files.
- Planted issues: the pale checkout button was found (HIGH). The hidden price filter was partly found (its link was
  called faint, not hidden). The coupon field and the 9 px returns link were not mentioned. One run only.
- Bug found: the model called the grey checkout button "brown", the colour of our own marker box, and the summary
  repeated it. The prompts now say that the boxes are not part of the site. **Not re-checked with a real run yet.**
- CI on GitHub (x86_64): 285 tests passing before this fix; 296 passing locally after it.
- **Not verified:** real AWS, a real Gemini call, the Docker image on x86_64.

## 2026-12-23: worker fits the 180 s task limit, mock image default
- Default `MAX_RUNTIME_SECONDS` 150 → 100: the 180 s limit also counts Fargate start-up and the image pull.
- The Docker image defaults to `LLM_PROVIDER=mock`, so it runs without a key; a mock run logs a warning.
- 303 tests passing locally. **Not verified:** real Fargate start-up time, the rebuilt image, a real LLM run at 100 s.

## 2026-12-23: DynamoDB key matches the infra
- The worker writes `itemType` = `PERSONA#<personaId>`. With the old key every status write failed against the real table schema, so the job would have ended `FAILED` with no reports.
- 304 tests passing locally. **Not verified:** a run in real AWS with this image.
