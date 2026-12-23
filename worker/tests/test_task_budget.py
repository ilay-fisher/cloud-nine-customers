"""Fitting one persona into the 180 s Step Functions task, container start included, and a safe image
default: the mock, which must say clearly that its report is not a real one."""
import json
import logging
import re
from pathlib import Path

from test_failures import TASK_TIMEOUT_S, _fake_gemini, clock  # noqa: F401 - clock is a fixture

from ux_agent import agent as agent_mod
from ux_agent import llm as llm_mod
from ux_agent.agent import run
from ux_agent.config import Config

ROOT = Path(__file__).resolve().parents[1]
STARTUP_S = 60          # image pull and container start, counted by ecs:runTask.sync
SLOW_ACTION_S = 31      # read href 10 + click 5 + settle 3 + go back 10 + settle 3; the 3 s sleep comes on top


# ---------- R1: runtime budget ----------
def test_default_budget_is_100_and_env_wins(monkeypatch):
    monkeypatch.delenv("MAX_RUNTIME_SECONDS", raising=False)
    assert Config().max_runtime_s == 100
    monkeypatch.setenv("MAX_RUNTIME_SECONDS", "1800")
    assert Config().max_runtime_s == 1800


def test_env_example_has_the_default_budget():
    """With --env-file the copied value replaces the default."""
    assert "MAX_RUNTIME_SECONDS=100\n" in (ROOT / ".env.example").read_text(encoding="utf-8")


def test_default_deadlines(env, stub_url, monkeypatch, clock):  # noqa: F811
    monkeypatch.delenv("MAX_RUNTIME_SECONDS", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    start, seen = clock.now, {}
    real_decide, real_summarize = llm_mod.MockLLM.decide, llm_mod.MockLLM.summarize

    def decide(self, ctx):
        seen["steps"] = self.deadline - start
        return real_decide(self, ctx)

    def summarize(self, *a, **k):
        seen["summary"] = self.deadline - start
        return real_summarize(self, *a, **k)

    monkeypatch.setattr(llm_mod.MockLLM, "decide", decide)
    monkeypatch.setattr(llm_mod.MockLLM, "summarize", summarize)
    run(Config(job_id="job-dl", url=stub_url, persona="non_tech_user", max_steps=2))
    assert seen == {"steps": 75, "summary": 100}
    assert TASK_TIMEOUT_S - seen["summary"] >= STARTUP_S


def test_worst_case_leaves_room_for_container_start(env, stub_url, monkeypatch, clock):  # noqa: F811
    """A decision arrives at the last moment and its action is slow and leaves the site."""
    monkeypatch.delenv("MAX_RUNTIME_SECONDS", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    start = clock.now
    real_decide = llm_mod.MockLLM.decide

    def late_decide(self, ctx):
        clock.now = self.deadline
        return real_decide(self, ctx)

    def slow_perform(self, action):
        clock.now += SLOW_ACTION_S
        return "failed: left the allowed site; went back"

    monkeypatch.setattr(llm_mod.MockLLM, "decide", late_decide)
    monkeypatch.setattr(agent_mod.BrowserSession, "perform", slow_perform)
    run(Config(job_id="job-wc", url=stub_url, persona="non_tech_user"))
    assert clock.now - start + STARTUP_S <= TASK_TIMEOUT_S, clock.now - start


# ---------- R2: image default ----------
def test_docker_image_defaults_to_the_mock():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.findall(r"\bLLM_PROVIDER=(\S+)", "\n".join(
        ln for ln in text.splitlines() if not ln.startswith("#"))) == ["mock"]


# ---------- R3: a mock run says so ----------
def _mock_warnings(caplog):
    return [r.getMessage() for r in caplog.records
            if r.levelno == logging.WARNING and r.name.startswith("ux_agent") and "mock" in r.getMessage()]


def test_mock_run_warns_once_and_is_named_in_debug(env, stub_url, caplog):
    cfg = Config(job_id="job-w", url=stub_url, persona="non_tech_user", max_steps=2)
    run(cfg)
    warnings = _mock_warnings(caplog)
    assert len(warnings) == 1 and "simulated" in warnings[0], warnings
    assert json.loads((env / cfg.report_prefix / "debug.json").read_text())["llm"] == "mock"


def test_other_providers_do_not_warn_about_the_mock(env, stub_url, monkeypatch, caplog, clock):  # noqa: F811
    _fake_gemini(monkeypatch, clock, lambda n: (1, "ok"))
    cfg = Config(job_id="job-r", url=stub_url, persona="non_tech_user", max_steps=2)
    run(cfg)
    assert _mock_warnings(caplog) == []
    assert json.loads((env / cfg.report_prefix / "debug.json").read_text())["llm"] == "gemini"
