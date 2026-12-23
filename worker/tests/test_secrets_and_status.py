"""Keys never reach any output, the final status is never lost silently, and bad settings end as FAILED."""
import json
import logging
import sys

import pytest

import run as cli
from conftest import TABLE
from ux_agent import agent as agent_mod
from ux_agent import anthropic_llm
from ux_agent import config as config_mod
from ux_agent import llm as llm_mod
from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.report import build_report, validate_report
from ux_agent.storage import Storage

DEAD = "http://127.0.0.1:9"  # nothing listens: requests fail at once, no network
KEY = "sk-dummy-Zq7Xw3Lp9Rt5Vb1Nm4Kc8"
PROVIDERS = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def _row(ddb, job, persona="non_tech_user"):
    return ddb.get_item(TableName=TABLE, Key={"jobId": {"S": job}, "itemType": {"S": f"PERSONA#{persona}"}}).get("Item", {})


def _leaks(text, key):
    return [key[i:i + 8] for i in range(len(key) - 7) if key[i:i + 8] in text]


@pytest.mark.parametrize("value", [KEY + "\n", "  " + KEY + "\r\n", KEY[:12] + "\n" + KEY[12:],
                                   KEY[:12] + " " + KEY[12:], KEY[:12] + "\x01" + KEY[12:]])
@pytest.mark.parametrize("provider", sorted(PROVIDERS))
def test_a_badly_formed_key_never_reaches_any_output(env, aws, stub_url, monkeypatch, caplog, provider, value):
    s3, ddb = aws
    caplog.set_level(logging.DEBUG, logger="ux_agent")
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv(PROVIDERS[provider], value)
    monkeypatch.setenv("OPENAI_BASE_URL", DEAD)
    monkeypatch.setattr(llm_mod.GeminiLLM, "BASE", DEAD)
    monkeypatch.setattr(anthropic_llm, "API_URL", DEAD)
    report = run(Config(job_id="job-key", url=stub_url, persona="non_tech_user"))
    assert report["status"] == "FAILED"
    files = "".join(p.read_text() for p in env.rglob("*.json"))
    everything = caplog.text + files + json.dumps(report) + json.dumps(_row(ddb, "job-key"))
    assert not _leaks(everything, KEY[:12]) and not _leaks(everything, KEY[12:])
    if value.strip() == KEY:  # surrounding whitespace is stripped, so the request is really attempted
        assert "Invalid header" not in everything and "Illegal header" not in everything


@pytest.mark.parametrize("form", [lambda k: k, lambda k: k.strip(), repr, lambda k: repr(k.encode()),
                                  lambda k: __import__("urllib.parse").parse.quote(k, safe="")])
def test_redact_covers_the_forms_a_key_can_take(monkeypatch, form):
    raw = KEY + "/+=\n"
    monkeypatch.setenv("GEMINI_API_KEY", raw)
    assert not _leaks(agent_mod._redact(f"bad header {form(raw)} here"), KEY)


# ---------- the final status ----------
def _flaky(monkeypatch, fail_times):
    """Makes the first `fail_times` final status writes fail; returns the statuses that were attempted."""
    seen, real = [], Storage.__init__

    def init(self, cfg):
        real(self, cfg)
        update = self.ddb.update_item

        def wrapped(**kw):
            status = kw["ExpressionAttributeValues"][":s"]["S"]
            seen.append(status)
            if status != "RUNNING" and len([s for s in seen if s != "RUNNING"]) <= fail_times:
                raise ConnectionError("throttled")
            return update(**kw)
        self.ddb.update_item = wrapped

    monkeypatch.setattr(Storage, "__init__", init)
    monkeypatch.setattr("ux_agent.storage.time.sleep", lambda s: None)
    return seen


def test_final_status_write_is_retried(env, aws, stub_url, monkeypatch):
    _, ddb = aws
    _flaky(monkeypatch, 2)
    assert run(Config(job_id="job-r", url=stub_url, persona="non_tech_user", max_steps=2))["status"] == "COMPLETED"
    assert _row(ddb, "job-r")["status"] == {"S": "COMPLETED"}


def test_lost_final_status_means_exit_1(env, aws, stub_url, monkeypatch):
    s3, ddb = aws
    seen = _flaky(monkeypatch, 99)
    monkeypatch.setattr(sys, "argv", ["run.py"])
    monkeypatch.setenv("JOB_ID", "job-lost")
    monkeypatch.setenv("URL", stub_url)
    monkeypatch.setenv("MAX_STEPS", "2")
    assert cli.main() == 1
    assert seen == ["RUNNING", "COMPLETED", "COMPLETED", "COMPLETED"]
    body = s3.get_object(Bucket="ux-reports-test", Key="reports/job-lost/non_tech_user/report.json")["Body"]
    assert json.loads(body.read())["status"] == "COMPLETED"  # left as it is


