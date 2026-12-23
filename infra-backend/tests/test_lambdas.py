"""finalize-job and get-job against moto's fake DynamoDB and S3."""
import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import time

import pytest

boto3 = pytest.importorskip("boto3")
from botocore.exceptions import ClientError  # noqa: E402
from moto import mock_aws  # noqa: E402

LAMBDAS = Path(__file__).resolve().parents[2] / "aws-export" / "lambdas"
TABLE, BUCKET = "CloudNineJobs", "cloud-nine-reports-test"
JOB = "job-abc"


@pytest.fixture
def cloud(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("TABLE_NAME", TABLE)
    monkeypatch.setenv("REPORTS_BUCKET", BUCKET)
    with mock_aws():
        table = boto3.resource("dynamodb").create_table(
            TableName=TABLE, BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "jobId", "KeyType": "HASH"},
                       {"AttributeName": "itemType", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "jobId", "AttributeType": "S"},
                                  {"AttributeName": "itemType", "AttributeType": "S"}])
        boto3.client("s3").create_bucket(Bucket=BUCKET)
        yield table


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"),
                                                  LAMBDAS / name / "lambda_function.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seed(table, personas, **rows):
    table.put_item(Item={"jobId": JOB, "itemType": "METADATA", "userId": "u1", "status": "RUNNING",
                         "url": "http://shop.example", "goal": "buy a shirt", "personas": personas})
    for persona, attributes in rows.items():
        table.put_item(Item={"jobId": JOB, "itemType": f"PERSONA#{persona}", **attributes})


def row(table, persona):
    return table.get_item(Key={"jobId": JOB, "itemType": f"PERSONA#{persona}"}).get("Item")


def test_finalize_fails_unfinished_and_missing_personas(cloud):
    seed(cloud, ["non_tech_user", "skeptical_buyer", "bargain_hunter", "impatient_mobile_shopper"],
         non_tech_user={"status": "COMPLETED", "uxScore": 80, "reportKey": "k"},
         skeptical_buyer={"status": "RUNNING", "uxScore": 10, "reportKey": "old"},
         bargain_hunter={"status": "FAILED", "error": "the worker's own error"})
    before = {p: row(cloud, p) for p in ("non_tech_user", "bargain_hunter")}

    result = load("cloud-nine-finalize-job").lambda_handler({"jobId": JOB}, None)

    for persona in ("skeptical_buyer", "impatient_mobile_shopper"):
        written = row(cloud, persona)
        assert written["status"] == "FAILED", persona
        assert written["error"] and "\n" not in written["error"]
        assert "uxScore" not in written and "reportKey" not in written
    assert {p: row(cloud, p) for p in before} == before
    assert result["status"] == "COMPLETED" and result["overallUxScore"] == 80.0
    assert result["completedPersonas"] == 1
    assert "Completed Personas: 1 / 4" in result["notificationMessage"]
    assert "- impatient_mobile_shopper: FAILED (UX Score: N/A)" in result["notificationMessage"]


def test_finalize_with_no_rows_at_all(cloud):
    seed(cloud, ["non_tech_user", "skeptical_buyer"])
    result = load("cloud-nine-finalize-job").lambda_handler({"jobId": JOB}, None)
    assert result["status"] == "FAILED" and result["overallUxScore"] == 0.0
    assert "Completed Personas: 0 / 2" in result["notificationMessage"]
    assert row(cloud, "non_tech_user")["status"] == "FAILED"
    meta = cloud.get_item(Key={"jobId": JOB, "itemType": "METADATA"})["Item"]
    assert meta["status"] == "FAILED"


