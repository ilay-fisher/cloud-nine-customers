"""Handoff provider: the worker pauses at each step, writes the screenshot + prompt to a folder,
and waits for a decision file written by an outside reasoner (for now: Claude, until we have an API key).
Written before the implementation."""
import json
import threading
import time

import pytest

from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.llm import HandoffLLM, StepContext, make_llm
from ux_agent.personas import get_persona
from ux_agent.report import validate_report

DECISION = {"thought": "I see the Samsung for $360, I'll open it.", "action": {"type": "click", "elementId": 15},
            "frictionSeverity": "LOW", "issueDescription": "", "recommendation": "", "goalAchieved": False}


@pytest.fixture
def ctx():
    return StepContext(get_persona("non_tech_user"), "Find a phone under $400", "en", 2, 10, "https://shop/", "STORE",
                       [{"id": 15, "tag": "a", "text": "Samsung galaxy s6", "href": "prod.html?idp_=1", "type": None}],
                       b"\x89PNGfake")


def _answer_later(path, payload, delay=0.2):
    def w():
        time.sleep(delay)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload))
        tmp.rename(path)
    threading.Thread(target=w, daemon=True).start()


def test_decide_writes_request_and_reads_decision(tmp_path, ctx):
    llm = HandoffLLM(tmp_path, timeout_s=5, poll_s=0.05)
    _answer_later(tmp_path / "step_2.decision.json", DECISION)
    d = llm.decide(ctx)
    assert d["action"] == {"type": "click", "elementId": 15, "value": ""}
    assert d["thought"].startswith("I see the Samsung")
    assert (tmp_path / "step_2.png").read_bytes() == b"\x89PNGfake"
    prompt = (tmp_path / "step_2.prompt.txt").read_text()
    assert "Find a phone under $400" in prompt and "[15] a \"Samsung galaxy s6\"" in prompt
    assert "non_tech_user" in prompt  # system prompt (persona) included


def test_decide_times_out_without_decision(tmp_path, ctx):
    llm = HandoffLLM(tmp_path, timeout_s=0.3, poll_s=0.05)
    with pytest.raises(TimeoutError):
        llm.decide(ctx)


def test_bad_decision_is_normalized(tmp_path, ctx):
    llm = HandoffLLM(tmp_path, timeout_s=5, poll_s=0.05)
    _answer_later(tmp_path / "step_2.decision.json", {"thought": "hm", "action": {"type": "fly"}, "frictionSeverity": "x"})
    d = llm.decide(ctx)
    assert d["action"]["type"] == "give_up" and d["frictionSeverity"] == "LOW"


def test_summarize_reads_summary_file(tmp_path):
    llm = HandoffLLM(tmp_path, timeout_s=5, poll_s=0.05)
    _answer_later(tmp_path / "summary.decision.json", {"summary": "Easy enough.", "uxScore": 140})
    steps = [{"stepNumber": 1, "frictionSeverity": "LOW", "thought": "ok", "issueDescription": ""}]
    s = llm.summarize(get_persona("non_tech_user"), "goal", "en", steps, True)
    assert s == {"summary": "Easy enough.", "uxScore": 100, "stepCritiques": []}
    assert "GOAL: goal" in (tmp_path / "summary.prompt.txt").read_text()


def test_jpeg_screenshot_gets_jpg_extension(tmp_path, ctx):
    llm = HandoffLLM(tmp_path, timeout_s=5, poll_s=0.05)
    ctx.image, ctx.image_mime = b"\xff\xd8jpeg", "image/jpeg"
    _answer_later(tmp_path / "step_2.decision.json", DECISION)
    llm.decide(ctx)
    assert (tmp_path / "step_2.jpg").read_bytes() == b"\xff\xd8jpeg"
    assert not (tmp_path / "step_2.png").exists()
    assert str(tmp_path / "step_2.jpg") in (tmp_path / "step_2.prompt.txt").read_text()
    assert llm.usage == {"calls": 1, "inputTokens": 0, "outputTokens": 0}