# ---------- ids that cannot be S3 keys ----------
def test_unsafe_job_id_still_marks_the_row_failed(env, aws, stub_url, monkeypatch):
    s3, ddb = aws
    monkeypatch.setattr(sys, "argv", ["run.py"])
    monkeypatch.setenv("JOB_ID", "job.1")
    monkeypatch.setenv("URL", stub_url)
    assert cli.main() == 1
    row = _row(ddb, "job.1")
    assert row["status"] == {"S": "FAILED"} and "JOB_ID" in row["error"]["S"] and "reportKey" not in row
    assert s3.list_objects_v2(Bucket="ux-reports-test")["KeyCount"] == 0 and not list(env.rglob("*.json"))


# ---------- runtime budget and delays ----------
@pytest.mark.parametrize("name,value", [
    ("MAX_RUNTIME_SECONDS", "0"), ("MAX_RUNTIME_SECONDS", "-5"), ("MAX_RUNTIME_SECONDS", "6"),
    ("STEP_DELAY_MIN", "nan"), ("STEP_DELAY_MAX", "inf"), ("STEP_DELAY_MIN", "-1"),
    ("HANDOFF_TIMEOUT_SECONDS", "nan")])
def test_unusable_numbers_are_rejected(env, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match="STEP_DELAY|" + name):
        Config().validate()


@pytest.mark.parametrize("provider", ["gemini", "anthropic", "openai", "bedrock", "handoff"])
def test_short_step_delay_is_only_for_the_mock(env, monkeypatch, provider):
    monkeypatch.setattr(config_mod, "MIN_STEP_DELAY_S", 2)
    Config(llm_provider="mock").validate()
    with pytest.raises(ValueError, match="STEP_DELAY_MIN"):
        Config(llm_provider=provider).validate()
    Config(llm_provider=provider, step_delay_min=2.0, step_delay_max=3.0).validate()


def test_a_run_without_any_decision_is_failed(env, stub_url, monkeypatch):
    monkeypatch.setattr(agent_mod, "MIN_CALL_S", 10_000)  # no step can start
    report = run(Config(job_id="job-0", url=stub_url, persona="non_tech_user"))
    assert report["status"] == "FAILED" and report["uxScore"] == 0 and report["steps"] == []


# ---------- stale attributes ----------
def test_failed_write_drops_the_earlier_score_and_report_key(aws):
    _, ddb = aws
    st = Storage(Config(job_id="job-s", persona="non_tech_user"))
    st.set_status("COMPLETED", uxScore=80, reportKey="k")
    st.set_status("FAILED", error="upload failed")
    row = _row(ddb, "job-s")
    assert row["error"] == {"S": "upload failed"} and "reportKey" not in row and "uxScore" not in row
    st.set_status("FAILED", error="x", uxScore=0, reportKey="k2")
    assert _row(ddb, "job-s")["reportKey"] == {"S": "k2"}


# ---------- model output ----------
def test_null_texts_do_not_become_the_word_none():
    step = llm_mod.normalize_step({"thought": None, "action": {"type": "back"}})
    assert step["thought"] == ""
    assert llm_mod.LLM._summary_out({"summary": None, "uxScore": 40})["summary"] == ""


def test_an_empty_summary_gets_the_default_text(env, stub_url, monkeypatch):
    monkeypatch.setattr(llm_mod.MockLLM, "summarize",
                        lambda self, *a, **k: self._summary_out({"summary": None, "uxScore": 50}))
    report = run(Config(job_id="job-es", url=stub_url, persona="non_tech_user", max_steps=2))
    assert report["summary"] and report["summary"] != "None"


@pytest.mark.parametrize("raw", [{"action": [1, 2]}, {"action": 7}, [1],
                                 {"action": {"type": "click"}}, {"action": {"type": "type", "value": "a"}},
                                 {"action": {"type": "select", "elementId": "abc", "value": "a"}}])
def test_unusable_actions_are_a_clear_error(raw):
    with pytest.raises(ValueError, match="action|elementId"):
        llm_mod.normalize_step(raw)


@pytest.mark.parametrize("value,expected", [("left", "down"), ("", "down"), (" UP ", "up"), (None, "down")])
def test_scroll_is_only_up_or_down(value, expected):
    assert llm_mod.normalize_step({"action": {"type": "scroll", "value": value}})["action"]["value"] == expected


@pytest.mark.parametrize("action", [{"type": "click", "elementId": None},
                                    {"type": "scroll", "elementId": None, "value": "left"}])
def test_validator_rejects_these_too(action):
    step = {"stepNumber": 1, "screenshotKey": "reports/j/p/step_1.png", "thought": "", "action": action,
            "frictionSeverity": "LOW", "issueDescription": "", "recommendation": ""}
    assert validate_report(build_report("j", "p", "COMPLETED", 50, "s", [step]))
