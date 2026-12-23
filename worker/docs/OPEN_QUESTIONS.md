# Open questions
Answered 2026-12-13: Python ✔, Bedrock ✘ (use Gemini; mock for now), uxScore formula ✔, bargain_hunter ✔, level = medium.

Still open:
1. GitHub: org name + repo link (Tal Vaizbord should be an owner)
2. DynamoDB sort key attribute name (`SK`?) and final env var names: ask infra owner
3. Which hosted provider for the PoC (`anthropic` or `gemini`), `claude-haiku-5-5` is confirmed by a real call, the Gemini names are not
4. Does the Learner Lab Fargate setup have outbound internet (needed to call the LLM API)?
5. The Dockerfile still sets `LLM_PROVIDER=gemini`: owner decides whether to change it
6. Does the 180 s task timeout include Fargate start-up? The worker budget does not cover it
7. For the `demo-site` owner: a new route keeps the previous scroll position, so the cart can open below its
   checkout button. Intended?
8. For the `demo-site` owner: checkout is reachable with an empty cart. Intended?
