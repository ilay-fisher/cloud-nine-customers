#!/usr/bin/env python3
"""Entry point. Locally: python run.py --url ... --persona ... ; in Docker: env vars only."""
import argparse
import json
import logging
import os
import sys
import traceback

from ux_agent.agent import StatusNotRecorded, run
from ux_agent.config import Config
from ux_agent.redact import redact


def main() -> int:
    p = argparse.ArgumentParser(description="Cloud Nine Customers UX worker (one persona per run)")
    for flag, env in [("--job-id", "JOB_ID"), ("--url", "URL"), ("--goal", "GOAL"), ("--persona", "PERSONA"),
                      ("--viewport", "VIEWPORT"), ("--llm", "LLM_PROVIDER"), ("--max-steps", "MAX_STEPS"),
                      ("--out", "OUTPUT_DIR")]:
        p.add_argument(flag, dest=env)
    p.add_argument("--fast", action="store_true", help="no sleep between steps (mock provider only, on your own stub)")
    p.add_argument("--headed", action="store_true", help="show the browser window")
    args = p.parse_args()
    for env, val in vars(args).items():
        if env.isupper() and val is not None:
            os.environ[env] = str(val)
    if args.fast:
        os.environ["STEP_DELAY_MIN"] = os.environ["STEP_DELAY_MAX"] = "0"
    if args.headed:
        os.environ["HEADLESS"] = "0"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    recorded = True
    try:
        report = run(Config())
    except StatusNotRecorded as e:
        report, recorded = e.report, False
        logging.error("%s: exit 1 so the caller treats the run as failed", e)
    except Exception:  # noqa: BLE001 - an uncaught traceback would print secrets as they are
        logging.error("run failed\n%s", redact(traceback.format_exc()))
        return 1
    print(json.dumps({k: report[k] for k in ("jobId", "personaId", "status", "uxScore", "summary")}, ensure_ascii=False))
    return 0 if recorded and report["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
