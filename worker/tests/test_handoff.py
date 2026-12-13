"""Handoff provider: the worker pauses at each step, writes the screenshot + prompt to a folder,
and waits for a decision file written by an outside reasoner (for now: Claude, until we have an API key).
Written before the implementation."""
import json
import threading
import time

import pytest

from ux_agent.config import Config
from ux_agent.llm import HandoffLLM, StepContext, make_llm
from ux_agent.personas import get_persona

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
    assert s == {"summary": "Easy enough.", "uxScore": 100}
    assert "GOAL: goal" in (tmp_path / "summary.prompt.txt").read_text()


def test_make_llm_handoff(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "handoff")
    monkeypatch.setenv("HANDOFF_DIR", str(tmp_path / "h"))
    monkeypatch.setenv("HANDOFF_TIMEOUT_SECONDS", "42")
    llm = make_llm(Config())
    assert isinstance(llm, HandoffLLM) and llm.name == "handoff"
    assert llm.dir == tmp_path / "h" and llm.timeout_s == 42
