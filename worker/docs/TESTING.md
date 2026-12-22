# Testing

Rule (ilay): **tests before code.** For each change: write the failing test → commit `... (red)` → implement → commit green.

```bash
pytest -q                      # everything, ~7 s, no network, no AWS, no API key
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
| `test_e2e_mock.py` | full run on `demo_stub/` with the mock LLM, desktop + mobile: SoM, actions, video, report |

Real-LLM tests are never run in CI (no keys, no spend). CI: `.github/workflows/worker-tests.yml`.
