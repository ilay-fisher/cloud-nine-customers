# Decisions log (newest last)

| date | decision | why | status |
|---|---|---|---|
| 2026-12-13 | Python 3.11+ with Playwright sync API | Playwright + boto3 first-class; simplest for a single-run container | default, awaiting ilay |
| 2026-12-13 | Pin `playwright==1.63.0` = Docker base image `v1.63.0-noble` | browser build must match the library version | done |
| 2026-12-13 | Bedrock **Converse API** with forced tool use (`toolChoice: tool`), falls back to `any` | one API for all Bedrock models; tool use = guaranteed JSON | done |
| 2026-12-13 | Default model `anthropic.claude-3-haiku-20240307-v1:0` (env `BEDROCK_MODEL_ID`) | cheap, vision, historically on-demand in us-east-1 | **confirm what the lab offers** |
| 2026-12-13 | 3 LLM providers: bedrock / openai-compatible / mock | lab may block Bedrock; mock lets the loop run for free | done |
| 2026-12-13 | Send only the **current** screenshot + text history (not past images) | fewer tokens, faster steps, fits 150 s | done |
| 2026-12-13 | SoM: tag elements with `data-som-id`, act via that attribute; also keep a CSS path for debugging | robust within one page state, no fragile selectors | done |
| 2026-12-13 | Screenshot keeps the marks, overlay removed right after | model needs the numbers; page stays clean for the next action | done |
| 2026-12-13 | uxScore = 0.6 × formula + 0.4 × LLM score. Formula = 100 − 15·HIGH − 7·MEDIUM − 2·LOW − 25 if goal not reached | explainable in the demo but still uses model judgment | default, awaiting ilay |
| 2026-12-13 | 4th persona `bargain_hunter` | exercises the planted coupon + price-filter issues | default, awaiting ilay |
| 2026-12-13 | Runtime budget 150 s (`MAX_RUNTIME_SECONDS`) | Fargate task timeout 180 s; still writes a partial report | done |
| 2026-12-13 | Navigation allow-list = start URL host | never wander to third-party sites (AWS policy) | done |
| 2026-12-13 | Report language auto-detected from the goal (Hebrew goal → Hebrew thoughts) | matches the contract example | done |