def test_finalize_keeps_a_row_that_finished_after_the_query(cloud):
    seed(cloud, ["non_tech_user"], non_tech_user={"status": "RUNNING"})
    module = load("cloud-nine-finalize-job")
    real = module.dynamodb.Table(TABLE)

    class WorkerFinishesLate:
        def __getattr__(self, name):
            return getattr(real, name)

        def query(self, **kwargs):
            answer = real.query(**kwargs)
            real.put_item(Item={"jobId": JOB, "itemType": "PERSONA#non_tech_user",
                                "status": "COMPLETED", "uxScore": 70})
            return answer

    module.dynamodb = type("Resource", (), {"Table": lambda self, name: WorkerFinishesLate()})()
    result = module.lambda_handler({"jobId": JOB}, None)
    assert row(cloud, "non_tech_user")["status"] == "COMPLETED"
    assert result["completedPersonas"] == 1 and result["overallUxScore"] == 70.0


def put_report(persona, video_key):
    report = {"personaId": persona, "videoKey": video_key,
              "steps": [{"screenshotKey": f"reports/{JOB}/{persona}/step_1.png"}]}
    boto3.client("s3").put_object(Bucket=BUCKET, Key=f"reports/{JOB}/{persona}/report.json",
                                  Body=json.dumps(report))


def get_job(module):
    event = {"pathParameters": {"jobId": JOB},
             "requestContext": {"http": {"method": "GET"}, "authorizer": {"jwt": {"claims": {"sub": "u1"}}}}}
    response = module.lambda_handler(event, None)
    assert response["statusCode"] == 200
    return {r["personaId"]: r for r in json.loads(response["body"])["reports"]}


def assert_presigned(url, key):
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    assert BUCKET in parsed.netloc + parsed.path and parsed.path.endswith(key)
    if "X-Amz-Expires" in query:
        assert query["X-Amz-Expires"] == ["3600"] and "X-Amz-Signature" in query
    else:
        assert "Signature" in query
        assert abs(int(query["Expires"][0]) - time.time() - 3600) < 60


def test_get_job_presigns_private_objects(cloud):
    seed(cloud, ["non_tech_user", "skeptical_buyer"],
         non_tech_user={"status": "COMPLETED"}, skeptical_buyer={"status": "COMPLETED"})
    put_report("non_tech_user", f"reports/{JOB}/non_tech_user/session.webm")
    put_report("skeptical_buyer", None)
    reports = get_job(load("cloud-nine-get-job"))
    assert_presigned(reports["non_tech_user"]["videoUrl"], "non_tech_user/session.webm")
    assert_presigned(reports["non_tech_user"]["steps"][0]["screenshotUrl"], "non_tech_user/step_1.png")
    assert "videoUrl" not in reports["skeptical_buyer"]
    assert "screenshotUrl" in reports["skeptical_buyer"]["steps"][0]


def test_get_job_is_quiet_about_a_missing_report(cloud, capsys):
    seed(cloud, ["non_tech_user"], non_tech_user={"status": "RUNNING"})
    assert get_job(load("cloud-nine-get-job")) == {}
    assert capsys.readouterr().out == ""


def test_get_job_logs_real_failures_and_keeps_the_rest(cloud, capsys):
    seed(cloud, ["non_tech_user", "skeptical_buyer", "bargain_hunter"],
         non_tech_user={}, skeptical_buyer={}, bargain_hunter={})
    put_report("non_tech_user", None)
    boto3.client("s3").put_object(Bucket=BUCKET, Key=f"reports/{JOB}/bargain_hunter/report.json", Body="{oops")
    module = load("cloud-nine-get-job")
    real_get = module.s3.get_object

    def get_object(**kwargs):
        if "skeptical_buyer" in kwargs["Key"]:
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "Access Denied"}}, "GetObject")
        return real_get(**kwargs)

    module.s3.get_object = get_object
    assert list(get_job(module)) == ["non_tech_user"]
    out = capsys.readouterr().out
    for part in (JOB, "skeptical_buyer", f"reports/{JOB}/skeptical_buyer/report.json", "AccessDenied",
                 f"reports/{JOB}/bargain_hunter/report.json"):
        assert part in out
