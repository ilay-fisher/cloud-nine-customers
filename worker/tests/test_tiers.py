"""Two model tiers (cheap step model, stronger summary/critique model), text-only mode,
token usage accounting, critique merge. Written before the implementation."""
import io
import json
import os

import pytest

from ux_agent import llm as llm_mod
from ux_agent.agent import run
from ux_agent.config import Config
from ux_agent.llm import GeminiLLM, StepContext, make_llm
from ux_agent.personas import get_persona
from ux_agent.report import merge_critiques

STEP = {"thought": "t", "action": {"type": "click", "elementId": 1}, "frictionSeverity": "LOW",
        "issueDescription": "", "recommendation": "", "goalAchieved": False}
SUMMARY = {"summary": "s", "uxScore": 60, "stepCritiques": [
    {"stepNumber": 1, "frictionSeverity": "HIGH", "issueDescription": "pale button", "recommendation": "make it blue"}]}


def _resp(payload):
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}}
    return io.BytesIO(json.dumps(body).encode())


@pytest.fixture
def http(monkeypatch):
    calls, queue = [], []

    def urlopen(req, timeout=None):
        calls.append(req)
        return queue.pop(0)

    monkeypatch.setattr(llm_mod.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    return calls, queue


def _ctx(image=b"\xff\xd8jpeg", mime="image/jpeg"):
    return StepContext(get_persona("non_tech_user"), "g", "en", 1, 10, "u", "t",
                       [{"id": 1, "tag": "a", "text": "x", "href": None, "type": None, "hints": []}],
                       image, image_mime=mime)


def test_step_and_summary_use_different_models(http):
    calls, queue = http
    queue.extend([_resp(STEP), _resp(SUMMARY)])
    m = GeminiLLM("cheap-model", summary_model="strong-model")
    m.decide(_ctx())
    s = m.summarize(get_persona("non_tech_user"), "g", "en", [], False,
                    images=[(1, b"\xff\xd8a", "image/jpeg"), (2, b"\xff\xd8b", "image/jpeg")])
    assert calls[0].full_url.endswith("/models/cheap-model:generateContent")
    assert calls[1].full_url.endswith("/models/strong-model:generateContent")
    parts = json.loads(calls[1].data)["contents"][0]["parts"]
    assert sum("inlineData" in p for p in parts) == 2                 # critique model sees the key screenshots
    assert s["stepCritiques"][0]["frictionSeverity"] == "HIGH"


def test_jpeg_mime_is_forwarded(http):
    calls, queue = http
    queue.append(_resp(STEP))
    GeminiLLM("m").decide(_ctx())
    part = json.loads(calls[0].data)["contents"][0]["parts"][1]
    assert part["inlineData"]["mimeType"] == "image/jpeg"


def test_text_only_mode_sends_no_image(http):
    calls, queue = http
    queue.append(_resp(STEP))
    GeminiLLM("m").decide(_ctx(image=None))
    parts = json.loads(calls[0].data)["contents"][0]["parts"]
    assert len(parts) == 1 and "inlineData" not in parts[0]


def test_usage_is_counted(http):
    calls, queue = http
    queue.extend([_resp(STEP), _resp(SUMMARY)])
    m = GeminiLLM("m")
    m.decide(_ctx())
    m.summarize(get_persona("non_tech_user"), "g", "en", [], False)
    assert m.usage == {"calls": 2, "inputTokens": 20, "outputTokens": 10}


def test_make_llm_reads_summary_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "cheap")
    monkeypatch.setenv("GEMINI_SUMMARY_MODEL", "strong")
    m = make_llm(Config())
    assert (m.model, m.summary_model) == ("cheap", "strong")


def test_merge_critiques_overrides_by_step_number():
    steps = [{"stepNumber": 1, "frictionSeverity": "LOW", "issueDescription": "", "recommendation": ""},
             {"stepNumber": 2, "frictionSeverity": "MEDIUM", "issueDescription": "a", "recommendation": "b"}]
    merge_critiques(steps, SUMMARY["stepCritiques"] + [{"stepNumber": 9, "frictionSeverity": "HIGH"},
                                                       {"stepNumber": 2, "frictionSeverity": "BOGUS"}])
    assert steps[0] == {"stepNumber": 1, "frictionSeverity": "HIGH", "issueDescription": "pale button",
                        "recommendation": "make it blue"}
    assert steps[1]["frictionSeverity"] == "MEDIUM"                     # invalid severity ignored


@pytest.mark.parametrize("mode", ["hybrid", "text"])
def test_observation_stats_in_debug(env, stub_url, monkeypatch, mode):
    monkeypatch.setenv("OBSERVATION_MODE", mode)
    cfg = Config(job_id=f"obs-{mode}", url=stub_url, persona="non_tech_user", max_steps=3)
    report = run(cfg)
    assert report["status"] == "COMPLETED"
    debug = json.loads((env / "reports" / cfg.job_id / cfg.persona / "debug.json").read_text())
    obs = debug["observation"]
    assert obs["mode"] == mode
    assert obs["pngBytes"] > 0
    if mode == "hybrid":
        assert 0 < obs["imageBytesSent"] < obs["pngBytes"]
    else:
        assert obs["imageBytesSent"] == 0
    assert obs["promptChars"] > 0
    # screenshots in the report stay full-quality PNG (contract unchanged)
    assert (env / report["steps"][0]["screenshotKey"]).read_bytes()[:4] == b"\x89PNG"
