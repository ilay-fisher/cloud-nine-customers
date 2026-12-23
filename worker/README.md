# /worker: UX bot engine (Part 1, Worker & AI)

Autonomous agent that opens a site in headless Chromium, marks every clickable element with a number
(Set-of-Mark), asks a multimodal LLM what a given persona would do next, acts, records video, and writes
`report.json` in the shared contract format.

## Quick start (local, no AWS needed)
```bash
cd worker
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
playwright install chromium ffmpeg        # once (not needed inside the Docker image)

# terminal 1: the local shop stub (4 planted UX issues)
cd demo_stub && python -m http.server 8000
# terminal 2: one persona run with the free mock LLM
python run.py --persona non_tech_user --url http://localhost:8000/index.html
python run.py --persona impatient_mobile_shopper --viewport mobile --headed   # watch it
pytest -q                                   # unit and full desktop + mobile runs
```
Output: `out/reports/{jobId}/{personaId}/` → `step_N.png`, `session.webm`, `report.json`, `debug.json`
(same keys as in S3, so the cloud upload is a 1:1 copy).

## Real LLM (later; the team uses the mock for now)
Bedrock is **not** available in the student lab. Two hosted providers are wired up. `anthropic` has
done one real run (2026-12-23, see `docs/PROGRESS.md`); **`gemini` has not been called for real yet**. Tests use fake HTTP:
```bash
export ANTHROPIC_API_KEY=...         # Claude API, default model claude-haiku-5-5
python run.py --llm anthropic --persona skeptical_buyer
export GEMINI_API_KEY=...            # https://aistudio.google.com/apikey
python run.py --llm gemini           # gemini-3.5-flash-lite steps, gemini-3.6-flash summary
OPENAI_API_KEY=... python run.py --llm openai    # any OpenAI-compatible API
```
Other model settings, including `OPENAI_SUMMARY_MODEL` and `BEDROCK_SUMMARY_MODEL_ID`, are in `.env.example`.
Free-tier note: requests per minute are limited; 3 parallel personas may hit the limit (see `docs/PLAN.md`).

### handoff (Claude, or you, as the brain)
```bash
MAX_RUNTIME_SECONDS=1800 python run.py --llm handoff
```
Each step writes `step_N.prompt.txt` (with the answer's JSON schema) and `step_N.jpg` to
`HANDOFF_DIR` (default `out/handoff/<job>/<persona>/`). Write the answer to a temporary name, then rename it to
`step_N.decision.json`. `HANDOFF_TIMEOUT_SECONDS` (default 600) is the wait per decision. If you set
`HANDOFF_DIR` yourself, give every persona its own folder, or parallel runs overwrite each other's files.

## Failure behaviour and exit codes
Exit 0 = `COMPLETED`. Exit 1 = `FAILED` (setup error, crash, upload error, or no LLM decision at all); the row
gets an `error` attribute and the report summary is a generic sentence, details are in `debug.json` and the log.
Exit 1 can also mean that the final status could not be written after 3 tries: the report may then be complete while
the row still says `RUNNING`, with no `error`.
`report.json` is uploaded last. The agent stops waiting for any LLM call at the deadline inside `MAX_RUNTIME_SECONDS`, also when the
reply trickles in. Browser shutdown, video and upload come after it (timing in `ux_agent/agent.py`).

## Working test-first
New behaviour gets a failing test first (commit "tests ... (red)"), then the code. See `docs/TESTING.md`.

## Layout
| file | what |
|---|---|
| `run.py` | CLI / container entry point (flags override env vars) |
| `ux_agent/config.py` | all settings from env vars (`.env.example`) |
| `ux_agent/browser.py` | Playwright: viewports, video, screenshots, actions, host allow-list |
| `ux_agent/som.js` | Set-of-Mark: finds clickables, draws numbered boxes, returns id → selector map |
| `ux_agent/personas.py` | 4 fixed personas |
| `ux_agent/observation.py` | what the model sees: 768px JPEG, compact element list with UX hints, trimmed history |
| `ux_agent/llm.py` | prompts, JSON schemas, providers: mock (default), handoff, Gemini, OpenAI-compatible, Bedrock |
| `ux_agent/anthropic_llm.py` | Claude API provider (official SDK) |
| `ux_agent/loop_guard.py` | stops on repeats, A-B-A-B oscillation, no progress, 3 errors in a row |
| `ux_agent/agent.py` | the loop |
| `ux_agent/report.py` | contract report + uxScore + validator |
| `ux_agent/storage.py` | local disk; S3 upload + DynamoDB status when `S3_BUCKET` / `JOBS_TABLE` set |
| `Dockerfile` | worker image (Playwright base image, env-driven, mock LLM by default) |
| `docs/` | plan, decisions, progress log, context (project memory) |

## Safety built in (course requirement)
* Hard cap `MAX_STEPS` ≤ 10 (validated), 2–3 s random sleep between steps, 100 s runtime budget enforced on LLM calls.
* Loop detection with an early warning to the model, then a hard stop.
* Navigation limited to the start URL's host (`ALLOWED_HOSTS`); only test the team's own demo site.
