"""verify-job.ps1 against the fake aws: what passes, what fails, and that it only reads."""
import copy
import json
import os

import pytest

JOB = "job-abc"
BUCKET = "cloud-nine-reports-live"
KEY = f"reports/{JOB}/non_tech_user/report.json"
CREATED = "2026-12-23T10:00:00.123456+00:00"
CREATED_MS = 1798020000123
BLOCK = {"BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True,
         "RestrictPublicBuckets": True}


def persona(name, status="COMPLETED", **extra):
    item = {"jobId": {"S": JOB}, "itemType": {"S": f"PERSONA#{name}"}, "status": {"S": status}}
    if status == "COMPLETED":
        item.update(uxScore={"N": "80"}, reportKey={"S": KEY.replace("non_tech_user", name)})
    item.update(extra)
    return item


def healthy():
    meta = {"jobId": {"S": JOB}, "itemType": {"S": "METADATA"}, "status": {"S": "COMPLETED"},
            "createdAt": {"S": CREATED}, "personas": {"L": [{"S": "non_tech_user"}, {"S": "skeptical_buyer"}]}}
    objects = {KEY.replace("non_tech_user", n): {"ContentLength": 10} for n in ("non_tech_user", "skeptical_buyer")}
    return {"responses": {
        "dynamodb query": {"Items": [meta, persona("non_tech_user"), persona("skeptical_buyer")]},
        "lambda get-function-configuration": BUCKET,
        "s3api head-object": {"by": "--key", "map": objects},
        "s3api get-public-access-block": BLOCK,
        "logs describe-log-streams": {"logStreams": [
            {"logStreamName": "ecs/cloud-nine-worker/1", "creationTime": CREATED_MS + 5000}]},
    }}


def verify(sandbox, scenario):
    result = sandbox.script("verify-job.ps1", "-JobId", JOB, scenario=scenario)
    lines = result.stdout.splitlines()
    return result, [l for l in lines if l.startswith("FAIL")], [l for l in lines if l.startswith("PASS")]


def test_healthy_job_passes_and_only_reads(sandbox):
    result, failed, passed = verify(sandbox, healthy())
    assert result.returncode == 0 and not failed, result.stdout + result.stderr
    assert len(passed) >= 7
    ((_, mode),) = sandbox.temp_dirs().items()
    assert os.name == "nt" or mode == 0o700, oct(mode)
    assert sandbox.leftovers() == []
    calls = sandbox.calls()
    query = next(c for c in calls if c["args"][:2] == ["dynamodb", "query"])
    values = query["args"][query["args"].index("--expression-attribute-values") + 1]
    assert values.startswith("file://")
    assert json.loads(query["files"][values]) == {":j": {"S": JOB}}
    assert {" ".join(c["args"][:2]) for c in calls} <= {
        "sts get-caller-identity", "lambda get-function-configuration", "dynamodb query",
        "s3api head-object", "s3api get-public-access-block", "logs describe-log-streams"}


def items(s):
    return s["responses"]["dynamodb query"]["Items"]


BROKEN = {
    "no metadata": (lambda s: items(s).pop(0), "METADATA"),
    "missing persona row": (lambda s: items(s).pop(), "skeptical_buyer"),
    "row still running": (lambda s: items(s).__setitem__(2, persona("skeptical_buyer", "RUNNING")), "RUNNING"),
    "failed row": (lambda s: items(s).__setitem__(
        2, persona("skeptical_buyer", "FAILED", error={"S": "browser crashed"})), "browser crashed"),
    "no score": (lambda s: items(s)[2].pop("uxScore"), "uxScore"),
    "no report key": (lambda s: items(s)[2].pop("reportKey"), "reportKey"),
    "report not in S3": (lambda s: s["responses"]["s3api head-object"]["map"].pop(KEY), "report.json"),
    "public bucket": (lambda s: s["responses"].update(
        {"s3api get-public-access-block": {**BLOCK, "RestrictPublicBuckets": False}}), "public"),
    "no log streams": (lambda s: s["responses"].update(
        {"logs describe-log-streams": {"logStreams": []}}), "log"),
    "only old log streams": (lambda s: s["responses"].update({"logs describe-log-streams": {"logStreams": [
        {"logStreamName": "old", "creationTime": CREATED_MS - 86400000}]}}), "log"),
    "query fails": (lambda s: s.update(fail={"dynamodb query": "AccessDeniedException"}), "AccessDenied"),
}


@pytest.mark.parametrize("name", BROKEN)
def test_each_problem_fails(sandbox, name):
    change, expected = BROKEN[name]
    scenario = copy.deepcopy(healthy())
    change(scenario)
    result, failed, _ = verify(sandbox, scenario)
    assert result.returncode != 0, result.stdout + result.stderr
    assert expected.lower() in "\n".join(failed).lower(), result.stdout + result.stderr
    assert sandbox.leftovers() == []
