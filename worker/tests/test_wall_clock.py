"""A server that trickles its reply never trips a per-read timeout. The deadline must hold in wall-clock
time for every provider, and the process must still exit. Real local server, dummy keys, scaled down."""
import http.server
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TRICKLE_S = 40   # how long the server keeps sending one byte at a time
BUDGET_S = 8     # MAX_RUNTIME_SECONDS in the child


class Trickle(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", "1000")
        self.end_headers()
        try:
            for _ in range(TRICKLE_S * 2):
                self.wfile.write(b" ")
                self.wfile.flush()
                time.sleep(0.5)
        except OSError:
            pass


@pytest.fixture(scope="module")
def trickle():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Trickle)
    srv.daemon_threads = True
    srv.block_on_close = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


CHILD = """
import sys
sys.path.insert(0, {root!r})
import run as cli
from ux_agent import agent, anthropic_llm, config, llm
config.MIN_RUNTIME_S = 1
config.MIN_STEP_DELAY_S = 0
llm.MIN_CALL_S = agent.MIN_CALL_S = 1
anthropic_llm.MIN_CALL_S = 1
llm.GeminiLLM.BASE = {server!r} + "/v1beta"
anthropic_llm.API_URL = {server!r}
sys.argv = ["run.py"]
sys.exit(cli.main())
"""


@pytest.mark.parametrize("provider", ["gemini", "openai", "anthropic", "bedrock"])
def test_trickling_server_cannot_pass_the_deadline(env, stub_url, trickle, provider):
    child = {k: v for k, v in os.environ.items() if not k.startswith(("AWS_", "ANTHROPIC_"))}
    child.update(LLM_PROVIDER=provider, URL=stub_url, JOB_ID="t-trickle", PERSONA="non_tech_user",
                 MAX_RUNTIME_SECONDS=str(BUDGET_S), GEMINI_API_KEY="dummy", OPENAI_API_KEY="dummy",
                 ANTHROPIC_API_KEY="dummy", OPENAI_BASE_URL=trickle, AWS_ENDPOINT_URL_BEDROCK_RUNTIME=trickle,
                 AWS_ACCESS_KEY_ID="testing", AWS_SECRET_ACCESS_KEY="testing", AWS_REGION="us-east-1",
                 AWS_SHARED_CREDENTIALS_FILE=os.devnull, AWS_CONFIG_FILE=os.devnull,
                 AWS_EC2_METADATA_DISABLED="true", NO_PROXY="127.0.0.1")
    t0 = time.monotonic()
    done = subprocess.run([sys.executable, "-c", CHILD.format(root=str(ROOT), server=trickle)], env=child,
                          capture_output=True, text=True, timeout=TRICKLE_S - 10)  # the process must exit
    took = time.monotonic() - t0
    assert done.returncode == 1, done.stderr[-2000:]
    assert took < BUDGET_S + 8, took  # interpreter, browser start and video come on top of the budget
    debug = json.loads((env / "reports/t-trickle/non_tech_user/debug.json").read_text())
    assert "DeadlineExceeded" in debug["stopReason"], debug["stopReason"]
