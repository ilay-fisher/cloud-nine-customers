# Testing

Rule (ilay): **tests before code.** For each change: write the failing test → commit `... (red)` → implement → commit green.

```bash
pip install -r requirements-dev.txt
pytest -q                      # everything: no network, no real AWS (moto), no API key
pytest -q tests/test_gemini.py # one file
```

| test file | covers |
|---|---|
| `test_loop_guard.py` | repeat / oscillation / error-streak stops, early warning |
| `test_report.py` | contract shape, keys, score formula, normalising bad model output |
| `test_bedrock_parsing.py` | Bedrock request + tool-use parsing (fake client) |
| `test_gemini.py` | Gemini request shape, auth header, retries, schema fallback (fake HTTP) |
| `test_som_labels.py` | Set-of-Mark labels for form fields (duplicate label-for, wrapping label, aria-label, placeholder) |
| `test_handoff.py` | handoff provider: writes prompt + screenshot, reads decision file, timeout, summary |
| `test_observation.py` | JPEG downscale, compact element list, trimmed history, SoM contrast/size hints |
| `test_tiers.py` | step vs summary model, text-only mode, usage counting, critique merge, debug stats |
| `test_anthropic.py` | Claude request shape, forbidden params, stop reasons, retries vs deadline, key never logged (fake transport) |
| `test_storage.py` | S3 keys and content types, DynamoDB status row, full mock run (moto) |
| `test_failures.py` | upload, setup and crash paths, runtime deadline (fake clock) |
| `test_price.py` | prices survive label truncation (demo-site card markup) |
| `test_som_hints.py` | contrast, size and off-screen hints |
| `test_review_fixes.py` | bad critiques, text-mode prompt, history, thinking tokens |
| `test_settle.py` | screenshots after client-side navigation, the 3 s settle cap |
| `test_mock_funnel.py` | the mock shopper adds a product before checkout |
| `test_som_visible.py` | partly covered elements are still marked and clickable |
| `test_wall_clock.py` | a trickling reply still stops at the deadline, for every provider |
| `test_redaction.py` | AWS secrets never reach a log or file |
| `test_secrets_and_status.py` | API keys never reach any output, the final status is not lost silently, bad settings end as `FAILED` |
| `test_marker_prompt.py` | the prompts say the marker boxes are not part of the site, only when a screenshot is sent |
| `test_task_budget.py` | the default budget fits the 180 s task, the image defaults to the mock, a mock run warns |
| `test_housekeeping.py` | `.env.example` complete and docker-safe |
| `test_e2e_mock.py` | full run on `demo_stub/` with the mock LLM, desktop + mobile: SoM, actions, video, report |

## Known limits
* Elements are marked when a grid of points over their visible part finds them uncovered; one that shows
  less than 24 px, or only a very thin strip beside an overlay, is left out until the page is scrolled.
* Text mode: prices that are not inside a clickable element (product page, cart total) are not in the
  element list at all.
* Text mode (`OBSERVATION_MODE=text`): the model only sees clickable elements. In `demo_stub/` the prices sit
  outside the `<a>`, so no price reaches the prompt there.
* Contrast hints are skipped over images and gradients. Placeholder text, `::before`/`::after` content and
  images positioned behind text are not judged.
* After an action the worker waits for 300 ms without DOM changes (3 s cap). A view that renders later than
  that after a silent pause, for example after a slow fetch, can still be captured too early.
* A model reply with no action at all (`{}`) counts as `give_up`, so the run ends `COMPLETED` with a score.
* A key or token variable holding a non-UTF-8 byte crashes the worker with exit 1 before it can write `FAILED`.

Real-LLM tests are never run in CI (no keys, no spend). CI: `.github/workflows/worker-tests.yml`.
