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
pytest -q                                   # 30 tests incl. full desktop + mobile runs
```
Output: `out/reports/{jobId}/{personaId}/` → `step_N.png`, `session.webm`, `report.json`, `debug.json`
(same keys as in S3, so the cloud upload is a 1:1 copy).

## Real LLM (later; the team uses the mock for now)
Bedrock is **not** available in the student lab, so the production/PoC provider is **Gemini** (free tier).
```bash
export GEMINI_API_KEY=...            # https://aistudio.google.com/apikey
python run.py --llm gemini --persona skeptical_buyer
GEMINI_MODEL=<model> python run.py --llm gemini
OPENAI_API_KEY=... python run.py --llm openai    # any OpenAI-compatible API, if a paid PoC budget appears
# Claude (or you) as the brain: answer each out/handoff/<job>/<persona>/step_N.prompt.txt with step_N.decision.json
MAX_RUNTIME_SECONDS=1800 python run.py --llm handoff
```
Free-tier note: requests per minute are limited; the 2–3 s sleep plus retry/backoff on 429 handles one persona,
3 parallel personas may hit the limit (see `docs/PLAN.md`).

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
| `ux_agent/llm.py` | prompts, JSON schemas, providers: mock (default), handoff (file-based, Claude as brain), Gemini, OpenAI-compatible, Bedrock |
| `ux_agent/loop_guard.py` | stops on repeats, A-B-A-B oscillation, no progress, 3 errors in a row |
| `ux_agent/agent.py` | the loop |
| `ux_agent/report.py` | contract report + uxScore + validator |
| `ux_agent/storage.py` | local disk; S3 upload + DynamoDB status when `S3_BUCKET` / `JOBS_TABLE` set |
| `Dockerfile` | week 3 draft (Playwright base image, env-driven) |
| `docs/` | plan, decisions, progress log, context (project memory) |

## Safety built in (course requirement)
* Hard cap `MAX_STEPS` ≤ 10 (validated), 2–3 s random sleep between steps, 150 s runtime budget.
* Loop detection with an early warning to the model, then a hard stop.
* Navigation limited to the start URL's host (`ALLOWED_HOSTS`); only test the team's own demo site.
