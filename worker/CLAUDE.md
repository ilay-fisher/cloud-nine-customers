# Notes for AI coding sessions on /worker
Read `docs/CONTEXT.md` (project, contract, constraints), `docs/DECISIONS.md`, `docs/PROGRESS.md` and `docs/PLAN.md` before changing anything.
- Work test-first: write the failing test, commit it, then implement (ilay's rule).
- Run `pytest -q` after changes; the e2e tests use the mock LLM and `demo_stub/`, no AWS needed.
- `report.json` must keep matching the contract in `docs/CONTEXT.md` (`report.validate_report`).
- Never raise MAX_STEPS above 10 or remove the sleep between steps (course rule).
- Append to `docs/PROGRESS.md` and `docs/DECISIONS.md` when you finish work or make a choice.
