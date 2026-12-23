# Open questions
Answered 2026-12-13: Python ✔, Bedrock ✘ (use Gemini; mock for now), uxScore formula ✔, bargain_hunter ✔, level = medium.

Still open:
1. GitHub: org name + repo link (Tal Vaizbord should be an owner)
2. ~~DynamoDB sort key and env var names~~ → `itemType` = `PERSONA#<personaId>`, `S3_BUCKET`, `JOBS_TABLE` (2026-12-23)
3. Which hosted provider for the PoC (`anthropic` or `gemini`), `claude-haiku-5-5` is confirmed by a real call, the Gemini names are not
4. Does the Learner Lab Fargate setup have outbound internet (needed to call the LLM API)?
5. ~~Dockerfile default provider~~ → `mock` (2026-12-23)
6. How long does Fargate start-up take with this image? The 100 s worker budget allows about 60 s; nobody has measured it
7. For the `demo-site` owner: a new route keeps the previous scroll position, so the cart can open below its
   checkout button. Intended?
8. For the `demo-site` owner: checkout is reachable with an empty cart. Intended?
