"""storage.py against moto (in-process fake S3 and DynamoDB): no AWS, dummy credentials only."""
import json
import os

import boto3
import pytest
from moto import mock_aws

from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.storage import Storage

BUCKET, TABLE = "ux-reports-test", "JobsTable"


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
            KeySchema=[{"AttributeName": "jobId", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "jobId", "AttributeType": "S"},
                                  {"AttributeName": "SK", "AttributeType": "S"}])
        yield s3, ddb


def _keys(s3):
    return sorted(o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", []))


def _row(ddb, job, persona):
    return ddb.get_item(TableName=TABLE, Key={"jobId": {"S": job}, "SK": {"S": persona}}).get("Item")


def test_upload_keys_content_types_and_count(aws):
    s3, _ = aws
    cfg = Config(job_id="job-1", persona="non_tech_user")
    st = Storage(cfg)
    for name in ("step_1.png", "session.webm", "report.json", "debug.json"):
        st.local_path(f"{cfg.report_prefix}/{name}").write_bytes(b"x")
    st.local_path("reports/job-1/bargain_hunter/step_1.png").write_bytes(b"other persona")
    st.local_path("outside.txt").write_bytes(b"no")

    assert st.upload_prefix(cfg.report_prefix) == 4
    prefix = "reports/job-1/non_tech_user"
    assert _keys(s3) == [f"{prefix}/{n}" for n in ("debug.json", "report.json", "session.webm", "step_1.png")]
    types = {n: s3.head_object(Bucket=BUCKET, Key=f"{prefix}/{n}")["ContentType"]
             for n in ("step_1.png", "session.webm", "report.json")}
    assert types == {"step_1.png": "image/png", "session.webm": "video/webm", "report.json": "application/json"}


def test_no_clients_without_bucket_or_table(env, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("boto3 must not be used")

    monkeypatch.setattr(boto3, "client", forbidden)
    cfg = Config(job_id="job-1", persona="non_tech_user")
    st = Storage(cfg)
    assert st.s3 is None and st.ddb is None
    st.local_path(f"{cfg.report_prefix}/report.json").write_text("{}")
    assert st.upload_prefix(cfg.report_prefix) == 0
    st.set_status("RUNNING")


def test_status_writes_keep_other_attributes(aws):
    _, ddb = aws
    ddb.put_item(TableName=TABLE, Item={"jobId": {"S": "job-1"}, "SK": {"S": "non_tech_user"},
                                        "url": {"S": "https://shop/"}})
    st = Storage(Config(job_id="job-1", persona="non_tech_user"))
    st.set_status("RUNNING")
    row = _row(ddb, "job-1", "non_tech_user")
    assert row["status"] == {"S": "RUNNING"} and int(row["updatedAt"]["N"]) > 0
    st.set_status("COMPLETED", uxScore=77, reportKey="reports/job-1/non_tech_user/report.json")
    row = _row(ddb, "job-1", "non_tech_user")
    assert row["status"] == {"S": "COMPLETED"} and row["uxScore"] == {"N": "77"}
    assert row["reportKey"] == {"S": "reports/job-1/non_tech_user/report.json"}
    assert row["url"] == {"S": "https://shop/"}


def test_failing_status_write_never_stops_the_run(aws, stub_url, monkeypatch):
    s3, _ = aws
    monkeypatch.setenv("JOBS_TABLE", "no-such-table")
    cfg = Config(job_id="job-nt", url=stub_url, persona="non_tech_user", max_steps=2)
    assert run(cfg)["status"] == "COMPLETED"
    assert f"{cfg.report_prefix}/report.json" in _keys(s3)


def test_full_mock_run_uploads_everything_the_report_points_to(aws, stub_url):
    s3, ddb = aws
    cfg = Config(job_id="job-full", url=stub_url, persona="impatient_mobile_shopper", viewport="mobile", max_steps=8)
    run(cfg)
    body = s3.get_object(Bucket=BUCKET, Key=f"{cfg.report_prefix}/report.json")["Body"].read()
    report = json.loads(body)
    keys = set(_keys(s3))
    assert report["steps"] and {s["screenshotKey"] for s in report["steps"]} <= keys
    assert report["videoKey"] in keys
    row = _row(ddb, "job-full", "impatient_mobile_shopper")
    assert row["status"] == {"S": "COMPLETED"} and row["uxScore"] == {"N": str(report["uxScore"])}
    assert row["reportKey"] == {"S": f"{cfg.report_prefix}/report.json"}
