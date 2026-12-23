"""Failure paths: upload errors, setup errors and the hard runtime deadline. Moto and fake clocks only."""
import io
import json
import sys
import urllib.error

import boto3
import pytest
from conftest import BUCKET, TABLE

import run as cli
from ux_agent import agent as agent_mod
from ux_agent import llm as llm_mod
from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.report import failure_summary, validate_report


def _keys(s3):
    return sorted(o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", []))


def _row(ddb, job, persona):
    return ddb.get_item(TableName=TABLE, Key={"jobId": {"S": job}, "itemType": {"S": f"PERSONA#{persona}"}}).get("Item")


def _wrap_uploads(monkeypatch, fail_suffix=None):
    """Records upload order; optionally makes one file fail."""
    order, real = [], boto3.client

    def client(service, **kw):
        c = real(service, **kw)
        if service == "s3":
            upload = c.upload_file

            def upload_file(path, bucket, key, **k):
                order.append(key)
                if fail_suffix and key.endswith(fail_suffix):
                    raise RuntimeError("AccessDenied for /secret/local/path")
                return upload(path, bucket, key, **k)

            c.upload_file = upload_file
        return c

    monkeypatch.setattr(boto3, "client", client)
    return order


# ---------- E1: upload errors ----------
def test_report_json_is_uploaded_last(aws, stub_url, monkeypatch):
    order = _wrap_uploads(monkeypatch)
    run(Config(job_id="job-o", url=stub_url, persona="non_tech_user", max_steps=2))
    assert len(order) > 2 and order[-1].endswith("/report.json")


@pytest.mark.parametrize("broken", ["step_1.png", "report.json"])
def test_upload_error_marks_the_run_failed(env, aws, stub_url, monkeypatch, broken):
    s3, ddb = aws
    env_dir = env
    _wrap_uploads(monkeypatch, fail_suffix=broken)
    monkeypatch.setattr(sys, "argv", ["run.py", "--job-id", "job-u", "--url", stub_url,
                                      "--persona", "non_tech_user", "--max-steps", "2"])
    for k in ("JOB_ID", "URL", "PERSONA", "MAX_STEPS"):  # main() writes these; restore afterwards
        monkeypatch.setenv(k, "")
    assert cli.main() == 1
    assert "reports/job-u/non_tech_user/report.json" not in _keys(s3)
    row = _row(ddb, "job-u", "non_tech_user")
    assert row["status"] == {"S": "FAILED"} and "reportKey" not in row
    assert row["error"]["S"] == "upload failed: RuntimeError: AccessDenied for <path>"  # one short line
    local = env_dir / "reports" / "job-u" / "non_tech_user"
    assert json.loads((local / "report.json").read_text())["summary"] == failure_summary("he")
    assert "/secret/local/path" in json.loads((local / "debug.json").read_text())["errorDetail"]


# ---------- E2: setup errors ----------
def _assert_failed(env, aws, job, persona, report):
    s3, ddb = aws
    assert report["status"] == "FAILED" and report["uxScore"] == 0 and validate_report(report) == []
    prefix = f"reports/{job}/{persona}"
    assert json.loads((env / prefix / "report.json").read_text())["status"] == "FAILED"
    assert f"{prefix}/report.json" in _keys(s3)
    row = _row(ddb, job, persona)
    assert row["status"] == {"S": "FAILED"} and row["error"]["S"]
    return row["error"]["S"]


@pytest.mark.parametrize("setting,value,expected", [
    ("LLM_PROVIDER", "gemini", "GEMINI_API_KEY"),
    ("VIEWPORT", "tablet", "VIEWPORT"),
    ("PERSONA", "nobody", "persona"),
    ("MAX_STEPS", "99", "MAX_STEPS"),
])
def test_setup_error_writes_failed_report_and_status(env, aws, stub_url, monkeypatch, setting, value, expected):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("PERSONA", "non_tech_user")
    monkeypatch.setenv(setting, value)
    cfg = Config(job_id="job-s", url=stub_url)
    report = run(cfg)
    assert expected in _assert_failed(env, aws, "job-s", cfg.persona, report)


def test_browser_start_error_writes_failed_report_and_status(env, aws, stub_url, monkeypatch):
    monkeypatch.setenv("CHROMIUM_EXECUTABLE", "/nonexistent/chromium")
    report = run(Config(job_id="job-b", url=stub_url, persona="non_tech_user"))
    s3, ddb = aws
    assert report["status"] == "FAILED" and "reports/job-b/non_tech_user/report.json" in _keys(s3)
    assert _row(ddb, "job-b", "non_tech_user")["status"] == {"S": "FAILED"}


def test_unusable_job_id_writes_only_the_status(env, aws, stub_url):
    s3, ddb = aws
    assert run(Config(job_id="../x", url=stub_url, persona="non_tech_user"))["status"] == "FAILED"
    assert _keys(s3) == [] and not list(env.rglob("*.json"))
    assert _row(ddb, "../x", "non_tech_user")["status"] == {"S": "FAILED"}


# ---------- E3: deadline ----------
TASK_TIMEOUT_S = 180


class Clock:
    """Stands in for the time module inside agent.py and llm.py."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(agent_mod, "time", c)
    monkeypatch.setattr(llm_mod, "time", c)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("STEP_DELAY_MIN", "3")
    monkeypatch.setenv("STEP_DELAY_MAX", "3")
    return c


def _ok(payload):
    return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}).encode())


SCROLL = {"thought": "t", "action": {"type": "scroll", "value": "down"}, "frictionSeverity": "LOW",
          "issueDescription": "", "recommendation": "", "goalAchieved": False}


def _fake_gemini(monkeypatch, clock, script):
    """script(n) -> (seconds the server takes, "ok" | "429"). Honours the request timeout."""
    calls = []

    def urlopen(req, timeout=None):
        calls.append((clock.now, timeout))
        took, outcome = script(len(calls))
        if took > timeout:
            clock.now += timeout
            raise TimeoutError("timed out")
        clock.now += took
        if outcome == "429":
            raise urllib.error.HTTPError("u", 429, "rate", {}, io.BytesIO(b"{}"))
        return _ok(SCROLL if b"record_step" in req.data else {"summary": "s", "uxScore": 50})

    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", urlopen)
    return calls


@pytest.mark.parametrize("script", [
    lambda n: (1000, "ok"),                              # server hangs on every request
    lambda n: (50, "429"),                               # slow rate limiting: retries + backoff
    lambda n: (1, "ok") if n < 3 else (1000, "ok"),      # two good steps, then it hangs
    lambda n: (55, "ok"),                                # every call slow but successful
])
def test_llm_never_runs_past_the_runtime_budget(env, stub_url, monkeypatch, clock, script):
    calls = _fake_gemini(monkeypatch, clock, script)
    start = clock.now
    cfg = Config(job_id="job-d", url=stub_url, persona="non_tech_user")
    report = run(cfg)
    assert cfg.max_runtime_s == 100
    assert all(t > 0 and at + t <= start + cfg.max_runtime_s + 0.01 for at, t in calls), calls
    assert clock.now - start <= cfg.max_runtime_s < TASK_TIMEOUT_S
    assert validate_report(report) == [] and (env / cfg.report_prefix / "report.json").exists()


def test_summary_is_skipped_when_no_time_is_left(env, stub_url, monkeypatch, clock):
    calls = _fake_gemini(monkeypatch, clock, lambda n: (20, "ok"))
    real = agent_mod.BrowserSession.perform

    def slow_perform(self, action):
        clock.now += 80  # a site that eats the whole budget, including the summary reserve
        return real(self, action)

    monkeypatch.setattr(agent_mod.BrowserSession, "perform", slow_perform)
    cfg = Config(job_id="job-k", url=stub_url, persona="non_tech_user")
    report = run(cfg)
    assert len(calls) == len(report["steps"])  # no summary request
    assert report["status"] == "COMPLETED" and report["summary"]
    debug = json.loads((env / cfg.report_prefix / "debug.json").read_text())
    assert debug["llmScore"] is None and "runtime budget" in debug["stopReason"]


def test_handoff_wait_is_capped_by_the_deadline_but_not_by_the_default_budget(tmp_path, monkeypatch):
    """With a raised MAX_RUNTIME_SECONDS the full HANDOFF_TIMEOUT applies; near the deadline it shrinks."""
    c = Clock()
    monkeypatch.setattr(llm_mod, "time", c)
    llm = llm_mod.HandoffLLM(tmp_path / "h", timeout_s=600, poll_s=1)
    llm.deadline = c.now + 1775
    with pytest.raises(TimeoutError, match="600"):
        llm._ask("step_1", "p", {"schema": {}})
    llm.deadline = c.now + 30
    with pytest.raises(TimeoutError, match="30"):
        llm._ask("step_2", "p", {"schema": {}})


# ---------- LLM errors: nothing internal in the report ----------
@pytest.mark.parametrize("goal,summary", [
    ("Buy a cable", "The test could not be completed because of a technical error."),
    ("קנה כבל", "הבדיקה לא הושלמה בגלל תקלה טכנית."),
])
def test_llm_error_text_stays_out_of_the_report(env, stub_url, monkeypatch, goal, summary):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-secret-value")

    def boom(self, ctx):
        raise RuntimeError("cannot read /Users/someone/private/file with dummy-secret-value")

    monkeypatch.setattr(llm_mod.MockLLM, "decide", boom)
    cfg = Config(job_id="t-err", url=stub_url, persona="non_tech_user", goal=goal)
    report = run(cfg)
    assert report["status"] == "FAILED" and report["summary"] == summary
    debug = (env / cfg.report_prefix / "debug.json").read_text()
    assert "/Users/someone/private/file" in debug and "dummy-secret-value" not in debug


def test_failed_summary_call_does_not_expose_the_error(env, stub_url, monkeypatch):
    real = llm_mod.MockLLM.decide
    seen = []

    def second_call_fails(self, ctx):
        seen.append(1)
        if len(seen) > 1:
            raise TimeoutError("no decision in /Users/someone/step_2.decision.json")
        return real(self, ctx)

    def no_summary(self, *a, **k):
        raise RuntimeError("/Users/someone/x")

    monkeypatch.setattr(llm_mod.MockLLM, "decide", second_call_fails)
    monkeypatch.setattr(llm_mod.MockLLM, "summarize", no_summary)
    report = run(Config(job_id="t-err2", url=stub_url, persona="non_tech_user", goal="Buy a cable"))
    assert report["status"] == "COMPLETED" and "/Users" not in report["summary"]
    assert report["summary"] == "No summary was generated for this run."


@pytest.mark.parametrize("where", ["__enter__", "goto"])
def test_crash_detail_is_logged_once_and_kept_out_of_report_and_status(env, aws, stub_url, monkeypatch, caplog,
                                                                       where):
    _, ddb = aws

    def crash(self, *a):
        raise OSError("BrowserType.launch: Target closed\n" + "browser log line\n" * 120 + "END-OF-LOG")

    monkeypatch.setattr(agent_mod.BrowserSession, where, crash)
    caplog.set_level("INFO")
    cfg = Config(job_id="job-c", url=stub_url, persona="non_tech_user", goal="Buy a cable")
    report = run(cfg)
    assert report["summary"] == "The test could not be completed because of a technical error."
    reason = "crash: OSError: BrowserType.launch: Target closed"
    assert _row(ddb, "job-c", "non_tech_user")["error"]["S"] == reason
    debug = json.loads((env / cfg.report_prefix / "debug.json").read_text())
    assert debug["stopReason"] == reason and "END-OF-LOG" in debug["errorDetail"]
    messages = [r.getMessage() for r in caplog.records if r.name.startswith("ux_agent")]
    assert sum("END-OF-LOG" in m for m in messages) == 1
    final = messages[-1]
    assert reason in final and "\n" not in final


def test_one_line_reason_is_capped():
    assert len(agent_mod._short_error(ValueError("x" * 900))) <= 200


def test_crash_after_some_steps_still_gives_the_generic_summary(env, stub_url, monkeypatch):
    real = agent_mod.BrowserSession.mark_and_screenshot
    shots = []

    def second_shot_crashes(self, path):
        shots.append(1)
        if len(shots) > 1:
            raise OSError("page closed")
        return real(self, path)

    monkeypatch.setattr(agent_mod.BrowserSession, "mark_and_screenshot", second_shot_crashes)
    report = run(Config(job_id="t-late", url=stub_url, persona="non_tech_user", goal="Buy a cable"))
    assert report["status"] == "FAILED" and len(report["steps"]) == 1
    assert report["summary"] == failure_summary("en")


@pytest.mark.parametrize("name", ["MAX_STEPS", "MAX_RUNTIME_SECONDS", "STEP_DELAY_MIN", "IMAGE_MAX_WIDTH",
                                  "HANDOFF_TIMEOUT_SECONDS"])
def test_non_numeric_setting_fails_like_other_bad_settings(env, aws, stub_url, monkeypatch, name):
    monkeypatch.setenv(name, "abc")
    report = run(Config(job_id="job-n", url=stub_url, persona="non_tech_user"))
    assert name in _assert_failed(env, aws, "job-n", "non_tech_user", report)


# ---------- publishing must not leave the row RUNNING ----------
SURROGATE = "hi \ud83d"


def test_lone_surrogate_in_model_text_is_cleaned(env, aws, stub_url, monkeypatch):
    s3, ddb = aws
    monkeypatch.setattr(llm_mod.MockLLM, "decide", lambda self, ctx: llm_mod.normalize_step(
        {"thought": SURROGATE, "action": {"type": "type", "elementId": 1, "value": SURROGATE},
         "issueDescription": SURROGATE, "recommendation": SURROGATE, "goalAchieved": True}))
    monkeypatch.setattr(llm_mod.MockLLM, "summarize", lambda self, *a, **k: self._summary_out(
        {"summary": SURROGATE, "uxScore": 50, "stepCritiques": [
            {"stepNumber": 1, "frictionSeverity": "HIGH", "issueDescription": SURROGATE,
             "recommendation": SURROGATE}]}))
    report = run(Config(job_id="job-sur", url=stub_url, persona="non_tech_user"))
    assert report["status"] == "COMPLETED" and report["summary"] == "hi ?"
    assert report["steps"][0]["issueDescription"] == "hi ?"
    assert _row(ddb, "job-sur", "non_tech_user")["status"] == {"S": "COMPLETED"}


@pytest.mark.parametrize("broken", ["_write_json", "build_report", "merge_critiques"])
def test_unexpected_error_while_publishing_still_ends_failed(env, aws, stub_url, monkeypatch, broken):
    _, ddb = aws
    real = getattr(agent_mod, broken)

    def boom(*a, **k):
        if broken == "build_report" and a[2] == "FAILED":
            return real(*a, **k)
        raise TypeError("unexpected")

    monkeypatch.setattr(agent_mod, broken, boom)
    report = run(Config(job_id="job-p", url=stub_url, persona="non_tech_user", max_steps=2))
    assert report["status"] == "FAILED"
    row = _row(ddb, "job-p", "non_tech_user")
    assert row["status"] == {"S": "FAILED"} and "TypeError" in row["error"]["S"]


def test_unwritable_output_dir_ends_failed(aws, tmp_path, stub_url, monkeypatch):
    _, ddb = aws
    blocker = tmp_path / "blocker"
    blocker.write_text("a regular file")  # nothing can be created below it, not even by root
    monkeypatch.setenv("OUTPUT_DIR", str(blocker / "out"))
    monkeypatch.setattr(sys, "argv", ["run.py"])
    monkeypatch.setenv("JOB_ID", "job-w")
    monkeypatch.setenv("PERSONA", "non_tech_user")
    monkeypatch.setenv("URL", stub_url)
    assert cli.main() == 1
    row = _row(ddb, "job-w", "non_tech_user")
    assert row["status"] == {"S": "FAILED"} and "Not a directory" in row["error"]["S"]
