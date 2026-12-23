# Decisions log (newest last)

| date | decision | why | status |
|---|---|---|---|
| 2026-12-13 | Python 3.11+ with Playwright sync API | Playwright + boto3 first-class; simplest for a single-run container | confirmed by ilay |
| 2026-12-13 | Pin `playwright==1.63.0` = Docker base image `v1.63.0-noble` | browser build must match the library version | done |
| 2026-12-13 | Structured output: Gemini `responseMimeType=application/json` + `responseJsonSchema`; fallback = schema in prompt | guaranteed JSON shape; older models may reject the schema field | done |
| 2026-12-13 | ~~Bedrock as the LLM~~ → **Gemini** (free tier), Bedrock code kept but unused | Bedrock not available in the student lab (ilay) | confirmed by ilay |
| 2026-12-13 | 3 LLM providers: bedrock / openai-compatible / mock | lab may block Bedrock; mock lets the loop run for free | done |
| 2026-12-13 | Send only the **current** screenshot + text history (not past images) | fewer tokens, faster steps, fits 150 s | done |
| 2026-12-13 | SoM: tag elements with `data-som-id`, act via that attribute; also keep a CSS path for debugging | robust within one page state, no fragile selectors | done |
| 2026-12-13 | Screenshot keeps the marks, overlay removed right after | model needs the numbers; page stays clean for the next action | done |
| 2026-12-13 | uxScore = 0.6 × formula + 0.4 × LLM score. Formula = 100 − 15·HIGH − 7·MEDIUM − 2·LOW − 25 if goal not reached | explainable in the demo but still uses model judgment | confirmed by ilay |
| 2026-12-13 | 4th persona `bargain_hunter` | exercises the planted coupon + price-filter issues | confirmed by ilay |
| 2026-12-13 | Runtime budget 150 s (`MAX_RUNTIME_SECONDS`) | Fargate task timeout 180 s; still writes a partial report | done |
| 2026-12-13 | Navigation allow-list = start URL host | never wander to third-party sites (AWS policy) | done |
| 2026-12-13 | Report language auto-detected from the goal (Hebrew goal → Hebrew thoughts) | matches the contract example | done |
| 2026-12-13 | Team uses the mock LLM only for now; Claude tests real-provider code with faked HTTP | no API spend, nobody needs a key yet | confirmed by ilay |
| 2026-12-13 | Default `GEMINI_MODEL=gemini-2.5-flash-lite` (env) | cheap vision model listed with structured output support; verify in AI Studio before first real call | to verify |
| 2026-12-13 | Gemini key sent in `x-goog-api-key` header, never in URL | keys in URLs leak into logs | done |
| 2026-12-13 | Test-first workflow: failing test commit, then implementation commit | ilay's rule | in use |
| 2026-12-13 | `handoff` LLM provider: Claude writes each step decision to a file until there is an API key; local only, raise `MAX_RUNTIME_SECONDS` when using it | ilay: "you are the reasoning for now, API later" | done |
| 2026-12-13 | Monorepo `cloud-nine-customers` (private) with worker/, infra-backend/, frontend/, demo-site/ + CI running worker tests | ilay; Tal should be an owner → GitHub org suggested | waiting on repo creation |
| 2026-12-13 | Model sees a **768px JPEG** (q70) of the marked screenshot; report keeps the full PNG | image cost grows with resolution; visual issues (pale button) still need pixels | done, ilay approved |
| 2026-12-13 | Element list = one short line per element + **UX hints from computed styles** (low-contrast <3:1, tiny-text <12px, small-target <24px, partly-offscreen); no raw HTML | HTML is thousands of tokens; hints catch what a small JPEG blurs | done |
| 2026-12-13 | History: last 4 steps in detail (thought ≤100 chars), older steps collapsed to one line | prompt stays flat as steps grow | done |
| 2026-12-13 | `OBSERVATION_MODE=text` option: no screenshot at all | cheapest; loses purely visual issues, so `hybrid` stays default | done |
| 2026-12-13 | Two tiers: `GEMINI_MODEL` (cheap, every step) + `GEMINI_SUMMARY_MODEL` (stronger, once): summary model re-checks up to `SUMMARY_IMAGES`=4 flagged screenshots and can correct step friction via `stepCritiques` | quality where it matters, cheap where it repeats | done |
| 2026-12-13 | Token usage per run in `debug.json` (`usage`, `observation`) | measure real cost once a key exists | done |
| 2026-12-22 | New provider `anthropic` (Claude API with structured output, not Bedrock), default `claude-haiku-5-5`, effort low, `max_tokens` 4000; base URL fixed to api.anthropic.com | a second hosted option; thinking counts toward output; the key must not follow a stray `ANTHROPIC_BASE_URL` | built, not called for real |
| 2026-12-22 | Gemini defaults `gemini-3.5-flash-lite` / `gemini-3.6-flash`, `maxOutputTokens` 4000 (replaces the 2.5 defaults) | 2.5 flash is deprecated per Google's deprecations page; newer models think by default | built, not called for real |
| 2026-12-22 | `MAX_RUNTIME_SECONDS` is a deadline for LLM calls: steps end by budget − 25 s, summary by budget | the 180 s task limit must not lose the report | done |
| 2026-12-22 | On any failure: generic report summary, one-line `error` on the row, detail in debug.json and log; report.json uploaded last | no internals in the dashboard; no report with missing files | done |
| 2026-12-22 | A retry-after longer than 10 s is not waited for | the SDK would sleep past the runtime budget | done |
| 2026-12-22 | The LLM deadline is wall-clock: each provider call runs in a daemon thread that is abandoned at the deadline; Playwright stays on the main thread | socket timeouts are per read, a trickling reply ran far past the budget | done |
| 2026-12-22 | Any unexpected error ends as `FAILED` with `error` on the row, even if the report cannot be written | a row must not stay `RUNNING` | done |
| 2026-12-22 | `OUTPUT_DIR` and `LLM_PROVIDER` are commented out in `.env.example` | with `docker run --env-file` they replaced the image's `/tmp/out` and provider | done |
| 2026-12-22 | The final status write is tried 3 times; if it still fails the process exits 1 (report stays uploaded) | a silent miss left the row `RUNNING` with exit 0 | done |
| 2026-12-22 | `MAX_RUNTIME_SECONDS` >= 30, step delay >= 2 s unless the provider is mock (handoff included), no decision means `FAILED` | 0 steps scored 75; the delay is a course safety rule | done |
| 2026-12-22 | A model action that is not an object, or click/type/select without `elementId`, is an LLM error | it must not reach the report as a valid action | done |
| 2026-12-23 | The prompts say the marker boxes are drawn by the tool and must not be judged | in the first real run the model reported our marker colour as the site's | done |
| 2026-12-23 | Default `MAX_RUNTIME_SECONDS` 150 → 100 | the plan's 180 s also counts Fargate start-up and image pull; a real run took 30 s for 4 steps | done, start-up not measured |
| 2026-12-23 | The Docker image defaults to `LLM_PROVIDER=mock`, with a warning in the log | an install on a clean account must work without a key | done |
| 2026-12-23 | Persona rows use sort key `itemType` = `PERSONA#<personaId>` (was `SK` = persona id) | matches the deployed table; get-job and finalize-job filter on `PERSONA#` | confirmed by the infra owner |