def test_text_mode_writes_no_screenshot(tmp_path, ctx):
    llm = HandoffLLM(tmp_path, timeout_s=5, poll_s=0.05)
    ctx.image = None
    _answer_later(tmp_path / "step_2.decision.json", DECISION)
    llm.decide(ctx)
    assert not list(tmp_path.glob("step_2.[pj]*g"))
    prompt = (tmp_path / "step_2.prompt.txt").read_text()
    assert "No screenshot this step" in prompt and "Screenshot: " not in prompt


def test_summary_writes_review_images_and_returns_critiques(tmp_path):
    llm = HandoffLLM(tmp_path, timeout_s=5, poll_s=0.05)
    crit = {"stepNumber": 1, "frictionSeverity": "HIGH", "issueDescription": "pale", "recommendation": "darker"}
    _answer_later(tmp_path / "summary.decision.json", {"summary": "s", "uxScore": 50, "stepCritiques": [crit]})
    s = llm.summarize(get_persona("non_tech_user"), "goal", "en", [], False,
                      images=[(1, b"\xff\xd8a", "image/jpeg")])
    assert s["stepCritiques"] == [crit]
    assert (tmp_path / "summary_step_1.jpg").read_bytes() == b"\xff\xd8a"
    assert "summary_step_1.jpg" in (tmp_path / "summary.prompt.txt").read_text()


def test_full_run_with_handoff(env, stub_url, monkeypatch):
    """run() with the handoff provider, answered by another thread, gives a valid report and debug.json."""
    handoff = env / "handoff"
    monkeypatch.setenv("LLM_PROVIDER", "handoff")
    monkeypatch.setenv("HANDOFF_DIR", str(handoff))
    monkeypatch.setenv("HANDOFF_TIMEOUT_SECONDS", "20")
    stop = threading.Event()

    def reasoner():
        answers = {
            "step_1": {**DECISION, "action": {"type": "scroll", "value": "down"}, "frictionSeverity": "MEDIUM"},
            "step_2": {**DECISION, "action": {"type": "done"}, "goalAchieved": True},
            "summary": {"summary": "Fine.", "uxScore": 80, "stepCritiques": [
                {"stepNumber": 1, "frictionSeverity": "HIGH", "issueDescription": "i", "recommendation": "r"}]},
        }
        while answers and not stop.is_set():
            for key in list(answers):
                if (handoff / f"{key}.prompt.txt").exists():
                    tmp = handoff / f"{key}.tmp"
                    tmp.write_text(json.dumps(answers.pop(key)))
                    tmp.rename(handoff / f"{key}.decision.json")
            time.sleep(0.02)

    t = threading.Thread(target=reasoner, daemon=True)
    t.start()
    try:
        cfg = Config(job_id="t-handoff", url=stub_url, persona="non_tech_user", max_steps=3)
        report = run(cfg)
    finally:
        stop.set()
        t.join(timeout=5)
    assert validate_report(report) == [], report
    assert report["status"] == "COMPLETED" and report["summary"] == "Fine."
    assert [s["frictionSeverity"] for s in report["steps"]] == ["HIGH", "LOW"]
    debug = json.loads((env / cfg.report_prefix / "debug.json").read_text())
    assert debug["llm"] == "handoff" and debug["goalAchieved"] and debug["usage"]["calls"] == 3
    assert (handoff / "step_1.jpg").read_bytes()[:2] == b"\xff\xd8"


def test_make_llm_handoff(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "handoff")
    monkeypatch.setenv("HANDOFF_DIR", str(tmp_path / "h"))
    monkeypatch.setenv("HANDOFF_TIMEOUT_SECONDS", "42")
    llm = make_llm(Config())
    assert isinstance(llm, HandoffLLM) and llm.name == "handoff"
    assert llm.dir == tmp_path / "h" and llm.timeout_s == 42
