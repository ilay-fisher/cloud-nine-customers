import functools
import http.server
import os
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def stub_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "demo_stub"))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    srv.shutdown()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("STEP_DELAY_MIN", "0")
    monkeypatch.setenv("STEP_DELAY_MAX", "0")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    for k in ("S3_BUCKET", "JOBS_TABLE"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path
