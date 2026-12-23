import functools
import http.server
import os
import sys
import threading
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ux_agent import config  # noqa: E402

BUCKET, TABLE = "ux-reports-test", "JobsTable"


@pytest.fixture(scope="session")
def stub_url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "demo_stub"))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/index.html"
    srv.shutdown()


@pytest.fixture(autouse=True)
def no_delay_rule(monkeypatch):
    """Tests run real providers against fakes with zero step delay; the 2 s rule has its own test."""
    monkeypatch.setattr(config, "MIN_STEP_DELAY_S", 0, raising=False)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.setenv("STEP_DELAY_MIN", "0")
    monkeypatch.setenv("STEP_DELAY_MAX", "0")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    for k in ("S3_BUCKET", "JOBS_TABLE"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


@pytest.fixture
def aws(env, monkeypatch):
    """Fake AWS. Dummy credentials and empty config files so real credentials can never be picked up."""
    for k in list(os.environ):
        if k.startswith("AWS_"):
            monkeypatch.delenv(k)
    for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_SECURITY_TOKEN"):
        monkeypatch.setenv(k, "testing")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", os.devnull)
    monkeypatch.setenv("AWS_CONFIG_FILE", os.devnull)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("S3_BUCKET", BUCKET)
    monkeypatch.setenv("JOBS_TABLE", TABLE)
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        ddb = boto3.client("dynamodb", region_name="us-east-1")
        ddb.create_table(
            TableName=TABLE, BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "jobId", "KeyType": "HASH"}, {"AttributeName": "itemType", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "jobId", "AttributeType": "S"},
                                  {"AttributeName": "itemType", "AttributeType": "S"}])
        yield s3, ddb
