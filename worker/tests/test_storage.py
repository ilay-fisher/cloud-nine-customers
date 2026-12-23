"""storage.py against moto (in-process fake S3 and DynamoDB): no AWS, dummy credentials only."""
import json
import os

import boto3
import pytest
from conftest import BUCKET, TABLE

from ux_agent.agent import StatusNotRecorded, run
from ux_agent.config import Config
from ux_agent.storage import Storage

def _keys(s3):
    return sorted(o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", []))


def _row(ddb, job, persona):
    return ddb.get_item(TableName=TABLE, Key={"jobId": {"S": job}, "itemType": {"S": f"PERSONA#{persona}"}}).get("Item")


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
    ddb.put_item(TableName=TABLE, Item={"jobId": {"S": "job-1"}, "itemType": {"S": "PERSONA#non_tech_user"},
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


def test_status_is_written_under_the_persona_item_type_only(aws):
    """get-job and finalize-job read persona rows by the PERSONA# prefix; METADATA is not the worker's row."""
    _, ddb = aws
    metadata = {"jobId": {"S": "job-k"}, "itemType": {"S": "METADATA"}, "status": {"S": "PENDING"}}
    ddb.put_item(TableName=TABLE, Item=metadata)
    st = Storage(Config(job_id="job-k", persona="non_tech_user"))
    st.set_status("RUNNING")
    st.set_status("COMPLETED", uxScore=50, reportKey="reports/job-k/non_tech_user/report.json")
    rows = {(r["jobId"]["S"], r["itemType"]["S"]): r for r in ddb.scan(TableName=TABLE)["Items"]}
    assert set(rows) == {("job-k", "METADATA"), ("job-k", "PERSONA#non_tech_user")}
    assert rows["job-k", "METADATA"] == metadata
    assert rows["job-k", "PERSONA#non_tech_user"]["status"] == {"S": "COMPLETED"}


def test_failing_status_write_never_stops_the_run(aws, stub_url, monkeypatch):
    """The run and the upload complete; the lost final status is reported at the end."""
    s3, _ = aws
    monkeypatch.setenv("JOBS_TABLE", "no-such-table")
    cfg = Config(job_id="job-nt", url=stub_url, persona="non_tech_user", max_steps=2)
    monkeypatch.setattr("ux_agent.storage.time.sleep", lambda s: None)
    with pytest.raises(StatusNotRecorded) as lost:
        run(cfg)
    assert lost.value.report["status"] == "COMPLETED"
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
    assert "error" not in row  # a successful run must not report one


@pytest.mark.parametrize("status", ["RUNNING", "COMPLETED"])
def test_a_new_attempt_removes_the_old_error(aws, status):
    _, ddb = aws
    ddb.put_item(TableName=TABLE, Item={"jobId": {"S": "job-r"}, "itemType": {"S": "PERSONA#non_tech_user"},
                                        "url": {"S": "https://shop/"}})
    st = Storage(Config(job_id="job-r", persona="non_tech_user"))
    st.set_status("FAILED", error="crash: OSError: x")
    assert _row(ddb, "job-r", "non_tech_user")["error"] == {"S": "crash: OSError: x"}
    st.set_status(status)
    row = _row(ddb, "job-r", "non_tech_user")
    assert "error" not in row and row["status"] == {"S": status} and row["url"] == {"S": "https://shop/"}
